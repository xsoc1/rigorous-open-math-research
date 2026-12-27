import {useEffect,useRef,useState} from "react"
import {Archive,ArrowLeft,CheckCircle2,ChevronDown,FolderSearch,HardDrive,LockKeyhole,RefreshCw,RotateCcw,Settings2,Trash2} from "lucide-react"
import {call,type Claim} from "./model"
import {Modal} from "./read"
import "./storage.css"

type Scope="folder"|"workspace"
type Status="archive"|"reclaim"|"protected"|"review"
type Action="tidy"|"restore"|"empty"|"recover"|"policy"|"deduplicate"
type Item={id:string,kind:string,title:string,path:string,size:number,project?:string,proof?:string,targets?:string[],count?:number,section?:string,
	claim?:string,owner?:string,uses?:string[],usedBy?:number,reason?:string,status:Status,phase?:string,updated?:string,stored?:number,allocated?:number,copyPath?:string}
type Body={operation:Action,scope:Scope,ids?:string[],automatic?:boolean}
type Scan={folder:string,workspace:string,items:Item[],history:Item[],total:number,skipped:number,warnings:string[],automatic:boolean,
	environments:{name:string,toolchain:string,sdk:string,library?:string,packages:number,platform:string}[]}
type Plan={body:Body,items:Item[],token:string,total:number}
type Outcome={status:string,remaining?:number,saved?:number,quarantined?:number,freeChange?:number,errors?:{title:string,reason:string}[],results:Item[]}
const labels={archive:"可归档",reclaim:"可隔离",protected:"受保护",review:"待辨认"}
const headings={tidy:"确认整理",empty:"永久清除缓存",recover:"恢复中断操作",restore:"恢复到原位置",policy:"确认归档方式",deduplicate:"删除重复的压缩副本"}
const pending=(item:Item)=>!["quarantined","archived","restored"].includes(item.phase||"")
const possible=(item:Item)=>item.status==="archive"||item.status==="reclaim"
const measure=(items:Item[])=>items.reduce((n,it)=>n+it.size,0)
function size(n:number)
{
	const units=["B","KiB","MiB","GiB","TiB"]
	let k=0
	while(n>=1024&&k<units.length-1){n/=1024;k++}
	return n.toLocaleString("zh-CN",{maximumFractionDigits:k>0?2:0})+" "+units[k]
}

function Breakdown({scan}:{scan:Scan})
{
	const groups=(Object.keys(labels) as Status[]).map(status=>({status,n:measure(scan.items.filter(it=>it.status===status))})).filter(g=>g.n)
	return <div className="space-summary">
		<div className="bar"><strong>{size(scan.total)}</strong><small>按文件大小统计 · 不含归档区</small></div>
		{!!scan.total&&<div className="space-rule">{groups.map(g=><i key={g.status} className={g.status} style={{flex:g.n/scan.total}}/>)}</div>}
		<div className="space-legend">{groups.map(g=><span key={g.status}><i className={g.status}/>{labels[g.status]} {size(g.n)}</span>)}</div>
	</div>
}

function Details({item,open}:{item:Item,open?:(path:string)=>void})
{
	return <details className="space-detail">
		<summary><ChevronDown/>位置{item.targets?.length?"与核验范围":""}</summary>
		{item.copyPath&&<p>还原位置</p>}
		<code>{item.path}</code>
		{item.copyPath&&<><p>{item.kind==="cache"?"隔离位置":"归档位置"}</p><code>{item.copyPath}</code></>}
		{item.project&&<p>来源项目　{item.project}</p>}
		{item.owner&&item.owner!==item.title&&<p>所属整稿　{item.owner}</p>}
		{item.proof&&<p>证明原件　{open?<button className="link" onClick={()=>open(item.proof!)}>查看本地证明</button>:item.proof}</p>}
		{!!item.uses?.length&&<p>被 {item.usedBy} 项成果引用　{item.uses.join("、")}{item.uses.length<(item.usedBy||0)?"…":""}</p>}
		{!!item.targets?.length&&<p>{item.targets.length} 项声明　{item.targets.join(" · ")}</p>}
	</details>
}

