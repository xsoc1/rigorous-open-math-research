import {ChevronRight,FileText,GitCompareArrows} from "lucide-react"
import {Markdown} from "./read"
import type {Reduction,StatementParts} from "./model"
import "./impact.css"

type Statement={reduction?:Reduction,challenges?:Reduction["conditions"],test?:string,text:string,needs:string[],interface?:StatementParts,formal?:{scope?:string,declaration?:string,coverage?:string,assumptions?:Record<string,string>}}
export type Variant=Statement&{id:string,title:string,previous?:Statement,changed:boolean,added:boolean,removed:boolean,
	tags:string[],causes:string[],downstream:string[],relationIssue?:string,eligible:boolean,linkOnly?:Record<string,string>,updateBranch?:boolean,proof?:{path:string,locator:string}}
export function CitationNotice({sources}:{sources?:Record<string,string>})
{
	const links=Object.entries(sources||{})
	if(!links.length)return null
	return <details className="citation-notice">
		<summary>{links.length} 条引用只登记了网址</summary>
		<p>离线审阅请附上可转发的原文片段和出处。若原文不能转发，请交给有权查阅的人核对。</p>
		<ul>{links.map(([id,title])=><li key={id}>{title}</li>)}</ul>
	</details>
}
export function Contract({value,expand=false}:{value?:StatementParts,expand?:boolean})
{
	if(!value)return null
	return <details className="contract" open={expand||undefined}>
		<summary>假设与结论摘录</summary>
		{value.inputs.length>0&&<><b>假设</b>{value.inputs.map(s=><Markdown key={s} text={s}/>)}</>}
		<b>结论</b><Markdown text={value.output}/>
	</details>
}
type Props={change:Variant,names:(ks:string[])=>string,side?:[string,string],openProof?:(name:string,loc:string)=>void}

export function MathChange({change:c,names,side=["基线","候选稿"],openProof}:Props)
{
	const a=c.previous, pair=!!a&&!c.removed&&(a.text!==c.text||c.tags.some(t=>["假设","结论","直接前提","形式化范围","拆题与适用条件","反例针对的陈述"].includes(t)))
	const older=a?.interface,newer=c.interface
	const difference=pair&&older&&newer&&(older.output!==newer.output||older.inputs.some(s=>!newer.inputs.includes(s))||newer.inputs.some(s=>!older.inputs.includes(s)))
	function excerpt(left:StatementParts,right:StatementParts,label:string){
		const inputs=left.inputs.filter(s=>!right.inputs.includes(s))
		return <div>
			<b className="delta-label">{label}</b>
			{inputs.map(s=><Markdown key={s} text={s}/>)}
			{left.output!==right.output&&<Markdown text={left.output}/>}
			{!inputs.length&&left.output===right.output&&<p>无对应表述</p>}
		</div>
	}
	function clause(s:Statement,label:string){
		return <div><b className="delta-label">{label}</b>
			<Markdown text={s.text}/>
			<Contract value={s.interface}/>
			{s.challenges&&<details className="contract" open={c.tags.includes("反例针对的陈述")||undefined}>
				<summary>反例针对的陈述</summary>
				{s.challenges.map(v=><Markdown key={v.id} text={v.text}/>)}
			</details>}
			{s.reduction&&<details className="contract" open={c.tags.includes("拆题与适用条件")||undefined}>
				<summary>归约目标与条件</summary>
				<b>目标</b><Markdown text={s.reduction.goal.text}/>
				<b>若以下条件都成立</b>
				{s.reduction.conditions.map(v=><Markdown key={v.id} text={v.text}/>)}
				<b>{s.reduction.example?"适用实例":"仍需检验"}</b>
				<Markdown text={s.reduction.example?.text||s.test||""}/>
			</details>}
			{(s.needs.length>0||c.tags.includes("直接前提"))&&<p>直接前提：{names(s.needs)||"无"}</p>}
			{s.formal&&c.tags.includes("形式化范围")&&<p>核验范围：{s.formal.scope||"未说明"}{s.formal.coverage==="partial"&&"（局部）"}
				{Object.values(s.formal.assumptions||{}).map(t=><span key={t}> · {t}</span>)}</p>}
		</div>
	}
	const full=<div className={pair?"delta-pair":"delta-single"}>
		{a&&pair&&clause(a,side[0])}
		{clause(c,c.removed?side[0]+" · 已移除":pair?side[1]:"")}
	</div>
	return <div className="math-change">
		{c.relationIssue&&<p className="alert">{c.relationIssue}</p>}
		{c.changed&&<div className="delta-tags"><GitCompareArrows/>{c.tags.length?c.tags.join(" · "):"复看下游"}</div>}
		{c.causes.length>0&&<p className="delta-reason">需复看的依据：{names(c.causes)}</p>}
		{c.downstream.length>0&&<p className="delta-reason">影响 {c.downstream.length} 项：{names(c.downstream)}</p>}
		{c.updateBranch&&<p className="alert">合并版与贡献分支的依据不同。请先更新分支，再委托复核。</p>}
		{difference?<>
			<div className="delta-pair delta-key">{excerpt(older,newer,side[0])}{excerpt(newer,older,side[1])}</div>
			{c.tags.includes("直接前提")&&<p>直接前提：{names(a.needs)||"无"} → {names(c.needs)||"无"}</p>}
			<details className="delta-fold"><summary>展开两版完整陈述</summary>{full}</details>
		</>:full}
		{openProof&&c.proof&&!c.removed&&!c.updateBranch&&<button className="link" onClick={()=>openProof(c.proof!.path,c.proof!.locator)}><FileText/>查看证明{c.proof.locator&&" · "+c.proof.locator}<ChevronRight/></button>}
	</div>
}
