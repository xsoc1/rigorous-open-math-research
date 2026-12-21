import {useState} from "react"
import {ArrowLeft, ArrowRight, CheckCircle2, Circle, GitFork, OctagonAlert} from "lucide-react"
import {Actions, Claim, Route} from "./model"
import {Proposition} from "./links"
import {Markdown} from "./read"
import {Review} from "./outcome"
import {Directions, Flow} from "./route-flow"
import "./routes.css"
import {AssemblyLine,Attribution,ProposalControls} from "./proposals"

type View={api:Actions,hidden:boolean,locate:(id:string)=>void}

function label(r:Route){
	if(Object.keys(r.objections).length)return "存在反例，暂缓"
	if(r.signals.length)return "有反例线索待核对"
	if(r.proposed){
		const p=r.contribution
		const adoption=p?.stale?"待重评":p?.state==="adopted"?"已采纳":p?.state==="parked"?"已搁置":p?.state==="replaced"?"已取代":""
		return (adoption?adoption+" · ":"")+r.conditions.length+" 项条件 · 待论证"
	}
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
	const goals=book?.goals||[]
	const many=goals.length>1
	const [choice,changeGoal]=useState("")
	const primary=(goals.includes(choice)?choice:goals[0])||
		(rows.get("Q1")?.kind==="question"?"Q1":api.data.intro?"":questions[0]?.id)
	const [trail,set]=useState<{id:string,picked:string,path:string[]}[]>([])
	const [picked,select]=useState("")
	const [path,follow]=useState<string[]>([])
	const active=trail.at(-1)?.id||primary
	const goal=rows.get(active)
	const choices=routes.filter(r=>r.goal===active)
	const branch=choices.find(r=>r.via===picked)||choices.find(r=>!Object.keys(r.objections).length)||choices[0]

	const topics=[...new Set([...(book?.frontier||[]),...goals,...questions.map(r=>r.id)])]
		.filter(k=>rows.has(k)&&k!==active)
	const focus=rows.get(picked)||rows.get(topics[0])
	const resultIds=(book?.main||[]).filter(k=>rows.has(k)&&k!==active)
	const inputs=[...new Set(choices.flatMap(r=>r.conditions))]
	const node=rows.get(path.at(-1)||"")
	const current=node||rows.get(branch?.via)||focus
	const assembly=book?.assemblies?.find(t=>t.goal===active)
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
		if(choices.some(r=>r.signalsByTarget?.[k]?.length))return {note:"有反例线索",tone:"gap" as const}
		const item=rows.get(k)
		if(choices.some(r=>r.missing.includes(k)))return {note:item?.check?.tierLabel||"条件待核",tone:"gap" as const}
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
	function hints(k:string,r?:Route){
		return r?.signalsByTarget?.[k]?.map(id=><div className="route-stop" key={id}>反例指向待核对：{open(id)}</div>)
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
				{pending&&item.gap&&<div className="route-gap"><Markdown text={item.gap}/></div>}
				{item.check?.tier&&<small>{item.check.tierLabel}{item.check.code==="external"?" · 依赖外引公理":""}</small>}
				{hints(k,r)}
				{blocked.map(x=><div key={x} className="route-stop">反例：{open(x)}</div>)}
			</div>
		</div>
	}
	function header(item:Claim){
		return <>
			<h2>{open(item.id)}</h2>
			{item.proposal&&<Attribution api={api} row={item}/> }
			{item.text&&<Markdown text={item.text}/>}
			{item.gap&&<div className="route-gap"><Markdown text={item.gap}/></div>}
			<Review api={api} row={item}/>
		</>
	}
	const statement=goal?.text||api.data.intro?.goal||goal?.title||""
	if(showMap)return <div className={"trace floating compass"+(many?" multi":"")} hidden={hidden}>
		{many&&<nav aria-label="切换研究问题"><h3>研究问题 · {goals.length}</h3>
			<select aria-label="当前研究问题" value={primary} onChange={e=>changeGoal(e.target.value)}>
				{goals.map(k=><option key={k} value={k}>{name(k)}</option>)}
			</select>
			{goals.map(k=>{
				const group=routes.filter(r=>r.goal===k)
				return <button key={k} className="route-choice" aria-pressed={primary===k} onClick={()=>changeGoal(k)}>
					{name(k)}<small>{group.length} 条路线</small>
				</button>
			})}
		</nav>}
		<article key={primary}>
			<div className="route-goal"><h3>{many?"当前问题":"主问题"}</h3><Markdown text={statement}/></div>
			{assembly&&<AssemblyLine key={assembly.version} api={api} item={assembly}/>}
			<Directions goal={goal} title={api.data.title} name={name} choose={start} status={status}
				choices={choices} problems={choices.length?choices.map(r=>r.via):topics} results={choices.length?inputs:resultIds}/>
			<div className="compass-legend"><span/>{choices.length>1?"悬停路线或条件，查看虚线对应的另一侧":choices.length?"虚线表示备选路线及其条件":"虚线表示研究方向，不代表证明依赖"}</div>
		</article>
	</div>
	const inBranch=choices.length>0
	const others=topics.filter(k=>!goals.includes(k)&&routes.some(r=>r.goal===k)&&!trail.some(t=>t.id===k)&&k!==primary)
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
				<h3>{trail.length||many?"当前问题":"主问题"}</h3><Markdown text={statement}/>
			</div>}
			{node&&<button className="link flow-back" onClick={()=>follow(path.slice(0,-1))}><ArrowLeft/>
				{path.length>1?"回到"+name(path[path.length-2]):!picked&&!trail.length?"方向总览":"回到"+name(branch?.via||focus?.id||primary)}</button>}
			{current&&<>
				<Flow item={current} rows={rows} routes={routes} name={name} choose={k=>follow([...path,k])}/>
				<section>
					<div className="route-line">
						{route?<strong className="route-kind"><GitFork/>{route.proposed?"拟议路线":route.verified?"归约已复核":"拟议归约 · 对应关系待审"}</strong>:
							routes.some(r=>r.goal===current.id)&&current.id!==active?
								<button className="link" onClick={()=>navigate(current.id)}>追踪子问题<ArrowRight/></button>:<span/>}
						<button className="link" onClick={()=>locate(current.id)}>{current.needs.length?"查看证明依赖":"查看关联"}<ArrowRight/></button>
					</div>
					{header(current)}
					{route?<>
						{route.objections[route.goal]?.map(k=><p className="route-stop" key={k}>目标陈述有反例：{open(k)}</p>)}
						{route.objections[current.id]?.map(k=><p className="route-stop" key={k}>这条归约有反例：{open(k)}</p>)}
						<h3>需要同时满足的条件</h3>
						{route.conditions.map(k=>line(k,route))}
						{hints(route.goal,route)}{hints(route.via,route)}
						<h3>{route.test?"如何检验":"适用实例"}</h3>
						{route.test?<Markdown text={route.test}/>:route.example&&<>
							<div className="route-line">{open(route.example)}<small>{route.sample?"实例已复核":"实例待核"}</small></div>
							{hints(route.example,route)}
							{route.exampleIssues.map(k=><p className="route-stop" key={k}>实例受到质疑：{open(k)}</p>)}
						</>}
						{current.context?.some(c=>c.label==="相关结果")&&<>
							<h3>相关成果</h3>
							{current.context.filter(c=>c.label==="相关结果").map(c=><div className="route-node" key={c.id}>{open(c.id)}</div>)}
						</>}
						{current.proposal&&<ProposalControls key={current.id} api={api} row={current}/>}
						{assembly&&current.id===goal?.assembly?.via&&<AssemblyLine key={assembly.version} api={api} item={assembly}/>}
						{!assembly&&route.verified&&route.sample&&!route.missing.length&&!Object.keys(route.objections).length&&
							<p className="route-gap">前提已有复核依据。主问题仍需完整的合并证明。</p>}
					</>:<>
						{choices.flatMap(r=>r.objections[current.id]||[]).filter((k,i,a)=>a.indexOf(k)===i)
							.map(k=><p className="route-stop" key={k}>反例：{open(k)}</p>)}
						{choices.flatMap(r=>r.signalsByTarget?.[current.id]||[]).filter((k,i,a)=>a.indexOf(k)===i)
							.map(k=><div className="route-stop" key={k}>反例指向待核对：{open(k)}</div>)}
						{!!current.needs.length&&<><h3>直接前提</h3>{current.needs.map(k=>line(k))}</>}
					</>}
				</section>
			</>}

		</article>
	</div>
}

