import {useState,Fragment} from "react"
import {Atlas,Preview} from "./atlas"
import {Batches} from "./batches"
import {ArrowRight,ArrowUpRight,BookOpen,ChevronDown,ChevronRight,Diamond,Download,FileText,GitFork,History,NotebookPen,Search,TriangleAlert} from "lucide-react"
import {Actions,Claim,Observation,call,kinds,roles,stateNames} from "./model"
import {heading,instructions} from "./reading"
import {Proposition} from "./links"
import {is_proof,source_of} from "./statement"
import {Markdown,Modal} from "./read"
import {FileChoice} from "./filechoice"

import {Tier,AppendixButton} from "./evidence"
import {Contract} from "./impact"
import {Purpose,Relations,Review} from "./outcome"
import {CheckQueue,ProgressNotes} from "./survey"
import {AssemblyQueue} from "./proposals"

function Status({row}:{row:Claim})
{
	const draft=level(row)==="unreviewed"
	return <span className={"tag kind-"+row.kind}>{draft&&row.kind==="result"?"研究草稿":kinds[row.kind]||"记录"}</span>
}

function Files({row,api}:{row:Claim,api:Actions})
{
	const files=row.files.filter(f=>["proof","note","data","source"].includes(f.role)&&!instructions(f.path))
	if(!files.length)return <p className="muted">暂无可阅读的原件</p>
	return <>{files.map((f,i)=>{
		const locator=/^L\d+/.exec(f.locator)?.[0]||""
		return <button className="asset evidence" key={i} disabled={f.state==="unavailable"||f.state==="changed"} onClick={()=>api.open(f.path)}>
			<FileText/><div><strong>{roles[f.role]}{locator&&" · "+locator}</strong>
			<small>{f.path}</small></div><span className={["unbound","same"].includes(f.state)?"muted":"bad"}>{stateNames[f.state]}</span><ChevronRight/>
		</button>
	})}</>
}

const levels:Record<string,string>={unreviewed:"未外部复核",natural:"已自然语言复核",lean:"已 Lean 复核"}
function level(row:Claim)
{
	return row.check?.tier||""
}

function Coverage({api,select}:{api:Actions,select:(value:string)=>void})
{
	const totals:Record<string,number>={}
	for(const row of api.data.claims){
		const k=level(row)
		if(k&&levels[k])totals[k]=(totals[k]||0)+1
	}
	const n=Object.values(totals).reduce((x,y)=>x+y,0)
	if(!n)return null
	return <section className="coverage">
		<div className="bar"><h3>命题复核层次</h3><button className="action" onClick={()=>select("all")}>{n} 项<ChevronRight/></button></div>
		{Object.keys(levels).filter(k=>totals[k]).map(k=><button key={k} onClick={()=>select(k)}>
			<span className={"tier "+k}>{levels[k]}</span><strong>{totals[k]}</strong>
		</button>)}
	</section>
}

function RowList({api,filter,change}:{api:Actions,filter:string,change:(s:string)=>void})
{
	const [query,type]=useState(""),[kind,filterKind]=useState("")
	const {data}=api
	const key=query.trim().toLowerCase()
	const onlyHistory=data.claims.every(c=>c.kind==="handoff")
	const all=data.claims.filter(r=>r.kind!=="handoff"||onlyHistory)
	const rows=all.filter(r=>(!kind||r.kind===kind)&&(!filter||(filter==="all"?!!level(r):level(r)===filter))
		&&(r.id+" "+data.reading[r.id].title+" "+r.text+" "+(r.purpose||"")).toLowerCase().includes(key))
	return <section className="catalogue" id="claim-list" tabIndex={-1}>
		{filter&&<button className="chip" onClick={()=>change("")}>{filter==="all"?"复核层次":levels[filter]} · {rows.length}　清除 ×</button>}
		<div className="bar"><h3>命题目录</h3>
			<select aria-label="命题类别" value={kind} onChange={e=>filterKind(e.target.value)}>
				<option value="">全部 · {all.length}</option>
				{[...new Set(all.map(r=>r.kind))].map(k=><option key={k} value={k}>{kinds[k]||"记录"} · {all.filter(r=>r.kind===k).length}</option>)}
			</select>
			<label className="input"><Search/><input aria-label="查找命题" placeholder="查找命题…" value={query} onChange={e=>type(e.target.value)}/></label></div>
		<div className="entries">
			{rows.map(r=><div className="entry" key={r.id} aria-current={api.claim?.id===r.id}>
				<Proposition id={r.id}>{data.reading[r.id].title}</Proposition>
				<button className="pick-entry" aria-label={"在总览中查看："+data.reading[r.id].title} title="在总览中查看" onClick={()=>{api.pick(r.id);api.go("home")}}>
					{level(r)?<Tier row={r}/>:<Status row={r}/>}<ChevronRight/>
				</button>
			</div>)}
			{!rows.length&&<p className="muted">没有匹配的命题</p>}
		</div>
	</section>
}