export function Storage({root,close,claims,open}:{root:string,close:()=>void,claims?:Claim[],open:(path:string)=>void})
{
	const [tab,setTab]=useState("files"),[scope,setScope]=useState<Scope>("workspace")
	const [scan,show]=useState<Scan>(),[ids,select]=useState<string[]>([])
	const [plan,preview]=useState<Plan>(),[error,fail]=useState(""),[busy,wait]=useState("")
	const [message,setMessage]=useState("")
	const view=useRef<HTMLDivElement>(null)
	const top=()=>view.current?.closest("dialog")?.scrollTo(0,0)
	const history=scan?.history||[],items=scan?.items||[]
	const proof=(it:Item)=>it.project===root&&claims?.some(c=>c.id===it.claim&&c.files.some(f=>f.path===it.proof&&f.role==="proof"&&f.state==="same"))?open:undefined
	const chosen=items.filter(it=>ids.includes(it.id)&&possible(it))
	async function read(where:Scope|"pick",preserve=false)
	{
		wait("正在分析目录和引用关系…");fail("")
		if(!preserve)setMessage("")
		try{
			const next=await call<Scan|null>(root,"storage",{storage:{operation:"scan",scope:where}})
			if(!next)return
			show(next);setScope(where==="pick"?"folder":where)
			select(next.items.filter(possible).slice(0,100).map(it=>it.id))
			preview(undefined);top()
		}catch(e){fail(String(e))}
		finally{wait("")}
	}
	useEffect(()=>{read("workspace")},[root])
	async function prepare(action:Action,it?:Item)
	{
		wait("核对本次选择的原件与版本…");fail("");setMessage("");top()
		const body:Body={operation:action,scope:action==="tidy"?scope:"workspace"}
		if(action==="policy")body.automatic=!scan?.automatic
		else body.ids=it?[it.id]:chosen.map(t=>t.id)
		try{
			const result=await call<Plan>(root,"storage",{storage:body})
			preview({...result,body})
		}catch(e){fail(String(e))}
		finally{wait("")}
	}
	async function apply()
	{
		if(!plan)return
		const action=plan.body.operation
		wait(action==="tidy"?"打包并核对原件，校验通过后才释放空间…":"正在处理已确认的操作…")
		fail("");top()
		try{
			const result=await call<Outcome>(root,"storage",{storage:plan.body,confirm:plan.token})
			let text=action==="policy"?(plan.body.automatic?"已开启自动归档。":"已关闭自动归档。"):
				action==="deduplicate"?"已复核原件并删除对应的压缩副本。":action==="empty"?"已清除已选的隔离缓存。":
				action==="restore"?"已按原路径恢复。请用原验证环境复查。":
				action==="recover"?"已处理上次中断的操作。":"已整理 "+result.results.length+" 项。"
			if(result.saved)text+=" 文件净减少 "+size(result.saved)+"。"
			if(result.saved&&result.freeChange!==undefined)text+=" 所在卷可用空间变化 "+(result.freeChange<0?"−":"+")+size(Math.abs(result.freeChange))+"。"
			if(result.quarantined)text+=" 缓存已隔离，清空后才会释放空间。"
			const done=result.results.length
			const errors=result.errors||[]
			const complete=result.status==="completed"&&!errors.length&&(action==="policy"||done===plan.items.length)
			setMessage(complete?text:"");preview(undefined)
			if(done&&action==="tidy")setTab("archive")
			await read(done&&action==="tidy"&&scope==="folder"?"workspace":scope,true)
			if(!complete){
				const pending=Math.max(0,(result.remaining??plan.items.length-done)-errors.length)
				fail("已完成 "+done+" 项，失败 "+errors.length+" 项，未处理 "+pending+" 项。"+
					errors.map(x=>x.title+"："+x.reason).join("；"))
			}
		}catch(e){fail(String(e));preview(undefined)}
		finally{wait("")}
	}
	const change=(k:string)=>{setTab(k);setMessage("");fail("");top()}
	return <Modal title="存储管理" wide locked={!!busy} close={close}>
		<div ref={view} className="storage-panel">
			{error&&<p className="alert" role="alert">{error}</p>}
			{message&&<p className="space-success" role="status"><CheckCircle2/>{message}</p>}
			{busy?<p role="status" className="space-busy"><RefreshCw className="spin"/>{busy}</p>:plan?<div>
				<button className="link" onClick={()=>preview(undefined)}><ArrowLeft/>返回选择</button>
				<h3>{headings[plan.body.operation]}</h3>
				{plan.body.operation==="policy"?<p>{plan.body.automatic?
					"仅对新建的自管批次，在整篇通过独审并登记后自动压缩，逐件校验后释放原目录。旧目录仍须手动确认。":"关闭后保留新批次的原目录，随时可手动归档。"}
				</p>:<>
					<p>{plan.items.length} 项，{plan.body.operation==="deduplicate"?"压缩副本 "+size(plan.items[0].stored||0):
						plan.items.every(i=>i.allocated!==undefined)?"磁盘占用 "+size(plan.items.reduce((n,i)=>n+(i.allocated||0),0)):"原件 "+size(plan.total)}。{{
						tidy:"归档经逐件比对后才替换核验目录。检索缓存先隔离，可撤销。",restore:"恢复需要原路径空闲，不覆盖新文件。恢复文件不等于重新通过核验。",
						deduplicate:"原件已恢复。再次逐件核对后，仅删除对应的压缩副本。此步不能撤销。",
						empty:"只删除已选的隔离缓存。此步不能撤销，下次检索将重建索引。",recover:"优先还原现场。保留有冲突的文件，不覆盖现有内容。"
					}[plan.body.operation]}</p>
					{plan.items.map(it=><div key={it.id} className="space-confirm"><strong>{it.title}</strong> <small>{it.count?it.count+" 项声明 · ":""}{size(it.size)}</small><code>{it.path}</code></div>)}
				</>}
				<div className="space-foot"><button className="outline" onClick={()=>preview(undefined)}>取消</button>
					<button className={"primary"+(["empty","deduplicate"].includes(plan.body.operation)?" danger":"")} onClick={apply}>{headings[plan.body.operation]}</button></div>
			</div>:<>
				<div className="space-tabs">{[["files","空间占用"],["archive","归档与恢复"],["settings","共享与策略"]].map(([k,t])=>
					<button key={k} aria-pressed={tab===k} onClick={()=>change(k)}>{t}{k==="archive"&&!!history.length?" · "+history.length:""}</button>)}
					<button title="重新分析" aria-label="重新分析" onClick={()=>read(scope)}><RefreshCw/></button></div>
				{tab==="files"&&<>
					<div className="space-choose"><div><strong>{scope==="folder"?"所选目录":"工作区核验记录与索引"}</strong>
						<code>{scan?.folder}</code></div>
						{scope==="folder"&&<button className="link" onClick={()=>read("workspace")}>回到工作区</button>}
						<button className="outline" onClick={()=>read("pick")}><FolderSearch/>分析旧目录</button></div>
					{scan&&<Breakdown scan={scan}/>}
					{scan?.warnings.map((msg,i)=><p key={i} className="alert">{msg}</p>)}
					{scan&&scan.skipped>0&&<small>跳过 {scan.skipped} 个链接、其它卷或受保护的目录。</small>}
					{!items.length&&<p>这里还没有核验记录。选择旧核验目录或其上级目录即可分析。</p>}
					{items.map(it=><div className="space-row" key={it.id+":"+it.path}>
						{possible(it)?<input type="checkbox" aria-label={"选择 "+it.title} checked={ids.includes(it.id)}
							onChange={()=>select(ids.includes(it.id)?ids.filter(i=>i!==it.id):[...ids,it.id])}/>:<LockKeyhole/>}
						<div><strong>{it.title}</strong>{!!it.count&&<small>　{it.count} 项声明</small>}<p>{it.reason}</p><Details item={it} open={proof(it)}/></div>
						<div className="space-value"><b>{size(it.size)}</b><small>{labels[it.status]}</small></div>
					</div>)}
					<div className="space-foot"><span>已选 {chosen.length} 项 · {size(measure(chosen))}</span>
						<button className="primary" disabled={!chosen.length||chosen.length>100} onClick={()=>prepare("tidy")}><Archive/>{chosen.length>100?"每次至多 100 项":"预览整理"}</button></div>
				</>}
				{tab==="archive"&&<>
					{!history.length&&<p>没有待恢复的记录。完成归档或隔离后，可在此还原。</p>}
					{history.map(it=><div className="space-row" key={it.id}>
						<Archive/><div><strong>{it.title}</strong>
							<p>{pending(it)?"操作中断":it.phase==="quarantined"?"缓存已隔离":it.phase==="restored"?"原件已恢复 · 保留压缩副本":"已归档"} · {size(it.size)}{it.stored?" → "+size(it.stored):""} · {it.updated?.slice(0,10)}</p>
							<Details item={it} open={proof(it)}/></div>
						<div className="space-actions">
							{it.phase==="restored"?<button className="link" onClick={()=>prepare("deduplicate",it)}>核对重复副本</button>:
							<button className="outline" onClick={()=>prepare(pending(it)?"recover":"restore",it)}><RotateCcw/>{pending(it)?"处理中断":"恢复"}</button>}
							{it.phase==="quarantined"&&<button className="link danger" onClick={()=>prepare("empty",it)}><Trash2/>清空此缓存</button>}
						</div>
					</div>)}
				</>}
				{tab==="settings"&&scan&&<>
					<div className="space-row"><Settings2/><div><strong>自动归档自管批次</strong><p>仅处理开启后新建、完成独审并登记的自管批次。运行中、待退修及仍被引用的记录保留。</p></div>
						<button role="switch" aria-checked={scan.automatic} className="outline" onClick={()=>prepare("policy")}>{scan.automatic?"已开启":"已关闭"}</button></div>
					<h3>共享 Lean 环境</h3>
					{!scan.environments.length&&<p>暂无共享环境。可通过本机命令行登记可信工具链和已编译的依赖。各项目的编译输出始终分开。</p>}
					{scan.environments.map(x=><div className="space-row" key={x.name}><HardDrive/><div><strong>{x.name}</strong>
						<p>{x.toolchain} · {x.platform} · {x.packages} 个共享库目录</p><code>{x.sdk}</code>{x.library&&<code>{x.library}</code>}</div></div>)}
				</>}
			</>}
		</div>
	</Modal>
}
