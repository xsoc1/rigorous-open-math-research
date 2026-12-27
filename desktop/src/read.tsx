import { memo,useEffect,useMemo,useState,ReactNode,useRef } from "react"
import ReactMarkdown from "react-markdown"
import math from "remark-math"
import gfm from "remark-gfm"
import katex from "rehype-katex"
import "katex/dist/katex.min.css"
import { ArrowLeft,ArrowRight,ChevronLeft,ChevronRight,FileText,FolderOpen,Paperclip,Plus,Search,X } from "lucide-react"
import { call,Actions,leaf,Reading } from "./model"
import { material_index,instructions,reading_markdown } from "./reading"
import {Proposition} from "./links"
import {delimiters,markdown_path} from "./statement"
import type {Root} from "mdast"

export function Modal({children,title,close,wide=false,locked=false}:{children:ReactNode,title:string,close:()=>void,wide?:boolean,locked?:boolean})
{
	const ref=useRef<HTMLDialogElement>(null)
	useEffect(()=>{
		const el=ref.current!
		el.showModal()
		return ()=>el.close()
	},[])
	return <dialog ref={ref} className={wide?"wide":""} aria-label={title} onCancel={e=>{e.preventDefault();e.stopPropagation();if(!locked)close()}} aria-modal="true">
		<div className="bar sticky"><h2>{title}</h2><button type="button" aria-label="关闭" disabled={locked} onClick={close}><X/></button></div>
		{children}
	</dialog>
}

function relative(base:string,path:string)
{
	const parts=base.split("/").slice(0,-1)
	for(const part of path.split("/"))
	{
		if(part==="..")
		{
			if(!parts.length) return ""
			parts.pop()
		}
		else if(part && part!==".") parts.push(part)
	}
	return parts.join("/")
}

