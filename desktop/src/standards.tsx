import {useEffect,useState} from "react"
import {BookOpenCheck,Check,ChevronDown,ChevronRight,Copy,FileCheck2,GitCompareArrows,GitPullRequest,History,Send} from "lucide-react"
import {type Actions,call} from "./model"
import {Markdown,Modal} from "./read"
import "./standards.css"

type Chapter={title:string,body:string}
type Guide={lead:string,chapters:Chapter[]}
let edition:Promise<Guide>|undefined
function load_guide(root:string)
{
	// Fixed text from the installed workflow. No manuscript, prompt, or workspace is cached here.
	return edition??=call<{text:string}>(root,"standards").then(({text})=>{
		const [intro,...sections]=text.trim().split(/^## /m)
		const chapters=sections.map(part=>{
			const [title,...body]=part.split("\n")
			return {title:title.trim(),body:body.join("\n").trim()}
		})
		if(!chapters.length)throw Error("未找到研究规范正文")
		return {lead:intro.replace(/^# .+\n/,"").trim(),chapters}
	}).catch(e=>{edition=undefined;throw e})
}

export function Standards({api,section="",compact=false}:{api:Actions,section?:string,compact?:boolean})
{
	const [guide,set]=useState<Guide>(),[error,warn]=useState(""),[tick,retry]=useState(0)
	const [key,pick]=useState(section),[copied,mark]=useState("")
	const chapter=guide?.chapters.find(s=>s.title.startsWith(key))||guide?.chapters[0]
	useEffect(()=>{
		let active=true
		warn("")
		load_guide(api.root).then(data=>{if(active)set(data)}).catch(e=>{if(active)warn(String(e))})
		return ()=>{active=false}
	},[api.root,tick])
	const choose=(title:string,control:HTMLButtonElement)=>{
		if(chapter?.title===title)return
		control.closest("dialog,main")?.scrollTo(0,0)
		pick(title);mark("")
	}
	async function copy(c:Chapter){
		try{await navigator.clipboard.writeText("## "+c.title+"\n\n"+c.body);mark(c.title)}
		catch{window.prompt("复制本节",c.body)}
	}
	return <section className={"standards"+(compact?" compact":"")}>
		{!compact&&<h1>研究规范</h1>}
		{error?<p className="alert">{error}　<button className="link" onClick={()=>retry(n=>n+1)}>重试</button></p>:
		guide&&chapter?<><p className="guide-lead">{guide.lead}</p>
			<div className="guide-spread">
				<nav aria-label="研究规范目录">
					{guide.chapters.map(c=><button key={c.title} aria-current={chapter===c?"page":undefined} onClick={e=>choose(c.title,e.currentTarget)}>
						{c.title}{chapter===c&&<ChevronRight/>}</button>)}
				</nav>
				<article key={chapter.title}>
					<div className="bar"><h2>{chapter.title}</h2>
						<button className="action" onClick={()=>copy(chapter)}>{copied===chapter.title?<><Check/>已复制</>:<><Copy/>复制本节</>}</button></div>
					<Markdown text={chapter.body}/>
				</article>
			</div></>:<p role="status">正在读取内置规范…</p>}
	</section>
}

// A reference inside a form must not discard the current draft or selected claims.
export function GuideLink({api,section="",label="研究规范"}:{api:Actions,section?:string,label?:string})
{
	const [opened,show]=useState(false)
	return <>
		<button className="action guide-link" type="button" onClick={()=>show(true)}><BookOpenCheck/>{label}</button>
		{opened&&<Modal title="研究规范" wide close={()=>show(false)}><Standards api={api} section={section} compact/></Modal>}
	</>
}

const routes=[
	["git","本地版本",History,"保存选中的修改，或与旧稿比较。提交只保存在这台电脑上。"],
	["workspace","本地与 GitHub",GitCompareArrows,"核对文件去向、两版综述和线上差异。需要合并时再交给助手。"],
	["board","议题与 PR",GitPullRequest,"用议题讨论问题，用拉取请求（PR）提议合入已推送的修改。"],
	["collab","委托审阅",Send,"把指定版本交给独立审阅人，收到报告后核对覆盖的命题。"]
] as const
export function PurposeLine({api,here,children}:{api:Actions,here:string,children:React.ReactNode})
{
	return <div className="role-line">
		<div>{children}</div>
		<details onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false}}
			onKeyDown={e=>{if(e.key==="Escape"){e.currentTarget.open=false;e.currentTarget.querySelector("summary")?.focus()}}}>
			<summary>如何协作<ChevronDown/></summary>
			<div className="role-choices">
				{routes.map(([id,label,Icon,hint])=><button key={id} aria-current={id===here?"page":undefined}
					disabled={id===here} onClick={()=>api.go(id)}><Icon/><span><strong>{label}</strong>{hint}</span></button>)}
				<button onClick={()=>api.go("standards")}><FileCheck2/><span><strong>研究规范</strong>查看命题、证明和复核附录的写法。</span></button>
			</div>
		</details>
	</div>
}
