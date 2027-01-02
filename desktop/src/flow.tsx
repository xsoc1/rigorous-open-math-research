import {useEffect,useRef,useState} from "react"
import {CheckCircle2,ChevronRight,ClipboardCopy,FileArchive,GitPullRequest,PackageOpen,Send} from "lucide-react"
import type {Config} from "./board"
import {Actions,call,Verification} from "./model"
import {Proposition} from "./links"
import {Markdown,Modal} from "./read"
import "./flow.css"

export type SourceDetail={file:string,level:"self"|"direct"|"indirect"|"paper"|"part",chain:{id:string,title:string}[]}

export function SourceList({items}:{items?:SourceDetail[]}){
	if(!items?.length)return null
	return <details className="source-chain">
		<summary>源码来自哪里？ · {items.length} 份</summary>
		{(["self","direct","indirect","paper","part"] as const).map(level=>{
			const rows=items.filter(item=>item.level===level)
			if(!rows.length)return null
			return <div key={level}>
				<strong>{{self:"本篇",direct:"直接前提",indirect:"间接前提",paper:"同稿其他声明的前提",part:"整稿与分项"}[level]} · {rows.length}</strong>
				{rows.map(item=><p key={item.file}><code>{item.file}</code><br/>
					{item.chain.map(i=>i.title||i.id).join(" → ")}</p>)}
			</div>
		})}
	</details>
}

export type Operation = "stage"|"publish"|"share"|"pack"|"sources"|"receive"|"register"|"borrow"|"part"|"trace"
export type Request = {operation:Operation,withSurvey?:boolean,owners?:Record<string,string[]>,claims?:string[],title?:string,root?:string,needs?:string[],as?:string,
	branch?:string,base?:string,repository?:string,link?:string}
type Envelope = {schema:string,status:string,error?:string,operation:string}
type Host = {config?:Config,peer?:string,confirm?:string}
export async function flow<T>(root:string,request:{operation:string}&Record<string,unknown>,host:Host={})
{
	const result=await call<(T&Envelope)|null>(root,"flow",{...host,flow:{schema:"mathdesk/flow-v1",...request}})
	if(result&&(result.schema!=="mathdesk/flow-v1"||result.operation!==request.operation))throw new Error("工作台和研究核心版本不一致")
	if(result?.error)throw new Error(result.error)
	return result
}
export function title(api:Actions,id:string){
	return api.data.reading[id]?.title||api.data.claims.find(c=>c.id===id)?.title||id
}

export type ChapterEdit={path:string,title:string,action:"edit"|"sync"|"review"|"conflict"|"deferred"|"add",
	reason?:string,missing?:string[],upstream?:boolean,comparison?:{ancestor:string,main:string,author:string}}
const chapterActions={edit:"修订",sync:"同步依据",review:"待核对",conflict:"需合并",deferred:"暂不带入",add:"新增"}

export function ChapterEdits({api,items,open}:{api:Actions,items:ChapterEdit[],open?:(path:string)=>void}){
	const count=items.filter(i=>i.reason).length
	return <details className="chapter-edits" open={count>0}>
		<summary>{count?"须先核对综述 · "+count:"随稿处理的综述 · "+items.length}</summary>
		{items.map(i=><div key={i.path+":"+i.title}>
			<span className={i.reason?"chapter-hold":""}>{chapterActions[i.action]}</span>
			<div>{open&&!i.upstream?<button className="link" onClick={()=>open(i.path)}>{i.title}</button>:<strong>{i.title}</strong>}
				{i.reason&&<p>{i.missing?"本节还引用了《"+i.missing.map(id=>title(api,id)).join("》《")+"》。请随同一批次交付。":i.reason}</p>}
				{i.comparison&&<details><summary>查看首处差异</summary>
					{([["ancestor","共同版本"],["main","当前主线"],["author","本次修订"]] as const).map(([key,name])=>
						<div className="chapter-diff" key={key}><b>{name}</b>
							{key==="main"&&i.comparison!.main===i.comparison!.ancestor?<span>与共同版本相同</span>:
								i.comparison![key]?<Markdown text={i.comparison![key]} names={api.data.reading}/>:<span>此处无正文</span>}
						</div>)}
				</details>}
			</div>
		</div>)}
	</details>
}

