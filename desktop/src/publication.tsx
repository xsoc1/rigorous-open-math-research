import {useMemo,useState} from "react"
import {BookOpen,CheckCircle2,ChevronLeft,ChevronRight,CircleAlert,Copy,ExternalLink,FileText,FolderLock,Github,Search} from "lucide-react"
import {Actions,call,leaf} from "./model"
import {instructions} from "./reading"
import type {Config} from "./board"
import "./publication.css"

type Group=[string,string[]][]
type Check={state:string,detail?:string}
export type Publication={git:boolean,problem?:string,ignored:Group,tracked:Group,new:Group,remote:Group,overlap:string[],matched:Group,
	survey:{problem?:string,exists:boolean,revisit:string[],page:Check,online?:Check}}
type Bucket="ignored"|"tracked"|"new"|"remote"|"catalog"
type Props={api:Actions,scope:Publication,config?:Config,revision?:string,changes?:Map<string,string>,diff?:(name:string)=>void}
const edition="docs/survey-github.md"
const labels:Record<string,string>={missing:"未生成",error:"无法读取",unverified:"待核对",same:"已同步",equivalent:"正文与附录一致",different:"未同步",broken:"链接不完整"}
const count=(n:number)=>n.toLocaleString("zh-CN")
const flatten=(g:Group)=>g.flatMap(([dir,files])=>dir?files.map(name=>dir+"/"+name):files)
const size=(g:Group)=>g.reduce((n,t)=>n+t[1].length,0)
const pageSize=40

function SurveyLine({check,online,read}:{check:Check,online:boolean,read:()=>void})
{
	const ok=check.state==="same"||check.state==="equivalent"
	const text=online&&check.state==="missing"?"该分支未收录":labels[check.state]
	return <div className="pub-line">
		<span>{online?"GitHub 线上版":"本地发布稿"}</span>
		<b className={ok?"pub-ok":"pub-hold"}>{ok?<CheckCircle2/>:<CircleAlert/>}{text}</b>
		{check.detail&&<small>{check.detail}</small>}
		{!["missing","error"].includes(check.state)&&<button className="link" onClick={read}>{online?"查看线上版":"查看发布稿"}{online&&<ExternalLink/>}</button>}
	</div>
}

export function SurveyCheck({api,survey,visit,pending=false}:{
	api:Actions,survey:Publication["survey"],visit:()=>void,pending?:boolean
}){
	return <div className="pub-survey">
			<div className="pub-origin"><strong><BookOpen/>研究综述</strong>
				{survey.exists?<button className="link" onClick={()=>api.go("survey")}>读本地综述</button>:<small>{survey.problem?"原文待检查":"尚无综述原文"}</small>}</div>
			<SurveyLine check={survey.page} online={false} read={()=>api.open(edition)}/>
			{survey.online?<SurveyLine check={survey.online} online read={visit}/>:<div className="pub-line"><span>GitHub 线上版</span><b>{pending?"正在核对…":"未核实"}</b></div>}
			{survey.revisit.length>0&&<details><summary>原文有 {survey.revisit.length} 节待复核，暂不判定同步</summary>{survey.revisit.join("、")}</details>}
			{survey.problem&&<p className="alert">{survey.problem}</p>}
		</div>
}

