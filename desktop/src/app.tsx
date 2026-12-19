import {createRoot} from "react-dom/client"
import {useState,useRef,useEffect,useCallback} from "react"
import {invoke} from "@tauri-apps/api/core"
import {listen} from "@tauri-apps/api/event"
import {ChevronDown,ChevronRight,ClipboardList,Files,FolderOpen,GitBranch,LayoutDashboard,Library,Network,PackageCheck,Plus,Power,RefreshCw,Search,X,Check} from "lucide-react"
import {Actions,Catalog,Data,call,observation,project_name} from "./model"
import {Modal,Reader} from "./read"
import {Delivery,Home,MapView} from "./research"
import {Handoff,Library as Assets,Versions} from "./work"
import {ReadingLayer} from "./peek"
import {ReviewBatch} from "./reviews"
import {use_directory} from "./directory"
import {Workspace} from "./workspace"
import {Copy,Blocks,ArrowLeftRight} from "lucide-react"
import {Board} from "./board"
import {AppUpdate,BuildLabel} from "./updates"
import {Collab,ReviewSeed} from "./collab"
import {GitPullRequest,BookOpen,UsersRound,CircleDot,Activity,MessageSquare} from "lucide-react"
import {SurveyView} from "./survey"
import {instructions} from "./reading"
import "./style.css"
import "./notebook.css"

const pages=[
	{id:"home",label:"研究总览",icon:LayoutDashboard},{id:"survey",label:"研究综述",icon:BookOpen},
	{id:"map",label:"研究地图",icon:Network},{id:"files",label:"项目材料",icon:Files},{id:"library",label:"资产检索",icon:Library},
	{id:"activity",label:"协作动态",icon:Activity,section:"协作"},{id:"issues",label:"研究问题",icon:CircleDot},
	{id:"board",label:"研究贡献",icon:GitPullRequest},{id:"collab",label:"审阅与讨论",icon:MessageSquare},
	{id:"delivery",label:"交付核对",icon:PackageCheck,section:"复核"},{id:"reviews",label:"批量审稿",icon:ClipboardList},
	{id:"workspace",label:"本地与 GitHub",icon:ArrowLeftRight,section:"版本"},{id:"git",label:"版本历史",icon:GitBranch}
]
function Brand({open}:{open:()=>void})
{
	return <div className="brand"><svg viewBox="-24 -24 48 48" aria-hidden="true">
		{[0,60,120].map(a=><ellipse key={a} rx="19" ry="8" fill="none" stroke="currentColor" strokeWidth="1.65" transform={"rotate("+a+")"}/>)}
		<circle r="3" fill="#f2c26e"/></svg><span>MathDesk<BuildLabel open={open}/></span></div>
}

function Toolkit({api,close}:{api:Actions,close:()=>void})
{
	const [kit,set]=useState<{folder:string,cli:string,skills:{id:string,version:string,file:string}[]}>()
	const [status,report]=useState("")
	useEffect(()=>{call<typeof kit>(api.root,"toolkit").then(set).catch(e=>report(String(e)))},[api.root])
	async function copy(text:string){
		try{await navigator.clipboard.writeText(text);report("已复制到剪贴板")}
		catch{window.prompt("复制到剪贴板",text)}
	}
	return <Modal title="内置研究插件" close={close}>
		<p>四个插件随研究台提供。让外部助手读取工作流和当前项目，再按需调用命令行，无需另装技能。</p>
		{kit&&<>
			{kit.skills.map(s=><button key={s.id} className="asset" title={"复制路径："+s.file} onClick={()=>copy(s.file)}>
				<div><strong>{{"math-research-workflow":"数学研究工作流","manage-math-research-program":"项目与资产管理","lean-verify":"Lean 复核","rigorous-open-math-research":"开放问题研究"}[s.id]||s.id} · {s.version}</strong>
				<small>{s.id}</small></div><Copy/></button>)}
			<p className="muted">实际编译需要项目指定的 Lean 工具链。仅将项目路径交给有权读取它的助手。</p>
			<div className="inline actions"><button className="primary" onClick={()=>copy(
				"读取 "+kit.skills.find(s=>s.id==="math-research-workflow")?.file+" 和项目根目录的 AGENTS.md。研究稿按工作流中的 references/research-standards.md 撰写与复核。先执行以下 PowerShell 命令了解现状，再按我的要求工作。\n& '"+kit.cli.replaceAll("'","''")+"' brief --project '"+api.root.replaceAll("'","''")+"'"
			)}><Copy/>复制项目接入说明</button><button className="outline" onClick={()=>copy(kit.folder)}>复制插件目录</button></div>
		</>}
		<small role="status">{status}</small>
	</Modal>
}

