import {useState} from "react"
import {ChevronRight,GitBranch,GitCommitHorizontal,Search,Check,NotebookPen} from "lucide-react"
import {Actions,call,Catalog,project_name} from "./model"
import {Modal} from "./read"
import {Proposition} from "./links"
import {instructions} from "./reading"

type History = {branch:string,commits:{id:string,title:string,date:string}[],changes:{path:string,flag:string}[],skipped:number}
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
		setFile(path);setRev(revision);if(!path)return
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
	return <><div className="heading"><h1>版本记录</h1>{info&&<button className="outline" disabled={busy} onClick={load}>重新读取 Git</button>}</div>
	{!info?<div className="panel"><h2>{api.data.git?"对照本地 Git 版本":"此文件夹没有本地 Git 仓库"}</h2>
	<p>仅对信任的项目使用 Git。版本对照不会自动提交、合并或推送。</p>
	{api.data.git&&<button className="primary" disabled={busy} onClick={load}><GitBranch/>{busy?"正在读取…":"查看本地历史"}</button>}</div>:
	<div className="gitgrid"><div className="panel self"><h3><GitBranch/>{info.branch}</h3><p>{info.changes.length} 处文本改动 · 另有 {info.skipped} 项未列出</p>
	<div className="changes">{info.changes.map(c=><div className="inline" key={c.path}>
		<input type="checkbox" aria-label={"保存 "+c.path} checked={paths.includes(c.path)} onChange={e=>select(e.target.checked?[...paths,c.path]:paths.filter(n=>n!==c.path))}/>
		<button aria-pressed={file===c.path} onClick={()=>compare(c.path,rev)} disabled={busy}><code>{c.flag}</code>{c.path}</button></div>)}</div>
	{info.changes.length>0&&<><input placeholder="一句话概括本次进展" value={msg} onChange={e=>setMsg(e.target.value)}/>
	<button className="primary" disabled={busy||!paths.length||!msg.trim()} onClick={()=>confirm(true)}><GitCommitHorizontal/>保存选中项 ({paths.length})</button></>}</div>
	<div className="panel self"><h3>旧版与工作区对照</h3>
	<label>比较版本<select disabled={busy} value={rev} onChange={e=>compare(file,e.target.value)}>
	{info.commits.map(c=><option key={c.id} value={c.id}>{c.id.slice(0,7)} · {c.date} · {c.title}</option>)}</select></label>
	<label>比较文件<select disabled={busy} value={file} onChange={e=>compare(e.target.value,rev)}><option value="">选择文件</option>
	{[...new Set([...api.data.files.filter(f=>!f.external).map(f=>f.path),...info.changes.map(c=>c.path)])].map(p=><option key={p} value={p}>{p}</option>)}</select></label>
	{file&&<pre className="diff">{diff.split("\n").map((s,i)=><div key={i} className={s.startsWith("+")?"add":s.startsWith("-")?"del":""}>{s}</div>)}</pre>}</div></div>}
	{confirming&&<Modal title="保存为本地 Git 版本" close={()=>confirm(false)}><p>{msg}</p><pre>{paths.join("\n")}</pre>
		<p>将按当前磁盘内容提交这些文件，可能触发项目 Git 钩子。请确认所选文件和仓库可信。</p>
		<button className="primary" onClick={save}>确认本地提交</button></Modal>}</>
}

type Hit={title?:string,path:string,snippet:string,line:number,offset?:number}
type Results={root:string,query:string,results:Hit[],more:boolean,count:number,errors:string[],error?:string}
export function Library({api,catalog,jump}:{api:Actions,catalog:Catalog,jump:(r:string,p:string,offset?:number)=>void})
{
	const [q,setQ]=useState(""),[busy,setBusy]=useState(false),[roots,setRoots]=useState([api.root])
	const [hits,setHits]=useState<Results[]>([])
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
		setHits([]);setBusy(true)
		for(const root of roots)await fetchPage(root,q)
		setBusy(false)
	}
	return <><div className="heading"><h1>资产检索</h1></div>
	<div className="panel"><form className="inline" onSubmit={e=>{e.preventDefault();find()}}>
		<label className="input"><Search/><input placeholder="搜索定理、证明步骤、反例或符号…" value={q} onChange={e=>setQ(e.target.value)}/></label>
		<button className="primary" disabled={!q.trim()||busy||!roots.length}>{busy?"检索中…":"搜索"}</button></form>
		<div className="scope">{[...new Set([api.root,...catalog.roots,catalog.example])].map(r=><label key={r} title={r}>
			<input type="checkbox" checked={roots.includes(r)} onChange={e=>setRoots(e.target.checked?[...roots,r]:roots.filter(n=>n!==r))}/>{project_name(catalog,r)}</label>)}</div>
		<small>检索命题和可阅读文本的全文。PDF、图片等附件按文件名和路径查找。</small>
	</div>
	{hits.map(h=><section className="panel block" key={h.root}><h3>{project_name(catalog,h.root)}</h3>
		<p>{h.error||"已显示 "+h.results.length+" 条线索 · "+h.count.toLocaleString()+" 份材料"}</p>
		{!!h.errors.length&&<details><summary>{h.errors.length} 处读取失败</summary>{h.errors.map(e=><p key={e}>{e}</p>)}</details>}
		{h.results.map(r=>r.title&&h.root===api.root?<div key={r.path} className="asset hit"><div>
			<Proposition id={r.path.slice(1)}>{r.title}</Proposition><small>{r.snippet}</small></div></div>:<button key={r.path} className="asset hit" onClick={()=>jump(h.root,r.path,r.offset)}><div>
			<strong>{r.title||r.path+(r.line?" · 第 "+r.line+" 行":" · 文件名")}</strong><small>{r.snippet}</small></div><ChevronRight/></button>)}
		{h.more&&<button className="action" disabled={busy} onClick={async()=>{setBusy(true);await fetchPage(h.root,h.query,h.results.length);setBusy(false)}}>显示更多</button>}
	</section>)}</>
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
		<label>绑定原文（可选，最多 12 份）<select value="" disabled={files.length>=12} onChange={e=>choose([...files,e.target.value])}><option value="" disabled>选择项目文件</option>
		{api.data.files.filter(f=>!instructions(f.path)&&f.size<=2000000&&/\.(tex|md|lean|txt|tsv|csv)$/i.test(f.path)&&!files.includes(f.path)).map(f=><option key={f.path}>{f.path}</option>)}</select></label>
		{files.map(f=><button type="button" className="chip" key={f} onClick={()=>choose(files.filter(n=>n!==f))}><Check/>{f} ×</button>)}
		{error&&<p className="alert">{error}</p>}
		<div className="bar"><small>基于交接版本 {base} · 保存为研究稿</small><button className="primary" disabled={busy}><NotebookPen/>保存交接</button></div>
		</form></Modal>
}
