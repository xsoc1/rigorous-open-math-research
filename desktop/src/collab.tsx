import {useEffect,useRef,useState} from "react"
import {Archive,ArrowRight,Check,Copy,FileInput,FileText,GitPullRequest,History,Inbox,PackageOpen,Send} from "lucide-react"
import {Actions,call,roles,stateNames} from "./model"
import {Markdown} from "./read"
import "./collab.css"
import {PurposeLine} from "./standards"
import {Receive} from "./flow"
import {Invite} from "./invite"
import {CitationNotice} from "./impact"

type PR={repo:string,head:string,base:string,number:number,visibility:string,draft:boolean}
export type ReviewSeed={pr:PR,selected:string[],goal:string,packet:string,raw:string}
type Task={packet:string,selected:string[],pr:PR|null,titles:string[],goal:string}
type Packet=Task & {attention?:{path:string,line:number,question:string}[],linkOnly?:Record<string,string>,excerpts?:Record<string,string>,inputs:string[],size:number,needs:number,authors:boolean}
type TaskRow=Task & {count:number,created:number}
type Choice={packet?:string,reportId?:string}
type RecordPage={rows:TaskRow[],past?:Past,error?:string}
type Past={task:Task,current:boolean,raw:string,reportId:string,changes:string[],blocks:string[],reports:{id:string,verdict:string}[],
	gaps?:{title:string,role:string,state:string}[]}
type Verdict={reportId:string,trust:string,action:string,blocks:string[],natural:Record<string,unknown>,
	report:{verdict:string,claim_results:{id:string,verdict:string,reason:string}[],limitations:string[],findings:string[],editorial?:string[]}}
type Preview={account:string,pr:PR,writable:boolean,action:string,body:string}
const tabs=[["send","准备送审",Send],["independent","整篇独审",PackageOpen],["receive","核对报告",Inbox],["history","审阅记录",History]] as const
const goals:Record<string,string>={research:"研究稿",formal:"正式成果",strict:"严格核验"}
const names:Record<string,string>={APPROVED:"通过",INCOMPLETE:"待补证",CHANGES_REQUIRED:"需修改",APPROVE:"批准",REQUEST_CHANGES:"请求修改",COMMENT:"仅评论"}
function link(p:PR|null){return p?"https://github.com/"+p.repo+"/pull/"+p.number:""}

type Isolated = {packet:string,kind:string,count:number,inputs:number,queue:string,output:string,state:string,verdict?:string}

function Independent({api}:{api:Actions})
{
	const [task,setTask]=useState<Isolated>(),[busy,wait]=useState(false),[error,fail]=useState("")
	const blind=task?.kind==="formal-readback",returned=task?.state==="RETURNED"
	async function open(action:"open"|"status"|"export")
	{
		wait(true);fail("")
		try{
			if(action==="export"){
				const to=await call<string|null>(api.root,"review-frozen-export",{packet:task?.packet})
				if(to)api.notify("已保存 "+to)
			}else{
				const next=await call<Isolated|null>(api.root,"review-frozen-"+action,{packet:task?.packet})
				if(next)setTask(next)
			}
		}catch(e){fail(String(e))}finally{wait(false)}
	}
	const copy=async(s:string)=>{
		try{await navigator.clipboard.writeText(s);api.notify("已复制路径")}catch(e){fail(String(e))}
	}
	return <section className="panel co-frozen">
		<div className="bar"><h3><PackageOpen/> {task?(blind?"类型盲读":"整篇比对"):"接入独审任务"}</h3>
			<button className={task?"outline":"primary"} disabled={busy} onClick={()=>open("open")}><FileInput/>{task?"切换任务":"选择 packet.json"}</button></div>
		{error&&<p role="alert" className="alert">{error}</p>}
		{!task?<><p>选择协调者用 Lean 复核工具生成的任务文件。没有任务文件时，先到研究贡献里准备本版材料。</p>
			<dl><dt>类型盲读</dt><dd>新会话只从实际声明、定义和环境还原数学陈述，不接触作者原稿。</dd>
				<dt>整篇比对</dt><dd>接收盲读结果后，由另一独立会话逐项核对正文、前提和引文。</dd></dl>
			<div className="inline flow-end"><button className="action" onClick={()=>api.go("delivery")}>去交付核对登记封装或回传</button><Receive api={api}/></div></>:
			<><p>{task.count} 项核对 · {task.inputs} 份原件 · <code>{task.packet.slice(0,12)}</code></p>
				<p>{blind?"只交给未读过原稿的独立会话。不要附上 PR 讨论或结论。":"请交给不同于作者和盲读者的全新会话。核对整篇，不沿用已有裁决。"}</p>
				<div className="co-actions"><button className="primary" disabled={busy} onClick={()=>open("export")}><Archive/>导出独审包</button>
					<button className="outline" onClick={()=>copy(task.queue)}><Copy/>复制本机队列路径</button></div>
				<div className="bar"><strong role="status">{returned?"已回传 · "+names[task.verdict!]:"等待报告"}</strong>
					<button className="link" disabled={busy} onClick={()=>open("status")}>刷新</button>
					<button className="link" onClick={()=>copy(task.output)}>复制报告路径</button></div>
				<small>回传只表示收到材料。协调者还须核实独立身份、执行记录和原件版本，再交原验收工具接收。</small></>}
	</section>
}