export const Markdown=memo(function Markdown({text,path="",open,names,line=1,anchor}:{text:string,path?:string,open?:(p:string)=>void,names?:Reading,line?:number,anchor?:(id:string,label:ReactNode)=>ReactNode})
{
	return <div className="md"><ReactMarkdown remarkPlugins={[gfm,math,()=>(root:Root)=>{
		if(path==="state/overview.md")root.children=root.children.filter(n=>n.type!=="html"||!/^<!-- focus: [\w.-]+ -->$/.test(n.value.trim()))
		if(names)reading_markdown(root,names)
		if(line>1)
		{
			const node=root.children.find(n=>(n.position?.end.line||0)>=line)
			if(node)node.data={...node.data,hProperties:{...node.data?.hProperties,"data-proof-start":"true"}}
		}
	}]} rehypePlugins={[[katex,{trust:false,maxExpand:500,maxSize:30,throwOnError:false}]]}
		components={{
			pre:({node,children})=>{
				const code=node?.children[0]
				if(code?.type==="element"&&String(code.properties.className).includes("language-mermaid"))
					return <details><summary>原图代码</summary><pre>{children}</pre></details>
				return <pre>{children}</pre>
			},
			table:({children})=><div className="table-scroll"><table>{children}</table></div>,
			td:({node,children})=>{
				const value=node?.properties["data-claims"]
				if(!names||typeof value!=="string")return <td>{children}</td>
				const keys:string[]=JSON.parse(value)
				const linked=node?.children.some(c=>c.type==="element"&&c.tagName==="a")
				return <td className="table-propositions">{keys.map((id,i)=>
					<Proposition id={id} key={i}>{names[id].title}</Proposition>)}
					{linked&&<small className="origin-link">{children}</small>}</td>
			},
			img:({alt})=><span>{alt||"图片"}</span>,
			a:({node,href="",children})=>{
				if(anchor&&href.startsWith("#")){
					try{return anchor(decodeURIComponent(href.slice(1)),children)}catch{return <span>{children}</span>}
				}
				if(node?.properties["data-original"])children=node.properties["data-original"]+" ↗"
				const url=href.split("#")[0]
				if(!url) return <span>{children}</span>
				if(/^https?:\/\//i.test(url))
					return <button className="link" title={"复制网址: "+url} onClick={async e=>{
						const node=e.currentTarget
						try {await navigator.clipboard.writeText(href);node.title="网址已复制";node.classList.add("copied")}
						catch {window.prompt("复制网址",href)}
					}}>{children}</button>
				let target=""
				try {target=relative(path,decodeURIComponent(url))} catch {}
				if(instructions(target))return /\.lean$/i.test(target)?<span>{children}</span>:null
				const id=node?.properties["data-claim"]
				const ref=names&&typeof id==="string"&&Object.hasOwn(names,id)?id:undefined
				if(ref)return <Proposition className="link" id={ref}>{children}</Proposition>
				return open&&target?<button className="link" title={target} onClick={()=>open(target)}>{children}</button>:<span>{children}</span>
			}
		}}>{delimiters(text)}</ReactMarkdown></div>
})

const pageSize=50
const groupOrder=["证明","文献","工具卡","复核","笔记","实验数据","项目导航","手稿","计算","附件","历史与实验","其他"]

type Page = {text:string,total:number,stamp:string,path:string}
export function Reader({api,name,start=0}:{api:Actions,name:string,start?:number})
{
	const {data,root,open,refresh,notify}=api
	const [query,setQuery]=useState(""),[group,setGroup]=useState("全部")
	const [offset,setOffset]=useState(start),[raw,setRaw]=useState(false)
	const [page,setPage]=useState<Page>(),[failure,setFailure]=useState("")
	const [source,setSource]=useState<Page>(),[body,setBody]=useState("")
	const [saving,setSaving]=useState(false)
	const [saveError,setSaveError]=useState("")
	const [scope,setScope]=useState("全部"),[position,setPosition]=useState(0)
	const directory=useRef<HTMLDivElement>(null)
	const reader=useRef<HTMLDivElement>(null)
	const catalogue=api.directory
	const materials=useMemo(()=>material_index(catalogue?.files||[],data.claims,data.reading),[catalogue,data.claims,data.reading])
	const selected=materials.find(f=>f.path===name)
	const ref=selected||data.files.find(f=>f.path===name)
	const stamp=ref?.stamp,external=ref?.external
	const matches=useMemo(()=>{
		const key=query.trim().toLowerCase()
		return materials.filter(f=>(scope==="全部"||Boolean(f.links.length)===(scope==="有关联"))&&f.key.includes(key))
	},[materials,scope,query])
	const totals=useMemo(()=>{
		const counts=new Map<string,number>()
		for(const f of matches)for(const label of f.labels)counts.set(label,(counts.get(label)||0)+1)
		return counts
	},[matches])
	const list=useMemo(()=>group==="全部"?matches:matches.filter(f=>f.labels.includes(group)),[matches,group])
	const pages=Math.max(1,Math.ceil(list.length/pageSize)),current=Math.min(pages-1,position)
	useEffect(()=>{directory.current?.scrollTo(0,0)},[group,scope,query,current])
	async function reveal()
	{
		try{await call(root,"reveal",{path:name})}catch(e){notify(String(e))}
	}
	useEffect(()=>{setOffset(start);setRaw(false)},[name,start])
	useEffect(()=>{
		setPage(undefined);setFailure("")
		let keep=true
		if(name&&!external) call<Page>(root,"read",{path:name,offset}).then(d=>{
			if(keep){setPage(d);reader.current?.scrollTo(0,0)}
		}).catch(e=>{if(keep)setFailure(String(e))})
		return ()=>{keep=false}
	},[root,name,stamp,offset,external])
	const md=markdown_path(name)
	async function save()
	{
		if(!source) return
		setSaving(true)
		try{
			const path=await call<string>(root,"annotate",{path:source.path,text:body,stamp:source.stamp})
			setSource(undefined);setBody("");await refresh();open(path);notify("已保存独立批注")
		}catch(e){setSaveError(String(e))}
		finally{setSaving(false)}
	}
	return <div className="reader">
		<aside className="filelist">
			{!catalogue?<p className="catalog-tools" role="status">{api.directoryError||"正在读取完整目录…"}</p>:<>
			<div className="catalog-tools">
				<label className="input"><Search/><input aria-label="查找材料" placeholder="查找题名、文件或路径" value={query}
					onChange={e=>{setQuery(e.target.value);setPosition(0)}}/></label>
				<div className="material-scope">{["全部","有关联","未关联"].map(s=>
					<button key={s} aria-pressed={scope===s} onClick={()=>{setScope(s);setPosition(0)}}>{s}</button>)}</div>
				<select aria-label="按材料用途分类" value={group} onChange={e=>{setGroup(e.target.value);setPosition(0)}}>
					<option value="全部">全部用途 · {matches.length.toLocaleString()}</option>
					{groupOrder.filter(g=>totals.has(g)||g===group).map(g=><option key={g} value={g}>{g} · {totals.get(g)||0}</option>)}
				</select>
			</div>
			<div ref={directory} className="file-rows">
				{!!catalogue.inventoryErrors.length&&<details><summary>未能读取的路径</summary>{catalogue.inventoryErrors.map(e=><p key={e}>{e}</p>)}</details>}
				{list.slice(current*pageSize,(current+1)*pageSize).map(f=><button className="file" aria-pressed={f.path===name}
					key={f.path} data-claim={f.claim} title={f.claim?undefined:f.path} onClick={()=>open(f.path)}>
					{f.external?<Paperclip/>:<FileText/>}<span>{f.title||leaf(f.path)}
						<small>{f.labels.join(" / ")}{f.links.length>1&&" · "+f.links.length+" 项命题"}</small>
						<small className="place">{f.title?f.path:f.path.includes("/")?f.path.slice(0,f.path.lastIndexOf("/")):"根目录"}</small>
					</span></button>)}
				{!list.length&&<p className="tiny">没有匹配的材料</p>}
			</div>
			<div className="bar pages"><small>{list.length.toLocaleString()} 份</small>
				{pages>1&&<div><button aria-label="上一页" disabled={!current} onClick={()=>setPosition(current-1)}><ChevronLeft/></button>
					<input aria-label="材料页码" type="number" min={1} max={pages} key={current} defaultValue={current+1}
						onFocus={e=>e.target.select()} onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur()}}
						onBlur={e=>{const n=Math.min(pages,Math.max(1,Math.trunc(Number(e.target.value))||1));e.target.value=String(n);setPosition(n-1)}}/>
					<small>/ {pages}</small>
					<button aria-label="下一页" disabled={current+1===pages} onClick={()=>setPosition(current+1)}><ChevronRight/></button></div>}
			</div>
			</>}
		</aside>
		<section className="paper">
			<div className="bar tools"><code>{name||"选择材料"}</code>
				{selected&&<button className="locate" title="在文件夹中定位" aria-label="在文件夹中定位" onClick={reveal}><FolderOpen/></button>}
				{page&&<div className="inline">{md&&<button onClick={()=>setRaw(!raw)}>{raw?"排版":"源码"}</button>}
					<button className="outline" onClick={()=>{setSaveError("");setSource(page)}}><Plus/>批注</button></div>}</div>
			<div className="readbody" ref={reader}>
				{selected?.related&&<div className="reading-note"><strong>{selected.related.title}</strong>
					<p>{selected.related.usage}</p></div>}
				{selected&&selected.links.length>0&&<details key={name} className="material-links" open={selected.links.length>1}>
					<summary>关联命题 · {selected.links.length}</summary>
					{selected.links.map(id=><Proposition key={id} id={id}>{data.reading[id].title}</Proposition>)}
				</details>}
				{external&&<section className="external"><Paperclip/><h2>{leaf(name)}</h2>
					<p className="muted">此原件不在面板中预览。</p>
					<button className="outline" onClick={reveal}><FolderOpen/>在文件夹中定位</button></section>}
				{failure&&<p className="alert">{failure}</p>}
				{page&&(md&&!raw?<Markdown text={page.text} open={open} path={name} names={data.reading}/>:<pre>{page.text}</pre>)}
				{page&&page.total>64000&&<div className="bar"><button disabled={!offset} onClick={()=>setOffset(offset-64000)}><ArrowLeft/> 上一段</button>
					{offset+1} – {Math.min(page.total,offset+64000)} / {page.total}
					<button disabled={offset+64000>=page.total} onClick={()=>setOffset(offset+64000)}>下一段 <ArrowRight/></button></div>}
				{!name&&catalogue&&<p className="muted">此文件夹暂未发现可阅读的文本材料。</p>}
			</div>
		</section>
		{source&&<Modal title="添加独立批注" close={()=>setSource(undefined)}>
			<p>{source.path}</p>
			<textarea autoFocus value={body} placeholder="写下想法、疑点或路线判断…" onChange={e=>setBody(e.target.value)}/>
			{saveError&&<p className="alert">{saveError}</p>}
			<div className="bar"><small>另存至 notes/annotations，不改原文</small>
				<button className="primary" onClick={save} disabled={saving||!body.trim()}>保存批注</button></div>
		</Modal>}
	</div>
}
