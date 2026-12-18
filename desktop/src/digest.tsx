import {useEffect,useMemo,useRef,useState} from "react"
import {ArrowUpRight,ChevronLeft,ChevronRight,RefreshCw,Search} from "lucide-react"
import {Actions,call} from "./model"
import {Markdown} from "./read"
import "./digest.css"

type Story=[string,string,number,string,string,string,string[]]
type Archive={rows:Story[],bundled:boolean,due:boolean,warning:string}
const size=30
const slot:Record<string,string>={am:"早刊",pm:"晚刊",sp:"专刊"}
const issue=(r:Story)=>r[0]+" · "+(slot[r[1]]||r[1])
const publicSite="https://xsoc1.github.io/math-frontier-digest/"

export function Digest({api}:{api:Actions})
{
	const [data,set]=useState<Archive>(),[query,search]=useState(""),[date,filter]=useState("")
	const [index,select]=useState(0),[busy,loading]=useState(false),[error,fail]=useState("")
	const list=useRef<HTMLDivElement>(null),body=useRef<HTMLElement>(null)
	const generation=useRef(0)
	async function refresh(force=false)
	{
		const token=++generation.current
		loading(true);fail("")
		try{
			if(!force){
				const local=await call<Archive>(api.root,"digest").catch(()=>null)
				if(token!==generation.current)return
				if(local){set(local);if(!local.due)return}
			}
			const fresh=await call<Archive>(api.root,"digest",{update:true,force})
			if(token!==generation.current)return
			set(fresh);fail(fresh.warning)
		}catch(e){if(token===generation.current)fail(String(e))}
		finally{if(token===generation.current)loading(false)}
	}
	useEffect(()=>{refresh();return ()=>{generation.current++}},[api.root])
	const open=(url:string)=>call(api.root,"source-url",{url}).catch(e=>api.notify(String(e)))
	const days=useMemo(()=>[...new Set(data?.rows.map(r=>r[0]))],[data])
	const rows=useMemo(()=>{
		const terms=query.trim().toLowerCase().split(/\s+/).filter(Boolean)
		return (data?.rows||[]).filter(r=>{
			if(date&&r[0]!==date)return false
			if(!terms.length)return true
			const haystack=r.join(" ").toLowerCase()
			return terms.every(t=>haystack.includes(t))
		})
	},[query,date,data])
	const page=Math.floor(index/size),row=rows[index]
	useEffect(()=>{list.current?.scrollTo(0,0)},[page,date,query])
	useEffect(()=>{body.current?.scrollTo(0,0)},[row])
	const parts=row?.[5].split("\n")||[]
	const info=parts.length>1&&parts[0].includes("｜")?parts.shift():""
	const labels=parts.at(-1)?.split(/\s+·\s+/)||[]
	const named=row&&row[6].length>0&&labels.length===row[6].length&&labels.every(t=>t.length<55&&!/[。！？]/.test(t))
	if(named)parts.pop()
	return <section className="digest">
		<div className="bar"><div><h1>数学日报</h1>
			<small>{data?(data.bundled?"内置快照":"本地副本")+" · 收录至 "+days[0]+" · "+data.rows.length.toLocaleString("en-US")+" 条":error?"暂无可用副本":"正在读取公开资料库…"}</small></div>
			<div className="inline"><button className="link" onClick={()=>open(publicSite)}>公开资料库 <ArrowUpRight/></button>
				<button className="ghost" disabled={busy} onClick={()=>refresh(true)}><RefreshCw className={busy?"spin":""}/>{busy?"正在更新":"更新资料"}</button></div></div>
		{error&&<p role="status" className="alert">{error}</p>}
		<div className="digest-tools"><div className="input"><Search/><input aria-label="检索日报" type="search" placeholder="搜索标题、正文、作者或原文网址" value={query} onChange={e=>{search(e.target.value);select(0)}}/></div>
			<select value={date} aria-label="收录日期" onChange={e=>{filter(e.target.value);select(0)}}><option value="">全部日期</option>{days.map(d=><option key={d}>{d}</option>)}</select></div>
		<div className="digest-pages">
			<section><div className="digest-list" ref={list}>
				{rows.slice(page*size,page*size+size).map((r,i)=><button key={i} aria-pressed={row===r} onClick={()=>select(page*size+i)}>
					<small>{issue(r)}</small>{r[3]}</button>)}</div>
				<div className="bar"><small>{rows.length?page*size+1:0}–{Math.min(rows.length,(page+1)*size)} / {rows.length}</small>
				<div className="inline"><button title="上一页" disabled={!page} onClick={()=>select((page-1)*size)}><ChevronLeft/></button>
				<button title="下一页" disabled={(page+1)*size>=rows.length} onClick={()=>select((page+1)*size)}><ChevronRight/></button></div></div>
			</section>
			<article ref={body}>{row?<><small>{issue(row)}　{row[4]}</small><h2>{row[3]}</h2>
				{info&&<p className="muted">{info}</p>}<Markdown text={parts.join("\n\n")}/>
				{row[6].length>0&&<footer><strong>原文与资料</strong>
					{row[6].map((url,i)=><button key={i} title={url} onClick={()=>open(url)}>{named?labels[i]:url.replace(/^https?:\/\//,"")}<ArrowUpRight/></button>)}</footer>}</>:data&&<p>没有匹配的报道。试试更短的关键词或改选日期。</p>}</article>
		</div>
	</section>
}
