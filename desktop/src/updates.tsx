import {useEffect,useState} from "react"
import {Channel,invoke} from "@tauri-apps/api/core"
import {ArrowDownToLine,ArrowUpRight,CheckCircle2,GitBranch,RefreshCw,RotateCw} from "lucide-react"
import {version as current} from "../package.json"
import {Actions,call} from "./model"
import type {Config} from "./board"
import {Modal} from "./read"
import "./updates.css"

type Release = {version:string,date:string,notes:string,download:string,size:number,portable:boolean,pin:object|null}
type Progress = {stage:"confirm"|"verify"|"restart"}|{stage:"download",bytes:number}
const mib=(bytes:number)=>(bytes/1048576).toFixed(1)
const releases="https://github.com/xsoc1/rigorous-open-math-research/releases"
function difference(version:string)
{
	const local=current.split(".").map(Number)
	return version.split(".").map((v,i)=>Number(v)-local[i]).find(n=>n!==0)||0
}

export function AppUpdate({root,close}:{root:string,close:()=>void})
{
	const [data,show]=useState<Release>(),[error,fail]=useState(""),[tick,retry]=useState(0)
	const [progress,report]=useState<Progress>()
	useEffect(()=>{
		let active=true
		call<Release>(root,"app-update").then(r=>{if(active)show(r)}).catch(e=>{if(active)fail(String(e))})
		return ()=>{active=false}
	},[tick,root])
	const delta=data?difference(data.version):0
	const automatic=delta>0&&data?.portable&&!!data.pin
	const open=(url:string)=>call(root,"source-url",{url}).catch(e=>fail(String(e)))
	async function install()
	{
		if(!automatic||progress)return
		report({stage:"confirm"})
		try{
			const channel=new Channel<Progress>(report)
			await invoke("install_update",{confirmed:data.pin,progress:channel})
		}catch(e){report(undefined);fail(String(e))}
	}
	return <Modal title="MathDesk 更新" close={close} locked={!!progress}>
		<div className="update-pane">
			<p>当前版本 {current}　·　Windows x64</p>
			{!data&&!error&&<p role="status"><RefreshCw className="spin"/>正在检查官方发布…</p>}
			{data&&<>
				<h3>{delta>0?"可更新至 "+data.version:delta===0?"已是最新正式版":"本机版本新于最新正式版"}</h3>
				<p>GitHub 正式版 {data.version}　·　{data.date}　·　{mib(data.size)} MiB</p>
				{automatic&&!progress&&!error&&<p>请先保存手头的内容。下载并校验通过后，MathDesk 将替换原程序、退出托盘并重新打开。工作区、个人规范和项目会保留。</p>}
				{delta>0&&!automatic&&<p>{!data.portable?"当前不是从可更新的单文件版启动。":"发布信息缺少可核对的文件标识或 SHA-256，不能自动安装。"}请手动下载，从托盘完全退出后替换原 EXE。</p>}
				{progress&&<div role="status" className="install-status">
					<p><RefreshCw className="spin"/>{progress.stage==="download"?
						"正在下载　"+mib(progress.bytes)+" / "+mib(data.size)+" MiB":
						{confirm:"正在核对官方版本和安装包…",verify:"正在核对 SHA-256 和程序版本…",restart:"已完成替换，正在退出并重启…"}[progress.stage]}</p>
					{progress.stage==="download"&&<progress aria-label="下载进度" max={data.size} value={progress.bytes}/>}
				</div>}
			</>}
			{error&&<p role="alert" className="alert">{error}</p>}
			{!progress&&<div className="inline">
				{automatic&&!error&&<button className="primary" onClick={install}><RotateCw/>更新并重启</button>}
				{error&&<button className="outline" onClick={()=>{fail("");show(undefined);retry(n=>n+1)}}>重新检查</button>}
				{data&&delta>0&&<button className={automatic?"link":"outline"} onClick={()=>open(data.download)}><ArrowDownToLine/>手动下载 EXE</button>}
				<button className="link" onClick={()=>open(data?.notes||releases)}>{data?"查看发布说明":"前往 GitHub 发布页"}<ArrowUpRight/></button>
			</div>}
		</div>
	</Modal>
}

export function BuildLabel({open}:{open:()=>void})
{
	return <button className="app-version" title="检查 MathDesk 更新" onClick={open}>{current} · 检查更新</button>
}

type Plan={allowed:boolean,message:string,remote:string,head:string,branch:string}
export function Upstream({api,config,refresh}:{api:Actions,config:Config,refresh:()=>void})
{
	const [checking,check]=useState(false),[writing,write]=useState(false),[plan,set]=useState<Plan>(),[error,fail]=useState("")
	const [open,display]=useState(false)
	async function inspect(){
		display(true);check(true);fail("");set(undefined)
		try{set(await call<Plan>(api.root,"board-upstream",{config}))}
		catch(e){fail(String(e))}finally{check(false)}
	}
	async function apply(){
		write(true);fail("")
		try{
			const updated=await call<{head:string}>(api.root,"board-fast-forward",{config,confirmed:plan})
			display(false);refresh();void api.refresh()
			api.notify("本地已更新至 "+updated.head.slice(0,9))
		}catch(e){set(undefined);fail(String(e))}finally{write(false)}
	}
	return <>
		<button className="outline" disabled={checking||writing} onClick={inspect}><ArrowDownToLine/>检查上游</button>
		{open&&<Modal title="检查项目上游" close={()=>{if(!writing)display(false)}}>
			<div className="update-pane">
				<p><GitBranch/>{config.repo} · {config.base}</p>
				{checking&&<p role="status"><RefreshCw className="spin"/>正在核对上游与本地状态…</p>}
				{plan&&<>
					<h3>{plan.head===plan.remote&&<CheckCircle2/>}{plan.message}</h3>
					<dl className="revision-pair">
						<dt>本地</dt><dd>{plan.branch||"未检出分支"}　<code>{plan.head.slice(0,10)}</code></dd>
						<dt>上游</dt><dd>{config.base}　<code>{plan.remote.slice(0,10)}</code></dd>
					</dl>
					<p className="muted">{api.root}</p>
					{plan.allowed&&<p>把本地分支更新到上方版本，不上传本地文件。若检测到新改动，会停止更新。</p>}
				</>}
				{error&&<p role="alert" className="alert">{error}</p>}
				<div className="inline">
					{plan?.allowed&&<button className="primary" disabled={writing} onClick={apply}><ArrowDownToLine/>{writing?"正在更新…":"确认更新本地"}</button>}
					{error&&<button className="outline" disabled={writing} onClick={inspect}>重新检查</button>}
					<button className="link" disabled={writing} onClick={()=>display(false)}>{plan?.allowed?"取消":"关闭"}</button>
				</div>
			</div>
		</Modal>}
	</>
}
