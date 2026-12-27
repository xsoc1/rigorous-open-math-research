import {ReactNode,startTransition,useEffect,useMemo,useState} from "react"
import {flushSync} from "react-dom"
import {ArrowUpRight,BookOpen,ChevronRight,Printer} from "lucide-react"
import {Actions,Source,Survey,call,roles,stateNames} from "./model"
import {Markdown} from "./read"
import {Feedback} from "./feedback"
import {Proposition} from "./links"
import "./survey.css"

const statuses:Record<string,string>={lead:"待核原文",read:"已对照",used:"已吸纳",disputed:"有争议"}
const date=(s:string)=>new Date(s).toLocaleString("zh-CN",{dateStyle:"medium",timeStyle:"short"})

function Claim({api,id}:{api:Actions,id:string}){
	const title=api.data.reading[id]?.title
	return title?<Proposition id={id}>{title}</Proposition>:<span>{id}</span>
}

function Attached({api,ids}:{api:Actions,ids:string[]}){
	return <div className="inline connected">{ids.map(k=><Claim key={k} api={api} id={k}/>)}</div>
}

function Original({url,api}:{url:string,api:Actions}){
	return <><button className="link" title={url} onClick={()=>call(api.root,"source-url",{url}).catch(e=>api.notify(String(e)))}>打开原文 <ArrowUpRight/></button><span className="print-url">{url}</span></>
}

function Citation({api,item,archive=false}:{api:Actions,item:Source,archive?:boolean}){
	return <div className="survey-reference">
		<strong>{item.title}</strong>
		<p>{[item.version,item.locator].filter(Boolean).join(" · ")}</p>
		<Markdown text={item.impact}/>
		<div className="inline">{item.url&&<Original url={item.url} api={api}/>}
			{!archive&&item.path&&<button className="action" onClick={()=>api.open(item.path!)}>阅读材料 <ArrowUpRight/></button>}</div>
		{!archive&&<Attached api={api} ids={item.claims}/>}
	</div>
}

export function ProgressNotes({api}:{api:Actions}){
	const d=api.data.research
	if(!d)return null
	const show=(ids:string[])=>ids.filter(k=>Object.hasOwn(api.data.reading,k))
	const main=show(d.main),front=show(d.frontier)
	const sources=Object.entries(d.sources),topics=Object.entries(d.topics)
	if(!main.length&&!front.length&&!topics.length&&!sources.length&&!d.hasSurvey)return null
	return <div className="discoveries">
		{d.hasSurvey&&<div className="inline"><button className="action" onClick={()=>api.go("survey")}><BookOpen/>阅读研究综述 <ChevronRight/></button>
			{!!d.revisit.length&&<small>{d.revisit.length} 节待核对</small>}</div>}
		{main.length>0&&<><h3>主要成果</h3><Attached api={api} ids={main}/></>}
		{front.length>0&&<><h3>研究前沿</h3>{front.map(k=>{
			const r=api.data.claims.find(r=>r.id===k)!
			return <div className="open-question" key={k}><Claim id={k} api={api}/><Markdown text={r.gap||r.text}/></div>
		})}</>}
		{!!topics.length&&<><h3>专题论证</h3>{topics.map(([k,t])=><div key={k} className="paper-row">
			<button className="action" onClick={()=>api.open(t.path)}>{t.title} <ArrowUpRight/></button>
			{t.obstacle&&<Markdown text={t.obstacle+"　**重访条件**　"+t.revisit}/>}
			<Attached api={api} ids={t.claims}/></div>)}</>}
		{!!sources.length&&<><h3>相关研究进展</h3>{sources.map(([k,item])=><details key={k} className="paper-row">
			<summary><small>{statuses[item.status]}</small>{item.title}</summary><Citation api={api} item={item}/></details>)}</>}
	</div>
}

