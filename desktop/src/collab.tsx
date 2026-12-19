import {useEffect,useRef,useState} from "react"
import {Archive,ArrowRight,Check,Copy,FileInput,FileText,GitPullRequest,History,Inbox,PackageOpen,Send} from "lucide-react"
import {Actions,call} from "./model"
import {Markdown} from "./read"
import "./collab.css"
import {PurposeLine,GuideLink} from "./standards"

type PR={repo:string,head:string,base:string,number:number,visibility:string,draft:boolean}
export type ReviewSeed={pr:PR,selected:string[],goal:string,packet:string,raw:string}
type Task={packet:string,selected:string[],pr:PR|null,titles:string[],goal:string}
type Packet=Task & {inputs:string[],size:number,needs:number,authors:boolean}
type TaskRow=Task & {count:number,created:number}
type Past={task:Task,current:boolean,raw:string,reports:{id:string,verdict:string}[]}
type Verdict={reportId:string,trust:string,action:string,blocks:string[],natural:Record<string,unknown>,
	report:{verdict:string,claim_results:{id:string,verdict:string,reason:string}[],limitations:string[],findings:string[]}}
type Preview={account:string,pr:PR,writable:boolean,action:string,body:string}
const tabs=[["send","准备送审",Send],["receive","核对报告",Inbox],["history","审阅记录",History]] as const
const goals:Record<string,string>={research:"研究稿",formal:"正式成果",strict:"严格核验"}
const names:Record<string,string>={APPROVED:"通过",INCOMPLETE:"待补证",CHANGES_REQUIRED:"需修改",APPROVE:"批准",REQUEST_CHANGES:"请求修改",COMMENT:"仅评论"}
function link(p:PR|null){return p?"https://github.com/"+p.repo+"/pull/"+p.number:""}