export function Counterexamples({api}:{api:Actions}){
	const {claims,research:book,reading}=api.data
	const [selected,pick]=useState("")
	const items=book?.counterexamples||[]
	const current=items.find(c=>c.id===selected)||items[0]
	const rows=new Map(claims.map(r=>[r.id,r]))
	const row=current&&rows.get(current.id)
	const title=(k:string)=>reading[k]?.title||rows.get(k)?.title||k
	if(!row)return <div className="floating blank">当前没有登记反例。</div>
	const consumers=book?.routes?.filter(r=>current.targets.some(k=>r.goal===k||r.via===k||r.conditions.includes(k)))||[]
	return <div className="trace floating comparison">
		<nav aria-label="选择反例"><h3>反例 · {items.length}</h3>
			{items.map(c=><button key={c.id} className="route-choice" aria-pressed={c===current} onClick={()=>pick(c.id)}>
				{title(c.id)}
			</button>)}
		</nav>
		<article key={row.id}>
			<div className="route-goal">
				<h3>被检验的原陈述</h3>
				{current.targets.map(k=>{
					const target=rows.get(k)
					return target&&<div key={k}>
						<Proposition id={k}>{title(k)}</Proposition>
						<Markdown text={target.text}/>
						{target.purpose&&<div className="scope-note"><Markdown text={target.purpose}/></div>}
					</div>
				})}
			</div>
			<section>
				<div className="route-line"><strong className="route-kind"><OctagonAlert/>反例</strong>
					<small>{current.verified?"反例与原陈述的对应已复核":"反例指向待核对"}</small>
				</div>
				<h2><Proposition id={row.id}>{title(row.id)}</Proposition></h2>
				<Markdown text={row.text}/>
				<Review row={row} api={api}/>
				{row.files.some(f=>f.role==="proof")&&<Proposition className="link proof-jump" id={row.id}>阅读证明<ArrowRight/></Proposition>}
				{consumers.length>0&&<>
					<h3>{current.verified?"受阻的路线":"需要对照的路线"}</h3>
					{consumers.map(r=><div key={r.via} className="route-node"><Proposition id={r.via}>{title(r.via)}</Proposition></div>)}
				</>}
			</section>
		</article>
	</div>
}