type RecordInfo={verification?:Verification,id:string,title:string,text:string,needs:string[],previous:string[],refutes?:string[],edits:{line?:number,original?:string,revised?:string,before?:string,after?:string}[],reports:number,axioms:string[],paperAxioms:string[],sameDraftProof?:boolean}
type LakeInfo = {status:"configured",command:string,added:string[],targets:string[]}|{status:"manual",reason:string}
type RouteDifference={id:string,role:string,current:string,incoming:string,page?:boolean,original?:boolean}
type Detail = Envelope & {
	plan?:"prepared"|"reused"|"stateless"|"rebuilt",routeDifference?:RouteDifference,
	appendixDifference?:{owner:string,key:string,changes:{label:string,current:string,incoming:string}[]},
	pinnedRoutes?:string[],routeContext?:{id:string,title:string,text:string,roles:string[],pageStatus?:"pinned"|"registration"}[],sourceDetails?:SourceDetail[],supportFiles?:string[],
	token?:string,paths?:string[],diff?:{path:string,add:string,remove:string}[],records?:RecordInfo[],claims?:string[],
	account?:{account:string,private:boolean},repository?:string,branch?:string,body?:string,base?:string,
	chapters?:Record<string,string>,source?:{repository?:string,commit?:string,package?:string,chapters?:Record<string,string>,withSurvey?:boolean},sections?:string[],downstream?:string[],
	reading?:{reported?:number,articles:number,lake?:LakeInfo,survey?:string[],totals?:{before:{articles:number,declarations:number},after:{articles:number,declarations:number}}},selection?:{survey?:ChapterEdit[],legacyImports?:string[],required:string[],changes:{type:string,path?:string,missing?:string[],owners?:string[],label?:string}[],imports:Record<string,string>},
	checks?:{ok:boolean,issues:{category:string,message?:string,reason?:string,path?:string}[]},
	supplements?:{group:"topics"|"sources"|"symbols",key:string,linkOnly:boolean,owners:string[],entry:{name?:string,title?:string,meaning?:string,version?:string,locator?:string,depends?:string[],status?:string,impact?:string,url?:string,path?:string}}[],
	questions?:string[],localReferences?:{path:string,target:string}[],missingReferences?:{path:string,target:string}[],notice?:string,toolchains?:{version:string,claims:string[]}[],
	legacyImports?:string[],attachment?:{url:string},pull?:{url:string,number:number},file?:string,directory?:string,
	links?:{declaration:string,id?:string}[],offers?:{owner:string,declaration:string}[]
}
const confirmText:Partial<Record<Operation,string>>={publish:"推送并创建草稿 PR",share:"上传成果包",stage:"选择存放位置并生成分支",receive:"确认来源，接入本项目",register:"登记为新版本",borrow:"按此版本引入",part:"登记分项"}
const labels:Record<Operation,string>={stage:"本地交付分支",publish:"创建草稿 PR",share:"分享成果包",pack:"保存成果包",sources:"导出源码",receive:"接收成果",register:"登记独审封装",borrow:"跨项目复用",part:"登记可引用的引理",trace:"实际证明调用"}
const completed:Record<string,string>={applied:"已接入本项目",unchanged:"本项目已有同版成果",saved:"已导出",staged:"已生成本地分支",published:"草稿 PR 已创建",shared:"已生成固定版本链接"}

function RouteConflict({api,diff}:{api:Actions,diff:RouteDifference}){
	const [full,setFull]=useState(false)
	const left=diff.current.split(/\n\s*\n/),right=diff.incoming.split(/\n\s*\n/)
	let pos=0
	while(pos<left.length&&left[pos]===right[pos])pos++
	const excerpt=(!diff.page||diff.original)&&pos<Math.max(left.length,right.length)&&Math.max(left.length,right.length)>1
	return <>
		<p className="alert" role="alert">路线{diff.role}《{title(api,diff.id)}》的{diff.page?"题面原文与来件版本不符":"两版陈述不同"}，暂未接入。</p>
		<div className="route-compare">
			<div><strong>{diff.page?"本地题面":"本地"}</strong><Markdown text={!full&&excerpt?left[pos]||"此处无正文":diff.current}/></div>
			<div><strong>{diff.original?"与来件一致的原文":diff.page?"双方登记的陈述":"来件"}</strong><Markdown text={!full&&excerpt?right[pos]||"此处无正文":diff.incoming}/></div>
		</div>
		{excerpt&&<button className="link" onClick={()=>setFull(!full)}>{full?"只看首处差异":"对照两版全文"}</button>}
		<p>{diff.page?"请先同步题面原文，再重新预览。":"请先同步同版陈述。"}若适用范围确实不同，请为新命题另立编号。</p>
	</>
}

