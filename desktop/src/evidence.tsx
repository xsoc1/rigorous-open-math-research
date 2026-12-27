import {useState} from "react"
import {createPortal} from "react-dom"
import {ArrowUpRight, BookOpen, ChevronRight} from "lucide-react"
import {Actions,Claim,Citation,ProofEntry,call} from "./model"
import {Markdown,Modal} from "./read"
import {markdown_path} from "./statement"
import "./evidence.css"

type Evidence=Pick<Claim,"title"|"check"|"id">
type Details={api:Actions,row:Evidence,revision?:{repo:string,head:string}}

export function Tier({row}:{row:Evidence}){
	const info=row.check
	return info?.tier?<span className={"tier "+(info.localSources?.problems.length||info.code==="stale"?"repair":info.code==="reported"?"reported":info.tier)}>{info.tierLabel}</span>:null
}

export function SourceStatus({row,remote=false,full=false}:{row:Evidence,remote?:boolean,full?:boolean}){
	const inputs=row.check?.localSources
	if(!inputs)return null
	const {recorded,problems,total}=inputs
	if(!problems.length)return full?<p className="source-complete">已核对 {total} 份项目源码，均与复核时一致。</p>:null
	const level=recorded==="external"?"依赖外部公理":recorded==="partial"?"部分核验":"严格核验"
	return <div className="source-warning">
		<p>{recorded&&("原版 Lean · "+level+"。")}{remote?"这次提交":"当前工作区"}有 {problems.length} 份源码需要恢复，暂不能复用。</p>
		{problems.slice(0,full?problems.length:1).map(p=><section key={p.path}>
			<div>
				<strong>{p.state==="changed"?"版本不同":p.state==="empty"?"文件为空":p.state==="missing"?"缺少原件":"无法读取"}</strong>
				<span title={p.path}>{full?p.path:p.file}</span>
			</div>
			{p.chain&&<details>
				<summary>查看源码导入链</summary>
				<span>{p.chain.join(" → ")}</span>
			</details>}
		</section>)}
		{full&&<p>请从同一版本取回原件后刷新。若要使用改稿，请另行核验。</p>}
	</div>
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

function passages(locator:string){
	const spans=locator.split(/\s*[,，;；]\s*/)
	return spans.every(s=>/^L[1-9]\d{0,8}(?:[-–—]L?[1-9]\d{0,8})?$/.test(s))?spans:[locator]
}

function ProofList({api,row,revision}:Details){
	const entries=row.check?.appendix?.coverage
	const [expanded,show]=useState(false)
	const [page,read]=useState<{text:string,path:string,locator:string,total:number,offset:number,range?:string,item:ProofEntry}>()
	const [busy,setBusy]=useState(false)
	const [error,fail]=useState("")
	if(!entries?.length||row.check?.tier!=="lean")return null

	async function open(item:ProofEntry, locator=item.locator){
		const {path,digest}=item
		const span=/^L([1-9]\d*)\b(?:[-–—]L?([1-9]\d*))?/.exec(locator)
		const line=span?.[1],end=span?.[2]
		setBusy(true);fail("")
		try{
			if(revision){
				const url="https://github.com/"+revision.repo+"/blob/"+revision.head+"/"+path.split("/").map(encodeURIComponent).join("/")
				await call(api.root,"source-url",{url:url+(line?"?plain=1#L"+line+(end?"-L"+end:""):"")})
			}else{
				const source=await call<{text:string,offset:number,total:number}>(api.root,"read",{path,proofDigest:digest,proofLine:Number(line||1)})
				const range=passages(item.locator).length>1&&end&&Number(end)>=Number(line)?
					source.text.split(/\r?\n/).slice(0,Number(end)-Number(line)+1).join("\n"):undefined
				read({...source,path,locator,range,item})
			}
		}catch(e){fail(String(e))}
		finally{setBusy(false)}
	}
	return <details className="proof-list" onToggle={e=>show(e.currentTarget.open)}>
		<summary>核验对照 · 同稿 {entries.length} 项声明</summary>
		{expanded&&entries.map((item,i)=><div className="proof-step" key={i}>
			<div className="bar">
				<strong>{item.current?"本命题":"同稿结论"}</strong>
				{passages(item.locator).map((loc,j)=><button key={j} disabled={busy} className="link" onClick={()=>open(item,loc)}>
					{revision?"在 GitHub 查看":"阅读证明"} · {loc}{revision&&<ArrowUpRight/>}</button>)}
			</div>
			<Markdown text={item.statement}/>
			{!!item.external.length&&<small>依赖外部公理：{item.external.join("、")}</small>}
		</div>)}
		{error&&<p className="bad" role="alert">{error}</p>}
		{page&&createPortal(<Modal wide title={"证明 · "+page.locator} close={()=>read(undefined)}>
			<div className="proof-section">
				{passages(page.item.locator).length>1&&<div className="inline">{passages(page.item.locator).map((loc,j)=>
					<button key={j} className="link" disabled={busy||loc===page.locator} onClick={()=>open(page.item,loc)}>{loc}</button>)}</div>}
				{error&&<p className="bad" role="alert">{error}</p>}
				{markdown_path(page.path)?<Markdown text={page.range??page.text} path={page.path}/>:<pre>{page.range??page.text}</pre>}
				{page.range!==undefined&&page.range.length<page.text.length&&<button className="link" onClick={()=>read({...page,range:undefined})}>展开后文</button>}
				{page.total-page.offset>64000&&<p>本段已达显示上限，完整证明见项目材料。</p>}
			</div>
		</Modal>,document.body)}
	</details>
}

function Appendix({row,api,revision}:Details){
	const info=row.check!,a=info.appendix!
	const external=Object.entries(a.axioms)
	const standard=Object.entries(a.standard)
	const expired=info.code==="stale"||info.tier==="unavailable"
	return <article className="proof-appendix">
		<h3>{revision?row.title:api.data.reading[row.id]?.title||row.title}</h3>
		<div className="review-line"><Tier row={row}/>{info.natural&&info.tier==="lean"&&<span>已自然语言复核</span>}</div>
		<SourceStatus row={row} remote={!!revision} full/>
		{expired&&!info.localSources?.problems.length&&<p className="bad">当前内容与登记的版本不一致。原记录仍对应当时的材料。</p>}
		{info.scope&&<Markdown text={info.scope}/>}
		<ProofList row={row} api={api} revision={revision}/>
		<h4>复核依据</h4>
		{!a.reviews.length&&!a.reports.length&&<p>尚无与本版命题对应的独立复核结论。</p>}
		{!!a.reviews.length&&!info.natural&&!expired&&<p>下列意见只覆盖部分论证，尚不能确认整项通过。</p>}
		{a.quantifiers&&!expired&&<details className="opinion">
			<summary>量词与条件 <small>已比对 {a.quantifiers.total} 处</small></summary>
			<p>其中有 {a.quantifiers.exists} 处存在量词，{a.quantifiers.premises} 处量词句整体作为前提。两者可重叠。</p>
			<p className="quotation">{a.quantifiers.reason}</p>
		</details>}
		{[...a.reviews,...a.reports].map((item,i)=><Record key={i} item={item}/>)}
		{!!a.limits.length&&<details className="opinion"><summary>审阅范围与限制</summary>
			{a.limits.map((line,i)=><p key={i} className="quotation">{line}</p>)}</details>}
		{(info.code!=="reported"||!!a.runs.length)&&<><h4>Lean 采用的公理</h4>
		{a.local&&<p className="local-build">下列公理取自作者的编译回执，尚未独立复核。</p>}
		{!a.runs.length?<p>没有可核对的公理清单，无法判断是否使用了外部公理。</p>:<>
			{external.length?external.map(([key,c])=><div className="axiom-reference" key={key}>
				<strong>{c.title}</strong><code>{key}</code>
				<p>{c.source}</p><p className="pinpoint">{c.locator}</p>
				{c.url&&<button className="action" onClick={()=>call(api.root,"source-url",{url:c.url}).catch(e=>api.notify(String(e)))}>打开原文 <ArrowUpRight/></button>}
			</div>):<p>{standard.length?"只使用 Lean 基础公理，没有额外数学公理。":"回执所列声明的公理闭包为空。"}</p>}
			{standard.map(([key,name])=><div className="axiom-pair" key={key}><span>{name}</span><code>{key}</code></div>)}
			<details className="opinion"><summary>{a.runs.length===1?"本命题的公理闭包":"关联声明的公理闭包 · "+a.runs.length}</summary>
				{a.runs.map(r=><div key={r.path+r.title} className="run"><code>{r.title}</code><br/>{r.locator}<Origin item={r}/></div>)}</details>
		</>}</>}
		<h4>外部文献与出处</h4>
		{!a.sources.length?<p>{external.length?"外引依据见上方各条公理。":"本项尚未登记外部文献依据。"}</p>:
			a.sources.map((item,i)=><Source key={i} api={api} item={item}/>)}
		{revision&&<details className="pr-appendix-links">
			<summary>在 GitHub 查看这一版的复核原件 · {revision.head.slice(0,9)}</summary>
			{[...new Set([...a.reviews,...a.reports,...a.runs,...a.sources,...external.map(([,c])=>c)].map(r=>r.path).filter(Boolean))].map(name=>
				<button className="link" key={name} onClick={()=>call(api.root,"source-url",{
					url:"https://github.com/"+revision.repo+"/blob/"+revision.head+"/"+name.split("/").map(encodeURIComponent).join("/")
				}).catch(e=>api.notify(String(e)))}>{name}<ArrowUpRight/></button>)}</details>}
		{a.missing.filter(name=>!info.localSources?.problems.some(p=>p.path===name)).map(name=><p className="bad" key={name}>未能读取依据：{name}</p>)}
	</article>
}

export function AppendixButton({api,row,revision}:Details){
	const [visible,show]=useState(false)
	const note=row.check?.verification
	if(!row.check?.appendix)return null
	const appendix=row.check.appendix
	let link=null
	if(note&&row.check.code!=="stale"&&row.check.tier!=="unavailable"){
		const read=()=>{
			if(!revision)return api.open(note.path)
			const url="https://github.com/"+revision.repo+"/blob/"+revision.head+"/"+note.path.split("/").map(encodeURIComponent).join("/")
			call(api.root,"source-url",{url}).catch(e=>api.notify(String(e)))
		}
		link=<button className="appendix-link" onClick={read}><BookOpen/>核验说明{revision?<ArrowUpRight/>:<ChevronRight/>}</button>
	}
	if(link&&row.check.code==="reported"&&!appendix.reviews.length&&!appendix.sources.length&&!appendix.reports.length)return link
	return <>{link}<button className="appendix-link" onClick={()=>show(true)}><BookOpen/>复核附录<ChevronRight/></button>
		{visible&&createPortal(<Modal wide title="复核附录" close={()=>show(false)}>
			<Appendix row={row} api={api} revision={revision}/>
		</Modal>,document.body)}</>
}
