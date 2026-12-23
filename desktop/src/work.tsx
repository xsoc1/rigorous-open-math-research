import {useMemo,useState} from "react"
import {ChevronRight,GitBranch,GitCommitHorizontal,Search,Check,NotebookPen} from "lucide-react"
import {Actions,call,Catalog,project_name,kinds} from "./model"
import {Markdown,Modal} from "./read"
import {FileChoice} from "./filechoice"
import {PurposeLine} from "./standards"
import {Proposition} from "./links"
import {Families} from "./families"
import {instructions} from "./reading"

type History = {branch:string,commits:{id:string,title:string,date:string}[],changes:{path:string,flag:string}[],skipped:number}
function change_name(flag:string)
{
	if(flag==="??")return "新文件"
	if(flag.includes("U")||["AA","DD"].includes(flag))return "有冲突"
	const names:Record<string,string>={A:"新增",M:"修改",D:"删除",T:"类型变更"}
	return [flag[0]!==" "?"已暂存"+(names[flag[0]]||flag[0]):"",flag[1]!==" "?"本地"+(names[flag[1]]||flag[1]):""].filter(Boolean).join("、")
}

export function Versions({api}:{api:Actions})
{
	const [info,setInfo]=useState<History>(),[busy,setBusy]=useState(false)
	const [rev,setRev]=useState(""),[file,setFile]=useState(""),[diff,setDiff]=useState("")
	const [paths,select]=useState<string[]>([]),[msg,setMsg]=useState(""),[confirming,confirm]=useState(false)
	async function load()
	{
		setBusy(true)
		try{
			const h=await call<History>(api.root,"history")
			setInfo(h);setRev(h.commits[0]?.id||"");setDiff("");select([]);setFile("")
		}catch(e){api.notify(String(e))}
		finally{setBusy(false)}
	}
	async function compare(path:string,revision:string)
	{
		setFile(path);setRev(revision);setDiff("正在对照…");if(!path)return
		setBusy(true)
		try{
			const d=await call<{text:string,partial:boolean}>(api.root,"diff",{path,revision})
			setDiff((d.text||"所选版本与工作区没有文本差异。")+(d.partial?"\n仅显示前 120,000 字符":""))
		}catch(e){setDiff(String(e))}
		finally{setBusy(false)}
	}
	async function save()
	{
		confirm(false);setBusy(true)
		try{
			const id=await call<string>(api.root,"commit",{paths,message:msg,base:info?.commits[0]?.id||""})
			setMsg("");await load();await api.refresh();api.notify("已保存本地版本 "+id.slice(0,8))
		}catch(e){api.notify(String(e))}
		finally{setBusy(false)}
	}
	return <><div className="heading"><h1>版本历史</h1>{info&&<button className="outline" disabled={busy} onClick={load}>重新读取 Git</button>}</div>
	<PurposeLine api={api} here="git">提交只保存在本机。准备协作时，到“本地与 GitHub”核对差异并交接 PR。</PurposeLine>
	{!info?<div className="panel"><h2>{api.data.git?"查看这台电脑上的改动":"此文件夹没有本地 Git 仓库"}</h2>
	<p>先读取未提交的文件和最近 25 次提交。只在你信任的项目中使用 Git。</p>
	{api.data.git&&<button className="primary" disabled={busy} onClick={load}><GitBranch/>{busy?"正在读取…":"读取改动与历史"}</button>}</div>:
	<div className="gitgrid"><div className="panel self"><h3><GitBranch/>{info.branch.split("...")[0]}</h3><p>{info.changes.length?info.changes.length+" 处文本改动":"没有待提交的文本改动"}{info.skipped>0&&" · 另有 "+info.skipped+" 项未列出"}</p>
	{info.changes.length>0&&<small>点文件看变化，勾选要一起保存的文件。</small>}
	<div className="changes">{info.changes.map(c=><div className="inline" key={c.path}>
		<input type="checkbox" aria-label={"保存 "+c.path} checked={paths.includes(c.path)} onChange={e=>select(e.target.checked?[...paths,c.path]:paths.filter(n=>n!==c.path))}/>
		<button aria-pressed={file===c.path} onClick={()=>compare(c.path,rev)} disabled={busy}><span><small>{change_name(c.flag)}</small>{c.path}</span></button></div>)}</div>
	{info.changes.length>0&&<><input placeholder="一句话概括本次进展" value={msg} onChange={e=>setMsg(e.target.value)}/>
	<button className="primary" disabled={busy||!paths.length||!msg.trim()} onClick={()=>confirm(true)}><GitCommitHorizontal/>提交到本地 ({paths.length})</button></>}</div>
	<div className="panel self"><h3>旧版与现稿对照</h3>
	{!info.commits.length?<p>第一次提交后，可以在这里查看历史版本。</p>:<>
	<label>比较版本<select disabled={busy} value={rev} onChange={e=>compare(file,e.target.value)}>
	{info.commits.map(c=><option key={c.id} value={c.id}>{c.id.slice(0,7)} · {c.date} · {c.title}</option>)}</select></label>
	<FileChoice api={api} label="比较文件" disabled={busy||!rev} placeholder={file||"选择文件"} choose={path=>compare(path,rev)}
		items={()=>{
			const docs=api.directory!.files.filter(f=>!f.external&&!f.hidden&&!instructions(f.path))
			const known=new Set(docs.map(f=>f.path))
			return [...docs,...info.changes.filter(c=>!known.has(c.path))]
		}}/>
	</>}
	{file&&<pre className="diff">{diff.split("\n").map((s,i)=><div key={i} className={s.startsWith("+")?"add":s.startsWith("-")?"del":""}>{s}</div>)}</pre>}</div></div>}
	{confirming&&<Modal title="保存为本地 Git 版本" close={()=>confirm(false)}><p>{msg}</p><pre>{paths.join("\n")}</pre>
		<p>将按当前磁盘内容提交这些文件，可能触发项目 Git 钩子。请确认所选文件和仓库可信。</p>
		<button className="primary" onClick={save}>确认本地提交</button></Modal>}</>
}