export function PublicationView({api,scope,config,revision,changes,diff}:Props)
{
	const {survey,git}=scope
	const online=!!config&&!!revision
	const [bucket,choose]=useState<Bucket>(online?"remote":git?"ignored":"catalog")
	const [query,type]=useState(""),[folder,focus]=useState(""),[page,move]=useState(0),[only,changed]=useState(false)
	const docs=useMemo(()=>new Map((api.directory?.files||api.data.files).map(f=>[f.path,f])),[api.directory,api.data.files])
	const overlaps=useMemo(()=>new Set(scope.overlap),[scope])
	const matched=useMemo(()=>new Set([...flatten(scope.matched),...scope.overlap]),[scope])
	const [rules,selectRules]=useState(false)
	const collections:[Bucket,string,number,string][]=[]
	if(online)collections.push(["remote",config.visibility==="public"?"GitHub 公开交付":config.visibility==="private"?"GitHub 私有仓库":"GitHub 内部仓库",
		size(scope.remote),"默认分支已收录的路径。标有差异的文件，工作区内容可能与线上版不同。"])
	if(git){
		collections.push(["ignored",online?"仅本地保留":"本地已忽略",size(scope.ignored),"Git 忽略了这些文件，普通提交不会包含它们。嵌套仓库只列目录。"])
		if(!online||scope.tracked.length)collections.push(["tracked",online?"仅本地跟踪":"本地已跟踪",size(scope.tracked),
			online?"本地 Git 已跟踪这些路径，GitHub 默认分支里没有。":"Git 已跟踪的路径，尚未核实 GitHub 是否收录。"])
		collections.push(["new","待归类",size(scope.new),"这些文件还没提交，也没设为忽略。决定哪些需要公开，哪些只留在本机。"])
	}else collections.push(["catalog","本地目录",docs.size,"按本地材料索引列出。没有可用的 Git 分类，无法断言哪些文件仅在本机。"])
	const current=collections.find(c=>c[0]===bucket)||collections[0]
	const paths=useMemo(()=>{
		if(bucket==="catalog")return [...docs.keys()]
		const names=flatten(scope[bucket])
		const first=["README.md","docs/survey-github.md","docs/living-survey.md","research_map.md","problems/README.md","state/overview.md"]
		const rest=names.filter(t=>!first.includes(t))
		return [...first.filter(t=>names.includes(t)),...rest.filter(t=>docs.has(t)),...rest.filter(t=>!docs.has(t))]
	},[bucket,docs,scope])
	const dirs=useMemo(()=>{
		const values=new Map<string,number>()
		for(const p of paths){
			const d=p.includes("/")?p.slice(0,p.indexOf("/"))+"/":"./"
			values.set(d,(values.get(d)||0)+1)
		}
		return [...values].sort((a,b)=>b[1]-a[1])
	},[paths])
	const hits=useMemo(()=>bucket==="remote"||bucket==="tracked"?paths.filter(t=>matched.has(t)).length:0,[bucket,paths,matched])
	const selection=useMemo(()=>{
		const q=query.trim().toLowerCase()
		return paths.filter(p=>(!rules||matched.has(p))&&(!only||changes?.has(p)||overlaps.has(p))&&(!folder||(folder==="./"?!p.includes("/"):p.startsWith(folder)))
			&&(!q||p.toLowerCase().includes(q)||docs.get(p)?.related?.title?.toLowerCase().includes(q)))
	},[paths,docs,folder,query,only,changes,overlaps,rules,matched])
	const start=Math.min(page,Math.max(0,Math.ceil(selection.length/pageSize)-1))*pageSize
	const visible=selection.slice(start,start+pageSize)
	function reset(b:Bucket){choose(b);focus("");move(0);changed(false);selectRules(false)}
	function visit(path:string){
		if(!config||!revision)return
		const url="https://github.com/"+config.repo+"/blob/"+revision+"/"+path.split("/").map(encodeURIComponent).join("/")
		call(api.root,"source-url",{url}).catch(e=>api.notify(String(e)))
	}
	const copy=(p:string)=>navigator.clipboard.writeText(p).then(()=>api.notify("已复制相对路径"),()=>api.notify("剪贴板不可用"))
	if(!git&&!api.directory)return <section className="pub">
		<SurveyCheck api={api} survey={survey} visit={()=>visit(edition)}/>
		{scope.problem&&<p className="alert">{scope.problem}</p>}
		<p role="status">{api.directoryError||"正在读取完整的本地材料目录…"}</p>
	</section>
	return <section className="pub">
		<div className="pub-context">{online?<><Github/>{config.repo} <span>{config.base} · {revision.slice(0,9)}</span></>:<><FolderLock/>{api.root}</>}</div>
		<SurveyCheck api={api} survey={survey} visit={()=>visit(edition)}/>
		<div className="pub-scopes" aria-label="材料去向">{collections.map(([k,t,n])=><button key={k} aria-pressed={k===bucket} onClick={()=>reset(k)}>
			{t}<b>{count(n)}</b></button>)}</div>
		{scope.problem&&<p className="alert">{scope.problem}</p>}
		<div className="pub-tools">
			<label className="input"><Search/><input type="search" value={query} placeholder="搜索题名、文件或路径" aria-label="搜索交付材料" onChange={e=>{type(e.target.value);move(0)}}/></label>
			<select value={folder} aria-label="所属目录" onChange={e=>{focus(e.target.value);move(0)}}>
				<option value="">全部目录</option>{dirs.map(([d,n])=><option value={d} key={d}>{d==="./"?"根目录":d} · {count(n)}</option>)}
			</select>
			{bucket==="remote"&&<label className="inline"><input type="checkbox" checked={only} onChange={e=>{changed(e.target.checked);move(0)}}/>只看差异</label>}
			{hits>0&&<label className="inline"><input type="checkbox" checked={rules} onChange={e=>{selectRules(e.target.checked);move(0)}}/>命中忽略规则 · {count(hits)}</label>}
			<div className="pub-pages"><small>{selection.length?count(start+1)+"–"+count(start+visible.length)+" / "+count(selection.length):"0 项"}</small>
				{selection.length>pageSize&&<><button aria-label="上一页" disabled={!start} onClick={()=>move(start/pageSize-1)}><ChevronLeft/></button>
					<button aria-label="下一页" disabled={start+pageSize>=selection.length} onClick={()=>move(start/pageSize+1)}><ChevronRight/></button></>}
			</div>
		</div>
		<small className="pub-explain">{rules?"忽略规则不会撤回已跟踪的文件，也不会从 GitHub 删除已有版本。":current[3]}</small>
		<div className="pub-list" key={[bucket,folder,only,rules,start,query].join(":")}>
			{visible.map(path=>{
				const doc=docs.get(path),change=overlaps.has(path)?"本机已忽略":changes?.get(path)
				const title=doc?.related?.title||({"README.md":"项目首页","docs/living-survey.md":"Desk 综述原文","docs/survey-github.md":"GitHub 阅读版","research_map.md":"研究地图","problems/README.md":"问题地图","state/overview.md":"研究目标与背景"} as Record<string,string>)[path]||leaf(path.replace(/\/$/,""))
				const readable=doc&&!doc.external&&!doc.hidden&&!instructions(path)
				return <div className="pub-row" key={path}>
					<FileText/><div>{readable?<button className="link" onClick={()=>api.open(path)}>{title}</button>:<b>{title}</b>}
						<small title={path}>{path}</small></div>
					{change&&diff&&changes?.has(path)?<button className="pub-hold" onClick={()=>diff(path)}>{change}</button>:<span className={change?"pub-hold":""}>{change||(matched.has(path)?"已跟踪 · 命中忽略":doc?.group)}</span>}
					<div><button aria-label={"复制路径 "+path} title="复制相对路径" onClick={()=>copy(path)}><Copy/></button>
						{bucket==="remote"&&<button title="查看 GitHub 原件" aria-label={"查看 GitHub 原件 "+path} onClick={()=>visit(path)}><ExternalLink/></button>}</div>
				</div>
			})}
			{!selection.length&&<div className="wv-empty">{query||only||rules||folder?"没有符合筛选条件的材料":"这类材料目前为空"}</div>}
		</div>
	</section>
}
