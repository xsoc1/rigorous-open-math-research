import type {ReviewItem,ReviewPath} from "./model.ts"

export const steps={
	all:"全部",waiting:"待审核",audited:"已审核",rewritten:"已重写",full:"整项 Lean",blocked:"需补正",archive:"已归档"
}
export type Stage=keyof typeof steps
export const stages=Object.keys(steps) as Stage[]
export const labels:Record<ReviewPath,string>={source:"阅读版",original:"原稿",audit:"审核记录",paper:"修订稿",report:"覆盖说明"}
export const levels:Record<string,string>={
	strict:"严格核验",external:"依赖外引",partial:"部分核验",local:"局部步骤",pending:"待核验",none:"未附核验",reported:"作者登记",stale:"版本或原件不符"
}

export function stage(row:ReviewItem,filter:Stage)
{
	switch(filter){
		case "waiting":return !row.audited
		case "audited":return row.audited
		case "rewritten":return !!row.paths.paper
		case "full":return row.lean==="strict"||row.lean==="external"
		case "blocked":return row.decision==="blocked"||row.issues.length>0
		case "archive":return row.decision==="archive"&&row.audited&&!!row.paths.report&&!row.paths.paper&&!row.issues.length
		default:return true
	}
}

export function level(row:ReviewItem)
{
	if(row.lean==="withdrawn")return "stale"
	if(row.lean!=="none"&&row.lean!=="pending")return row.lean
	if(row.steps||row.targets)return "local"
	return row.pending?"pending":row.lean
}

export function review_status(row:ReviewItem)
{
	if(row.issues.length)return "需核对"
	if(row.decision==="blocked")return "仍有缺口"
	if(stage(row,"archive"))return "已归档"
	if(row.decision==="covered"&&!stage(row,"full"))return "作者已核对"
	if(!row.audited)return "待审核"
	return row.paths.paper?"已重写":"已有记录"
}

export function first_path(row:ReviewItem,requested?:ReviewPath)
{
	if(requested&&row.paths[requested])return requested
	return (["paper","source","original","audit","report"] as const).find(k=>row.paths[k])
}

export function select_items(items:ReviewItem[],filter:Stage,section:string,lean:string,query:string)
{
	const key=query.trim().toLowerCase()
	const rank=(r:ReviewItem)=>r.active?0:stage(r,"blocked")?1:r.audited||r.paths.paper?2:3
	return items.filter(r=>stage(r,filter)&&(!section||r.section===section)&&(!lean||level(r)===lean)
		&&(!key||[r.title,r.paperTitle,r.id,r.claim,r.registered,r.section,...Object.values(r.paths)].join(" ").toLowerCase().includes(key)))
		.sort((a,b)=>rank(a)-rank(b))
}
