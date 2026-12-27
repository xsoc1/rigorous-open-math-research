import {useEffect,useState} from "react"
import {Markdown} from "./read"
import {Actions,call,Claim,RouteCredit,Reduction} from "./model"
import type {Config,Item} from "./board"
import {AppendixButton,Tier} from "./evidence"
import "./review-status.css"

type Step={state:string,canPrepare?:boolean,action:string,blocked:string[],parts:string[],listed:number,successor?:string,migrations?:Record<string,string>,
	unbound?:string[],invalid?:string[],conflicts?:string[],missing?:string[]}
type Idea={text:string,credit:RouteCredit,reduction:Reduction,test?:string,submitter?:string,at?:string,url?:string}
type Proof=Pick<Claim,"id"|"title"|"issues"|"check">&{delivery?:Step,proposal?:Idea,
	inventory?:{listed:number,unlisted:string[],conflicts:string[],invalid:string[]}}
type ReviewStatus={key:string,rows?:Proof[],problem?:string}

export function useProofStatus(root:string,config:Config|null,item?:Item)
{
	const [record,show]=useState<ReviewStatus>(),[retry,refresh]=useState(0)
	const key=JSON.stringify([root,config,item?.number,item?.headRefOid,item?.baseRefOid,retry])
	useEffect(()=>{
		if(!config||item?.__typename!=="PullRequest")return
		let active=true
		const target={config,number:item.number,head:item.headRefOid,base:item.baseRefOid}
		call<Proof[]>(root,"board-review-status",target).then(rows=>{
			if(active)show({key,rows})
		}).catch(e=>{if(active)show({key,problem:String(e)})})
		return ()=>{active=false}
	},[key])
	return {...(record?.key===key?record:{}),reload:()=>refresh(i=>i+1)}
}

type PanelProps={api:Actions,record:ReturnType<typeof useProofStatus>,head:string,repo:string,
	busy?:boolean,prepare?:(keys:string[])=>void,open?:(path:string)=>void}

export function ProofStatus(props:PanelProps)
{
	const {record,head}=props
	const results=record.rows?.filter(r=>!r.proposal)||[]
	const ideas=record.rows?.filter(r=>r.proposal)||[]
	return <section className="pr-evidence" aria-label="命题核验状态">
		<div className="pr-evidence-head"><strong>{ideas.length&&!results.length?"路线提案":"核验状态"}</strong><small>本次改动 · {head.slice(0,9)}</small></div>
		{record.problem?<div className="pr-unknown" role="alert">未能核对：{record.problem} <button className="link" onClick={record.reload}>重试</button></div>:
			!record.rows?<small role="status">正在读取这版提交的核验说明…</small>:
			!record.rows.length?<small>没有新增或受影响的交付命题。</small>:
			results.length>0&&<Preparation key={record.key} {...props} rows={results}/>}
		{ideas.map(({id,proposal:p,title})=>p&&<details className="idea-pr" key={id}>
			<summary>{title} · 路线提案</summary>
			<small>{p.credit.by?"提出者 "+p.credit.by+" · ":""}{p.submitter?"提交者 @"+p.submitter+" · ":""}
				{p.at?.slice(0,10)} · 不计入已证结果</small>
			<h4>目标</h4><Markdown text={p.reduction.goal.text}/>
			<h4>核心思路</h4><Markdown text={p.text}/>
			<h4>所需条件</h4>{p.reduction.conditions.map(c=><Markdown key={c.id} text={c.text}/>)}
			<h4>{p.test?"首个检验点":"适用实例"}</h4><Markdown text={p.test||p.reduction.example?.text||""}/>
		</details>)}
	</section>
}

