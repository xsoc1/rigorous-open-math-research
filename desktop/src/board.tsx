import {useEffect,useRef,useState} from "react"
import {BookOpen,Check,CircleDot,Copy,GitMerge,GitPullRequest,Github,MessageSquare,Plus,RefreshCw,Send,Unplug} from "lucide-react"
import {Actions,call} from "./model"
import {Markdown,Modal} from "./read"
import type {ReviewSeed} from "./collab"
import "./board.css"
import {Proposals} from "./proposals"
import {CitationNotice,MathChange,type Variant} from "./impact"
import {Activity,CheckResults,type Checks} from "./activity"
import {Invite} from "./invite"
import {ProofStatus,useProofStatus} from "./review-status"
import {PurposeLine} from "./standards"

export type Config={repo:string,account:string,visibility:string,base:string,permission:string,repository:number}
type Status={template?:string,proposal?:{title:string,body:string},config:Config|null,suggest:string,branch:{name:string,head:string},cli:boolean}
type Person={login:string}
type Message={body:string,author:Person|null,createdAt?:string,submittedAt?:string,state?:string,commit?:{oid:string},url:string}
export type Item={__typename:string,mergedAt?:string,number:number,title:string,body:string,url:string,state:string,updatedAt:string,author:Person|null,
	assignees:{nodes:Person[]},comments:{nodes:Message[],totalCount:number},reviews?:{nodes:Message[],totalCount:number},
	latestReviews?:{nodes:Message[]},reviewRequests?:{nodes:{requestedReviewer:Person|null}[]},isDraft:boolean,reviewDecision:string,
	headRefName:string,baseRefName:string,headRefOid:string,baseRefOid:string,reportedBase?:string,changedFiles:number,
	files?:{nodes:{path:string,additions:number,deletions:number,changeType:string}[]},
	commits?:{totalCount:number,nodes:{commit:{messageHeadline:string,statusCheckRollup?:{state:string}}}[]}}
type Job=Partial<ReviewSeed>&{sheet?:string,preparation?:string,auto?:boolean,paused?:boolean,unchanged?:boolean,queue?:string,path?:string,problem?:string,
	targets?:Record<string,{title:string,proof?:{path:string,locator:string}}>,
	report?:{verdict:string,claim_results:{id:string,reason:string,verdict:string}[],findings:string[],limitations:string[]}}