export function CheckQueue({api}:{api:Actions}){
	const {lean,research}=api.data
	const now=lean?.desk_now,back=lean?.review_return,chain=now?.chain,current=lean?.current,queue=lean?.delivery
	const proofs=back&&api.data.claims.find(c=>c.id===back.claim)?.files.filter(f=>f.role==="proof"&&f.state==="same")
	const step=current?.progress
	const active=step&&now?.focus===current?.claim&&now?.state==="checking"
	const phase=step&&({sources:"整理源码",verify:"Lean 逐项核验",recheck:"复查版本与公理",evidence:"核对最终原件"})[step.phase]
	const detailsNeeded=!active||!!now?.missing_targets?.length||!!Object.keys(now?.migrations||{}).length||
		Object.values(now?.closure||{}).some(item=>item.issue||item.unbound||item.other?.length)
	const replaced=Object.entries(lean?.corrections||{})
	const [expanded,expand]=useState(false)
	const totals=chain&&[chain.strict&&chain.strict+" 项严格核验",chain.external&&chain.external+" 项依赖外引",
		chain.needs_check&&chain.needs_check+" 项待核对"].filter(Boolean).join("，")
	return <>
		{queue?.items?.length?<section className="handoff-list">
			<div className="bar"><h3>复核交接 <small>{queue.pending} 项</small></h3>
				{queue.items.length>3&&<button className="link" onClick={()=>expand(!expanded)}>{expanded?"收起":"查看全部"}</button>}
			</div>
			{(expanded?queue.items:queue.items.slice(0,3)).map(item=><div className="handoff-item" key={item.id}>
				<span><Claim api={api} id={item.id}/></span>
				<strong>{item.action}</strong>
				{back?.claim===item.id&&<details>
					<summary>{back.verdict==="INCOMPLETE"?"查看待补材料":"查看退修意见"}</summary>
					<Feedback api={api} note={back}/>
					{!back.findings?.length&&proofs?.length===1&&<button className="link" onClick={()=>api.open(proofs[0].path)}>对照送审原稿 <ArrowUpRight/></button>}
				</details>}
			</div>)}
		</section>:back&&<div className="open-question"><small>{back.verdict==="INCOMPLETE"?"待补证":"需修改"} · 审阅意见</small>　<Claim api={api} id={back.claim}/>
			<Feedback api={api} note={back}/></div>}
		{now&&<details className="paper-row" open={detailsNeeded&&(!!now.inspect||!!now.next)}>
			<summary>{active?"查看本稿原件与前提":"本次复用核对 · "+(api.data.reading[now.focus]?.title||now.focus)}</summary>
			{chain&&<p>本次核对{chain.total>1?"本项及 "+(chain.total-1)+" 项前提":"本项"}：{totals}。</p>}
			{now.next&&(!active||now.missing_targets?.length)&&(!queue||queue.claims[0]!==now.start||queue.state!==now.state)&&<p>{now.next}{now.missing_targets?.length?"："+now.missing_targets.join("、"):""}</p>}
			{Object.entries(now.migrations||{}).map(([key,to])=><p key={key}>
				<Claim api={api} id={key}/> 的后继版本：<Claim api={api} id={to}/>。请逐项核对引用。</p>)}
			<small>与登记版本一致的原件数 / 应有原件数。复核只覆盖各命题所列的范围。</small>
			{Object.entries(now.closure).map(([k,item])=>{
				const row=api.data.claims.find(c=>c.id===k)
				return <div key={k} className="co-proof">
					<div className="bar"><Claim api={api} id={k}/><small>{row?.check?.label||"缺少命题"}　{item.unbound?item.unbound+" 份未绑定":item.localSources?(item.localSources.total-item.localSources.unavailable)+" / "+item.localSources.total+" 份源码":item.files!==undefined&&item.same+" / "+item.files}</small></div>
					{item.issue&&<p>{item.issue}</p>}
					{item.other?.map(f=><details key={f.path} className="proof-path">
						<summary>{roles[f.role]} · {stateNames[f.state]} · 查看路径</summary><code>{f.path}</code>
					</details>)}
				</div>
			})}
			{!!now.omitted&&<small>另有 {now.omitted} 项已计入汇总，未在此展开。</small>}
		</details>}
		{!!research?.affected.length&&<div className="gap">所用来源有争议，暂停引用以下结果，待复核原文和下游论证。<Attached api={api} ids={research.affected}/></div>}
		{current&&<div className="paper-row">
			{current.status==="planned"?"已列出核验目标":current.status==="checking"?(phase||"等待核验结果"):"核验未完成"}　<Claim api={api} id={current.claim}/>
			{step&&<div className="run-progress" role="status">
				<progress aria-label={phase} value={step.done} max={step.total}/>
				<span>{step.phase==="verify"&&step.done<step.total?"正在核验第 "+(step.done+1)+" 项，共 "+step.total+" 项":
					step.phase==="recheck"?"已复查 "+step.done+" / "+step.total+" 项":step.total+" 项"}</span>
			</div>}
			{!!current.attention?.length&&<details className="citation-notice">
				<summary>正文中值得对照的表述 · {current.attention.length} 处</summary>
				{current.attention.map((f,i)=><p key={i}>第 {f.line} 行 · {f.question}</p>)}
				{current.proof&&<button className="link" onClick={()=>api.open(current.proof!)}>阅读原稿</button>}
			</details>}
		</div>}
		{lean?.suspended?.map(s=><div className="open-question" key={s.claim}>
			<small>暂缓 · {s.kind==="math"?"数学缺口":"工具受阻"}</small>　<Claim api={api} id={s.claim}/>
			<Markdown text={s.reason+"　**恢复条件**　"+s.until}/></div>)}
		{!!replaced.length&&<details className="paper-row"><summary>已有核验后继的原稿 · {replaced.length}</summary>
			<p>原稿保留自己的复核等级。引用方核对过声明后，再换用新版。</p>
			{replaced.map(([key,to])=><div className="bar" key={key}><Claim api={api} id={key}/> → <Claim api={api} id={to}/></div>)}</details>}
		{!!lean?.debt.length&&<details className="paper-row"><summary>待整项核验 · {lean.debt.length}　<small>按直接引用次数排列</small></summary>
			{lean.debt.map(d=><div className="bar" key={d.id}><Claim api={api} id={d.id}/><small>{d.uses} 项使用</small></div>)}</details>}
	</>
}