function Notes({report}:{report:Verdict["report"]}){
	return <>
		{report.findings.map((s,i)=><p key={i}><strong>需修改：</strong>{s}</p>)}
		{report.limitations.map((s,i)=><p key={i}><strong>{report.verdict==="APPROVED"?"复核范围":"需补核"}：</strong>{s}</p>)}
		{!!report.editorial?.length&&<details><summary>编辑建议 · 不影响交付</summary>{report.editorial.map((s,i)=><p key={i}>{s}</p>)}</details>}
	</>
}

function AttachedFiles({packet,api}:{packet:Packet,api:Actions})
{
	const labels=[...new Set(Object.values(packet.excerpts??{}))]
	return <details className="co-files"><summary>随附 {packet.needs} 项前提 · {packet.inputs.length} 份原件 · {Math.ceil(packet.size/1024)} KB
		{labels.length>0&&"，含"+labels.join("和")}</summary>
		{packet.inputs.map(p=>{
			const excerpt=packet.excerpts?.[p]
			return <div key={p}>{excerpt&&<button className="link" onClick={()=>api.open(p)}>{excerpt}</button>}{p}</div>
		})}
	</details>
}

function ReviewRecord({past,fresh,choose,resume}:{past:Past,fresh:boolean,choose:(c:Choice)=>void,resume:()=>void})
{
	const {task,raw,current,blocks}=past
	const report:Verdict["report"]|undefined=raw?JSON.parse(raw):undefined
	const action=!current?"请按当前版本重新送审。":report?.verdict==="CHANGES_REQUIRED"?"按意见修订，再送审新版本。":
		report?.verdict==="INCOMPLETE"?"先补齐依据，再请审阅人核对。":past.gaps?.length?"先找回对应版本的原件，再核对报告。":
		blocks.length?"先核对上述缺口，暂不能沿用原意见。":
		report?"使用前核对独立审阅见证与交付等级。":"将此版本交给独立审阅人。"
	return <div className="co-record" aria-busy={!fresh}>
		<h3>{task.titles.join("、")}</h3>
		<small>{goals[task.goal]} · {task.packet.slice(0,12)}{task.pr&&" · "+link(task.pr)+" · "+task.pr.head.slice(0,10)}</small>
		{fresh?<div className={!current||blocks.length?"co-warning":"co-status"}>
			<strong>{!current?"旧版本 · 仅供追溯":blocks.length?"送审版本相同 · 复核依据待核对":"送审版本与当前原件一致"}</strong>
			{past.changes.map((s,i)=><div key={i}>{s}</div>)}
			{past.gaps?.length?<>{past.gaps.map((g,i)=><div key={i}>《{g.title}》的{roles[g.role]||g.role}{stateNames[g.state]}。</div>)}
				<details><summary>查看原件路径与影响</summary>{blocks.map((s,i)=><div key={i}>{s}</div>)}</details>
			</>:blocks.map((s,i)=><div key={i}>{s}</div>)}
		</div>:<p role="status">正在核对当前原件与报告…</p>}
		{report&&<div className="co-verdict"><h3>{!fresh||!current||blocks.length?"送审时的意见":"审阅意见"} · {names[report.verdict]}</h3>
			{report.claim_results.map(c=><p key={c.id}>{task.selected.length>1&&<strong>{task.titles[task.selected.indexOf(c.id)]} · {names[c.verdict]}<br/></strong>}{c.reason}</p>)}
			<Notes report={report}/></div>}
		{fresh&&<div className="co-next"><strong>下一步</strong>　{action}
			{current&&<button className="action" onClick={resume}>{raw?"重新核对报告":"继续委托"}<ArrowRight/></button>}</div>}
		{past.reports.length>1&&<div className="co-actions">{past.reports.map((r,i)=><button className="outline" key={r.id}
			aria-pressed={past.reportId===r.id} onClick={()=>choose({packet:task.packet,reportId:r.id})}>{i===0?"最新 · ":""}{names[r.verdict]} · {r.id.slice(0,8)}</button>)}</div>}
		{report&&<details key={past.reportId}><summary>报告原文 · JSON</summary><pre>{JSON.stringify(report,null,2)}</pre></details>}
	</div>
}

