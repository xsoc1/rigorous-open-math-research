import {useState} from "react"
import {ChevronLeft,ChevronRight} from "lucide-react"
import {Claim,Route,kinds} from "./model"
import {Proposition} from "./links"

type Side={ids:string[],label:string,context:boolean}
type Highlight={ids:Set<string>,hover:(id:string)=>void}
type Chart={rows:Map<string,Claim>,routes:Route[],name:(id:string)=>string,choose:(k:string)=>void}
type State={note:string,tone?:"gap"|"ready"|"stop"}

// Only solid lines are actual proof uses. Topic links and proposed conditions
// are intentionally not fed to the proof graph or its transitive closure.
function neighborhood(row:Claim,rows:Map<string,Claim>,routes:Route[]):[Side,Side]{
	const via=routes.find(r=>r.via===row.id)
	const entries=Array.from(rows.values())
	const users=entries.filter(q=>q.needs.includes(row.id)).map(q=>q.id)
	const ties=(q:Claim)=>(q.context||[]).filter(l=>l.label==="所属问题"&&rows.has(l.id)).map(l=>l.id)
	const of=(ids:string[],label:string,context=false)=>({ids:[...new Set(ids.filter(k=>rows.has(k)))],label,context})
	const parts=routes.filter(r=>r.goal===row.id).map(r=>r.via)
	const paths=routes.filter(r=>r.conditions.includes(row.id)).map(r=>r.via)
	return [
		via?of(via.conditions,"所需条件",true):row.needs.length?of(row.needs,"直接前提"):
			parts.length?of(parts,"可选归约",true):of(entries.filter(q=>ties(q).includes(row.id)).map(q=>q.id),"相关成果",true),
		via?of([via.goal],"指向目标",true):users.length?of(users,"用到它的成果"):
			paths.length?of(paths,"需要它的路线",true):of(ties(row),"所属问题",true)
	]
}
function Fan({side,right=false,choose,name,status,highlight}:{side:Side,right?:boolean,choose:Chart["choose"],
	name:Chart["name"],status?:(k:string)=>State|undefined,highlight?:Highlight}){
	const [page,step]=useState(0)
	const size=highlight?5:3
	const pages=Math.ceil(side.ids.length/size)
	const at=Math.min(page,Math.max(pages-1,0))
	const shown=side.ids.slice(at*size,(at+1)*size)
	if(!shown.length)return <div/>
	return <div className={"flow-fan"+(right?" out":"")+(shown.length>3?" dense":"")}>
		<div className="flow-label"><span>{side.label} · {side.ids.length}</span>
			{pages>1&&<><button disabled={!at} aria-label={side.label+"上一页"} onClick={()=>step(at-1)}><ChevronLeft/></button>
				<button disabled={at===pages-1} aria-label={side.label+"下一页"} onClick={()=>step(at+1)}><ChevronRight/></button></>}
		</div>
		<div className="flow-branches">{shown.map(k=>{
			const meta=status?.(k)
			return <button key={k} data-claim={k} onClick={()=>choose(k)} data-linked={highlight?.ids.has(k)||undefined}
				onPointerEnter={()=>highlight?.hover(k)} onPointerLeave={()=>highlight?.hover("")}
				onFocus={()=>highlight?.hover(k)} onBlur={()=>highlight?.hover("")}>{name(k)}
				{meta&&<small className={meta.tone}>{meta.note}</small>}
			</button>
		})}
			<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
				{shown.map((k,i)=>{
					const y=(i+.5)*100/shown.length
					return <path key={k} data-linked={highlight?.ids.has(k)||undefined} d={"M0 "+y+" C40 "+y+" 60 50 100 50"} stroke="currentColor" vectorEffect="non-scaling-stroke"
						strokeWidth="1.6" strokeDasharray={side.context?"4 4":undefined} fill="none"/>
				})}
			</svg>
		</div>
	</div>
}

export function Flow({item,rows,routes,name,choose}:Chart&{item:Claim}){
	const [left,right]=neighborhood(item,rows,routes)
	if(!left.ids.length&&!right.ids.length)return null
	return <div className="reading-flow">
		<div className="flow-grid" key={item.id}>
			<Fan side={left} choose={choose} name={name}/>
			<div className="flow-hub"><small>{kinds[item.kind]||"命题"}</small>
				<Proposition id={item.id}>{name(item.id)}</Proposition>
			</div>
			<Fan side={right} right choose={choose} name={name}/>
		</div>
	</div>
}

// A project overview is editorial. Even reviewed results need not imply the goal.
export function Directions({goal,title,problems,results,name,choose,status,choices}:{
	goal?:Claim,title:string,problems:string[],results:string[],name:Chart["name"],choose:Chart["choose"],
	status:(k:string)=>State|undefined,choices:Route[]
}){
	const [point,hover]=useState("")
	const explicit=choices.length>0
	const ids=new Set<string>()
	if(point)for(const r of choices){
		if(r.via===point)for(const k of r.conditions)ids.add(k)
		if(r.conditions.includes(point))ids.add(r.via)
	}
	const highlight=explicit?{ids,hover}:undefined
	const left={label:explicit?"可选路线":"研究问题",ids:problems,context:true}
	const right={label:explicit?"所需条件":"主线成果",ids:results,context:true}
	return <div className="reading-flow directions">
		<div className="flow-grid">
			<Fan side={left} choose={choose} name={name} status={status} highlight={highlight}/>
			<div className="flow-hub"><small>研究目标</small>
				{goal?<Proposition id={goal.id}>{name(goal.id)}</Proposition>:<strong>{title}</strong>}
			</div>
			<Fan side={right} right choose={choose} name={name} status={status} highlight={highlight}/>
		</div>
	</div>
}
