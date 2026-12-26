import {ReactNode,useEffect,useLayoutEffect,useMemo,useRef,useState} from "react"
import {ArrowLeft,ArrowUpRight,Diamond,X} from "lucide-react"
import {Actions,Claim,Material,call,kinds} from "./model"
import {OpenClaim} from "./links"
import {Markdown} from "./read"
import {is_proof,markdown_path,passage,place_preview,proof_of,source_of} from "./statement"
import {Tier} from "./evidence"
import {Contract} from "./impact"
import {Purpose,Relations,Review} from "./outcome"
import "./peek.css"

type Hit={anchor:Element,id:string}
type Page={text:string,total:number,stamp:string}

export function use_source(api:Actions,file?:Material)
{
	const [page,load]=useState<Page>()
	const [error,fail]=useState("")
	const path=file?.path,stamp=api.data.files.find(f=>f.path===path)?.stamp
	useEffect(()=>{
		if(!path)return
		let keep=true
		load(undefined);fail("")
		call<Page>(api.root,"read",{path,offset:0}).then(result=>{
			if(!keep)return
			if(stamp&&result.stamp!==stamp)fail("原件已更新，请先刷新项目。")
			else load(result)
		}).catch(e=>{if(keep)fail(String(e))})
		return ()=>{keep=false}
	},[api.root,path,stamp])
	const section=useMemo(()=>page&&file?passage(file,page.text):undefined,[page,file])
	return {page,section,error}
}

function Card({api,row,anchor,show,close}:{api:Actions,row:Claim,anchor:Element,show:()=>void,close:()=>void})
{
	const file=proof_of(row)
	const title=api.data.reading[row.id].title
	const position=place_preview(anchor.getBoundingClientRect(),innerWidth,innerHeight)
	const action=is_proof(row,file)?"阅读证明":source_of(row)?"阅读原文":"查看条目"
	return <aside id="statement-preview" aria-label="命题预览" className="peek" style={position}>
		<div className="peek-top"><Diamond/><span>{kinds[row.kind]||"命题"}</span>
			<button aria-label="关闭预览" onClick={close}><X/></button></div>
		<div className="peek-text">
			<strong className="peek-title">{title}</strong>
			<Purpose row={row}/>
			{row.text?<Markdown text={row.text}/>:<p className="muted">未登记完整陈述。</p>}
			{row.gap&&<p className="boundary">{row.gap}</p>}
		</div>
		<div className="peek-end"><button className="action" onClick={show}>{action}<ArrowUpRight/></button>
			{row.check?.tier?<Tier row={row}/>:!file&&<small>{row.files.some(f=>f.role==="proof")?"证明文件待核":"未登记证明"}</small>}</div>
	</aside>
}

// A proof opens above the current page. Closing it preserves the scroll position,
// selected proposition, expanded premises and any search or graph filters.
function Manuscript({api,row,file,close,leave,show}:{api:Actions,row:Claim,file:Material,close:()=>void,leave:()=>void,show:(id:string)=>void})
{
	const ref=useRef<HTMLDialogElement>(null)
	const [notes,setNotes]=useState(true)
	const body=useRef<HTMLDivElement>(null)
	const {page,section,error}=use_source(api,file)
	const line=section?.line||1
	const title=api.data.reading[row.id].title
	useLayoutEffect(()=>{
		const el=ref.current!
		el.showModal()
		return ()=>el.close()
	},[])
	useLayoutEffect(()=>{
		const area=body.current
		const focus=area?.querySelector("[data-proof-start]")
		if(area)area.scrollTop=focus&&line>3?focus.getBoundingClientRect().top-area.getBoundingClientRect().top+area.scrollTop-30:0
	},[line,page])
	function read(path:string){leave();api.open(path)}
	const lines=page?.text.split("\n")||[]
	return <dialog ref={ref} className="manuscript" aria-label={title} onCancel={close}>
		<div className="bar manuscript-nav">
			<button className="quiet" onClick={close}><ArrowLeft/>返回</button>
			<strong>{is_proof(row,file)?"证明":"原文"} · {title}</strong>
			<button className="action" aria-pressed={notes} onClick={()=>setNotes(!notes)}>{notes?"收起侧栏":"展开侧栏"}</button>
			<button className="action" title={file.path} onClick={()=>read(file.path)}>在项目材料中打开<ArrowUpRight/></button>
		</div>
		<div className={notes?"sheet":"sheet reading-only"}>
		<div className="readbody" ref={body} tabIndex={0}>
			{error?<p className="alert">{error}</p>:!page?<p className="muted">正在读取原件…</p>:
				markdown_path(file.path)?<Markdown text={page.text} path={file.path} names={api.data.reading} open={read} line={line}/>:
				<pre>{lines.slice(0,line-1).map(s=>s+"\n").join("")}<span data-proof-start="">{lines[line-1]}</span>{"\n"+lines.slice(line).join("\n")}</pre>}
			{page&&page.total>64000&&<button className="action" onClick={()=>read(file.path)}>在项目材料中继续阅读 <ArrowUpRight/></button>}
		</div>
		{notes&&<aside className="margin-notes result-side">
			<h3>命题</h3><Purpose row={row}/><Markdown text={row.text}/><Contract value={row.interface}/>
			{row.gap&&<p className="boundary">{row.gap}</p>}
			<Review api={api} row={row}/><Relations row={row} api={api} compact read={read}/>
		</aside>}</div>
		{api.preview&&<Hover api={api} show={show}/>}
	</dialog>
}