export function Collab({api,seed,revision,independent}:{api:Actions,seed?:ReviewSeed,revision:number,independent?:boolean})
{
	const {data,root,notify}=api
	const eligible=data.claims.filter(c=>["lemma","result","method","counterexample"].includes(c.kind)&&c.files.some(f=>f.role==="proof"))
	const first=eligible.find(c=>c.id===api.claim?.id)||eligible[0]
	const [selected,select]=useState<string[]>(seed?.selected||(first?[first.id]:[]))
	const [goal,setGoal]=useState(seed?.goal||"research"),[url,setUrl]=useState(link(seed?.pr||null)),[pr,setPr]=useState<PR|null>(seed?.pr||null)
	const [query,filter]=useState(""),[page,show]=useState(independent?"independent":seed?"receive":"send"),[packet,setPacket]=useState<Packet>()
	const [raw,setRaw]=useState(""),[result,setResult]=useState<Verdict>(),[preview,setPreview]=useState<Preview>()
	const [choice,choose]=useState<Choice>({})
	const [records,setRecords]=useState<RecordPage & {revision:number,choice:Choice}>()
	const pinned=useRef<Choice>({})
	const fresh=records?.revision===revision&&records.choice===choice
	const past=records?.choice===choice?records.past:undefined
	useEffect(()=>{
		if(page!=="history")return
		let live=true
		// Reuse the visible project's refresh. Do not remount drafts or follow a different report silently.
		const request=pinned.current.packet===choice.packet&&!choice.reportId?pinned.current:choice
		call<RecordPage>(root,"review-refresh",request).then(result=>{
			if(!live)return
			if(result.past)pinned.current={packet:choice.packet,reportId:result.past.reportId}
			setRecords({...result,revision,choice})
		}).catch(e=>{if(live)setRecords({rows:[],error:String(e),revision,choice})})
		return ()=>{live=false}
	},[page,root,revision,choice])
	const [reviewer,identify]=useState(""),[reference,referenceAt]=useState(""),[witness,attest]=useState<object>()
	const [busy,wait]=useState(false),[error,fail]=useState(""),[sent,setSent]=useState("")
	const input=useRef<HTMLInputElement>(null)
	const chosen=selected.map(k=>eligible.find(c=>c.id===k)).filter(c=>!!c)
	const title=(id:string)=>data.reading[id]?.title||eligible.find(c=>c.id===id)?.title||id
	const request={selected,goal,pr,url,packet:packet?.packet}
	const bound={...request,reportId:result?.reportId,witness}
	async function run(fn:()=>Promise<void>)
	{
		wait(true);fail("")
		try{await fn()}catch(e){fail(String(e))}finally{wait(false)}
	}
	function clearReport(value="")
	{
		setRaw(value);setResult(undefined);setPreview(undefined);attest(undefined);identify("");referenceAt("");setSent("")
	}
	useEffect(()=>{
		let live=true
		setPacket(undefined);fail("");clearReport()
		if(page!=="independent"&&selected.length&&(!url||pr))
			call<Packet>(root,"review-preview",{selected,goal,pr}).then(p=>{if(live)setPacket(p)}).catch(e=>{if(live)fail(String(e))})
		return ()=>{live=false}
	},[selected,goal,pr,url,root,page==="independent"])
	function change(id:string)
	{
		select(selected.includes(id)?selected.filter(k=>k!==id):[...selected,id])
	}
	function view(id:string)
	{
		fail("");show(id)
		if(id==="history")choose({...choice})
	}
	function recall(c:Choice)
	{
		pinned.current=c
		choose(c)
	}
	async function resume(h:Past)
	{
		const task=h.task
		const current=await call<Packet>(root,"review-preview",task)
		if(task.packet!==current.packet)throw Error("送审内容已变，请重新送审")
		select(task.selected);setGoal(task.goal);setPr(task.pr);setUrl(link(task.pr))
		restore.current={packet:task.packet,raw:h.raw}
		show(h.raw?"receive":"send")
	}
	const restore=useRef<{packet:string,raw:string}|null>(seed||null)
	useEffect(()=>{
		if(packet&&restore.current&&restore.current.packet!==packet.packet){fail("本地原件与送审版本不一致，请先在对应提交的本地副本中核对");restore.current=null}
		if(packet&&restore.current?.packet===packet.packet){clearReport(restore.current.raw);restore.current=null}
	},[packet])
	function check(confirmed=false)
	{
		run(async()=>{
			const proof=confirmed?{reviewer,reference,packet_sha256:packet?.packet,report_sha256:result?.reportId,attested:true}:undefined
			const v=await call<Verdict>(root,"review-import",{...request,raw,witness:proof})
			setResult(v);attest(proof);setPreview(undefined)
		})
	}
	async function copy(text:string)
	{
		await navigator.clipboard.writeText(text);notify("已复制到剪贴板")
	}
	async function save(natural?:string)
	{
		const file=await call<string|null>(root,natural?"review-natural":"review-export",{...bound,claim:natural})
		if(file)notify("已另存为 "+file)
	}
	return <div className="co">
		<div className="heading"><h1>审阅与讨论</h1><button className="link" onClick={()=>api.go("board")}>查看 PR 讨论</button>
			<div className="co-tabs">{tabs.map(([id,label,Icon])=>
				<button key={id} aria-pressed={page===id} disabled={busy} onClick={()=>view(id)}><Icon/>{label}</button>)}</div>
		</div>
		<PurposeLine api={api} here="collab">{page==="independent"?"独审使用已冻结的任务包。一次只交给一位审阅人，按原版材料回传。":page==="send"?"选择证明，请合作者在 GitHub 复查，或导出材料交给独立审阅人。":page==="receive"?"导入审阅意见，核对版本与覆盖范围。报告先保存在本地，发布到 GitHub 需另行确认。":"按送审时的版本查看原件和历次意见。原稿有改动时，需要重新送审。"}</PurposeLine>
		{error&&<div role="alert" className="alert">{error}</div>}
		{busy&&<div className="muted" role="status">正在核对…</div>}
		{page==="independent"?<Independent api={api} key={root}/>:page==="history"?<div className="co-grid">
			<section className="panel co-left"><h3>本项目的审阅记录</h3>
				{!fresh&&<small role="status">正在刷新审阅记录…</small>}
				{fresh&&!records.error&&!records.rows.length&&<p>尚无记录。导出审阅包或导入报告后会保存在本机工作区。</p>}
				{records?.rows.map(t=><button key={t.packet} className="co-row" aria-pressed={choice.packet===t.packet} onClick={()=>recall({packet:t.packet})}>
					<span>{t.titles.join("、")}<small>{new Date(t.created*1000).toLocaleDateString()} · {goals[t.goal]} · {t.count} 份报告 · {t.packet.slice(0,8)}</small></span></button>)}
			</section>
			<section className="panel">{fresh&&records.error?<div className="alert" role="alert">{records.error}</div>:
				past?<ReviewRecord past={past} fresh={fresh} choose={recall} resume={()=>run(()=>resume(past))}/>:
				<p>{choice.packet?"正在核对当前原件与报告…":"选择一条委托，查看送审版本和历次报告。"}</p>}</section>
		</div>:<div className="co-grid">
			<section className="panel co-left">
				<div className="bar"><h3>送审命题</h3><span className="muted">已选 {selected.length} / {eligible.length}</span></div>
				{page==="send"?<>
					<input type="search" aria-label="查找命题" placeholder="按题名或陈述查找" value={query} onChange={e=>filter(e.target.value)}/>
					<div className="co-list">{eligible.filter(c=>(title(c.id)+c.text).toLowerCase().includes(query.trim().toLowerCase())).map(c=>
						<label key={c.id} className="co-row" data-active={selected.includes(c.id)}><input type="checkbox" checked={selected.includes(c.id)} disabled={busy} onChange={()=>change(c.id)}/>
							<span>{title(c.id)}<small>{c.check?.tierLabel||"未外部复核"}</small></span></label>)}</div>
					{!eligible.length&&<p>请先为交付命题登记证明原文。</p>}
				</>:<>
					{chosen.map(c=><div className="co-row" key={c.id}><span>{title(c.id)}<small>{c.check?.tierLabel}</small></span></div>)}
					<p>{goals[goal]} · {packet?.packet.slice(0,12)}</p>
					<button className="link" onClick={()=>view("send")}>修改送审范围</button>
				</>}
			</section>
			{page==="send"?<section className="panel co-body">
				<div className="bar"><h3><PackageOpen/>请人复查证明</h3><span className="muted">{pr?"PR #"+pr.number:""}</span></div>
				{!chosen.length&&<p>先在左侧勾选命题。Desk 会一并找出证明、前提和复核依据。</p>}
				{chosen.map((c,i)=><details className="co-statement" key={c.id} open={i===0}><summary>{title(c.id)}</summary>
					<Markdown text={c.text}/>{c.files.filter(f=>f.role==="proof").map(f=><button className="link" key={f.path} onClick={()=>api.open(f.path)}><FileText/>阅读证明 {f.locator}</button>)}</details>)}
				<div className="co-label">通过审阅需要什么？</div>
				<div className="co-goals">{Object.entries(goals).map(([k,v])=><button key={k} disabled={busy} onClick={()=>setGoal(k)} aria-pressed={k===goal}>{k===goal&&<Check/>}{v}</button>)}</div>
				<small>{{research:"核对完整证明及引文。要进行 Lean 类型盲读，请转到「整篇独审」。",formal:"检查已有的整项 Lean 封装与外部公理依据。",strict:"检查已有的整项 Lean 封装，且不使用额外公理。"}[goal]}</small>
				<details className="co-pr"><summary><GitPullRequest/>关联 GitHub PR <small>可选</small></summary>
					<div className="inline"><input aria-label="PR 链接" placeholder="https://github.com/…/pull/…" value={url} disabled={busy} onChange={e=>{setUrl(e.target.value.trim());setPr(null)}}/>
						<button className="outline" disabled={busy||!url} onClick={()=>run(async()=>setPr(await call<PR>(root,"review-pin",{url})))}>读取版本</button></div>
					<small>仅在点击时连接 GitHub。请在对应提交的本地副本中送审。</small>
				</details>
				{pr&&<p>{pr.repo} #{pr.number} · {pr.base.slice(0,8)} → {pr.head.slice(0,8)} {pr.draft&&" · 草稿"}</p>}
				{!packet&&selected.length>0&&!error&&(!url||pr)&&<small role="status">正在核对原件和直接前提…</small>}
				{packet&&<AttachedFiles packet={packet} api={api}/>}
				<CitationNotice sources={packet?.linkOnly}/>
				{!!packet?.attention?.length&&<details className="citation-notice">
					<summary>送审前请核对 {packet.attention.length} 处原文</summary>
					{packet.attention.map((f,i)=><p key={i}>{f.question} <button className="link" title={f.path} onClick={()=>api.open(f.path)}>{f.path.split("/").pop()} · L{f.line}</button></p>)}
				</details>}
				{url&&!pr&&<small>先读取 PR 版本，或清空链接改为本地送审。</small>}
				<Invite api={api} selected={selected} goal={goal} packet={packet?.packet} pr={pr} disabled={busy||!packet} lock={wait}/>
				<div className="co-offline">离线送审</div>
				<div className="co-actions"><button className="outline" disabled={busy||!packet} onClick={()=>run(()=>save())}><Archive/>导出 ZIP 审阅包</button>
					<button className="outline" disabled={busy||!packet} onClick={()=>run(async()=>copy(await call<string>(root,"review-prompt",request)))}><Copy/>复制送审内容</button>
					<button className="link" disabled={busy||!packet} onClick={()=>view("receive")}>核对报告<ArrowRight/></button></div>
				<small>将 ZIP 或复制的内容交给独立审阅人。拿到 JSON 报告后，再点「核对报告」。</small>
			</section>:<section className="panel co-body">
				<div className="bar"><h3><Inbox/>导入审阅报告</h3>
					<input hidden ref={input} type="file" accept=".json" onChange={e=>{const f=e.target.files?.[0];e.target.value="";if(f)run(async()=>{if(f.size>1000000)throw Error("报告超过 1 MB");clearReport(await f.text())})}}/>
					<button className="outline" disabled={busy} onClick={()=>input.current?.click()}><FileInput/>选择 JSON</button></div>
				<details key={result?"reviewed":"new"} open={!result}><summary>{result?"报告原文":"粘贴 JSON"}</summary>
				<textarea aria-label="审阅报告" value={raw} disabled={busy} onChange={e=>clearReport(e.target.value)} placeholder="粘贴 Agent 返回的 JSON 原文，或选择报告文件。"/></details>
				{!result?<><button className="primary" disabled={!raw||busy||!packet} onClick={()=>check()}>核对版本与结论</button>
					<small>只保存到本机工作区，不修改命题等级。旧任务可从历史记录打开。</small></>:<>
					<div className="co-verdict"><h3>建议动作 · {names[result.action]}</h3><small>{witness?"已登记协调者见证":"未见证 · 仅供参考"}</small>
						{result.report.claim_results.map(c=><p key={c.id}><strong>{title(c.id)} · 审阅人意见：{names[c.verdict]}</strong><br/>{c.reason}</p>)}
						<Notes report={result.report}/>{result.blocks.map((s,i)=><p key={i}>{s}</p>)}</div>
					{!witness&&(packet?.authors?<details><summary>登记独立审阅见证</summary>
						<input placeholder="独立审阅人的会话标识" value={reviewer} onChange={e=>identify(e.target.value)}/>
						<input placeholder="派发及完成记录的位置" value={reference} onChange={e=>referenceAt(e.target.value)}/>
						<small>仅限亲自核实了非作者、全新只读会话及原始输出的协调者。模型自报不能作证。</small>
						<button disabled={busy||!reference.trim()||!reviewer.trim()} className="outline" onClick={()=>check(true)}>我已核实，登记见证</button>
					</details>:<small>原稿未登记作者会话，无法排除自审。本次只能保留建议。</small>)}
					{Object.keys(result.natural).map(k=><button className="link" key={k} disabled={busy} onClick={()=>run(()=>save(k))}>另存自然语言意见 · {title(k)}</button>)}
					{pr&&!sent&&<button className="outline" disabled={busy} onClick={()=>run(async()=>setPreview(await call<Preview>(root,"review-github",bound)))}><GitPullRequest/>核对 PR 并预览正文</button>}
					{preview&&!sent&&<><h3>{preview.account||"未登录"} · {preview.pr.visibility} · {preview.pr.repo} #{pr?.number}</h3>
						<pre>{preview.body}</pre><div className="co-actions"><button className="outline" onClick={()=>run(()=>copy(preview.body))}>复制正文</button>
						{preview.writable&&<button className="primary" disabled={busy} onClick={()=>run(async()=>{
							setSent((await call<{url:string}>(root,"review-publish",{...bound,confirmed:preview})).url)
						})}>确认提交至 GitHub · {names[preview.action]}</button>}</div></>}
					{sent&&<p>GitHub 已回读：{sent}</p>}
				</>}
			</section>}
		</div>}
	</div>
}