function App()
{
	const [preview,setPreview]=useState(true),[saving,setSaving]=useState(false)
	async function toggle_preview()
	{
		setSaving(true)
		try{
			await invoke("remember",{preview:!preview})
			setPreview(!preview)
		}catch(e){setNotice(String(e))}
		finally{setSaving(false)}
	}
	const [merged,setMerged]=useState(0)
	const [seed,setSeed]=useState<ReviewSeed>()
	const [catalog,setCatalog]=useState<Catalog>({roots:[],example:""})
	const [root,setRoot]=useState(""),[data,setData]=useState<Data>()
	const [page,setPage]=useState("home"),[file,setFile]=useState(""),[start,setStart]=useState(0),[key,pick]=useState("")
	const [modal,setModal]=useState(""),[error,fail]=useState(""),[notice,setNotice]=useState("")
	const [loading,setLoading]=useState(false),[title,setTitle]=useState(""),[q,setQ]=useState("")
	const [pending,setPending]=useState(""),[background,setBackground]=useState("")
	const exampleRef=useRef(""),seq=useRef(0),scroll=useRef<HTMLElement>(null)
	const [tick,setTick]=useState(false),[reviewRevision,refreshReviews]=useState(0)
	const project=project_name(catalog,root)
	const {directory,problem,scan}=use_directory(root,page==="files",loading||!!modal)
	const warnings=[...new Set([...(data?.warnings||[]),...(directory?.warnings||[])])]
	if(directory?.inventoryErrors.length)warnings.push("有 "+directory.inventoryErrors.length+" 处路径无法读取："+directory.inventoryErrors[0])
	const go=useCallback((p:string)=>
	{
		setMerged(0);setSeed(undefined);setPage(p);scroll.current?.scrollTo(0,0)
	},[])
	const open=useCallback((path:string,offset=0)=>
	{
		if(!instructions(path)){setFile(path);setStart(offset);go("files")}
	},[go])
	function close(){setModal("");setPending("")}
	async function get_catalog()
	{
		const list=await invoke<Catalog>("catalog")
		exampleRef.current=list.example
		setCatalog(list)
		return list
	}
	async function load(r:string,path="",init=false,offset=0)
	{
		const token=++seq.current
		setLoading(true);fail("")
		try{
			const result=await call<Data>(r,init?"init":"snapshot",init?{title,question:q,background,survey:true,summary:true}:{survey:true,summary:true})
			if(seq.current!==token)return
			setRoot(r);setData(result);close()
			const target=path.startsWith("@")?result.claims.find(c=>c.id===path.slice(1)):undefined
			if(path.startsWith("@"))path=""
			pick(target?.id||result.intro?.focus||result.claims.find(c=>c.kind==="result")?.id||result.claims.find(c=>c.id==="Q1")?.id||result.claims[0]?.id||"")
			setStart(offset);setFile(path||result.files.find(f=>!f.hidden&&!f.external&&!instructions(f.path))?.path||result.files.find(f=>!f.hidden)?.path||"");go(path?"files":"home")
			if(r!==exampleRef.current){
				await invoke("remember",{project:r}).catch(e=>setNotice(String(e)))
			}
			if(init){setTitle("");setQ("");setBackground("");setNotice("已建立本地 Git 项目，文献尚未核对");await get_catalog()}
		}catch(e){fail(String(e));if(!init)setModal("projects")}
		finally{if(seq.current===token)setLoading(false)}
	}
	async function refresh(manual=false,background=false)
	{
		const token=++seq.current
		if(page==="collab")refreshReviews(token)
		if(manual)setTick(true)
		try{
			if(manual)await get_catalog()
			const snap=await call<Data>(root,"snapshot",{summary:true,reviews:page==="reviews",survey:true})
			if(token!==seq.current)return
			// Keep the verified reading packet separate. Late directory scans cannot replace it.
			setData(old=>JSON.stringify(old)===JSON.stringify(snap)?old:snap)
			if(manual){
				if(!await scan(true))return
			}else if(!background||data?.revision!==snap.revision||snap.files.length!==data?.files.length||snap.files.some((f,i)=>
				data?.files[i]?.path!==f.path||data.files[i]?.stamp!==f.stamp))void scan(!background)
			if(token!==seq.current)return
			fail("")
			if(manual)setNotice("已从本地文件刷新")
		}catch(e){if(token===seq.current)fail(String(e))}
		finally{setTick(false)}
	}
	async function choose(create:boolean)
	{
		try{
			const r=await invoke<string|null>("choose",{create})
			if(!r)return
			await get_catalog()
			if(create){setPending(r);setModal("new");fail("")}
			else await load(r)
		}catch(e){fail(String(e))}
	}
	useEffect(()=>{
		get_catalog().then(async c=>{
			let enabled=c.preview
			if(enabled==null){
				// Migrate this WebView's old setting once. Future launches use the workspace.
				try{enabled=localStorage.getItem("mathdesk.statementPreview")!=="off"}catch{enabled=true}
				await invoke("remember",{preview:enabled}).catch(e=>setNotice(String(e)))
			}
			setPreview(enabled)
			await load(c.launch||c.lastProject||c.roots[0]||c.example)
		}).catch(e=>fail(String(e)))
	},[])
	useEffect(()=>{
		const subscription=listen<{Ok:string}|{Err:string}>("project-requested",async({payload})=>{
			if("Err" in payload){fail(payload.Err);return}
			try{
				await get_catalog()
				if(payload.Ok===root)return
				// A second launch must not discard an annotation, handoff or pending form.
				if(loading||modal||document.querySelector("dialog[open], form:focus-within")){
					setNotice("项目已加入左上角的切换列表，请完成当前操作后打开")
					return
				}
				await load(payload.Ok)
			}catch(e){fail(String(e))}
		})
		return ()=>{subscription.then(unlisten=>unlisten())}
	},[root,loading,modal])
	useEffect(()=>{
		if(!root||loading||modal)return
		const visible=()=>{if(!document.hidden)refresh(false,true)}
		const timer=setInterval(visible,15000)
		document.addEventListener("visibilitychange",visible)
		return ()=>{clearInterval(timer);document.removeEventListener("visibilitychange",visible)}
	},[root,loading,modal,page,data])
	useEffect(()=>{
		if(page==="reviews"&&root&&!loading)refresh(false,true)
	},[root,page,loading])
	useEffect(()=>{
		if(!notice)return
		const timer=setTimeout(()=>setNotice(""),5000)
		return ()=>clearTimeout(timer)
	},[notice])
	useEffect(()=>{
		const search=(e:KeyboardEvent)=>{
			if(!modal&&!document.querySelector("dialog[open]")&&e.ctrlKey&&e.key.toLowerCase()==="k"){e.preventDefault();go("library");setTimeout(()=>document.querySelector<HTMLInputElement>("main form input")?.focus(),50)}
		}
		window.addEventListener("keydown",search)
		return ()=>window.removeEventListener("keydown",search)
	},[modal])
	function navigate(p:string)
	{
		go(p)
		if(p==="home")requestAnimationFrame(()=>scroll.current?.querySelector(".notebook .statement")?.scrollIntoView({block:"start"}))
	}
	const api:Actions={preview,directory,directoryError:problem,data:data!,claim:data?.claims.find(c=>c.id===key)||data?.claims[0],pick,root,open,go:navigate,refresh:()=>refresh(),note:()=>setModal("note"),notify:setNotice}
	return <div className="shell">
		<aside className="rail">
			<Brand open={()=>setModal("update")}/>
			<button className="project" title={root} onClick={()=>setModal("projects")}><FolderOpen/><span>{project||"选择项目"}</span><ChevronDown/></button>
			<div className="section">项目目录<button title="内置研究插件" disabled={!data} onClick={()=>setModal("kit")}><Blocks/>插件</button></div>
			<nav aria-label="项目目录">{pages.map(({id,label,icon:Icon,section})=><div key={id}>
				{section&&<div className="section">{section}</div>}
				<button aria-current={page===id?"page":undefined} onClick={()=>go(id)}><Icon/>{label}</button></div>)}</nav>
			<div className="spacer"/>
			<button onClick={()=>choose(false)}><FolderOpen/>打开文件夹</button>
			<button className="new" onClick={()=>choose(true)}><Plus/>新建项目</button>
			<small className="personal-use">仅供个人研究学习使用</small>
		</aside>
		<div className="content">
		<header><button title={root} onClick={()=>setModal("projects")}>{project}</button><ChevronRight/>{pages.find(p=>p.id===page)?.label}
			<div className="spacer"/><button role="switch" className="preview-switch" aria-checked={preview} disabled={saving||!root} onClick={toggle_preview}
				title="悬停或键盘聚焦时预览完整陈述"><i/>命题预览</button><button className="search" onClick={()=>go("library")}><Search/>搜索材料或正文…<kbd>Ctrl K</kbd></button>
			<button aria-label="刷新" title="从本地文件刷新" disabled={tick||!root||loading} onClick={()=>refresh(true)}><RefreshCw className={tick?"spin":""}/></button></header>
		<main ref={scroll}>
		{(error||catalog.warning||problem||warnings.length)&&!modal?<div className="alert">{[error,catalog.warning,problem,...warnings].filter(Boolean).join(" · ")}</div>:null}
		{data?<div className={page==="files"?"wrap files":"wrap"} key={root}><ReadingLayer api={api}>
			{page==="home"&&<Home key={root} api={api} record={observation(catalog,root)}/>}
			{page==="survey"&&<SurveyView api={api}/>}
			{page==="map"&&<MapView api={api}/>}
			{page==="files"&&<Reader name={file||directory?.files.find(f=>!f.hidden&&!f.external&&!instructions(f.path))?.path||""} api={api} start={start}/>}
			{page==="reviews"&&<ReviewBatch api={api}/>}
			{page==="delivery"&&<Delivery api={api}/>}
			{page==="workspace"&&<Workspace key={merged} api={api} number={merged}/>}
			{["activity","issues","board"].includes(page)&&<Board page={page} api={api} compareMerged={n=>{go("workspace");setMerged(n)}} handoff={task=>{go("collab");setSeed(task)}}/>}
			{page==="collab"&&<Collab key={root} api={api} seed={seed} revision={reviewRevision}/>}
			{page==="library"&&<Assets api={api} catalog={catalog} jump={(r,p,offset)=>r===root&&!p.startsWith("@")?open(p,offset):load(r,p,false,offset)}/>}
			{page==="git"&&<Versions api={api}/>}
		</ReadingLayer></div>:<p>{loading?"正在读取项目…":"请打开一个项目"}</p>}
		</main>
		</div>
		{notice&&<div className="toast" role="status">{notice}<button onClick={()=>setNotice("")}><X/></button></div>}
		{modal==="kit"&&<Toolkit api={api} close={close}/>}
		{modal==="note"&&<Handoff api={api} close={close}/>}
		{modal==="new"&&<Modal title="新建研究项目" close={close}>
			<form onSubmit={e=>{e.preventDefault();load(pending,"",true)}}>
				<p>在空目录建立本地 Git 仓库，先记录原题，再开始调研。</p><code>{pending}</code>
				<label>项目名称<input autoFocus required value={title} onChange={e=>setTitle(e.target.value)} placeholder="例如：环图的谱隙"/></label>
				<label>研究目标<input required value={q} onChange={e=>setQ(e.target.value)} placeholder="写明对象、条件与要判断的命题"/></label>
				<label>数学背景（可选）<textarea rows={3} value={background} onChange={e=>setBackground(e.target.value)} placeholder="已知什么，还需证明什么？支持 LaTeX 公式。"/></label>
				{error&&<p className="alert">{error}</p>}
				<button className="primary" disabled={loading}>建立项目</button>
			</form></Modal>}
		{modal==="update"&&<AppUpdate root={catalog.example||root} close={close}/>}
		{modal==="projects"&&<Modal title="切换研究项目" close={close}>
			{error&&<p className="alert">{error}</p>}
			{[...new Set([...catalog.roots,catalog.example])].filter(Boolean).map(r=><button key={r} className="asset" disabled={loading} onClick={()=>load(r)}>
				<FolderOpen/><div><strong>{r===catalog.example?"内置示例 · 环图的谱隙":project_name(catalog,r)}</strong><small>{r}</small></div>{root===r?<Check/>:<ChevronRight/>}</button>)}
			<div className="inline actions"><button className="primary" onClick={()=>choose(false)}>打开其他文件夹</button>
			<button className="outline" onClick={()=>choose(true)}>新建项目</button></div>
			<div className="bar workspace">
				<small>工作区 <span>{catalog.workspace}</span></small>
				<button disabled={loading||saving} onClick={()=>invoke("quit_mathdesk").catch(e=>fail(String(e)))}><Power/>完全退出</button>
			</div>
		</Modal>}
	</div>
}

createRoot(document.getElementById("root")!).render(<App/>)
