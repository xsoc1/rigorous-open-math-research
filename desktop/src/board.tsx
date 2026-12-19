import {useEffect,useRef,useState} from "react"
import {BookOpen,Check,CircleDot,Copy,GitPullRequest,Github,MessageSquare,Plus,RefreshCw,Send,Unplug} from "lucide-react"
import {Actions,call} from "./model"
import {Markdown,Modal} from "./read"
import type {ReviewSeed} from "./collab"
import "./board.css"
import {PurposeLine} from "./standards"

export type Config={repo:string,account:string,visibility:string,base:string,permission:string,repository:number}
type Status={config:Config|null,suggest:string,branch:{name:string,head:string},cli:boolean}
type Person={login:string}
type Message={body:string,author:Person|null,createdAt?:string,submittedAt?:string,state?:string,commit?:{oid:string},url:string}
type Item={__typename:string,number:number,title:string,body:string,url:string,state:string,updatedAt:string,author:Person|null,
	assignees:{nodes:Person[]},comments:{nodes:Message[],totalCount:number},reviews?:{nodes:Message[],totalCount:number},
	latestReviews?:{nodes:Message[]},reviewRequests?:{nodes:{requestedReviewer:Person|null}[]},isDraft:boolean,reviewDecision:string,
	headRefName:string,baseRefName:string,headRefOid:string,baseRefOid:string,changedFiles:number,
	files?:{nodes:{path:string,additions:number,deletions:number,changeType:string}[]},
	commits?:{totalCount:number,nodes:{commit:{messageHeadline:string,statusCheckRollup?:{state:string}}}[]}}
type Job=Partial<ReviewSeed>&{auto?:boolean,paused?:boolean,unchanged?:boolean,queue?:string,path?:string,problem?:string,
	report?:{verdict:string,claim_results:{id:string,reason:string}[]}}