function Preparation({api,rows,head,repo,busy,prepare,open}:PanelProps&{rows:Proof[]})
{
	const [all,expand]=useState(false),[target,focus]=useState("")
	const titles=new Map(rows.map(r=>[r.id,r.title]))
	const inventory=rows[0].inventory
	const work=rows.filter(r=>r.delivery)
	const complete=work.filter(r=>["recorded","sealed"].includes(r.delivery!.state)).length
	const ready=work.filter(r=>r.delivery!.state==="prepare"||r.delivery!.canPrepare).map(r=>r.id)
	const visible=target?rows.filter(r=>r.id===target):all?rows:rows.slice(0,3)
	const dependencies=(row:Proof)=>{
		const step=row.delivery!
		const parents=step.successor?[step.successor]:step.state==="migrate"?[...new Set(Object.values(step.migrations||{}))]:
			step.state==="reuse"?step.parts:step.state==="wait"?step.blocked:[]
		if(!parents.length)return step.action
		return <>{step.state==="reuse"?"复用原稿":step.state==="wait"?"等待前提":step.action}：{parents.map((k,i)=><span key={k}>
			{i>0?"、":""}{titles.has(k)?<button className="link" onClick={()=>focus(k)}>{titles.get(k)}</button>:api.data.reading[k]?.title||k}
		</span>)}</>
	}
	return <>
		<div className="pr-status-tools">
		{inventory&&work.length>0&&<div className="pr-tally">
			<span>核验状态已登记 <b>{complete} / {work.length}</b></span>
			{!!inventory.listed&&<span>已登记 {inventory.listed} 条目标</span>}
			{!!inventory.unlisted.length&&<span className="pr-unknown">另有 {inventory.unlisted.length} 条待确认</span>}
			{!!(inventory.invalid.length||inventory.conflicts.length)&&<span className="pr-unknown">请核对冲突或无法读取的目标</span>}
		</div>}
		<div className="pr-prep-actions">
			{!target&&rows.length>3&&<button className="link" onClick={()=>expand(!all)}>{all?"收起清单":"全部 "+rows.length+" 项"}</button>}
			{!!ready.length&&prepare&&!target&&<button className="outline" title="只交接给本机协调者，不通知其他人" disabled={busy} onClick={()=>prepare(ready)}>
				本机准备独审 · {ready.length} 项</button>}
		</div>
		</div>
		{target&&<button className="link" onClick={()=>focus("")}>← 返回本次交付</button>}
		{visible.map(row=><div key={row.id} className="pr-tier-row">
			<span>{row.title}</span>
			<div><Tier row={row}/>
				{row.check?.code==="reported"&&<small>Lean · {row.check.verification?.compilation}</small>}
				{row.check?.tier==="lean"&&<small>{row.check.code==="strict"?"无额外公理":"使用外部公理"}</small>}
				<AppendixButton api={api} row={row} revision={{head,repo}}/></div>
			{row.check?.code==="reported"&&row.check.scope&&<div className="pr-next"><Markdown text={row.check.scope}/></div>}
			{row.delivery&&!["sealed","recorded"].includes(row.delivery.state)&&<div className="pr-next">
				{row.delivery.state==="targets"?<details>
					<summary>{row.delivery.missing?.length?"确认 "+row.delivery.missing.length+" 条未登记的补充目标":"请核对目标清单"}</summary>
					{[...new Set([...(row.delivery.unbound||[]),...(row.delivery.invalid||[])])].map(name=>
						open?<button key={name} className="link" onClick={()=>open(name)}>{name.split("/").pop()}</button>:<span key={name}>{name}</span>)}
					<p>{[...(row.delivery.missing||[]),...(row.delivery.conflicts||[])].join("、")}</p>
					<span>随稿交付的目标请绑定为核验材料；仅供试算的清单另外保留。</span>
				</details>:<small>{dependencies(row)}</small>}
				{row.delivery.state==="prepare"&&<small>{row.delivery.listed} 条目标 · 前提已齐</small>}
			</div>}
			{row.issues.length>0&&<small className="pr-unknown">{row.issues.slice(0,2).join("；")}</small>}
		</div>)}
	</>
}