function Progress({api,record}:{api:Actions,record?:Observation})
{
	const [show,setShow]=useState(false)
	const {data}=api
	const files=new Map((show&&api.directory?api.directory.files:data.files).map(f=>[f.path,f.stamp]))
	const current=record?.links.find(l=>l.label==="接续页")?.path
	const resume=[current,"state/RESUME.md","RESUME.md","whiteboard.md"].find((p):p is string=>!!p&&files.has(p)&&!instructions(p))
	return <>
		<button className="quiet" onClick={()=>setShow(true)}><History/>研究记录</button>
		{show&&<Modal title="研究记录" close={()=>setShow(false)}>
			{record&&<>
				<small>{record.status} · {record.at}</small>
				<p>{record.summary}</p>
				{record.links.filter(l=>!instructions(l.path)&&l.path!==resume).map(({path,label,stamp})=>{
					const current=files.get(path)
					return <button className="asset" key={path} disabled={!current} title={path} onClick={()=>api.open(path)}>
						<FileText/>{heading(label,data.reading)}{!current?"（未索引）":current!==stamp?"（已更新）":""}<ArrowUpRight/>
					</button>
				})}
			</>}
			<div className="inline actions">{resume&&<button className="action" onClick={()=>api.open(resume)}>查看接续页 <ArrowUpRight/></button>}
				<button className="outline" onClick={()=>{setShow(false);api.note()}}><NotebookPen/>记录交接</button></div>
		</Modal>}
	</>
}

function Statement({row,api,choose=false}:{row:Claim,api:Actions,choose?:boolean})
{
	const {data,open}=api
	return <article className="statement">
		<div className="bar"><div className="inline"><Diamond/><Status row={row}/></div>
			{row.issues.length>0&&row.kind!=="withdrawn"&&<span className="flag"><TriangleAlert/>待核对</span>}</div>
		<h2 className="claim-heading">
			<Proposition id={row.id}>{data.reading[row.id].title}</Proposition>
			{choose&&<span className="claim-picker" title="切换交付命题"><ChevronDown/><select aria-label="选择交付命题" value={row.id} onChange={e=>api.pick(e.target.value)}>
				{data.claims.filter(c=>c.kind!=="handoff"||c.id===row.id).map(c=><option key={c.id} value={c.id}>{data.reading[c.id].title}</option>)}
			</select></span>}
		</h2>
		<Purpose row={row}/>
		{row.text?<Markdown text={row.text} names={data.reading} path={row.origin} open={open}/>:<p className="muted">陈述与适用条件见原文。</p>}
		<Contract value={row.interface}/>
		{row.gap&&<p className="boundary"><strong>适用边界</strong>　{row.gap}</p>}
		<Review api={api} row={row}/>
	</article>
}

function ProjectMap({api}:{api:Actions})
{
	return <section><div className="bar"><h3><GitFork/>研究地图</h3><button className="action" onClick={()=>api.go("map")}>展开 <ArrowUpRight/></button></div>
		<Preview api={api}/></section>
}