type Feed={detail?:Item,items:Item[],at:number,more:boolean,jobs:Record<number,Job>}
type Form={action:string,number:number,title:string,body:string,ref:string}
type Plan=Form&{config:Config,target?:Item,head?:string,base?:string}
type Variant={id:string,title:string,text:string,needs:string[],before:string,changed:boolean,added:boolean}
const verbs:Record<string,string>={issue:"新建议题",draft:"发起草稿 PR",comment:"发表评论",claim:"认领议题",close:"关闭议题",reopen:"重开议题",ready:"标记为可审阅"}
const verdicts:Record<string,string>={APPROVED:"建议通过",INCOMPLETE:"待补证",CHANGES_REQUIRED:"需修改",COMMENTED:"评论",DISMISSED:"已撤销",CHANGES_REQUESTED:"请求修改"}
const when=(date:string)=>new Date(date).toLocaleString("zh-CN",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"})
const pull=(i:Item)=>i.__typename==="PullRequest"
function state(i:Item)
{
	if(i.state!=="OPEN")return i.state==="MERGED"?"已合并":"已关闭"
	if(!pull(i))return i.assignees.nodes.length?"已认领":"待认领"
	return i.isDraft?"草稿":verdicts[i.reviewDecision]||"待审阅"
}
function Who({c}:{c:Config})
{
	return <span className="gb-who">{c.account} · {c.visibility==="private"?"私有":c.visibility==="public"?"公开":"内部"} · {c.repo}</span>
}

export function Board({api,handoff,compareMerged}:{api:Actions,compareMerged:(n:number)=>void,handoff:(s:ReviewSeed)=>void})
{
	const {root,notify}=api
	const req=<T,>(op:string,args:object={})=>call<T>(root,"board-"+op,args)
	const [status,load]=useState<Status>(),[config,connect]=useState<Config|null>(null),[repo,type]=useState(""),[found,inspect]=useState<Config>()
	const [feed,display]=useState<Feed>(),[cursor,pick]=useState(0),[filter,choose]=useState("全部"),[limit,extend]=useState(25)
	const [problem,warn]=useState(""),[error,fail]=useState(""),[busy,block]=useState(false),[syncing,spin]=useState(false)
	const [form,edit]=useState<Form>(),[plan,preview]=useState<Plan>(),[tick,refresh]=useState(0),[unbind,confirm]=useState(false)
	const [tab,view]=useState("overview"),[variants,compare]=useState<Variant[]>(),[keys,check]=useState<string[]>([])
	const [goal,standard]=useState("research"),[auto,repeat]=useState(false),[diff,showFile]=useState<{name:string,head:string,base:string}>()
	const sequence=useRef(0),initial=useRef(0)
	const selected=cursor||feed?.detail?.number||0
	const d=feed?.detail?.number===selected?feed.detail:undefined
	const job=feed?.jobs[selected]
	const pinned=d?{config,number:d.number,head:d.headRefOid,base:d.baseRefOid}:{}
	const account=config?.account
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
		if(!config||busy||form||unbind)return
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
	},[config,cursor,limit,tick,busy,!!form,unbind])
	useEffect(()=>{view("overview");compare(undefined);showFile(undefined);check([]);repeat(false);standard("research")},[selected,d?.headRefOid,d?.baseRefOid,d?.state])
	function compose(action:string)
	{
		const draft=action==="draft"
		preview(undefined);fail("")
		edit({action,number:draft||action==="issue"?0:selected,title:draft&&d&&!pull(d)?d.title:"",
			body:draft?(d&&!pull(d)?"关联 #"+d.number+"\n\n":"")+"**改变的结论**\n\n**证明与复核范围**\n\n**请核对的地方**\n":"",ref:status?.branch.name||""})
	}
	function close(){if(!busy){edit(undefined);preview(undefined);fail("");confirm(false)}}
	function reset(){initial.current=0;display(undefined);warn("");pick(0);choose("全部");extend(25)}
	async function copy(text:string){
		try{await navigator.clipboard.writeText(text);notify("已复制")}catch{fail("无法写入剪贴板："+text)}
	}
	const reply=(action:string)=><button key={action} disabled={busy||!!problem} onClick={()=>compose(action)}>{verbs[action]}</button>
	const chat=[...(d?.comments?.nodes||[]),...(d?.reviews?.nodes||[])].sort((a,b)=>(a.createdAt||a.submittedAt||"").localeCompare(b.createdAt||b.submittedAt||""))
	const last=d?.commits?.nodes.at(-1)?.commit
	const jobTitle=job?.problem?"需核对":job?.paused?"已暂停":job?.unchanged?"原件未变，未重复送审":job?.report?verdicts[job.report.verdict]:"待外部审阅"
	return <div className="gb">
		<div className="heading"><div><h1>议题与 PR</h1>{config&&<Who c={config}/>}</div>
			{config&&<div className="gb-actions">
				<button className="outline" disabled={busy||!!problem} onClick={()=>compose("issue")}><Plus/>新建议题</button>
				<button className="primary" disabled={busy||!!problem} onClick={()=>compose("draft")}><GitPullRequest/>发起草稿 PR</button>
			</div>}
		</div>
		<PurposeLine api={api} here="board">在议题里讨论问题。要把一份修改合入主线，先推送分支，再发起拉取请求（PR）。</PurposeLine>
		{error&&!form&&!unbind&&<p className="alert" role="alert">{error}</p>}
		{!status&&!error?<p role="status">正在读取项目连接…</p>:!config?<section className="panel gb-connect">
			<h2><Github/>连接 GitHub 仓库</h2>
			<p>选择与这个文件夹对应的仓库。确认后，可查看讨论、认领问题和跟进合入进度。</p>
			<div className="inline"><input aria-label="目标仓库" value={repo} onChange={e=>{type(e.target.value);inspect(undefined)}} placeholder="owner/repo 或 GitHub 仓库链接" disabled={busy}/>
				<button className="outline" disabled={busy||!repo.trim()||!status?.cli} onClick={()=>run(async()=>inspect(await req<Config>("inspect",{repo})))}>{busy?"正在核对…":"核对仓库"}</button></div>
			{found?<><p><Who c={found}/>　默认分支 {found.base||"尚未创建"} · {found.permission}</p>
				<button className="primary" disabled={busy} onClick={()=>run(async()=>{const c=await req<Config>("connect",{config:found});reset();connect(c)})}>确认连接</button></>:
				<small>{status&&!status.cli?"请先安装 GitHub CLI 并使用 gh auth login 登录。":"仅本项目启用。不会上传本地文件，也不会切换分支。"}</small>}
		</section>:<>
			<div className="gb-top">
				<div className="gb-tabs">{["全部","与我有关","PR","议题"].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>{
					choose(f)
					const next=feed?.items.find(i=>matches(i,f))
					if(next&&next.number!==selected&&(!d||!matches(d,f)))pick(next.number)
				}}>{f}</button>)}</div>
				<div className="gb-actions"><button className="link" onClick={()=>api.go("workspace")}>对照本地与 GitHub</button><small>{feed?"上次同步 "+new Date(feed.at*1000).toLocaleTimeString():"同步中"} · {problem?"需重试":"每 30 秒更新"}</small>
					<button title="刷新 GitHub" aria-label="刷新 GitHub" onClick={reload} disabled={busy||syncing}><RefreshCw className={syncing?"spin":""}/></button>
					<button aria-label="断开连接" title="断开连接" disabled={busy} onClick={()=>confirm(true)}><Unplug/></button></div>
			</div>
			{problem&&<p className="alert">{problem} <button onClick={()=>{initial.current=0;pick(0);reload()}}>重新读取</button></p>}
			{busy&&!form&&<div role="status" className="gb-info">正在核对远端资料…</div>}
			<div className="gb-grid">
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
					{pull(d)&&<div className="gb-progress"><span>{d.headRefName} → {d.baseRefName}</span>
						<small>{d.headRefOid.slice(0,9)} · {d.commits?.totalCount} 次提交 · {d.changedFiles} 个文件 · CI {last?.statusCheckRollup?.state||"无记录"}</small>
						{last?.messageHeadline}<br/>{job&&<button className="link" onClick={()=>view("review")}>独立审阅 · {jobTitle}</button>}</div>}
					<div className="gb-actions gb-toolbar">
						{!pull(d)&&d.state==="OPEN"&&!d.assignees.nodes.some(a=>a.login===account)&&reply("claim")}
						{!pull(d)&&reply(d.state==="OPEN"?"close":"reopen")}
						{pull(d)&&d.isDraft&&d.state==="OPEN"&&reply("ready")}
						{d.state==="MERGED"&&<button className="primary" onClick={()=>compareMerged(d.number)}><BookOpen/>查看合入的结果</button>}
						{reply("comment")}
						{pull(d)&&d.state==="OPEN"&&<button className="link" onClick={()=>view("review")}><Send/>委托审阅</button>}
					</div>
					<div className="gb-sections">{[["overview","正文"],["chat","讨论 · "+((d.comments?.totalCount||0)+(d.reviews?.totalCount||0))],...(pull(d)?[...(d.state==="OPEN"?[["changes","文件改动"]]:[]),["review","审阅任务"]]:[])].map(([k,t])=>
						<button key={k} aria-pressed={tab===k} onClick={()=>view(k)}>{t}</button>)}</div>
					{tab==="overview"&&<Markdown text={d.body||"尚未填写正文。"} />}
					{tab==="chat"&&<>{chat.length===0&&<p>暂无讨论。</p>}{chat.map(c=><article key={c.url}><b>{c.author?.login}　{c.state&&verdicts[c.state]}</b>
						<small>{when(c.createdAt||c.submittedAt||"")} {c.commit&&" · "+c.commit.oid.slice(0,9)}</small>
						<Markdown text={c.body||"无附言"}/></article>)}
						{(d.comments.totalCount>25||(d.reviews?.totalCount||0)>15)&&<small>仅显示最近 25 条评论和 15 次审阅。</small>}</>}
					{tab==="changes"&&<>
						{d.files?.nodes.map(f=><button key={f.path} className="gb-file" disabled={busy||!!problem} onClick={()=>run(async()=>{
							const r=await req<{head:string,base:string}>("diff",{...pinned,path:f.path})
							showFile({name:f.path,...r})
						})}><span>{f.path}</span><small>+{f.additions}　−{f.deletions}</small></button>)}
						{d.changedFiles>60&&<small>只列出前 60 个文件。</small>}
						{diff&&<div className="gb-diff"><b>{diff.name}</b><small>各预览前 6 万字符 · 不执行远端代码</small>
							{(["head","base"] as const).map(k=><details key={k} open={k==="head"}><summary>{k==="head"?"候选稿":"基线"}</summary>
								{diff.name.endsWith(".md")?<Markdown text={diff[k]||"该版本无此原件"}/>:<pre>{diff[k]||"该版本无此原件"}</pre>}</details>)}</div>}
					</>}
					{tab==="review"&&<>
						{job&&<div className="gb-progress"><b>{jobTitle} · {job.auto?"跟随新稿":"单次"}</b>
							{job.problem&&<p>{job.problem}</p>}
							{job.path&&<small>只读委托 · 未经独立身份核对的报告仅作建议</small>}
							{job.report?.claim_results.map(v=><p key={v.id}>{v.reason}</p>)}
							{job.path&&<div className="gb-actions"><button onClick={()=>copy(job.path!)}>复制审阅包路径</button>
								<button onClick={()=>copy(job.queue!)}>复制队列路径</button>
								<button className="link" disabled={busy||!!problem} onClick={()=>run(async()=>handoff(await req<ReviewSeed>("handoff",{...pinned,packet:job.packet})))}>在本地核对报告</button></div>}
							<button disabled={busy} onClick={()=>run(async()=>{await req("cancel",pinned);reload()})}>停止委托</button></div>}
						{d.state==="OPEN"&&<>
							<p>按本次提交读取远端命题和前提。只为外部审阅人准备材料，不运行模型或自动发帖。</p>
							{!variants?<button className="outline" disabled={busy||!!problem} onClick={()=>run(async()=>{
								const v=await req<Variant[]>("compare",{...pinned,paths:d.files?.nodes.map(f=>f.path)||[]})
								compare(v);check(v.filter(t=>t.changed).map(t=>t.id))
							})}><BookOpen/>读取命题与变动</button>:<>
								{!variants.length&&<p>未找到有证明的命题。</p>}
								{variants.map(v=><div key={v.id} className="gb-claim">
									<label className="inline"><input type="checkbox" checked={keys.includes(v.id)} onChange={()=>check(keys.includes(v.id)?keys.filter(k=>k!==v.id):[...keys,v.id])}/><b>{v.title}</b>
										<small>{v.added?"新增":v.changed?"有变更":"前版本已有"}</small></label>
									<Markdown text={v.text}/>{v.before&&<details><summary>基线陈述</summary><Markdown text={v.before}/></details>}</div>)}
								<select aria-label="送审要求" value={goal} onChange={e=>standard(e.target.value)}><option value="research">研究稿</option><option value="formal">正式成果</option><option value="strict">严格核验</option></select>
								{!d.isDraft&&<label className="inline"><input type="checkbox" checked={auto} onChange={e=>repeat(e.target.checked)}/>本页同步时，新提交或基线变动自动重新送审</label>}
								<button className="primary" disabled={busy||!keys.length||!!problem} onClick={()=>run(async()=>{
									const j=await req<Job>("watch",{...pinned,selected:keys,goal,auto})
									display(v=>v&&({...v,jobs:{...v.jobs,[selected]:j}}));compare(undefined);notify("已备好审阅包")
								})}>为外部审阅人准备材料</button>
							</>}
						</>}
					</>}
				</section>:<section className="gb-empty">{problem?"请重新读取 GitHub":syncing?"正在读取讨论与提交…":!feed?.items.length?"还没有协作记录。可以先建一条议题，写下需要核对的命题。":!items.length?"没有符合筛选条件的事项。":"从左侧选择议题或 PR"}</section>}
			</div>
			{unbind&&<Modal title="断开项目连接" close={close}>
				<p>停止同步和后续复审。已保存的本地历史和 GitHub 内容不变。</p>
				{error&&<p className="alert">{error}</p>}
				<button className="primary" disabled={busy} onClick={()=>run(async()=>{await req("disconnect",{config});reset();connect(null);confirm(false);inspect(undefined)})}>确认断开</button>
			</Modal>}
			{form&&<Modal title={verbs[form.action]} close={close}>
				<div className="gb-form"><Who c={config}/>
					{form.number>0&&<b>#{form.number} · {d?.title}</b>}
					{plan?<>{plan.head&&<p>{plan.ref} @ {plan.head.slice(0,10)} → {config.base} @ {plan.base?.slice(0,10)}</p>}
						{form.title&&<h3>{form.title}</h3>}{form.body&&<pre>{form.body}</pre>}
						<div className="bar"><button disabled={busy} onClick={()=>preview(undefined)}>返回修改</button>
						<button className="primary" disabled={busy} onClick={()=>run(async()=>{
							const done=await req<{number:number}>("send",{config,form,confirmed:plan})
							edit(undefined);preview(undefined);choose("全部");pick(done.number);reload();notify("GitHub 已回读 #"+done.number)
						})}><Check/>确认{verbs[form.action]}</button></div></>:<>
						{form.action==="draft"&&<label>已推送的候选分支 → {config.base}<input placeholder="branch 或 owner:branch" value={form.ref} onChange={e=>edit({...form,ref:e.target.value})}/></label>}
						{!form.number&&<input placeholder="标题" value={form.title} onChange={e=>edit({...form,title:e.target.value})}/>}
						{(!form.number||form.action==="comment")&&<textarea placeholder="正文，支持 Markdown 与数学公式" value={form.body} onChange={e=>edit({...form,body:e.target.value})}/>}
						{form.action==="issue"&&api.claim&&<button className="link" onClick={()=>edit({...form,title:form.title||api.claim!.title,body:(form.body+"\n\n"+api.claim!.text).trim()})}>插入当前命题</button>}
						<button className="primary" disabled={busy} onClick={()=>run(async()=>preview(await req<Plan>("plan",{config,form})))}>
							{busy?"核对中…":"预览 GitHub 操作"}</button>
					</>}
					{error&&<p className="alert" role="alert">{error}</p>}
				</div>
			</Modal>}
		</>}
	</div>
}