function Scope({api,info:d}:{api:Actions,info:Detail}){
	if(d.routeDifference)return <RouteConflict api={api} diff={d.routeDifference}/>
	if(d.appendixDifference){
		const diff=d.appendixDifference
		return <>
			<p className="alert" role="alert">《{title(api,diff.owner)}》的附录条目 {diff.key} 与本地版本不同，暂未接入。</p>
			{diff.changes.map(c=><div key={c.label} className="route-compare">
				<div><strong>本地 · {c.label}</strong><Markdown text={c.current}/></div>
				<div><strong>来件 · {c.label}</strong><Markdown text={c.incoming}/></div>
			</div>)}
			<p>请核对定义与关联范围。若两条含义不同，请为来件另取标识后重新打包。</p>
		</>
	}
	const url=d.attachment?.url||d.pull?.url
	const unresolved=d.selection?.changes.filter(x=>["deferred","reference"].includes(x.type))
	const attached=d.selection?.changes.filter(x=>x.type==="citation"&&x.owners)
	const local=d.directory||d.file
	const sections=Object.values(d.source?.chapters||d.chapters||{})
	const historical=d.legacyImports||d.selection?.legacyImports
	const lake=d.reading?.lake
	return <>
		{completed[d.status]&&<p className="flow-ok"><CheckCircle2/>{completed[d.status]}</p>}
		{url&&<div className="flow-link"><code>{url}</code><button className="outline" onClick={async()=>{
			try{await navigator.clipboard.writeText(url);api.notify("已复制链接")}catch{window.prompt("复制链接",url)}
		}}><ClipboardCopy/>复制链接</button></div>}
		{local&&<p className="flow-path">{local}</p>}
		{d.directory&&d.operation==="stage"&&<p>变更已暂存。可从新目录比较差异并继续提交，原研究分支保持不变。</p>}
		{d.operation==="sources"&&<>
			{d.notice?<p className="alert">{d.notice}</p>:<p>请用目标项目的 Lean 环境编译这些源码，再核对新证明是否真的调用了相应声明。</p>}
			<SourceList items={d.sourceDetails}/>
			{!!d.supportFiles?.length&&<details className="flow-record"><summary>另含导入模块 · {d.supportFiles.length}</summary>
				{d.supportFiles.map(f=><p key={f}><code>{f}</code></p>)}</details>}
			{!!d.toolchains?.length&&<details className="flow-record" open={d.toolchains.length>1}>
				<summary>原项目记录的 Lean 版本</summary>
				{d.toolchains.map(t=><p key={t.version}><code>{t.version}</code> · {t.claims.map(k=>title(api,k)).join("、")}</p>)}
			</details>}
		</>}
		{!!historical?.length&&<p className="alert">以下源码来自旧稿对应的 Git 版本，未单独核验，请对照原库后重新编译：{historical.join("、")}</p>}
		{d.source?.repository&&<p>来源：{d.source.repository}{d.source.commit&&" · 工作树基线 "+d.source.commit.slice(0,10)}</p>}
		{d.source?.package&&<p className="flow-caption">以包内原件为准 · 成果包 {d.source.package.slice(0,12)}。打包时尚未提交的改动不在基线中。</p>}
		{d.account&&<p><strong>{d.account.account}</strong> → {d.repository}（{d.account.private?"私有":"公开"}）<br/>新分支：{d.branch}</p>}
		{d.operation==="share"&&d.status==="preview"&&<p>将原件上传到独立附件分支，生成可交给合作者的链接。能访问该仓库的人都能下载。</p>}
		{!!d.pinnedRoutes?.length&&<p>为同版旧稿补记路线版本：{d.pinnedRoutes.map(k=>title(api,k)).join("、")}</p>}
		{!!d.routeContext?.length&&<details className="flow-record">
			<summary>{d.operation==="pack"||d.operation==="share"?"随稿核对的陈述":"已核对所引陈述"} · {d.routeContext.length} 项</summary>
			{d.routeContext.map(i=><section key={i.id}><strong>{i.roles.join("、")} · {i.title}</strong>
				{i.pageStatus&&<small>{i.pageStatus==="pinned"?"题面版本已记录":"仅核对登记，旧版未附原作者的题面版本"}</small>}
				<Markdown text={i.text}/></section>)}
		</details>}
		{!!attached?.length&&<details className="flow-record"><summary>随稿附录 · {attached.length} 项</summary>
			{attached.map((a,i)=><section key={i}><Markdown text={a.label||""}/><small>关联：{a.owners!.map(k=>title(api,k)).join("、")}</small></section>)}
		</details>}
		{!!d.supplements?.length&&<details className="flow-record" open>
			<summary>{d.status==="preview"?"将补入附录":"已补入附录"} · {d.supplements.length} 项</summary>
			{d.supplements.map(({group,key,linkOnly,owners,entry:e})=><div className="flow-appendix" key={group+":"+key}>
				{linkOnly&&<small>沿用已有定义，补充关联：{owners.map(k=>d.records?.find(r=>r.id===k)?.title||title(api,k)).join("、")}</small>}
				{group==="symbols"?<Markdown text={e.name+"　"+e.meaning}/>:<>
					<strong>{group==="sources"?"文献":"专题"} · {e.title}</strong>
					<small>{[e.version,e.locator].filter(Boolean).join(" · ")}</small>
					{e.impact&&<Markdown text={e.impact}/>}
					{(e.url||e.path)&&<small>{e.url||e.path}</small>}
				</>}
				{e.status==="disputed"&&<p className="alert">该来源存在争议，请先核对。</p>}
				{!!e.depends?.length&&<small>直接引用：{e.depends.map(k=>d.records?.find(r=>r.id===k)?.title||title(api,k)).join("、")}</small>}
			</div>)}
		</details>}
		{d.records?.filter(r=>r.edits.length>0).map(r=><div className="flow-edits" key={r.id}>
			{r.edits.map((e,i)=><div key={i}><strong>{e.line?"正文首处变化 · 第 "+e.line+" 行":"证明文件有变化"}</strong>
				{e.line?<><p><s>{e.original}</s></p><p><ins>{e.revised}</ins></p></>:<p>{e.before} → {e.after}</p>}</div>)}
		</div>)}
		{d.records?.map(r=><details key={r.id} className="flow-record" open={d.records?.length===1&&!r.edits.length}>
			<summary>{r.title}</summary><Markdown text={r.text}/>
			{r.verification?<><div className="flow-caption">作者登记 · {r.verification.status} · Lean：{r.verification.compilation}</div>
				<Markdown text={r.verification.scope}/></>:<div className="flow-caption">独立报告 {r.reports} 份 · {r.axioms.length?"本项依赖外引："+r.axioms.join("、"):"本项无外引数学公理"}
				{r.paperAxioms.length>0&&<p>整稿外引公理：{r.paperAxioms.join("、")}</p>}</div>}
			{!!r.needs.length&&<p>前提：{r.needs.map(i=>title(api,i)).join("、")}</p>}
			{!!r.refutes?.length&&<p>反例针对：{r.refutes.map(i=>title(api,i)).join("、")}</p>}
			{!!r.previous.length&&<p>保留原稿，另存修订版。</p>}
			{r.sameDraftProof&&<p>两版正文相同。仅接入审定版，保留原稿的版本记录。</p>}
		</details>)}
		{d.operation==="borrow"&&<p>锁定原命题与核验依据。本项目如何满足它的假设，仍须在新证明中说明。</p>}
		{!!d.questions?.length&&<p>关联问题：{d.questions.map((id,i)=><span key={id}>{i>0?"、":""}
			<Proposition id={id}>{title(api,id)}</Proposition></span>)}</p>}
		{!!sections.length&&<div className="flow-record">
			<strong>{!d.source?"随包综述":!d.source.withSurvey?"仅收成果，未接入以下综述":d.status==="preview"?"同时接收综述":"同版综述已在项目中"}</strong>
			{sections.map(name=><p key={name}>{name}</p>)}
			{d.source&&!d.source.withSurvey&&<small>如需合稿，接收时勾选“同时接收综述”。同版成果不会重复登记。</small>}
		</div>}
		{!!d.localReferences?.length&&<details className="flow-record">
			<summary>仅本机有同名文件 · {d.localReferences.length} 处引用</summary>
			<p>作者未随包提供这些阅读材料，本机版本未经比对。</p>
			{d.localReferences.map(r=><p key={r.path+":"+r.target}>{r.path} → {r.target}</p>)}
		</details>}
		{!!d.missingReferences?.length&&<details className="flow-record" open>
			<summary>本机和成果包均未找到的引用 · {d.missingReferences.length}</summary>
			{d.missingReferences.map(r=><p key={r.path+":"+r.target}>{r.path} → {r.target}</p>)}
			<p>证明用到的前提应由作者补充登记。普通阅读链接不自动附带文件。</p>
		</details>}
		{!!d.sections?.length&&<p>接入后请复查综述：{d.sections.join("、")}</p>}
		{!!d.downstream?.length&&<p>需对照的后续命题：{d.downstream.map(i=>title(api,i)).join("、")}</p>}
		{d.links&&<><p>沿已核验的证明项追踪至首个有登记的调用。请再对照正文，判断哪些是直接前提。</p>
			{d.links.length?d.links.map(l=><div className="flow-call" key={l.declaration}>
				{l.id?title(api,l.id):"需要核对版本或补登记"}<code>{l.declaration}</code></div>):<p>没有发现可匹配的调用。</p>}
			{d.offers?.map(i=><p key={i.declaration}>可从《{title(api,i.owner)}》登记分项：{i.declaration}</p>)}</>}
		{d.checks&&(d.checks.ok?<p className="flow-ok"><CheckCircle2/>隔离候选通过交付检查 · 基线 {d.base?.slice(0,9)}</p>:
			<div className="alert">{d.checks.issues.map((i,n)=><p key={n}>{i.message||i.reason||i.category} {i.path}</p>)}</div>)}
		{d.plan==="prepared"&&<small>确认时会核对所选稿件、依据和主线版本；有变动需重新预检。</small>}
		{d.plan==="reused"&&<small>已沿用预览中的交付计划，并重新检查实际交付文件。</small>}
		{d.reading&&<p>新增 {d.reading.articles} 篇正文 · {d.claims?.length} 项登记 · 沿用 {d.selection?.required.length||0} 项主线前提</p>}
		{!!d.reading?.reported&&<p>随稿核验说明 · {d.reading.reported} 篇</p>}
		{d.reading?.totals&&<p>独立核验记录：{d.reading.totals.before.articles} → {d.reading.totals.after.articles} 篇，{d.reading.totals.before.declarations} → {d.reading.totals.after.declarations} 条不同声明</p>}
		{lake&&(lake.status==="manual"?<p className="flow-caption"><strong>另行核对构建方式：</strong>{lake.reason}</p>:
			<div className="flow-lake">
				<strong>在项目根目录复现</strong>
				<span className="flow-caption">{lake.added.length?"新增 "+lake.added.length+" 个 Lake 目标":"沿用现有 Lake 目标"} · 预检不执行项目代码</span>
				<div className="flow-link"><code>{lake.command}</code><button className="outline" onClick={async()=>{
					try{await navigator.clipboard.writeText(lake.command);api.notify("已复制构建命令")}catch{window.prompt("复制构建命令",lake.command)}
				}}><ClipboardCopy/>复制命令</button></div>
			</div>)}
		{d.selection&&Object.keys(d.selection.imports).length>0&&<details className="flow-record"><summary>本地导入模块 · {Object.keys(d.selection.imports).length}</summary>
			{Object.entries(d.selection.imports).map(([mod,path])=><div className="flow-call" key={mod}><strong>{mod}</strong><small>{path}</small></div>)}</details>}
		{d.selection?.survey?.length?<ChapterEdits api={api} items={d.selection.survey}/>:!!d.reading?.survey?.length&&<p>同步综述：{d.reading.survey.join("、")}</p>}
		{!!unresolved?.length&&<details className="flow-note"><summary>需另外核对的阅读材料 · {unresolved.length}</summary>
			{unresolved.map((i,k)=><p key={k}>{i.path}：{i.missing?"涉及本次以外的命题，未随本批提交":"请核对相关阅读链接"}</p>)}</details>}
		{!!d.paths?.length&&<details className="flow-files"><summary>查看文件{d.diff?"差异":"范围"} · {d.paths.length}</summary>
			{d.paths.map(path=>{const row=d.diff?.find(i=>i.path===path)
				return <div key={path}><span>{path}</span>{row&&<small>+{row.add}　−{row.remove}</small>}</div>})}</details>}
		{d.body&&<details className="flow-record"><summary>草稿 PR 正文</summary><Markdown text={d.body}/></details>}
		{d.operation==="receive"&&d.status==="preview"&&<p>请确认来源、版本和核验范围后再接入。原有材料不会被覆盖。</p>}
	</>
}