export function Home({api,record}:{api:Actions,record?:Observation})
{
	const {claim:r,data,open,go}=api
	const [filter,change]=useState("")
	function select(value:string){
		change(value)
		requestAnimationFrame(()=>document.getElementById("claim-list")?.scrollIntoView({block:"start"}))
	}
	const graph=<><ProjectMap api={api}/><Coverage api={api} select={select}/></>
	const doc=r&&source_of(r)
	const first=(data.intro?.focus&&data.intro.path)||["README.md","state/RESUME.md"].find(p=>data.files.some(f=>f.path===p))||data.files.find(f=>!f.external&&!f.hidden&&!instructions(f.path))?.path
	return <>
		<div className="heading"><h1>{data.title}</h1><div className="inline">
			{first&&<button className="quiet" onClick={()=>open(first)}><BookOpen/>项目首页</button>}
			<Progress api={api} record={record}/></div></div>
		{data.intro&&<div className="notebook prologue">
			<article className="project-intro">
				<section><h2>研究目标</h2>
					<Markdown text={data.intro.goal} names={data.reading} path={data.intro.path} open={open}/></section>
				{data.intro.background&&<section><h2>数学背景</h2>
					<Markdown text={data.intro.background} names={data.reading} path={data.intro.path} open={open}/></section>}
				<ProgressNotes api={api}/>
			</article>
			{r&&<aside className="margin-notes">{graph}</aside>}
		</div>}
		{!data.intro&&<ProgressNotes api={api}/>}
		{r?<div className="notebook">
			<div>
				<Statement row={r} api={api}/>
				{!!r.issues.length&&!r.gap&&<p className="gap">{data.reading[r.id].alerts[0]}</p>}
				<div className="inline actions">
					{doc&&<Proposition className="action" id={r.id}>{is_proof(r,doc)?"阅读证明":"阅读原文"}<ArrowUpRight/></Proposition>}
					<button className="action" onClick={()=>go("delivery")}>核对交付 <ArrowRight/></button>
				</div>
				<RowList key={filter} api={api} filter={filter} change={change}/>
			</div>
			<div className="margin-notes">
				{!data.intro&&graph}
				<Relations api={api} row={r}/>
			</div>
		</div>:<section><h2>从已有材料开始</h2>
			<div className="inline actions"><button className="primary" onClick={()=>go("files")}>浏览项目材料</button>
				<button className="outline" onClick={api.note}>记录交接</button></div></section>}
	</>
}

export function MapView({api}:{api:Actions})
{
	const [show,setShow]=useState(false)
	return <>
		<Atlas api={api} register={()=>setShow(true)}>{api.claim&&<Files api={api} row={api.claim}/>}</Atlas>
		{show&&<Register api={api} close={()=>setShow(false)}/>}
	</>
}

