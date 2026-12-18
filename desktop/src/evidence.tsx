import {useState} from "react"
import {createPortal} from "react-dom"
import {ArrowUpRight, BookOpen, ChevronRight} from "lucide-react"
import {Actions,Claim,Citation,call} from "./model"
import {Markdown,Modal} from "./read"
import "./evidence.css"

export function Tier({row}:{row:Claim}){
	const info=row.check
	return info?.tier?<span className={"tier "+info.tier}>{info.tierLabel}</span>:null
}

function Origin({item}:{item:Citation}){
	return <small className="origin" title={item.path}>{item.path}</small>
}

function Source({api,item}:{api:Actions,item:Citation}){
	return <div className="citation">
		{item.url?<button className="cited-work" title={item.url}
			onClick={()=>call(api.root,"source-url",{url:item.url}).catch(e=>api.notify(String(e)))}>
			{item.title}<ArrowUpRight/></button>:<strong>{item.title}</strong>}
		<div className="pinpoint">{[item.source,item.locator].filter(Boolean).join(" · ")}</div>
		{item.detail&&<Markdown text={item.detail}/>}
		<Origin item={item}/>
	</div>
}

function Record({item}:{item:Citation}){
	return <details className="opinion">
		<summary>{item.title} <small>{item.locator}</small></summary>
		{item.detail&&<p className="quotation">{item.detail}</p>}
		<Origin item={item}/>
	</details>
}

function Appendix({row,api}:{row:Claim,api:Actions}){
	const info=row.check!,a=info.appendix!
	const external=Object.entries(a.axioms)
	const standard=Object.entries(a.standard)
	const expired=info.code==="stale"
	return <article className="proof-appendix">
		<h3>{api.data.reading[row.id].title}</h3>
		<div className="review-line"><Tier row={row}/>{info.natural&&info.tier==="lean"&&<span>已自然语言复核</span>}</div>
		{expired&&<p className="bad">原件或前提已变动，旧记录不能用于本版。</p>}
		{info.scope&&<Markdown text={info.scope}/>}
		<h4>复核依据</h4>
		{!a.reviews.length&&!a.reports.length&&<p>尚无与本版命题对应的独立复核结论。</p>}
		{!!a.reviews.length&&!info.natural&&!expired&&<p>下列意见只覆盖部分论证，尚不能确认整项通过。</p>}
		{[...a.reviews,...a.reports].map((item,i)=><Record key={i} item={item}/>)}
		{!!a.limits.length&&<details className="opinion"><summary>审阅范围与限制</summary>
			{a.limits.map((line,i)=><p key={i} className="quotation">{line}</p>)}</details>}
		<h4>Lean 采用的公理</h4>
		{a.local&&<p className="local-build">下列公理取自作者的编译回执，尚未独立复核。</p>}
		{!a.runs.length?<p>没有可核对的公理清单，无法判断是否使用了外部公理。</p>:<>
			{external.length?external.map(([key,c])=><div className="axiom-reference" key={key}>
				<strong>{c.title}</strong><code>{key}</code>
				<p>{c.source}</p><p className="pinpoint">{c.locator}</p>
				{c.url&&<button className="action" onClick={()=>call(api.root,"source-url",{url:c.url}).catch(e=>api.notify(String(e)))}>打开原文 <ArrowUpRight/></button>}
			</div>):<p>{standard.length?"只使用 Lean 基础公理，没有额外数学公理。":"回执所列声明的公理闭包为空。"}</p>}
			{standard.map(([key,name])=><div className="axiom-pair" key={key}><span>{name}</span><code>{key}</code></div>)}
			<details className="opinion"><summary>逐条声明的公理闭包 · {a.runs.length}</summary>
				{a.runs.map(r=><div key={r.path+r.title} className="run"><code>{r.title}</code><br/>{r.locator}<Origin item={r}/></div>)}</details>
		</>}
		<h4>外部文献与出处</h4>
		{!a.sources.length?<p>{external.length?"外引依据见上方各条公理。":"本项尚未登记外部文献依据。"}</p>:
			a.sources.map((item,i)=><Source key={i} api={api} item={item}/>)}
		{a.missing.map(name=><p className="bad" key={name}>未能读取依据：{name}</p>)}
	</article>
}

export function AppendixButton({api,row}:{api:Actions,row:Claim}){
	const [visible,show]=useState(false)
	if(!row.check?.appendix)return null
	return <><button className="appendix-link" onClick={()=>show(true)}><BookOpen/>复核附录<ChevronRight/></button>
		{visible&&createPortal(<Modal wide title="复核附录" close={()=>show(false)}>
			<Appendix row={row} api={api}/>
		</Modal>,document.body)}</>
}
