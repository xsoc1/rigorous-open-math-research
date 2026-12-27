import {Tier,AppendixButton,SourceStatus} from "./evidence"
import type {Actions,Claim,Document} from "./model"
import {Proposition} from "./links"
import {Markdown} from "./read"
import {ChevronRight} from "lucide-react"

export function Purpose({row}:{row:Claim})
{
	return row.purpose?<div className="purpose"><strong>这一步的作用</strong><Markdown text={row.purpose}/></div>:null
}

export function Review({row,api}:{row:Claim,api:Actions})
{
	const info=row.check
	if(!info?.tier)return null
	const note=info.code==="reported"&&info.verification
	const detail=note?"Lean · "+note.compilation+(note.sources?" · "+note.sources+" 份源码":""):
		info.appendix?.local?"作者编译通过":
		info.code==="partial"?"Lean 只覆盖部分结论":info.code==="external"?"依赖外部公理":
		info.code==="strict"?"无额外公理":info.code==="pending"?"已附 Lean 材料，待核对":
		info.code==="stale"?"请对照登记时的原件":info.appendix?.reviews.length&&!info.natural?"仅局部复核":""
	return <div className="verification">
		<div className="review-line"><Tier row={row}/>
			{detail&&!info.localSources?.problems.length&&<span className="lean-detail">{detail}</span>}
			<AppendixButton row={row} api={api} key={row.id}/>
		</div>
		<SourceStatus row={row}/>
		{info.code==="stale"&&!info.localSources?.problems.length&&row.issues[0]&&<p className="alert">{row.issues[0]}</p>}
		{info.scope&&info.scope.trim()!==row.text.trim()&&<Markdown text={info.scope}/>}
	</div>
}

function FurtherReading({api,id,open}:{api:Actions,id:string,open:(path:string)=>void})
{
	const groups=new Map<string,Document[]>()
	for(const item of api.directory?.files||api.data.files){
		if(!item.related?.claims.includes(id))continue
		const label=item.related.group
		if(!groups.has(label))groups.set(label,[])
		groups.get(label)!.push(item)
	}
	if(!groups.size)return null
	return <section className="related further" key={id}>
		<h3>延伸阅读</h3>
		{["文献","工具卡","笔记","手稿","计算","实验数据","复核","历史与实验"].map(label=>{
			const files=groups.get(label)
			if(!files)return null
			return <details key={label}>
				<summary>{label} · {files.length}</summary>
				{files.map(f=><button key={f.path} title={f.path} onClick={()=>open(f.path)}>
					{f.related!.title}<small>{f.related!.usage}</small>
				</button>)}
			</details>
		})}
	</section>
}

export function Relations({api,row,contextOnly=false,compact=false,read}:{api:Actions,row:Claim,contextOnly?:boolean,compact?:boolean,read?:(path:string)=>void})
{
	const groups=new Map<string,string[]>()
	const add=(label:string,id:string)=>{
		if(!Object.hasOwn(api.data.reading,id))return
		if(!groups.has(label))groups.set(label,[])
		groups.get(label)!.push(id)
	}
	if(!contextOnly){
		row.needs.forEach(id=>add(api.data.mode==="legacy"?"原图上游":"直接前提",id))
		api.data.claims.filter(n=>n.needs.includes(row.id)).forEach(n=>add("引用此项",n.id))
	}
	row.context?.forEach(l=>add(l.label,l.id))
	return <>{[...groups].map(([label,ids])=><section className="related" key={label}>
		<h3>{label}</h3>
		{ids.map(id=><div key={id} className="relation"><Proposition id={id}>{api.data.reading[id].title}</Proposition>
			{!compact&&<button aria-label={"在总览中查看："+api.data.reading[id].title} onClick={()=>{api.pick(id);api.go("home")}}><ChevronRight/></button>}</div>)}
	</section>)}
		<FurtherReading api={api} id={row.id} open={read||api.open}/>
	</>
}
