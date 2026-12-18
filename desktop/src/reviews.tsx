import {useEffect,useRef,useState} from "react"
import {ArrowUpRight,ChevronLeft,ChevronRight,Search,X} from "lucide-react"
import type {Actions,Batch,ReviewItem,ReviewPath} from "./model"
import {Markdown} from "./read"
import {Proposition} from "./links"
import {use_source} from "./peek"
import {markdown_path} from "./statement"
import {Review} from "./outcome"
import {first_path,labels,level,levels,review_status,select_items,stage,stages,steps,type Stage} from "./review"
import "./reviews.css"

type Selection={id:string,tab:ReviewPath}

function Lean({row}:{row:ReviewItem})
{
	const code=level(row)
	return <span className={"lean-state "+code}>{code==="local"?
		(row.steps?"局部 "+row.steps+" 步":"已查 "+row.targets+" 个目标"):levels[code]}</span>
}

function ReviewText({api,path}:{api:Actions,path:string})
{
	const {page,error}=use_source(api,{path,role:"note",state:"unbound",locator:""})
	if(error)return <p className="alert">{error}</p>
	if(!page)return <p className="muted">正在读取…</p>
	return <>
		{markdown_path(path)?<Markdown text={page.text} path={path} open={api.open}/>:<pre>{page.text}</pre>}
		{page.total>64000&&<button className="action" onClick={()=>api.open(path)}>在项目材料中继续阅读 <ArrowUpRight/></button>}
	</>
}

function ReviewReader({api,row,tab,index,total,move,change,close}:{
	api:Actions,row:ReviewItem,tab:ReviewPath,index:number,total:number,
	move:(delta:number)=>void,change:(tab:ReviewPath)=>void,close:()=>void})
{
	const ref=useRef<HTMLDialogElement>(null)
	useEffect(()=>{
		const dialog=ref.current!
		dialog.showModal()
		return ()=>dialog.close()
	},[])
	const path=row.paths[tab]
	const claim=api.data.claims.find(c=>c.id===(tab==="paper"?row.registered:row.claim))
	return <dialog ref={ref} className="review-reader" aria-label={row.title} onCancel={close}>
		<div className="bar manuscript-nav">
			<div className="inline">
				<button aria-label="上一篇" disabled={index<=0} onClick={()=>move(-1)}><ChevronLeft/></button>
				<span>{index<0?"已移出筛选":(index+1)+" / "+total}</span>
				<button aria-label="下一篇" disabled={index<0||index+1>=total} onClick={()=>move(1)}><ChevronRight/></button>
			</div>
			<strong>{tab==="paper"&&row.paperTitle||row.title}</strong>
			<button aria-label="返回审稿列表" onClick={close}><X/></button>
		</div>
		<div className="review-tabs">
			{(Object.keys(labels) as ReviewPath[]).filter(k=>row.paths[k]).map(k=>
				<button key={k} aria-pressed={tab===k} onClick={()=>change(k)}>{labels[k]}</button>)}
			<div className="spacer"/>
			{tab==="paper"&&<Lean row={row}/>}
			{path&&<button className="action" title={path} onClick={()=>api.open(path)}>项目材料<ArrowUpRight/></button>}
		</div>
		<div className="readbody" tabIndex={0} key={path}>
			{path?<ReviewText api={api} path={path}/>:<p>原件已变化，请返回列表重新核对。</p>}
			{claim&&(tab==="source"||tab==="paper")&&claim.files.some(f=>f.path===path)&&<Review api={api} row={claim}/>}
		</div>
	</dialog>
}