type Hit={title?:string,material?:string,path:string,snippet:string,line:number,offset?:number}
type Results={root:string,query:string,results:Hit[],more:boolean,count:number,errors:string[],error?:string}
export function Library({api,catalog,jump}:{api:Actions,catalog:Catalog,jump:(r:string,p:string,offset?:number)=>void})
{
	const [assets,browse]=useState(false)
	const [q,setQ]=useState(""),[busy,setBusy]=useState(false),[roots,setRoots]=useState([api.root])
	const [hits,setHits]=useState<Results[]>([])
	const needle=q.trim().toLowerCase()
	const quick=useMemo(()=>{
		if(!needle||!roots.includes(api.root))return []
		const rows:Hit[]=api.data.claims.filter(c=>c.kind!=="handoff"&&(c.title+" "+c.text).toLowerCase().includes(needle))
			.slice(0,6).map(c=>({path:"@"+c.id,title:api.data.reading[c.id]?.title||c.title,snippet:c.text,line:0}))
		for(const f of api.directory?.files||[]){
			if(rows.length>=6)break
			if(!f.hidden&&!instructions(f.path)&&(f.path+" "+(f.related?.title||"")).toLowerCase().includes(needle))
				rows.push({path:f.path,material:f.related?.title,snippet:f.group,line:0})
		}
		return rows
	},[needle,roots,api.root,api.data,api.directory])
	function hit(r:Hit,root:string,inline=false){
		const claim=r.title&&root===api.root&&api.data.claims.find(c=>c.id===r.path.slice(1))
		if(claim)return <div key={r.path} className="asset hit">
			<Proposition id={claim.id}>{r.title}</Proposition>
			{inline&&api.preview&&claim.text&&claim.text.length<=360?<Markdown text={claim.text}/>:
				<small>{kinds[claim.kind]||"命题"} · 点击题名阅读原文</small>}
		</div>
		return <button key={r.path} className="asset hit" onClick={()=>jump(root,r.path,r.offset)}><div>
			<strong>{r.title||r.material||r.path+(r.line?" · 第 "+r.line+" 行":"")}</strong>
			<small>{r.title?"在对应项目中查看完整陈述":r.material?r.snippet+" · "+r.path:r.snippet}</small></div><ChevronRight/></button>
	}
	async function fetchPage(root:string,query:string,offset=0)
	{
		try{
			const found=await call<Omit<Results,"root"|"query">>(root,"search",{query,offset})
			setHits(prev=>offset?prev.map(h=>h.root===root?{...h,...found,results:[...h.results,...found.results]}:h)
				:[...prev,{root,query,...found}])
		}catch(e){
			if(offset)api.notify(String(e))
			else setHits(prev=>[...prev,{root,query,results:[],more:false,errors:[],count:0,error:String(e)}])
		}
	}
	async function find()
	{
		if(busy||!roots.length||!needle)return
		setHits([]);setBusy(true)
		for(const root of roots)await fetchPage(root,q)
		setBusy(false)
	}
	return <><div className="heading"><h1>资产检索</h1><div className="flow-tabs">
		<button aria-pressed={!assets} onClick={()=>browse(false)}>全部材料</button>
		<button aria-pressed={assets} onClick={()=>browse(true)}>命题与复用</button></div></div>
	{assets?<Families api={api} catalog={catalog} jump={jump}/>:<>
	<div className="panel"><form className="inline" onSubmit={e=>{e.preventDefault();find()}}>
		<label className="input"><Search/><input placeholder="搜索定理、证明步骤、反例或符号…" value={q} onChange={e=>{setQ(e.target.value);setHits([])}}/></label>
		<button className="primary" disabled={!q.trim()||busy||!roots.length}>{busy?"检索正文中…":"检索全文"}</button></form>
		<div className="scope">{[...new Set([api.root,...catalog.roots,catalog.example])].map(r=><label key={r} title={r}>
			<input type="checkbox" disabled={busy} checked={roots.includes(r)} onChange={e=>{setHits([]);setRoots(e.target.checked?[...roots,r]:roots.filter(n=>n!==r))}}/>{project_name(catalog,r)}</label>)}</div>
		<small>输入时先匹配本项目的命题、题名和路径。按回车检索所选项目的正文；PDF、图片等附件只查路径。</small>
	</div>
	{quick.length>0&&!hits.some(h=>h.root===api.root&&h.query===q)&&<section className="panel block"><h3>本项目速查</h3>
		<small>最多列出 6 项{busy?"，正在查找正文…":""}</small>{quick.map(r=>hit(r,api.root,true))}</section>}
	{hits.filter(h=>h.query===q).map(h=><section className="panel block" key={h.root}><h3>{project_name(catalog,h.root)}</h3>
		<p>{h.error||"已显示 "+h.results.length+" 条线索 · "+h.count.toLocaleString()+" 份材料"}</p>
		{!!h.errors.length&&<details><summary>{h.errors.length} 处读取失败</summary>{h.errors.map(e=><p key={e}>{e}</p>)}</details>}
		{h.results.map(r=>hit(r,h.root))}
		{h.more&&<button className="action" disabled={busy} onClick={async()=>{setBusy(true);await fetchPage(h.root,h.query,h.results.length);setBusy(false)}}>显示更多</button>}
	</section>)}</>}</>
}

