import {useState} from "react"
import {ArrowLeft, ArrowRight, CheckCircle2, Circle, GitFork, OctagonAlert} from "lucide-react"
import {Actions, Claim, Route} from "./model"
import {Proposition} from "./links"
import {Markdown} from "./read"
import {Review} from "./outcome"
import {Directions, Flow} from "./route-flow"
import "./routes.css"

type View={api:Actions,hidden:boolean,locate:(id:string)=>void}

function label(r:Route){
	if(Object.keys(r.objections).length)return "存在反例，暂缓"
	if(!r.verified)return "归约待审"
	if(r.exampleIssues.length)return "适用实例有反例"
	return [r.missing.length?r.missing.length+" 项条件待核":"",!r.sample?"适用性待核":""].filter(Boolean).join(" · ")||"待整合"
}

export function Trace({api,hidden,locate}:View){
	const {claims,research:book,reading}=api.data
	const rows=new Map(claims.map(r=>[r.id,r]))
	const routes=book?.routes||[]
	const name=(k:string)=>reading[k]?.title||rows.get(k)?.title||k
	const questions=claims.filter(r=>["question","open"].includes(r.kind))
	const nested=new Set(routes.flatMap(r=>r.conditions))
	const roots=routes.filter(r=>!nested.has(r.goal))
	const primary=roots.find(r=>r.goal==="Q1")?.goal||roots[0]?.goal||
		(rows.get("Q1")?.kind==="question"?"Q1":api.data.intro?"":questions[0]?.id)
	const [trail,set]=useState<{id:string,picked:string,path:string[]}[]>([])
	const [picked,select]=useState("")
	const [path,follow]=useState<string[]>([])
	const active=trail.at(-1)?.id||primary
	const goal=rows.get(active)
	const choices=routes.filter(r=>r.goal===active)
	const branch=choices.find(r=>r.via===picked)||choices.find(r=>!Object.keys(r.objections).length)||choices[0]
	const alternatives=roots.filter(r=>r.goal!==active)
	const topics=[...new Set([...(book?.frontier||[]),...alternatives.map(r=>r.goal),...questions.map(r=>r.id)])]
		.filter(k=>rows.has(k)&&k!==active)
	const focus=rows.get(picked)||rows.get(topics[0])
	const resultIds=(book?.main||[]).filter(k=>rows.has(k)&&k!==active)
	const inputs=[...new Set(choices.flatMap(r=>r.conditions))]
	const node=rows.get(path.at(-1)||"")
	const current=node||rows.get(branch?.via)||focus
	const route=current&&routes.find(r=>r.via===current.id)
	const showMap=!trail.length&&!picked&&!node&&(choices.length>0||topics.length>0&&resultIds.length>0)
	function choose(id:string){
		follow([]);select(id)
	}
	function start(id:string){
		if(routes.some(r=>r.goal===id))navigate(id)
		else if(choices.length&&!choices.some(r=>r.via===id))follow([id])
		else choose(id)
	}
	function status(k:string){
		const r=choices.find(r=>r.via===k)
		if(r)return {note:label(r),tone:Object.keys(r.objections).length?"stop" as const:"gap" as const}
		if(choices.some(r=>r.objections[k]))return {note:"有反例",tone:"stop" as const}
		const item=rows.get(k)
		if(choices.some(r=>r.missing.includes(k)))return {note:"条件待核",tone:"gap" as const}
		if(!item||item.kind==="question"||item.kind==="open")return
		if(item.kind==="withdrawn")return {note:"已撤回",tone:"stop" as const}
		if(item.issues.length||book?.affected.includes(k))return {note:"需重新核对",tone:"gap" as const}
		const check=item.check
		if(check?.tierLabel)return {note:check.code==="external"?"已 Lean 复核 · 依赖外引":check.tierLabel,tone:check.tier==="lean"?"ready" as const:undefined}
	}
	function navigate(id:string){
		set([...trail,{id,picked,path}]);choose("")
	}
	function back(){
		const last=trail.at(-1)
		if(!last)return
		set(trail.slice(0,-1));select(last.picked);follow(last.path)
	}
	function open(id:string){
		return <Proposition id={id}>{name(id)}</Proposition>
	}
	function line(k:string,r?:Route){
		const item=rows.get(k)
		if(!item)return null
		const blocked=r?.objections[k]||[]
		const pending=r?r.missing.includes(k):item.check?.tier!=="lean"||!!item.issues.length||!!book?.affected.includes(k)
		return <div key={k} className="route-node">
			<div className="route-pin">{blocked.length?<OctagonAlert/>:pending?<Circle/>:<CheckCircle2 className="ready"/>}</div>
			<div className="route-point">
				<div className="route-line">{open(k)}{routes.some(v=>v.goal===k)&&<button className="link" onClick={()=>navigate(k)}>追踪子问题<ArrowRight/></button>}</div>
				{pending&&item.text&&<Markdown text={item.text}/>}
				{pending&&item.gap&&<p className="route-gap">{item.gap}</p>}
				{item.check?.tier&&<small>{item.check.tierLabel}{item.check.code==="external"?" · 依赖外引公理":""}</small>}
				{blocked.map(x=><div key={x} className="route-stop">反例：{open(x)}</div>)}
			</div>
		</div>
	}
	function header(item:Claim){
		return <>
			<h2>{open(item.id)}</h2>
			{item.text&&<Markdown text={item.text}/>}
			{item.gap&&<p className="route-gap">{item.gap}</p>}
			<Review api={api} row={item}/>
		</>
	}
	const statement=goal?.text||api.data.intro?.goal||goal?.title||""
	if(showMap)return <div className="trace floating compass" hidden={hidden}>
		<article>
			<div className="route-goal"><h3>主问题</h3><Markdown text={statement}/></div>
			<Directions goal={goal} title={api.data.title} name={name} choose={start} status={status}
				explicit={!!choices.length} problems={choices.length?choices.map(r=>r.via):topics} results={choices.length?inputs:resultIds}/>
			<div className="compass-legend"><span/>虚线表示{choices.length?"备选路线及其条件，各条路线分别核对":"研究方向，不代表证明依赖"}</div>
		</article>
	</div>
	const inBranch=choices.length>0
	const others=topics.filter(k=>routes.some(r=>r.goal===k)&&!trail.some(t=>t.id===k)&&k!==primary)
	return <div className="trace floating" hidden={hidden}>
		<nav aria-label="选择路线">
			{trail.length>0?<button className="link" onClick={back}><ArrowLeft/>返回上一级</button>:
			(inBranch||topics.length>0&&resultIds.length>0)&&<button className="link" onClick={()=>choose("")}><ArrowLeft/>方向总览</button>}
			<h3>{choices.length?"可选路线":"研究问题"}</h3>
			{choices.length?choices.map(r=><button key={r.via} className="route-choice" aria-pressed={r===branch} onClick={()=>choose(r.via)}>
				{name(r.via)}<small>{label(r)}</small></button>):topics.map(k=><button key={k} className="route-choice"
					aria-pressed={k===focus?.id} onClick={()=>start(k)}>{name(k)}</button>)}
			{!inBranch&&!!resultIds.length&&<details open={resultIds.includes(picked)||undefined}>
				<summary>主线成果</summary>{resultIds.map(k=><button key={k} className="route-choice" aria-pressed={k===focus?.id}
					onClick={()=>choose(k)}>{name(k)}</button>)}</details>}
			{!choices.length&&!topics.length&&<small>还没有列出子问题。</small>}
			{inBranch&&others.length>0&&
				<details><summary>其他问题</summary>{others.map(k=>
					<button key={k} className="route-choice" onClick={()=>navigate(k)}>{name(k)}</button>)}</details>}
		</nav>
		<article key={JSON.stringify([active,picked,node?.id])}>
			{(goal||api.data.intro)&&<div className="route-goal">
				<h3>{trail.length?"当前问题":"主问题"}</h3><Markdown text={statement}/>
			</div>}
			{node&&<button className="link flow-back" onClick={()=>follow(path.slice(0,-1))}><ArrowLeft/>
				{path.length>1?"回到"+name(path[path.length-2]):!picked&&!trail.length?"方向总览":"回到"+name(branch?.via||focus?.id||primary)}</button>}
			{current&&<>
				<Flow item={current} rows={rows} routes={routes} name={name} choose={k=>follow([...path,k])}/>
				<section>
					<div className="route-line">
						{route?<strong className="route-kind"><GitFork/>{route.verified?"归约已复核":"拟议归约 · 对应关系待审"}</strong>:
							routes.some(r=>r.goal===current.id)&&current.id!==active?
								<button className="link" onClick={()=>navigate(current.id)}>追踪子问题<ArrowRight/></button>:<span/>}
						<button className="link" onClick={()=>locate(current.id)}>查看证明依赖<ArrowRight/></button>
					</div>
					{header(current)}
					{route?<>
						{route.objections[route.goal]?.map(k=><p className="route-stop" key={k}>目标陈述有反例：{open(k)}</p>)}
						{route.objections[current.id]?.map(k=><p className="route-stop" key={k}>这条归约有反例：{open(k)}</p>)}
						<h3>需要同时满足的条件</h3>
						{route.conditions.map(k=>line(k,route))}
						{route.signals.map(k=><p className="route-gap" key={k}>待核实的反例线索：{open(k)}</p>)}
						<h3>适用性</h3>
						{route.test?<Markdown text={route.test}/>:route.example&&<>
							<div className="route-line">{open(route.example)}<small>{route.sample?"实例已复核":"实例待核"}</small></div>
							{route.exampleIssues.map(k=><p className="route-stop" key={k}>实例受到质疑：{open(k)}</p>)}
						</>}
						{route.verified&&route.sample&&!route.missing.length&&!Object.keys(route.objections).length&&
							<p className="route-gap">前提已有复核依据。主问题仍需完整的合并证明。</p>}
					</>:<>
						{choices.flatMap(r=>r.objections[current.id]||[]).filter((k,i,a)=>a.indexOf(k)===i)
							.map(k=><p className="route-stop" key={k}>反例：{open(k)}</p>)}
						{!!current.needs.length&&<><h3>直接前提</h3>{current.needs.map(k=>line(k))}</>}
					</>}
				</section>
			</>}

		</article>
	</div>
}