function Register({api,close}:{api:Actions,close:()=>void})
{
	type Draft={id:string,draft?:string,basis:unknown,advice:{path:string,line:number,reason:string,excerpt?:string,target?:string}[]}
	const [preview,showPreview]=useState<Draft>()
	const [draftId,rememberId]=useState<string>()
	const [data]=useState(api.data)
	const [files,setFiles]=useState<{path:string,role:string,stamp:string,locator?:string}[]>([])
	const [links,setLinks]=useState<{type:string,id:string}[]>([])
	const [relation,relate]=useState("question")
	const context:Record<string,string>={question:"所属问题",condition:"待证条件",related:"相关结果",generalizes:"推广自",specializes:"特例所属",corrects:"修订原稿",refutes:"反例针对的命题",source:"来源",part:"局部依据"}
	const conditions=links.filter(l=>l.type==="condition").map(l=>l.id)
	const [role,setRole]=useState("proof"),[error,fail]=useState(""),[busy,setBusy]=useState(false)
	const options=data.claims.filter(c=>c.kind!=="handoff"&&!c.origin&&data.mode==="claims")
	const [kind,chooseKind]=useState("result"),[gap,hasGap]=useState(false)
	const proof=kind!=="question"&&kind!=="open"
	const attached=proof&&files.some(f=>f.role==="note"&&f.locator==="核验说明")
	const hasLean=files.some(f=>f.role==="lean")
	const [writing,writeNote]=useState(false)
	const papers=files.filter(f=>f.role==="proof")
	const folder=papers.length===1&&/(^|\/)proof\.md$/.test(papers[0].path)?papers[0].path.slice(0,-8):null
	const adjacent=proof&&!attached&&folder!==null?api.directory?.files.filter(f=>!f.hidden&&!f.external&&f.size>0&&
		(f.path===folder+"verification.md"||f.path===folder+"核验说明.md")&&!files.some(i=>i.path===f.path)):[]
	const canWrite=proof&&folder!==null&&!attached&&!adjacent?.length
	const supplied=attached||canWrite&&writing
	const missing=preview?.advice.some(a=>a.target)
	function attachData(path:string){
		const file=api.directory?.files.find(f=>f.path===path)
		if(!file||file.hidden||file.external||!file.size||file.size>8000000||instructions(path)||!/\.(csv|tsv|txt|md)$/i.test(path))return null
		return <button type="button" className="link" onClick={()=>{
			showPreview(undefined)
			setFiles(current=>[...current,{path,stamp:file.stamp,role:"data",locator:"L1"}])
		}}>附上随稿数据 · {path.split("/").pop()}</button>
	}
	async function save(form:HTMLFormElement,draft=false)
	{
		fail("")
		setBusy(true)
		const values=new FormData(form)
		try{
			const input=String(values.get("inputs")||"").trim(),output=String(values.get("output")||"").trim()
			const parts=input||output?{interface:{inputs:input?input.split(/\r?\n\s*\r?\n/).map(t=>t.trim()):[],output}}:{}
			const write_note=canWrite&&writing?{status:values.get("status"),scope:values.get("scope"),
				build:hasLean?values.get("build"):"none",details:values.get("details")}:undefined
			for(const field of ["status","scope","build","details"])values.delete(field)
			const request={...Object.fromEntries(values.entries()),...parts,files,links:links.filter(l=>l.type!=="condition"),conditions,write_note,
				id:draftId,needs:values.getAll("needs"),module:data.modules,base:data.files.find(f=>f.path==="state/claims.json")?.stamp||""}
			let checked=preview
			if(draft||proof&&!preview){
				checked=await call<Draft>(api.root,"register",{...request,draft,preview:!draft})
				if(draft||checked.advice.length){
					rememberId(checked.id)
					showPreview(checked)
					return
				}
			}
			const id=await call<string>(api.root,"register",{...request,id:checked?.id??draftId,basis:checked?.basis})
			const snapshot=await api.refresh()
			const saved=snapshot?.claims.find(c=>c.id===id)
			close()
			if(!saved){api.notify("已保存，请刷新核对登记状态");return}
			api.pick(id)
			if(!proof)api.notify("已登记研究问题")
			else if(saved.check?.code==="reported")api.notify("已登记成果与核验说明")
			else api.notify(supplied?"已保存研究稿，请核对缺口与登记状态":"已保存研究稿，未登记核验说明")
		}catch(e){fail(String(e))}
		finally{setBusy(false)}
	}
	return <Modal title="登记条目" close={close} wide>
		<form onChange={()=>showPreview(undefined)} onSubmit={e=>{e.preventDefault();save(e.currentTarget)}}>
			<p className="muted">标题写清对象和结论，条件放入陈述。新版本请用“修订”关联旧命题。</p>
			<div className="inline">
			<label>类型<select name="kind" value={kind} onChange={e=>chooseKind(e.target.value)}>{["result","lemma","question","method","counterexample","open"].map(k=><option value={k} key={k}>{kinds[k]}</option>)}</select></label></div>
			<label>标题<input required name="title" placeholder="例如：相邻特征值比的下确界为 1 且不取到"/></label>
			<label>用途<input name="purpose" maxLength={2000} placeholder="这一步解决什么？计算表请说明符号的读法和能推出的结论。"/></label>
			<label>完整数学陈述<textarea name="text" required placeholder="写全对象、量词、假设和结论。公式用 $…$ 或 $$…$$。"/></label>
			<details className="contract"><summary>标出假设和结论（可选）</summary>
				<p>从完整陈述中原样摘取。等价命题把两个方向一起列为结论。未证条件写入假设，不列为直接前提。</p>
				<label>假设<textarea name="inputs" placeholder="多条假设之间空一行"/></label>
				<label>结论<textarea name="output" placeholder="包含适用范围与量词"/></label>
			</details>
			{options.length>0&&<><strong>直接使用的前提</strong><div className="scope">{options.map(o=><label key={o.id} title={o.id}><input name="needs" value={o.id} type="checkbox"/>{data.reading[o.id].title}</label>)}</div></>}
			{options.length>0&&<><div className="inline"><label>上下文<select value={relation} onChange={e=>relate(e.target.value)}>
				{Object.entries(context).filter(([k])=>k!=="condition"||["result","lemma","method"].includes(kind)).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
				<label className="spacer">关联条目<select value="" onChange={e=>setLinks([...links,{type:relation,id:e.target.value}])}>
				<option value="" disabled>选择关联（不作前提）</option>
				{options.filter(o=>!links.some(l=>l.id===o.id&&l.type===relation)).map(o=><option key={o.id} value={o.id}>{data.reading[o.id].title}</option>)}</select></label></div>
				{links.map((l,i)=><button type="button" className="chip" key={i} onClick={()=>{showPreview(undefined);setLinks(links.filter(x=>x!==l))}}>{context[l.type]} · {data.reading[l.id].title} ×</button>)}</>}
			{!!conditions.length&&<label>下一步检验<input name="test" required maxLength={1000} placeholder="怎样检验这些条件？请同时选择一个所属问题。"/></label>}
			{proof&&<small>选择证明和核验说明。证明用到的表格请附上随稿数据，Lean 只附源码。</small>}
			<div className="inline"><label>材料类型<select value={role} onChange={e=>setRole(e.target.value)}>{Object.entries({...roles,data:"随稿数据",verification:"核验说明"}).filter(([k])=>["proof","source","verification","lean","note","data"].includes(k)).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
			<FileChoice api={api} label="绑定当前版本" placeholder="选择原件，可多次添加"
				items={()=>api.directory!.files.filter(f=>!f.external&&f.size>0&&f.size<=8000000&&f.path!=="state/claims.json"
					&&(role==="lean"?f.path.endsWith(".lean"):!f.hidden&&!instructions(f.path)&&(role!=="verification"||/\.md$/i.test(f.path)))
					&&!files.some(g=>g.path===f.path&&g.role===(role==="verification"?"note":role)))}
				choose={path=>{
					const f=api.directory!.files.find(x=>x.path===path)!
					const note=role==="verification"||(role==="note"&&/(^|\/)(verification|核验说明)\.md$/.test(path))
					showPreview(undefined)
					if(role==="proof")rememberId(undefined)
					setFiles([...files,{path,stamp:f.stamp,role:note?"note":role,locator:note?"核验说明":role==="proof"?"L1":undefined}])
				}}/></div>
			{files.map((f,i)=><div key={i} className="inline"><button type="button" className="chip" key={i} onClick={()=>{showPreview(undefined);setFiles(files.filter(g=>g!==f))}}>{f.locator==="核验说明"?"核验说明":f.role==="data"?"随稿数据":roles[f.role]} · {f.path} ×</button>{f.role==="proof"&&<input aria-label="证明起点" placeholder="如 L12 或 §2" value={f.locator||""} onChange={e=>setFiles(files.map(x=>x===f?{...x,locator:e.target.value}:x))}/>}</div>)}
			<label>未闭合的缺口（可选）<input name="gap" onChange={e=>hasGap(!!e.target.value.trim())}/></label><label>下一步（可选）<input name="next"/></label>
			{error&&<p className="alert">{error}</p>}
			{!!adjacent?.length&&<div className="inline">{adjacent.map(f=><button type="button" className="outline" key={f.path}
				onClick={()=>{showPreview(undefined);setFiles([...files,{path:f.path,stamp:f.stamp,role:"note",locator:"核验说明"}])}}>附上同目录的 {f.path.slice(folder!.length)}</button>)}</div>}
			{canWrite&&<div className="write-note">
				<label><input type="checkbox" checked={writing} onChange={e=>writeNote(e.target.checked)}/>在证明旁新建核验说明</label>
				{writing&&<>
					<label>核验状态<input name="status" required placeholder="例如：作者自查，未独立复审"/></label>
					<label>核验范围<input name="scope" required placeholder="哪些结论和步骤已核对？还有哪些限制？"/></label>
					{hasLean?<label>Lean 编译<select required name="build" defaultValue="">
						<option disabled value="">选择实际结果</option>
						<option value="unbuilt">未编译</option><option value="compiled">已编译</option>
						<option value="passed">编译通过</option><option value="partial">部分通过</option><option value="failed">编译失败</option>
					</select></label>:<p>Lean 编译：无源码</p>}
					<label>依据与复现说明（可选）<textarea name="details" placeholder="引文、适用范围、编译环境等，可用 Markdown。"/></label>
					<small>将写入 {folder}verification.md</small>
				</>}
			</div>}
			{preview&&<div role="status" className="write-note">
				{preview.draft&&<><strong>已保留本地草稿，可以继续修改。</strong>
					<button type="button" className="link" onClick={async()=>{
						try{await navigator.clipboard.writeText(api.root+"/"+preview.draft);api.notify("已复制本版草稿路径")}
						catch{fail("本版草稿："+preview.draft)}
					}}>复制草稿路径</button></>}
				{preview.advice.map((a,i)=><div className="draft-hint" key={i}>
					<small>{a.path} · 第 {a.line} 行</small>
					<p>{a.reason}</p>
					{a.excerpt&&<pre>{a.excerpt}</pre>}
					{a.target&&attachData(a.target)}
				</div>)}
				{!!preview.advice.length&&!missing&&<small>请核对排版。若确实需要这种写法，可以继续登记。</small>}
			</div>}
			<div className="inline">
				<button className="primary" disabled={busy||!files.length||missing}>{!proof?"登记问题":missing?"待补齐原件":preview?.advice.length?"确认并登记":supplied&&!gap?"登记成果":"登记研究稿"}</button>
				{proof&&<button className="outline" type="button" disabled={busy||!files.length} onClick={e=>{const f=e.currentTarget.form;if(f?.reportValidity())save(f,true)}}>检查并保留草稿</button>}
			</div>
			{proof&&<small>草稿只存本机。登记后固定本版，后续改动另作修订。</small>}
		</form>
	</Modal>
}

const columns=["证明文本","复核层次","依据"]

function Checklist({api,rows}:{api:Actions,rows:Claim[]})
{
	const [expanded,toggle]=useState<Set<string>>(()=>new Set(rows.length===1?[rows[0].id]:[]))
	const {reading,mode}=api.data
	return <div className="table-scroll"><table className="checklist">
		<thead><tr><th>命题与依据</th>{columns.map(role=><th key={role}>{role}</th>)}</tr></thead>
		<tbody>{rows.map(row=>{
			const visible=expanded.has(row.id)
			return <Fragment key={row.id}>
				<tr className={visible?"selected":""}>
					<th scope="row"><div className="table-title"><button className="unfold" aria-label={(visible?"收起依据：":"展开依据：")+reading[row.id].title} aria-expanded={visible} onClick={()=>{
						const next=new Set(expanded)
						if(visible)next.delete(row.id);else next.add(row.id)
						toggle(next)
					}}>{visible?<ChevronDown/>:<ChevronRight/>}</button><Proposition id={row.id}>{reading[row.id].title}</Proposition></div></th>
					<td>{is_proof(row,source_of(row))?<Proposition className="link" id={row.id}>读证明</Proposition>:source_of(row)?"原文":"待补"}</td>
					<td>{level(row)?<Tier row={row}/>:"不适用"}</td>
					<td><AppendixButton api={api} row={row}/></td>
				</tr>
				{visible&&<tr className="sources"><td colSpan={columns.length+1}>
					{row.id!==api.claim?.id&&<Purpose row={row}/>}
					{row.id!==api.claim?.id&&row.text&&<Markdown text={row.text} path={row.origin} open={api.open} names={reading}/>}
					{row.needs.length>0&&<div className="citations"><small>{mode==="legacy"?"原图上游":"直接前提"}</small>
						{row.needs.map((id,i)=>Object.hasOwn(reading,id)?
							<span className="inline" key={i}><Proposition className="link" id={id}>{reading[id].title}</Proposition>
								<button aria-label={"切换核对："+reading[id].title} onClick={()=>{api.pick(id);api.go("delivery")}}><ChevronRight/></button></span>:
							<span className="bad" key={i}>未登记：{id}</span>)}</div>}
					<Relations api={api} row={row} contextOnly/>
					{row!==api.claim&&<Review api={api} row={row}/>}
					<Files row={row} api={api}/>
				</td></tr>}
			</Fragment>
		})}</tbody>
	</table></div>
}

export function Delivery({api}:{api:Actions})
{
	const {claim:r,data}=api
	const [detail,show]=useState(!data.modules&&data.mode!=="claims")
	const [busy,setBusy]=useState(false)
	// Preserve manifest order for the version check, regardless of presentation order.
	const nodes=data.claims.filter(n=>r?.closure.includes(n.id))
	async function output()
	{
		setBusy(true)
		try{
			const file=await call<string|null>(api.root,"export",{id:r?.id,selection:nodes})
			if(file)api.notify("已导出研究稿："+file)
		}catch(e){api.notify(String(e))}
		finally{setBusy(false)}
	}
	const alerts=r?data.reading[r.id].alerts.filter((_,i)=>r.issues[i]!==r.id+" · "+r.gap):[]
	return <div className="delivery">
		<div className="heading"><h1>交付核对</h1><div className="flow-tabs">
			<button aria-pressed={!detail} onClick={()=>show(false)}>交付批次</button>
			<button aria-pressed={detail} onClick={()=>show(true)}>逐项核对</button></div></div>
		{!detail?<Batches api={api}/>:<>
		<div className="inline flow-draft">{r?.local_only?<small>本机交接 · 仅供本地阅读</small>:
			<button className="outline" disabled={busy||!r} onClick={output}><Download/>导出研究稿</button>}</div>
		<AssemblyQueue api={api}/>
		<CheckQueue api={api}/>
		{!r?<p>先选择有原文的命题，或记录一份交接。</p>:<>
			<Statement row={r} api={api} choose/>
			{alerts.length>0&&<div className="gap">{alerts.map((s,i)=><p key={i}>{s}</p>)}</div>}
			{(data.mode!=="claims"||r.origin||r.kind==="handoff")&&<p className="gap">此项未声明完整依赖，仅列出可识别的材料。</p>}
			<div className="bar inventory"><h3>命题与材料</h3><small>点击题名读原文，左侧箭头展开依据。</small></div>
			<Checklist key={r.id} rows={[r,...nodes.filter(n=>n!==r)]} api={api}/>
			<p className="muted">导出仅含所选命题和直接、间接前提。缺失或与登记版本不符的材料不随稿导出。</p>
		</>}</>}
	</div>
}