export function Handoff({api,close}:{api:Actions,close:()=>void})
{
	const [topic,a]=useState(""),[finding,b]=useState(""),[gap,c]=useState(""),[next,d]=useState("")
	const [files,choose]=useState<string[]>([]),[base]=useState(api.data.revision),[busy,setBusy]=useState(false)
	const [id]=useState(()=>crypto.randomUUID())
	const [error,fail]=useState("")
	async function submit()
	{
		setBusy(true)
		try{
			await call(api.root,"record",{note:{base,id,topic,kind:"handoff",finding,...(gap.trim()?{gap}:{}),next,evidence:files}})
			await api.refresh();api.pick("交接:"+id);api.go("home");close();api.notify("交接已记录，尚未正式验收")
		}catch(e){fail(String(e))}
		finally{setBusy(false)}
	}
	return <Modal title="记录研究交接" close={close}>
		<form onSubmit={e=>{e.preventDefault();submit()}}>
		<label>主题<input autoFocus required value={topic} maxLength={160} onChange={e=>a(e.target.value)}/></label>
		<label>这次得到的结论<textarea required value={finding} maxLength={2000} onChange={e=>b(e.target.value)}/></label>
		<label>尚存缺口（可选）<input value={gap} onChange={e=>c(e.target.value)}/></label>
		<label>下一步或收束理由<input required value={next} onChange={e=>d(e.target.value)}/></label>
		<FileChoice api={api} label="绑定原文（可选，最多 12 份）" placeholder="选择项目文件" disabled={files.length>=12}
			items={()=>api.directory!.files.filter(f=>!instructions(f.path)&&f.size<=2000000&&/\.(tex|md|lean|txt|tsv|csv)$/i.test(f.path)&&!files.includes(f.path))}
			choose={f=>choose([...files,f])}/>
		{files.map(f=><button type="button" className="chip" key={f} onClick={()=>choose(files.filter(n=>n!==f))}><Check/>{f} ×</button>)}
		{error&&<p className="alert">{error}</p>}
		<div className="bar"><small>基于交接版本 {base} · 保存为研究稿</small><button className="primary" disabled={busy}><NotebookPen/>保存交接</button></div>
		</form></Modal>
}