function Article({api,book,archive}:{api:Actions,book:Survey,archive:boolean}){
	const [active,set]=useState("part-0")
	// Paint the opening first. Navigation and print may demand the entire article immediately.
	const [complete,finish]=useState(false)
	function jump(id:string){
		if(!document.getElementById(id))flushSync(()=>finish(true))
		document.getElementById(id)?.scrollIntoView({block:"start"})
	}
	useEffect(()=>{
		if(complete)return
		let frame=requestAnimationFrame(()=>{frame=requestAnimationFrame(()=>startTransition(()=>finish(true)))})
		const print=()=>flushSync(()=>finish(true))
		window.addEventListener("beforeprint",print)
		return ()=>{cancelAnimationFrame(frame);window.removeEventListener("beforeprint",print)}
	},[complete])
	const [tip,peek]=useState<{title:string,text:string,x:number,y:number}>()
	useEffect(()=>{
		const scroll=document.querySelector("main")!
		const update=()=>{
			const list=[...document.querySelectorAll<HTMLElement>(".survey-text>section")]
			const last=complete&&scroll.scrollHeight-scroll.scrollTop-scroll.clientHeight<3
			const node=last?list.at(-1):list.filter(n=>n.getBoundingClientRect().top<scroll.getBoundingClientRect().top+100).at(-1)
			set(node?.id||"part-0");peek(undefined)
		}
		scroll.addEventListener("scroll",update)
		return ()=>scroll.removeEventListener("scroll",update)
	},[book,complete])
	const symbols=Object.entries(book.symbols),refs=Object.entries(book.sources)
	const list=book.sections.map((s,i)=>({label:i?s.title:"篇首",id:"part-"+i,warn:!!s.issues.length}))
	if(symbols.length)list.push({label:"附录 A　记号与约定",id:"notation",warn:false})
	if(refs.length)list.push({label:"附录 B　参考文献",id:"references",warn:false})
	function anchor(id:string,label:ReactNode){
		const cut=id.indexOf("-"),kind=id.slice(0,cut),key=id.slice(cut+1)
		if(kind==="claim"&&!archive&&Object.hasOwn(api.data.reading,key))return <Proposition className="link" id={key}>{label}</Proposition>
		const topic=api.data.research?.topics[key]
		if(kind==="topic"&&topic?.path&&!archive)return <button className="link" onClick={()=>api.open(topic.path)}>{label}</button>
		const source=kind==="ref"&&book.sources[key],sym=kind==="sym"&&book.symbols[key]
		const preview=source?{title:source.title,text:[source.version,source.locator].filter(Boolean).join(" · ")}:sym?{title:sym.name,text:sym.meaning}:null
		if(!preview)return <span>{label}</span>
		function enter(el:HTMLElement){
			const r=el.getBoundingClientRect()
			if(api.preview&&preview)peek({...preview,x:Math.min(innerWidth-370,r.left),y:r.bottom+180<innerHeight?r.bottom+8:r.top-174})
		}
		return <button className="link reference-anchor" onPointerEnter={e=>enter(e.currentTarget)} onFocus={e=>enter(e.currentTarget)}
			onPointerLeave={()=>peek(undefined)} onBlur={()=>peek(undefined)} onClick={()=>{peek(undefined);jump(id)}}>{label}</button>
	}
	// Scrolling the contents or hovering a citation must not re-typeset the paper.
	const parts=useMemo(()=>book.sections.map((s,i)=><section key={i} id={"part-"+i}>
				{i?<h2>{s.title}</h2>:<h1>{s.title}</h1>}
				{s.issues.length>0&&<div className="survey-warning">{s.issues.join(" · ")}</div>}
				<Markdown text={s.text} path="docs/living-survey.md" open={archive?undefined:api.open} anchor={anchor}/>
			</section>),[api.root,api.data,api.open,book,archive])
	const appendices=useMemo(()=><>
			{symbols.length>0&&<section id="notation"><h2>附录 A　记号与约定</h2>{symbols.map(([k,v])=>
				<div className="notation-row" key={k} id={"sym-"+k}><Markdown text={v.name}/><Markdown text={v.meaning}/></div>)}</section>}
			{refs.length>0&&<section id="references"><h2>附录 B　参考文献</h2>
				{refs.map(([k,item])=><div key={k} id={"ref-"+k}><Citation api={api} item={item} archive={archive}/></div>)}</section>}
		</>,[api,book,archive])
	return <div className="survey-layout"><nav aria-label="综述目录"><h3>目录</h3>
		{list.map(item=><button key={item.id} aria-current={item.id===active} onClick={()=>jump(item.id)}>{item.label}{item.warn&&<i title="本节待核对"/>}</button>)}</nav>
		<article className="survey-text" aria-busy={!complete}>
			{complete?parts:parts.slice(0,2)}
			{complete&&appendices}
		</article>
		{tip&&api.preview&&<aside role="tooltip" className="survey-tip" style={{left:tip.x,top:tip.y}}><Markdown text={"**"+tip.title+"**\n\n"+tip.text}/></aside>}
	</div>
}