export function Collab({api,seed}:{api:Actions,seed?:ReviewSeed})
{
	const {data,root,notify}=api
	const eligible=data.claims.filter(c=>["lemma","result","method","counterexample"].includes(c.kind)&&c.files.some(f=>f.role==="proof"))
	const first=eligible.find(c=>c.id===api.claim?.id)||eligible[0]
	const [selected,select]=useState<string[]>(seed?.selected||(first?[first.id]:[]))
	const [goal,setGoal]=useState(seed?.goal||"research"),[url,setUrl]=useState(link(seed?.pr||null)),[pr,setPr]=useState<PR|null>(seed?.pr||null)
	const [query,filter]=useState(""),[page,show]=useState(seed?"receive":"send"),[packet,setPacket]=useState<Packet>()
	const [raw,setRaw]=useState(""),[result,setResult]=useState<Verdict>(),[preview,setPreview]=useState<Preview>()
	const [history,setHistory]=useState<TaskRow[]>([]),[past,setPast]=useState<Past>()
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
		if(selected.length&&(!url||pr))
			call<Packet>(root,"review-preview",{selected,goal,pr}).then(p=>{if(live)setPacket(p)}).catch(e=>{if(live)fail(String(e))})
		return ()=>{live=false}
	},[selected,goal,pr,url,root])
	function change(id:string)
	{
		select(selected.includes(id)?selected.filter(k=>k!==id):[...selected,id])
	}
	function view(id:string)
	{
		fail("");show(id)
		if(id==="history")run(async()=>{setPast(undefined);setHistory(await call<TaskRow[]>(root,"review-list"))})
	}
	function recall(packet:string,reportId?:string)
	{
		run(async()=>{setPast(await call<Past>(root,"review-history",{packet,reportId}))})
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
		<div className="heading"><h1>委托审阅</h1>
			<div className="co-tabs">{tabs.map(([id,label,Icon])=>
				<button key={id} aria-pressed={page===id} disabled={busy} onClick={()=>view(id)}><Icon/>{label}</button>)}</div>
		</div>
		<PurposeLine api={api} here="collab">{page==="send"?"选定命题，把证明及其前提送交独立审阅人。收到报告后，核对它对应的原稿版本。":page==="receive"?"导入审阅意见，核对版本与覆盖范围。报告先保存在本地，发布到 GitHub 需另行确认。":"按送审时的版本查看原件和历次意见。原稿有改动时，需要重新送审。"}</PurposeLine>
		{error&&<div role="alert" className="alert">{error}</div>}
		{busy&&<div className="muted" role="status">正在核对…</div>}
		{page==="history"?<div className="co-grid">
			<section className="panel co-left"><h3>本项目的审阅记录</h3>
				{!history.length&&!busy&&<p>尚无记录。导出审阅包或导入报告后会保存在本机工作区。</p>}
				{history.map(t=><button key={t.packet} className="co-row" aria-pressed={past?.task.packet===t.packet} onClick={()=>recall(t.packet)}>
					<span>{t.titles.join("、")}<small>{new Date(t.created*1000).toLocaleDateString()} · {goals[t.goal]} · {t.count} 份报告</small></span></button>)}
			</section>
			<section className="panel">{past?<><h3>{past.task.titles.join("、")}</h3>
				<p>{past.current?"与当前项目原件一致":"旧版本 · 仅供追溯"} · {past.task.packet.slice(0,12)}</p>
				{past.task.pr&&<p>{link(past.task.pr)} · {past.task.pr.head.slice(0,10)}</p>}
				{past.current&&<button className="primary" onClick={()=>run(()=>resume(past))}>{past.raw?"重新核对这份报告":"继续委托"}<ArrowRight/></button>}
				<div className="co-actions">{past.reports.map(r=><button className="outline" key={r.id} onClick={()=>recall(past.task.packet,r.id)}>{names[r.verdict]} · {r.id.slice(0,8)}</button>)}</div>
				{past.raw&&<pre>{JSON.stringify(JSON.parse(past.raw),null,2)}</pre>}</>:<p>选择一条委托，查看送审版本和历次报告。</p>}</section>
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
				<div className="bar"><h3><PackageOpen/>独立审阅包</h3><span className="muted">{pr?"GitHub PR":"本地送审"}</span></div>
				{!chosen.length&&<p>选择要审阅的命题，直接前提和对应原件会自动随附。</p>}
				{chosen.map((c,i)=><details className="co-statement" key={c.id} open={i===0}><summary>{title(c.id)}</summary>
					<Markdown text={c.text}/>{c.files.filter(f=>f.role==="proof").map(f=><button className="link" key={f.path} onClick={()=>api.open(f.path)}><FileText/>阅读证明 {f.locator}</button>)}</details>)}
				<div className="bar"><div className="co-label">送审标准</div><GuideLink api={api} label="复核等级与依据" section="复核"/></div>
				<div className="co-goals">{Object.entries(goals).map(([k,v])=><button key={k} disabled={busy} onClick={()=>setGoal(k)} aria-pressed={k===goal}>{k===goal&&<Check/>}{v}</button>)}</div>
				<small>{{research:"核对完整证明及引文，需独立自然语言复核或整项 Lean 复核。",formal:"要求整项 Lean 复核，逐一列明外部公理及依据。",strict:"要求整项 Lean 复核，且不使用额外公理。"}[goal]}</small>
				<details className="co-pr"><summary><GitPullRequest/>关联 GitHub PR <small>可选</small></summary>
					<div className="inline"><input aria-label="PR 链接" placeholder="https://github.com/…/pull/…" value={url} disabled={busy} onChange={e=>{setUrl(e.target.value.trim());setPr(null)}}/>
						<button className="outline" disabled={busy||!url} onClick={()=>run(async()=>setPr(await call<PR>(root,"review-pin",{url})))}>读取版本</button></div>
					<small>仅在点击时连接 GitHub。请在对应提交的本地副本中送审。</small>
				</details>
				{pr&&<p>{pr.repo} #{pr.number} · {pr.base.slice(0,8)} → {pr.head.slice(0,8)} {pr.draft&&" · 草稿"}</p>}
				{!packet&&selected.length>0&&!error&&(!url||pr)&&<small role="status">正在核对原件和直接前提…</small>}
				{packet&&<details className="co-files"><summary>随附 {packet.needs} 项前提 · {packet.inputs.length} 份原件 · {Math.ceil(packet.size/1024)} KB</summary>
					{packet.inputs.map(p=><div key={p}>{p}</div>)}</details>}
				{url&&!pr&&<small>先读取 PR 版本，或清空链接改为本地送审。</small>}
				<div className="co-actions"><button className="primary" disabled={busy||!packet} onClick={()=>run(()=>save())}><Archive/>导出 ZIP 审阅包</button>
					<button className="outline" disabled={busy||!packet} onClick={()=>run(async()=>copy(await call<string>(root,"review-prompt",request)))}><Copy/>复制送审内容</button>
					<button className="link" disabled={busy||!packet} onClick={()=>view("receive")}>核对报告<ArrowRight/></button></div>
				<small>两种方式任选一种，交给非作者的独立会话。请先核对随附原件，Desk 不会自动发送。</small>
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
						{[...result.report.findings,...result.report.limitations,...result.blocks].map((s,i)=><p key={i}>{s}</p>)}</div>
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
