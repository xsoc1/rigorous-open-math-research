import {useEffect,useState} from "react"
import {Actions,call,Claim} from "./model"
import type {Config,Item} from "./board"
import {AppendixButton,Tier} from "./evidence"
import "./review-status.css"

type Proof=Pick<Claim,"id"|"title"|"issues"|"check">
type Record={key:string,rows?:Proof[],problem?:string}

export function useProofStatus(root:string,config:Config|null,item?:Item)
{
	const [record,show]=useState<Record>(),[retry,refresh]=useState(0)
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

export function ProofStatus({api,record,head,repo}:{api:Actions,record:ReturnType<typeof useProofStatus>,head:string,repo:string})
{
	return <section className="pr-evidence" aria-label="命题的外部复核">
		<div className="pr-evidence-head"><strong>外部复核</strong><small>本次改动 · {head.slice(0,9)}</small></div>
		{record.problem?<div className="pr-unknown" role="alert">未能核对：{record.problem} <button className="link" onClick={record.reload}>重试</button></div>:
			!record.rows?<small role="status">正在核对这版证明及复核依据…</small>:
			!record.rows.length?<small>没有新增或受影响的交付命题。</small>:
			record.rows.map(row=><div key={row.id} className="pr-tier-row">
				<span>{row.title}</span>
				<div><Tier row={row}/>
					{row.check?.tier==="lean"&&<small>{row.check.code==="strict"?"无额外公理":"使用外部公理"}</small>}
					<AppendixButton api={api} row={row} revision={{head,repo}}/></div>
				{row.issues.length>0&&<small className="pr-unknown">{row.issues.slice(0,2).join("；")}</small>}
			</div>)}
	</section>
}