function List({api,batch}:{api:Actions,batch:Batch})
{
	const [filter,setFilter]=useState<Stage>("all"),[query,setQuery]=useState("")
	const [section,setSection]=useState(""),[lean,setLean]=useState("")
	const [selection,select]=useState<Selection>()
	const items=batch.items
	const total=items.length
	const sections=[...new Set(items.map(r=>r.section).filter(Boolean))]
	const counts=(s:Stage)=>items.filter(r=>stage(r,s)).length
	const audited=counts("audited"),external=items.filter(r=>r.lean==="external").length
	const list=select_items(items,filter,section,lean,query)
	const current=items.find(r=>r.id===selection?.id)
	const index=list.findIndex(r=>r.id===selection?.id)
	const unit=batch.implicit?"项":"篇"
	function show(row:ReviewItem,requested?:ReviewPath){
		const tab=first_path(row,requested)
		if(tab)select({id:row.id,tab})
	}
	if(!total)return <section className="batch"><h1>批量审稿</h1>
		<p>尚无审稿条目。登记带有手稿或证明的命题后，可在这里按项查看。</p>
		<p className="muted">如需限定一批稿件，可在项目中提供 state/review-batch.json。</p></section>
	return <section className="batch">
		<div className="bar batch-top">
			<h1>{batch.title}</h1>
			<button onClick={()=>setFilter("audited")} aria-label="筛选已有审核记录的条目">
				<span>已有审核记录</span><strong>{audited}</strong><span>/ {total} {unit}</span>
			</button>
		</div>
		<div className="audit-meter" role="progressbar" aria-label="已有审核记录" aria-valuenow={audited} aria-valuemin={0} aria-valuemax={total}>
			<i style={{width:(audited/total*100)+"%"}}/>
		</div>
		<div className="batch-filters" role="group" aria-label="按进度筛选">
			{stages.filter(s=>!batch.implicit||!(s==="rewritten"||s==="archive")).map(s=>
				<button key={s} aria-pressed={filter===s} onClick={()=>setFilter(s)}>{steps[s]}<b>{counts(s)}</b></button>)}
		</div>
		<p className="batch-hint">{batch.implicit?"按命题统计文字复审，未指定手稿批次。":"审核包括作者自查，同一篇可计入多栏。"}
			{external?"整项 Lean 中有 "+external+" 项依赖外引。":"局部步骤不计入整项 Lean。"}</p>
		<div className="batch-tools">
			<label className="input"><Search/><input aria-label="搜索稿件" type="search" placeholder="查找题名、编号或文件…" value={query} onChange={e=>setQuery(e.target.value)}/></label>
			{sections.length>0&&<select aria-label="专题" value={section} onChange={e=>setSection(e.target.value)}>
				<option value="">全部专题</option>{sections.map(s=><option key={s}>{s}</option>)}</select>}
			<select aria-label="Lean 范围" value={lean} onChange={e=>setLean(e.target.value)}>
				<option value="">全部 Lean 状态</option>
				{Object.entries(levels).map(([k,v])=><option key={k} value={k}>{v} · {items.filter(r=>level(r)===k).length}</option>)}
			</select>
			<span aria-live="polite">{list.length} {unit}</span>
		</div>
		<div className="batch-row batch-labels"><span>题名</span><span>{batch.implicit?"文字复审":"审稿状态"}</span><span>Lean 核验</span><span>材料</span></div>
		{list.map(r=>{
			const tab=first_path(r)
			return <div className={"batch-row"+(r.active?" current":"")} key={r.id}>
				<div>
					{batch.implicit&&r.claim?<Proposition id={r.claim} className="batch-title">{r.title}</Proposition>:
						<button className="batch-title" data-claim={r.claim||undefined} disabled={!tab} onClick={()=>show(r)}>{r.title}</button>}
					{r.section&&<small>{r.section}</small>}
					{r.issues.length>0&&<small className="bad">{r.issues.join(" · ")}</small>}
				</div>
				<div className="batch-status">{r.active&&<strong>当前项</strong>}
					<span className={stage(r,"blocked")?"need":r.audited?"reviewed":""}>{review_status(r)}</span>
				</div>
				<Lean row={r}/>
				<div className="batch-links">
					{(["audit","paper","report"] as const).map(k=>r.paths[k]&&<button key={k} onClick={()=>show(r,k)}
						title={k==="paper"?r.paperTitle:labels[k]}>{k==="audit"?"审核":k==="paper"?"修订稿":r.decision==="blocked"?"缺口":"说明"}</button>)}
					{!r.paths.audit&&!r.paths.paper&&!r.paths.report&&tab&&<button onClick={()=>show(r)}>原文</button>}
				</div>
			</div>
		})}
		{!list.length&&<div className="batch-zero"><p>没有符合条件的稿件</p>
			<button className="action" onClick={()=>{setQuery("");setSection("");setLean("");setFilter("all")}}>查看全部</button></div>}
		{selection&&current&&<ReviewReader row={current} api={api} tab={selection.tab} index={index} total={list.length}
			move={i=>show(list[index+i],selection.tab)} change={tab=>show(current,tab)} close={()=>select(undefined)}/>}
	</section>
}

export function ReviewBatch({api}:{api:Actions})
{
	const batch=api.data.reviews
	if(!batch)return <p>正在读取审稿清单…</p>
	if("error" in batch)return <p className="alert">{batch.error}</p>
	return <List key={batch.title+":"+batch.implicit} api={api} batch={batch}/>
}