function Hover({api,show}:{api:Actions,show:(id:string)=>void})
{
	const [hit,set]=useState<Hit>()
	const rows=useMemo(()=>new Map(api.data.claims.map(row=>[row.id,row])),[api.data])
	useEffect(()=>{
		let timer=0
		const clear=()=>window.clearTimeout(timer)
		function dismiss(){clear();set(undefined)}
		function enter(e:PointerEvent|FocusEvent)
		{
			if(!(e.target instanceof Element)||document.querySelector("dialog[open]:not(.manuscript)"))return
			if("pointerType" in e&&(e.pointerType==="touch"||e.buttons))return
			if(e.target.closest(".peek")){clear();return}
			const anchor=e.target.closest("[data-claim]")
			const id=anchor?.getAttribute("data-claim")
			if(!anchor||!id||!rows.has(id))return
			if(e.type==="focusin"&&!anchor.matches(":focus-visible"))return
			if(e.relatedTarget instanceof Node&&anchor.contains(e.relatedTarget))return
			clear()
			if(anchor===hit?.anchor)return
			timer=window.setTimeout(()=>{if(anchor.isConnected)set({anchor,id})},220)
		}
		function leave(e:PointerEvent|FocusEvent)
		{
			const scope=e.target instanceof Element&&e.target.closest(".peek,[data-claim]")
			if(!scope||e.relatedTarget instanceof Node&&scope.contains(e.relatedTarget))return
			clear()
			timer=window.setTimeout(dismiss,180)
		}
		function scroll(e:Event)
		{
			if(!(e.target instanceof Element&&e.target.closest(".peek")))dismiss()
		}
		function escape(e:KeyboardEvent)
		{
			if(e.key==="Escape"&&hit){e.preventDefault();e.stopImmediatePropagation();dismiss()}
		}
		function click(e:Event)
		{
			if(!(e.target instanceof Element&&e.target.closest(".peek")))dismiss()
		}
		const events=new AbortController()
		const options={signal:events.signal,capture:true}
		document.addEventListener("map-preview",event=>{
			if(!(event.target instanceof HTMLElement))return
			const anchor=event.target,id=(event as CustomEvent<string|null>).detail
			clear()
			if(!id||!rows.has(id))timer=window.setTimeout(dismiss,180)
			else timer=window.setTimeout(()=>{if(anchor.isConnected)set({anchor,id})},220)
		},options)
		document.addEventListener("pointerover",enter,options)
		document.addEventListener("pointerout",leave,options)
		document.addEventListener("focusin",enter,options)
		document.addEventListener("focusout",leave,options)
		document.addEventListener("pointerdown",click,options)
		document.addEventListener("scroll",scroll,options)
		window.addEventListener("keydown",escape,options)
		window.addEventListener("resize",dismiss,options)
		window.addEventListener("blur",dismiss,options)
		hit?.anchor.setAttribute("aria-describedby","statement-preview")
		return ()=>{clear();events.abort();hit?.anchor.removeAttribute("aria-describedby")}
	},[hit,rows])
	const row=hit&&rows.get(hit.id)
	return hit&&row&&hit.anchor.isConnected?<Card api={api} anchor={hit.anchor} row={row} key={row.id}
		show={()=>{set(undefined);show(row.id)}} close={()=>set(undefined)}/>:null
}

export function ReadingLayer({api,children}:{api:Actions,children:ReactNode})
{
	const [stack,trail]=useState<string[]>([])
	const key=stack.at(-1)
	function open(id:string)
	{
		const row=api.data.claims.find(r=>r.id===id)
		if(!row)return
		if(source_of(row))trail(old=>old.at(-1)===id?old:[...old,id])
		else{trail([]);api.pick(id);api.go("home")}
	}
	const row=key?api.data.claims.find(r=>r.id===key):undefined
	const file=row&&source_of(row)
	return <OpenClaim.Provider value={open}>
		{children}
		{row&&file?<Manuscript key={key} row={row} file={file} api={api} show={open} close={()=>trail(old=>old.slice(0,-1))} leave={()=>trail([])}/>:api.preview&&<Hover api={api} show={open}/>}
	</OpenClaim.Provider>
}