type Task={request:Request,host:Host}
export function useTransfer(api:Actions){
	const [task,setTask]=useState<Task>(),[info,setInfo]=useState<Detail>()
	const [busy,setBusy]=useState(false),[error,fail]=useState("")
	const serial=useRef(0)
	useEffect(()=>()=>{serial.current++},[api.root])
	async function run(request:Request,host:Host={}){
		if(busy)return
		const turn=++serial.current
		setTask({request,host});setBusy(true);fail("")
		if(!host.confirm)setInfo(undefined)
		try{
			const data=await flow<Detail>(api.root,request,host)
			if(turn!==serial.current)return
			if(!data){if(!host.confirm)setTask(undefined);return}
			setInfo(data)
			if(data.status==="applied")await api.refresh()
		}catch(e){if(turn===serial.current){fail(String(e));setInfo(undefined)}}
		finally{if(turn===serial.current)setBusy(false)}
	}
	function close(){if(!busy){setTask(undefined);setInfo(undefined);fail("")}}
	const op=task?.request.operation
	const dialog=task&&op&&<Modal title={labels[op]} wide locked={busy} close={close}>
		<div className="flow-result">
			{error&&<p className="alert" role="alert">{error}</p>}
			{info&&<Scope api={api} info={info}/>}
			{busy?<p role="status">{op==="stage"||op==="publish"?"正在建立独立候选并核对交付范围…":"正在核对版本和原件…"}</p>:
			<div className="flow-controls">
				<button className="outline" onClick={close}>{info?.status==="preview"?"取消":"关闭"}</button>
				{info?.status==="preview"&&info.token&&<button className="primary" onClick={()=>run(task.request,{...task.host,confirm:info.token})}>
					{op==="publish"?<GitPullRequest/>:op==="share"?<Send/>:<PackageOpen/>}{confirmText[op]}</button>}
			</div>}
		</div>
	</Modal>
	return {run,busy,dialog}
}