type Assignment={position:number,reason:string,focus?:string}
export type Feed={assignments?:Record<number,Assignment>,assignmentError?:string,activity?:Record<string,{number:number,reason:string,tab:string}[]>,detail?:Item,items:Item[],at:number,more:boolean,jobs:Record<number,Job>}
type Form={focus?:string,handoff?:boolean,updatedAt?:string,method?:string,head?:string,base?:string,proposal?:boolean,action:string,number:number,title:string,body:string,ref:string}
type Plan=Form&{config:Config,target?:Item,source?:string,files?:number,decision?:string,review?:string,check?:string,methods?:string[],behind?:number}
const pages:Record<string,string>={activity:"协作动态",issues:"研究问题",board:"研究贡献"}
const states:Record<string,string>={SUCCESS:"通过",PENDING:"进行中",EXPECTED:"等待运行",ERROR:"运行错误",FAILURE:"未通过"}
const verbs:Record<string,string>={issue:"新建议题",draft:"发起草稿 PR",comment:"发表评论",claim:"认领议题",close:"关闭议题",reopen:"重开议题",ready:"标记为可审阅",merge:"合并 PR",updateBranch:"更新 PR 分支"}
const verdicts:Record<string,string>={APPROVED:"建议通过",INCOMPLETE:"待补证",CHANGES_REQUIRED:"需修改",COMMENTED:"评论",DISMISSED:"已撤销",CHANGES_REQUESTED:"请求修改"}
const when=(date:string)=>new Date(date).toLocaleString("zh-CN",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"})
const pull=(i:Item)=>i.__typename==="PullRequest"
function state(i:Item)
{
	if(i.state!=="OPEN")return i.state==="MERGED"?"已合并":"已关闭"
	if(!pull(i))return i.assignees.nodes.length?"已认领":"待认领"
	if(i.reportedBase&&!i.isDraft&&i.reviewDecision!=="CHANGES_REQUESTED")return "待核对新基线"
	return i.isDraft?"草稿":verdicts[i.reviewDecision]||"待审阅"
}
function Who({c}:{c:Config})
{
	return <span className="gb-who">{c.account} · {c.visibility==="private"?"私有":c.visibility==="public"?"公开":"内部"} · {c.repo}</span>
}

function MergeSummary({plan,select}:{plan:Plan,select:(method:string)=>void})
{
	const merge=plan.action==="merge"
	return <>
		<dl className="revision-pair">
			<dt>候选</dt><dd>{plan.source!==plan.config.repo?plan.source+":":""}{plan.ref}　<code>{plan.head?.slice(0,10)}</code></dd>
			<dt>{merge?"目标":"引入"}</dt><dd>{plan.config.base}　<code>{plan.base?.slice(0,10)}</code></dd>
			{merge?<><dt>交付检查</dt><dd>{plan.check==="success"?"两端版本匹配，检查通过":"仓库未启用 MathDesk 检查"}</dd>
				<dt>审阅</dt><dd>{plan.decision==="APPROVED"?"GitHub 审阅已批准":plan.review==="APPROVED"?"委托报告建议通过":"请自行核对审阅记录"}</dd>
				<dt>合并方式</dt><dd><select aria-label="合并方式" value={plan.method} onChange={e=>select(e.target.value)}>
					{plan.methods?.map(m=><option key={m} value={m}>{m==="merge"?"保留原提交":"压缩为一个提交"}</option>)}
				</select></dd></>:<><dt>主线新增</dt><dd>{plan.behind} 次提交</dd></>}
		</dl>
		<p className="merge-scope">{merge?"将 "+plan.files+" 个文件的改动合入 "+plan.config.base+"。本地文件夹需单独更新。":"将最新主线合入这个 PR 的候选分支。主线不变，更新后需重新检查与审阅。"}</p>
	</>
}

export function Board({api,handoff,compareMerged,page}:{api:Actions,page:string,compareMerged:(n:number)=>void,handoff:(s:ReviewSeed|"independent")=>void})
{
	const {root,notify}=api
	const [ideas,setIdeas]=useState(false)
	const localIdeas=ideas&&page==="board"
	const proposalCount=api.data.claims.filter(c=>c.proposal).length
	const req=<T,>(op:string,args:object={})=>call<T>(root,"board-"+op,args)
	const [status,load]=useState<Status>(),[config,connect]=useState<Config|null>(null),[repo,type]=useState(""),[found,inspect]=useState<Config>()
	const activity=page==="activity", defaultFilter=page==="issues"?"议题":page==="board"?"PR":"全部"
	const [feed,display]=useState<Feed>(),[cursor,pick]=useState(0),[filter,choose]=useState(defaultFilter),[limit,extend]=useState(25)
	const [problem,warn]=useState(""),[error,fail]=useState(""),[busy,block]=useState(false),[syncing,spin]=useState(false)
	const [form,edit]=useState<Form>(),[plan,preview]=useState<Plan>(),[tick,refresh]=useState(0),[unbind,confirm]=useState(false)
	const [tab,view]=useState("overview"),[variants,compare]=useState<Variant[]>(),[keys,check]=useState<string[]>([])
	const [goal,standard]=useState("research"),[auto,repeat]=useState(false),[diff,showFile]=useState<{name:string,head:string,base:string,loc?:string}>()
	const [checks,setChecks]=useState<Checks>(), [expanded,expand]=useState(false)
	const focus=useRef<{number:number,tab:string}|null>(null)
	const sequence=useRef(0),initial=useRef(0)
	const selected=cursor||feed?.detail?.number||0
	const d=feed?.detail?.number===selected?feed.detail:undefined
	const assigned=d?.assignees.nodes.some(u=>u.login===config?.account)
	const assignment=feed?.assignments?.[selected]
	const questions=api.data.claims.filter(c=>c.kind==="question"||c.kind==="open")
	function focusPicker(value:string|undefined,onPick:(key:string)=>void){
		return questions.length>0&&<label className="gb-focus">接续问题
			<select disabled={busy||!!problem} value={value||""} onChange={e=>onPick(e.target.value)}>
				<option value="">不指定</option>
				{questions.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}
			</select>
		</label>
	}
	const job=feed?.jobs[selected]
	const external=useProofStatus(root,config,activity?undefined:d)
	const names=(keys:string[])=>keys.map(k=>variants?.find(v=>v.id===k)?.title||api.data.reading[k]?.title||k).join("、")
	const pinned=d?{config,number:d.number,head:d.headRefOid,base:d.baseRefOid}:{}
	const account=config?.account
	const writable=["ADMIN","MAINTAIN","WRITE"].includes(config?.permission||"")
	const branchAction=form?.action==="merge"||form?.action==="updateBranch"
	function prepare(action:string){
		if(!d||!config)return
		const f={action,number:d.number,head:d.headRefOid,base:d.baseRefOid,body:"",title:"",ref:d.headRefName}
		preview(undefined);edit(f)
		void run(async()=>preview(await req<Plan>("plan",{config,form:f})))
	}
	const matches=(i:Item,f:string)=>f==="全部"||f==="议题"&&!pull(i)||f==="PR"&&pull(i)
		||f==="与我有关"&&(i.author?.login===account||i.assignees.nodes.some(a=>a.login===account)||i.reviewRequests?.nodes.some(r=>r.requestedReviewer?.login===account))
	const items=feed?.items.filter(i=>matches(i,filter))||[]
	const reload=()=>refresh(v=>v+1)
	async function run(fn:()=>Promise<void>)
	{
		block(true);fail("")
		try{await fn()}catch(e){fail(String(e))}finally{block(false)}
	}
	useEffect(()=>{
		let live=true
		req<Status>("status").then(s=>{if(live){load(s);connect(s.config);type(s.suggest)}}).catch(e=>fail(String(e)))
		return ()=>{live=false}
	},[root])
	useEffect(()=>{
		if(!config||busy||form||unbind||diff||localIdeas)return
		const token=++sequence.current
		let live=true,running=false,retries=0,paused=false
		let timer:ReturnType<typeof setTimeout>
		async function sync()
		{
			clearTimeout(timer)
			if(!live||running||document.hidden||paused)return
			running=true;spin(true)
			try{
				const res=await req<Feed>("sync",{config,number:cursor||initial.current,limit})
				if(!live||sequence.current!==token)return
				display(res);warn("");retries=0
				if(!cursor&&res.detail)initial.current=res.detail.number
				if(!cursor&&!res.detail&&res.items.length)pick(res.items[0].number)
			}catch(e){
				if(live){
					const msg=String(e)
					retries++;warn(msg)
					if(!msg.includes("离线")&&!msg.includes("限流"))display(undefined)
					if(msg.includes("限流")||msg.includes("权限")||msg.includes("连接"))paused=true
				}
			}finally{
				running=false
				if(live){spin(false);timer=setTimeout(sync,Math.min(240000,30000*2**retries))}
			}
		}
		sync()
		document.addEventListener("visibilitychange",sync)
		return ()=>{live=false;clearTimeout(timer);document.removeEventListener("visibilitychange",sync)}
	},[config,cursor,limit,tick,busy,!!form,unbind,!!diff,localIdeas])
	useEffect(()=>{choose(defaultFilter)},[defaultFilter])
	useEffect(()=>{
		if(!feed||activity||busy||form||items.length===0||items.some(i=>i.number===selected)||cursor&&!d||d&&matches(d,filter))return
		pick(items[0].number)
	},[feed,filter,page,cursor,busy,!!form])
	useEffect(()=>{
		const target=focus.current
		const next=target?.number===selected?target.tab:"overview"
		view(next);compare(undefined);showFile(undefined);check([]);repeat(false);standard("research");setChecks(undefined);expand(false)
		if(d&&target?.number===selected&&!activity){
			focus.current=null
			if(next==="checks")void loadChecks()
		}
	},[selected,d?.number,d?.headRefOid,d?.baseRefOid,d?.state,activity])
	function jump(item:Item,tab:string)
	{
		focus.current={number:item.number,tab}
		fail("");pick(item.number);api.go(pull(item)?"board":"issues")
	}
	async function loadChecks(){
		view("checks")
		await run(async()=>setChecks(await req<Checks>("checks",pinned)))
	}
	async function openFile(name:string,loc?:string){
		await run(async()=>{
			const r=await req<{head:string,base:string}>("diff",{...pinned,path:name})
			showFile({name,...r,loc})
		})
	}
	async function changes(){
		view("review")
		if(variants)return
		await run(async()=>{
			const v=await req<Variant[]>("compare",pinned)
			compare(v);check(v.filter(t=>t.changed&&t.eligible).map(t=>t.id))
		})
	}
	useEffect(()=>{
		if(!diff?.loc)return
		const token=requestAnimationFrame(()=>document.querySelector("dialog[open] .gb-diff [data-proof-start]")?.scrollIntoView({block:"center"}))
		return ()=>cancelAnimationFrame(token)
	},[diff])
	function compose(action:string)
	{
		const draft=action==="draft",proposal=action==="proposal"
		preview(undefined);fail("")
		const branch=status?.branch.name
		edit({action:proposal?"issue":action,proposal,number:draft||proposal||action==="issue"?0:selected,title:proposal?status?.proposal?.title||"研究提案：":"",
			body:draft?status?.template||"":proposal?status?.proposal?.body||"":"",ref:branch&&branch!==config?.base?branch:""})
	}
	async function delegate(remove=false,focus?:string){
		if(!d||!config)return
		await run(async()=>{
			const result=await req<Assignment>(remove?"task-remove":"task-save",{config,number:d.number,updatedAt:d.updatedAt,focus})
			notify(remove?"已结束本地交接，GitHub 认领不变":focus!==undefined?(focus?"已关联本机研究问题":"已取消本机关联"):result.position===1?"已写入本机，等待 Agent 接续":"已排入本机任务 · 第 "+result.position+" 项")
			reload()
		})
	}
	function claim(){
		if(!d||!config)return
		const f={action:"claim",number:d.number,updatedAt:d.updatedAt,handoff:true,body:"",title:"",ref:""}
		preview(undefined);edit(f)
		void run(async()=>preview(await req<Plan>("plan",{config,form:f})))
	}
	function close(){if(!busy){edit(undefined);preview(undefined);fail("");confirm(false)}}
	function reset(){initial.current=0;display(undefined);warn("");pick(0);choose(defaultFilter);extend(25)}
	async function copy(text:string){
		try{await navigator.clipboard.writeText(text);notify("已复制")}catch{fail("无法写入剪贴板："+text)}
	}
	const reply=(action:string)=><button key={action} disabled={busy||!!problem} onClick={()=>compose(action)}>{verbs[action]}</button>
	const chat=[...(d?.comments?.nodes||[]),...(d?.reviews?.nodes||[])].sort((a,b)=>(a.createdAt||a.submittedAt||"").localeCompare(b.createdAt||b.submittedAt||""))
	const last=d?.commits?.nodes.at(-1)?.commit
	const jobTitle=job?.preparation?"已交接给本机协调者":job?.problem?"需核对":job?.paused?"已暂停":job?.unchanged?"原件未变，合并时核对原报告":job?.report?verdicts[job.report.verdict]:"待外部审阅"
	return <div className="gb">
		<div className="heading"><div><h1>{pages[page]}</h1>{config&&<Who c={config}/>}</div>
			{page==="board"&&<div className="gb-tabs">
				<button aria-pressed={!localIdeas} onClick={()=>setIdeas(false)}>GitHub</button>
				<button aria-pressed={localIdeas} onClick={()=>setIdeas(true)}>路线提案 · {proposalCount}</button>
			</div>}
			{config&&!localIdeas&&<div className="gb-actions">
				{page!=="board"&&<button className="outline" disabled={busy||!!problem} onClick={()=>compose("issue")}><Plus/>新建议题</button>}
				{page!=="board"&&<button className={page==="issues"?"primary":"outline"} disabled={busy||!!problem} onClick={()=>compose("proposal")}><MessageSquare/>研究提案</button>}
				{(page!=="issues"||d&&!pull(d))&&<button className={page==="issues"?"outline":"primary"} disabled={busy||!!problem} onClick={()=>compose("draft")}><GitPullRequest/>发起草稿 PR</button>}
			</div>}
		</div>
		{!localIdeas&&<PurposeLine api={api} here={page}>{activity?"从提案、贡献和审阅记录中查看进度。选择一项，回到原讨论或证明。":page==="issues"?"用议题提出缺口或认领问题。需要共同选择路线时，再发研究提案。":"对照陈述、证明和前提的变化。修改原分支即可更新同一份 PR。"}</PurposeLine>}
		{error&&!form&&!unbind&&<p className="alert" role="alert">{error}</p>}
		{activity&&!config&&status&&<Activity api={api} jump={jump} more={()=>{}} limit={limit} busy={busy}/>}
		{localIdeas?<Proposals api={api} reviewer={config?.account} invite={config?(title,body)=>{
			setIdeas(false);preview(undefined);fail("");edit({action:"issue",number:0,title,body,ref:""})
		}:undefined}/>:!status&&!error?<p role="status">正在读取项目连接…</p>:!config?<section className="panel gb-connect">
			<h2><Github/>连接 GitHub 仓库</h2>
			<p>选择与这个文件夹对应的仓库。确认后，可查看讨论、认领问题和跟进合入进度。</p>
			<div className="inline"><input aria-label="目标仓库" value={repo} onChange={e=>{type(e.target.value);inspect(undefined)}} placeholder="owner/repo 或 GitHub 仓库链接" disabled={busy}/>
				<button className="outline" disabled={busy||!repo.trim()||!status?.cli} onClick={()=>run(async()=>inspect(await req<Config>("inspect",{repo})))}>{busy?"正在核对…":"核对仓库"}</button></div>
			{found?<><p><Who c={found}/>　默认分支 {found.base||"尚未创建"} · {found.permission}</p>
				<button className="primary" disabled={busy} onClick={()=>run(async()=>{const c=await req<Config>("connect",{config:found});reset();connect(c)})}>确认连接</button></>:
				<small>{status&&!status.cli?"请先安装 GitHub CLI 并使用 gh auth login 登录。":"仅本项目启用。不会上传本地文件，也不会切换分支。"}</small>}
		</section>:<>
			<div className="gb-top">
				{activity?<div className="gb-actions"><button className="link" onClick={()=>api.go("issues")}>全部问题</button>
					<button className="link" onClick={()=>api.go("board")}>全部贡献</button></div>:
				<div className="gb-tabs">{[defaultFilter,"与我有关","全部"].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>{
					choose(f)
					const next=feed?.items.find(i=>matches(i,f))
					if(next&&next.number!==selected&&(!d||!matches(d,f)))pick(next.number)
				}}>{f==="PR"?"拉取请求":f==="议题"?"议题与提案":f}</button>)}</div>}
				<div className="gb-actions"><button className="link" onClick={()=>api.go("workspace")}>对照本地与 GitHub</button><small>{feed?"上次同步 "+new Date(feed.at*1000).toLocaleTimeString():"同步中"} · {problem?"需重试":"每 30 秒更新"}</small>
					<button title="刷新 GitHub" aria-label="刷新 GitHub" onClick={reload} disabled={busy||syncing}><RefreshCw className={syncing?"spin":""}/></button>
					<button aria-label="断开连接" title="断开连接" disabled={busy} onClick={()=>confirm(true)}><Unplug/></button></div>
			</div>
			{problem&&<p className="alert">{problem} <button onClick={()=>{initial.current=0;pick(0);reload()}}>重新读取</button></p>}
			{busy&&!form&&<div role="status" className="gb-info">正在核对远端资料…</div>}
			{activity?<>{!feed&&!problem&&<p role="status">正在同步提案和贡献…</p>}<Activity api={api} feed={feed} jump={jump} more={()=>extend(limit+25)} limit={limit} busy={busy}/></>:<div className="gb-grid">
				<aside className="gb-list">
					{items.map(i=><button key={i.number} aria-pressed={i.number===selected} disabled={busy} onClick={()=>{fail("");pick(i.number)}}>
						{pull(i)?<GitPullRequest/>:<CircleDot/>}<span><b>{i.title}</b>
						<small>#{i.number} · {state(i)} · {i.assignees.nodes.map(a=>a.login).join("、")||i.author?.login}</small>
						<small>{pull(i)?"PR":"议题"} · {when(i.updatedAt)}{feed?.jobs[i.number]&&" · 已委托"}</small></span></button>)}
					{!items.length&&<p>{!feed?(problem?"无法读取协作列表":"正在同步…"):"此筛选下暂无事项"}</p>}
					{feed?.more&&(limit<100?<button onClick={()=>extend(limit+25)}>更多历史事项</button>:<p>已显示每类最近 100 项</p>)}
				</aside>
				{d&&matches(d,filter)?<section className="gb-detail">
					<div className="bar"><span className="gb-kind">{pull(d)?"PR":"议题"} #{d.number}　{state(d)}</span>
						<button className="link" onClick={()=>copy(d.url)}><Copy/>复制链接</button></div>
					<h2>{d.title}</h2>
					<small>{d.author?.login||"原作者"} · 最后更新 {when(d.updatedAt)}{d.assignees.nodes.length>0?" · 负责人 "+d.assignees.nodes.map(a=>a.login).join("、"):""}</small>
					{pull(d)&&<div className="gb-progress"><span>{d.headRefName} → {d.baseRefName} · {d.baseRefOid.slice(0,9)}</span>
						<small>{d.headRefOid.slice(0,9)} · {d.commits?.totalCount} 次提交 · {d.changedFiles} 个文件
							{d.reportedBase?" · 目标分支已更新，请按新基线核对交付。":" · CI "+(states[last?.statusCheckRollup?.state||""]||"无记录")}</small>
						{last?.messageHeadline}<br/>{job&&<button className="link" onClick={()=>view("review")}>独立审阅 · {jobTitle}</button>}</div>}
					{pull(d)&&<ProofStatus api={api} record={external} head={d.headRefOid} repo={config.repo}
						busy={busy||!!problem} open={d.state==="OPEN"?openFile:undefined}
						prepare={d.state==="OPEN"&&!job?keys=>run(async()=>{
							const j=await req<Job>("prepare",{...pinned,selected:keys})
							display(v=>v&&({...v,jobs:{...v.jobs,[selected]:j}}))
							view("review");notify("已准备本版清单，未派发或通知他人")
						}):undefined}/>}
					{!pull(d)&&assignment&&<div className="gb-handoff">
						{assignment.reason?<strong>交接暂停 · {assignment.reason}</strong>:
							<><strong>{assignment.position===1?"本机接续任务":"本机队列 · 第 "+assignment.position+" 项"}</strong>
							<small>Agent 下次接续时读取，不会打断当前工作。</small>
							{focusPicker(assignment.focus,id=>delegate(false,id))}</>}
						<button className="link" disabled={busy} onClick={()=>delegate(true)}>结束本地交接</button>
					</div>}
					{!pull(d)&&feed?.assignmentError&&<p role="alert" className="alert">{feed.assignmentError}</p>}
					<div className="gb-actions gb-toolbar">
						{!pull(d)&&d.state==="OPEN"&&!assigned&&<button disabled={busy||!!problem} onClick={claim}>认领议题</button>}
						{!pull(d)&&d.state==="OPEN"&&assigned&&(!assignment||assignment.reason)&&
							<button className="primary" disabled={busy||!!problem} onClick={()=>delegate()}>交给本机 Agent</button>}
						{!pull(d)&&reply(d.state==="OPEN"?"close":"reopen")}
						{pull(d)&&d.isDraft&&d.state==="OPEN"&&reply("ready")}
						{pull(d)&&d.state==="OPEN"&&writable&&<>
							{!d.isDraft&&<button className="primary" disabled={busy||!!problem} onClick={()=>prepare("merge")}><GitMerge/>合并 PR</button>}
							<button className="link" disabled={busy||!!problem} onClick={()=>prepare("updateBranch")}>更新 PR 分支</button>
						</>}
						{d.state==="MERGED"&&<button className="primary" onClick={()=>compareMerged(d.number)}><BookOpen/>查看合入的结果</button>}
						{reply("comment")}
						{pull(d)&&d.state==="OPEN"&&<>
							<button className="link" disabled={busy||!!problem} onClick={changes}><BookOpen/>数学差异</button>
							<button className="link" onClick={()=>view("review")}><Send/>委托审阅</button>
						</>}
					</div>
					<div className="gb-sections">{[["overview","正文"],["chat","讨论 · "+((d.comments?.totalCount||0)+(d.reviews?.totalCount||0))],...(pull(d)?[...(d.state==="OPEN"?[["changes","文件改动"],["checks","交付检查"]]:[]),["review","审阅任务"]]:[])].map(([k,t])=>
						<button key={k} aria-pressed={tab===k} disabled={busy} onClick={()=>k==="checks"?loadChecks():view(k)}>{t}</button>)}</div>
					{tab==="overview"&&<Markdown text={d.body||"尚未填写正文。"} />}
					{tab==="chat"&&<>{chat.length===0&&<p>暂无讨论。</p>}{chat.map(c=><article key={c.url}><b>{c.author?.login}　{c.state&&verdicts[c.state]}</b>
						<small>{when(c.createdAt||c.submittedAt||"")} {c.commit&&" · "+c.commit.oid.slice(0,9)}</small>
						<Markdown text={c.body||"无附言"}/></article>)}
						{(d.comments.totalCount>25||(d.reviews?.totalCount||0)>15)&&<small>仅显示最近 25 条评论和 15 次审阅。</small>}</>}
					{tab==="checks"&&checks&&<CheckResults result={checks} api={api} open={openFile}/>}
					{tab==="changes"&&<>
						{d.files?.nodes.map(f=><button key={f.path} className="gb-file" disabled={busy||!!problem} onClick={()=>openFile(f.path)}><span>{f.path}</span><small>+{f.additions}　−{f.deletions}</small></button>)}
						{d.changedFiles>60&&<small>只列出前 60 个文件。</small>}

					</>}
					{tab==="review"&&<>
						{job&&<div className="gb-progress"><b>{jobTitle} · {job.auto?"跟随新稿":"单次"}</b>
							{job.problem&&<p>{job.problem}</p>}
							{job.sheet&&<>
								<p>本机助手下次接续时将看到这版清单。如需复审 Lean 声明，可分别安排盲读与比对。</p>
								<div className="gb-actions"><button className="link" onClick={()=>copy(job.sheet!)}>复制交接清单路径</button>
								<button className="link" onClick={()=>handoff("independent")}>前往专项复审</button></div></>}
							{job.path&&<small>只读委托 · 未经独立身份核对的报告仅作建议</small>}
							{job.report?.claim_results.map(v=>{
								const target=job.targets?.[v.id], file=target?.proof||variants?.find(i=>i.id===v.id)?.proof
								return <div key={v.id}><b>{target?.title||names([v.id])} · {verdicts[v.verdict]}</b>
									<p>{v.reason}</p>{file&&<button className="link" disabled={busy||!!problem}
										onClick={()=>openFile(file.path,file.locator)}>查阅对应证明</button>}</div>
							})}
							{job.report&&[...new Set([...job.report.findings,...job.report.limitations])].map(s=><p key={s} className="alert">{s}</p>)}
							{job.path&&<div className="gb-actions"><button onClick={()=>copy(job.path!)}>复制审阅包路径</button>
								<button onClick={()=>copy(job.queue!)}>复制队列路径</button>
								<button className="link" disabled={busy||!!problem} onClick={()=>run(async()=>handoff(await req<ReviewSeed>("handoff",{...pinned,packet:job.packet})))}>在本地核对报告</button></div>}
							<button className="outline" disabled={busy} onClick={()=>run(async()=>{await req("cancel",pinned);reload()})}>{job.sheet?"结束交接":"停止委托"}</button></div>}
						{d.state==="OPEN"&&<>
							{!!d.reviewRequests?.nodes.some(r=>r.requestedReviewer?.login)&&<p>已邀请：{d.reviewRequests.nodes.flatMap(r=>r.requestedReviewer?.login?["@"+r.requestedReviewer.login]:[]).join("、")}</p>}
							{!variants?<button className="outline" disabled={busy||!!problem} onClick={changes}><BookOpen/>选择送审命题</button>:<>
								<div className="gb-delta-head">
									<b>数学差异</b><small>涉及 {variants.filter(v=>v.changed).length} 项 · 已选 {keys.length} 项送审</small>
								</div>
								{!variants.some(v=>v.changed)&&<p>本次没有发现命题或证明依据的变化。</p>}
								{variants.filter(v=>v.changed||expanded).map(v=><div key={v.id} className="gb-claim">
									<label className="inline">{v.eligible&&<input type="checkbox" aria-label={"送审："+v.title} checked={keys.includes(v.id)}
										onChange={()=>check(keys.includes(v.id)?keys.filter(k=>k!==v.id):[...keys,v.id])}/>}<b>{v.title}</b></label>
									<MathChange change={v} names={names} openProof={openFile}/>
								</div>)}
								{variants.some(v=>!v.changed)&&<button className="link" onClick={()=>expand(!expanded)}>{expanded?"收起未变命题":"另选未变命题 · "+variants.filter(v=>!v.changed).length}</button>}
								<CitationNotice sources={Object.fromEntries(variants.filter(v=>keys.includes(v.id))
									.flatMap(v=>Object.entries(v.linkOnly||{})))}/>
								<select aria-label="送审要求" value={goal} onChange={e=>standard(e.target.value)}><option value="research">数学复审</option><option value="formal">Lean 记录</option><option value="strict">严格核验</option></select>
								<Invite api={api} config={config} selected={keys} goal={goal} pr={{number:d.number,head:d.headRefOid,base:d.baseRefOid,draft:d.isDraft}}
									disabled={busy||!!problem||!keys.length} lock={block} refresh={reload}/>
								{!d.isDraft&&<label className="inline"><input type="checkbox" checked={auto} onChange={e=>repeat(e.target.checked)}/>跟随此 PR：只重新送审所选项中依据变动的命题。目标分支变化时重新核对全部所选项。</label>}
								<button className="primary" disabled={busy||!keys.length||!!problem} onClick={()=>run(async()=>{
									const j=await req<Job>("watch",{...pinned,selected:keys,goal,auto})
									display(v=>v&&({...v,jobs:{...v.jobs,[selected]:j}}));compare(undefined);notify("已备好审阅包")
								})}>准备离线审阅包</button>
							</>}
						</>}
					</>}
				</section>:<section className="gb-empty">{problem?"请重新读取 GitHub":syncing?"正在读取讨论与提交…":!feed?.items.length?"还没有协作记录。可以先建一条议题，写下需要核对的命题。":!items.length?"没有符合筛选条件的事项。":"从左侧选择议题或 PR"}</section>}
			</div>}
			{unbind&&<Modal title="断开项目连接" close={close}>
				<p>停止同步和后续复审。已保存的本地历史和 GitHub 内容不变。</p>
				{error&&<p className="alert">{error}</p>}
				<button className="primary" disabled={busy} onClick={()=>run(async()=>{await req("disconnect",{config});reset();connect(null);confirm(false);inspect(undefined)})}>确认断开</button>
			</Modal>}
			{diff&&<Modal title="原件对照" wide close={()=>showFile(undefined)}>
				<div className="gb-diff"><b>{diff.name} {diff.loc}</b><small>　各显示前 6 万字符</small>
					{(["head","base"] as const).map(k=><details key={k} open={k==="head"||!diff.head}><summary>{k==="head"?"候选稿":"目标分支"}</summary>
						{diff.name.endsWith(".md")?<Markdown text={diff[k]||"该版本无此原件"} line={k==="head"?Number(diff.loc?.match(/^L(\d+)/)?.[1])||undefined:undefined}/>:<pre>{diff[k]||"该版本无此原件"}</pre>}</details>)}</div>
			</Modal>}
			{form&&<Modal wide={!form.number} title={form.proposal?"研究提案":verbs[form.action]} close={close}>
				<div className={"gb-form"+(form.proposal?" gb-proposal":"")}><Who c={config}/>
					{form.number>0&&<b>#{form.number} · {d?.title}</b>}
					{plan?<>{branchAction?<MergeSummary plan={plan} select={method=>{
						if(!busy){edit({...form,method});preview({...plan,method})}
					}}/>:plan.head&&<p>{plan.ref} @ {plan.head.slice(0,10)} → {config.base} @ {plan.base?.slice(0,10)}</p>}
						{plan.action==="merge"&&plan.head&&plan.head===d?.headRefOid&&plan.base===d?.baseRefOid&&<ProofStatus api={api} record={external} head={plan.head} repo={config.repo}/>}
						{form.action==="claim"&&<label className="inline">
							<input type="checkbox" checked={!!form.handoff} disabled={busy} onChange={e=>{
								const f={...form,handoff:e.target.checked}
								edit(f);preview(undefined)
								void run(async()=>preview(await req<Plan>("plan",{config,form:f})))
							}}/>同时交给本机 Agent</label>}
						{form.handoff&&<>
							{focusPicker(form.focus,id=>{
								const focus=id||undefined
								edit({...form,focus});preview({...plan,focus})
							})}
							<small>选定的问题会出现在下次接续简报中，优先于议题正文中的链接。只在本机交接，不会启动 Agent。</small>
						</>}
						{plan.target?.headRefOid&&<p>候选 {plan.target.headRefOid.slice(0,10)} → {plan.target.baseRefName} @ {plan.target.baseRefOid.slice(0,10)}</p>}
						{form.title&&<h3>{form.title}</h3>}{form.body&&<Markdown text={form.body}/>}
						<div className="bar"><button disabled={busy} onClick={branchAction?close:()=>preview(undefined)}>{branchAction?"取消":"返回修改"}</button>
						<button className="primary" disabled={busy} onClick={()=>run(async()=>{
							const done=await req<{number:number,merged?:string,baseChanged?:boolean,requested?:boolean,assignment?:Assignment,assignmentError?:string}>("send",{config,form,confirmed:plan})
							edit(undefined);preview(undefined)
							if(!form.number){api.go(form.action==="draft"?"board":"issues");choose(form.action==="draft"?"PR":"议题")}
							pick(done.number);reload()
							if(done.assignmentError)fail("GitHub 已认领，本地交接未完成："+done.assignmentError+"。修正后点「交给本机 Agent」。")
							else if(done.assignment)notify(done.assignment.position===1?"已认领，等待本机 Agent 接续":"已认领，排入本机队列第 "+done.assignment.position+" 项")
							else if(done.baseChanged)fail("已合并，但合入时目标发生变化。请立即核对合入的结果。")
							else if(done.merged)notify("已合并 #"+done.number+" · "+done.merged.slice(0,9))
							else if(done.requested)notify("GitHub 已接受更新请求，请等待新提交与检查结果")
							else notify("GitHub 已回读 #"+done.number)
						})}>{busy?<><RefreshCw className="spin"/>正在提交…</>:<><Check/>确认{form.handoff?"认领并交接":verbs[form.action]}</>}</button></div></>:branchAction||form.action==="claim"?
						(busy?<p role="status"><RefreshCw className="spin"/> 正在核对提交与权限…</p>:
						<button className="outline" onClick={()=>{close();reload()}}>返回并刷新</button>):<>
						{form.proposal&&<small>保留“研究提案：”前缀，写下要决定的数学问题。没有内容的段落可删。</small>}
						{form.action==="draft"&&<label>已推送的候选分支 → {config.base}<input placeholder="branch 或 owner:branch" value={form.ref} onChange={e=>edit({...form,ref:e.target.value})}/></label>}
						{!form.number&&<input aria-label="标题" placeholder={form.action==="draft"?"标题：这次改动解决了什么？":"议题标题"} value={form.title} onChange={e=>edit({...form,title:e.target.value})}/>}
						{(!form.number||form.action==="comment")&&<textarea placeholder="正文，支持 Markdown 与数学公式" value={form.body} onChange={e=>edit({...form,body:e.target.value})}/>}
						{form.action==="draft"&&d&&!pull(d)&&d.state==="OPEN"&&!form.body.includes("关联 #"+d.number)&&
							<button className="link" onClick={()=>edit({...form,body:"关联 #"+d.number+"\n\n"+form.body})}>关联议题 #{d.number}</button>}
						{form.action==="issue"&&api.claim&&<button className="link" onClick={()=>edit({...form,title:form.title||api.claim!.title,body:(form.body+"\n\n"+api.claim!.text).trim()})}>插入当前命题</button>}
						<button className="primary" disabled={busy||!!form.proposal&&(!form.title.startsWith("研究提案：")||!form.title.slice(5).trim()||!form.body.trim()||form.body.trim()===status?.proposal?.body.trim())} onClick={()=>run(async()=>preview(await req<Plan>("plan",{config,form})))}>
							{busy?"核对中…":"预览 GitHub 操作"}</button>
					</>}
					{error&&<p className="alert" role="alert">{error}</p>}
				</div>
			</Modal>}
		</>}
	</div>
}