export function SurveyView({api}:{api:Actions}){
	const [old,load]=useState<Survey>(),[key,choose]=useState("")
	const data=api.data,book=old||data.survey
	useEffect(()=>{
		if(!key){load(undefined);return}
		let current=true
		call<Survey>(api.root,"survey-history",{key}).then(b=>{if(current)load(b)}).catch(()=>{
			if(current){api.notify("未找到本机留存的该版综述");choose("")}
		})
		return ()=>{current=false}
	},[key,api.root])
	if(!book)return <><div className="heading"><h1>研究综述</h1></div>
		<p>{data.research?.hasSurvey?"正在读取综述…":"本项目尚无独立综述。可先阅读研究目标和已有调研。"}</p>
		<div className="inline actions"><button className="action" onClick={()=>api.go("home")}>研究总览 <ArrowUpRight/></button>
			{data.files.some(f=>f.path==="literature/survey.md")&&<button className="action" onClick={()=>api.open("literature/survey.md")}>开题调研 <ArrowUpRight/></button>}</div>
		<ProgressNotes api={api}/></>
	return <div className="survey">
		<div className="survey-bar"><small>{old?"历史留稿":"正文修订"} · {date(old?.synced||book.updated)}{book.synced&&!old?"　编校于 "+date(book.synced):""}</small>
			<div className="spacer"/>
			{!!data.survey?.history.length&&<select aria-label="综述版本" value={key} onChange={e=>{choose(e.target.value);document.querySelector("main")?.scrollTo(0,0)}}>
				<option value="">当前版本</option>{[...data.survey.history].reverse().map((h,i)=><option key={h.key} value={h.key}>{date(h.date)} · 版本 {data.survey!.history.length-i}</option>)}</select>}
			<button className="outline" title="在打印窗口中选择另存为 PDF" onClick={()=>window.print()}><Printer/>打印 / PDF</button>
		</div>
		<Article api={api} book={book} archive={!!old} key={old?.synced||"live"}/>
	</div>
}