export function Receive({api}:{api:Actions}){
	const [open,show]=useState(false),[url,setUrl]=useState("")
	const [joint,setJoint]=useState(false)
	const transferOptions=joint?{withSurvey:true}:{}
	const transfer=useTransfer(api)
	return <>
		<button className="outline" onClick={()=>{setJoint(false);show(true)}}><PackageOpen/>接收成果</button>
		{open&&<Modal title="接收成果" close={()=>show(false)}>
			<p>选择合作者发来的成果包，或粘贴指向固定提交的 GitHub 成果链接。先看差异，再决定是否接入。</p>
			{api.data.modules&&api.data.research?.hasSurvey&&<label className="flow-check joint-chapters">
				<input type="checkbox" checked={joint} onChange={e=>setJoint(e.target.checked)}/>同时接收综述 · 合稿时使用
			</label>}
			<button className="outline" onClick={()=>{show(false);transfer.run({operation:"receive",...transferOptions})}}><FileArchive/>选择本地 ZIP</button>
			<form className="flow-link" onSubmit={e=>{e.preventDefault();show(false);transfer.run({operation:"receive",link:url.trim(),...transferOptions})}}>
				<input aria-label="GitHub 成果链接" placeholder="https://github.com/…/blob/…/mathdesk-result.zip" value={url} onChange={e=>setUrl(e.target.value)}/>
				<button className="primary" disabled={!url.trim()}>预检<ChevronRight/></button></form>
			<small>若收到的是单份审稿报告，请到「审阅与讨论」核对。</small>
		</Modal>}
		{transfer.dialog}
	</>
}
