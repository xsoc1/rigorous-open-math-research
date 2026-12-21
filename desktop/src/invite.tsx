import {useEffect,useRef,useState} from "react"
import {ArrowUpRight,Check,Github,Send} from "lucide-react"
import {Actions,call} from "./model"
import {Markdown} from "./read"
import type {Config} from "./board"
import "./invite.css"

type Target={number:number,head:string,base:string,repo?:string,draft?:boolean}
type People=Record<string,string>
type Preview={users:People,pending:string[],config:Config,plan?:{title:string,body:string,head:string}}
type Receipt={discussion?:boolean,reviewers?:string[],url:string,warning?:string,number:number}
type Props={api:Actions,selected:string[],goal:string,pr?:Target|null,packet?:string,config?:Config,
	disabled:boolean,lock:(busy:boolean)=>void,refresh?:()=>void}

export function Invite(props:Props)
{
	// A different issue, proof selection or commit must not inherit the previous confirmation.
	const {api,selected,goal,pr,packet,config}=props
	return <Invitation key={JSON.stringify([api.root,config,pr,selected,goal,packet])} {...props}/>
}

function Invitation({api,selected,goal,pr,packet,config,disabled,lock,refresh}:Props)
{
	const [preview,setPreview]=useState<Preview>(),[waiting,wait]=useState(false),[people,setPeople]=useState<People>({})
	const [error,fail]=useState(""),[sent,done]=useState<Receipt>(),[connect,missing]=useState(false)
	const draft=!!pr?.draft
	const body={selected,goal,packet,draft,number:pr?.number||0,head:pr?.head,base:pr?.base}
	const names=Object.keys(people)
	const box=useRef<HTMLDivElement>(null)
	useEffect(()=>{if(preview)box.current?.scrollIntoView({block:"nearest"})},[preview])
	async function prepare()
	{
		wait(true);fail("");missing(false);setPeople({})
		try{
			const target=config||(await call<{config:Config|null}>(api.root,"board-status")).config
			if(!target){missing(true);return}
			if(pr?.repo&&pr.repo!==target.repo)throw Error("PR 不属于本项目绑定的 GitHub 仓库。")
			setPreview(await call<Preview>(api.root,"board-invite-preview",{...body,config:target}))
		}catch(e){fail(String(e))}finally{wait(false)}
	}
	async function send()
	{
		if(!preview?.plan||!names.length||waiting)return
		wait(true);lock(true);fail("")
		try{
			const result=await call<Receipt>(api.root,"board-invite-send",{...body,config:preview.config,users:people,confirmed:preview.plan})
			done(result);refresh?.()
		}catch(e){setPreview(undefined);fail(String(e))}finally{lock(false);wait(false)}
	}
	function toggle(name:string)
	{
		const next={...people}
		if(Object.hasOwn(next,name))delete next[name]
		else next[name]=preview!.users[name]
		setPeople(next)
	}
	if(sent)return <div className="invite-receipt" role="status">
		{sent.warning?<span className="alert">{sent.warning}</span>:<span><Check/> 已向 {sent.reviewers!.map(n=>"@"+n).join("、")} {sent.discussion?"发出草稿协审留言":"请求审阅"}</span>}
		<button className="link" onClick={()=>call(api.root,"source-url",{url:sent.url}).catch(e=>api.notify(String(e)))}>
			查看{pr?" PR":"议题"} #{sent.number}<ArrowUpRight/></button>
	</div>
	return <div ref={box} className="invitation">
		{!preview?<div className="invite-line">
			<button className="primary" disabled={disabled||waiting} onClick={prepare}><Github/>{waiting?"正在核对版本和协作者…":draft?"邀请合作者协审":"通过 GitHub 送审"}</button>
			{connect?<button className="link" onClick={()=>api.go("board")}>连接项目仓库</button>:
				<small>{draft?"只在草稿下留言，不请求合并批准":pr?"请合作者审阅这版 PR":"指派审阅议题，只发送已同步的原文链接"}</small>}
		</div>:<>
			<div className="invite-line"><strong><Github/> {draft?"邀请协审草稿 #"+pr!.number:pr?"邀请审阅 PR #"+pr.number:"新建并指派审阅议题"}</strong>
				<button className="link" disabled={waiting} onClick={()=>setPreview(undefined)}>取消</button></div>
			<small>{preview.config.repo} · {preview.config.visibility==="private"?"私有":preview.config.visibility==="public"?"公开":"内部"}
				{preview.plan&&" · "+preview.plan.head.slice(0,10)} · 由 @{preview.config.account} 发送</small>
			{!!preview.pending.length&&<small>已邀请：{preview.pending.join("、")}</small>}
			{preview.plan?<><fieldset disabled={disabled||waiting}>
				<legend>选择合作者</legend>
				{Object.keys(preview.users).sort().map(n=><label key={n} className="invite-person">
					<input type="checkbox" checked={Object.hasOwn(people,n)} onChange={()=>toggle(n)}
						disabled={names.length>=10&&!Object.hasOwn(people,n)}/>@{n}</label>)}
			</fieldset>
			<details><summary>查看送审内容</summary><h4>{preview.plan.title}</h4><Markdown text={(draft&&names.length?[...names].sort().map(n=>"@"+n).join(" ")+"\n\n":"")+preview.plan.body}/></details>
			<div className="invite-line"><button className="primary" onClick={send} disabled={disabled||waiting||!names.length}><Send/>
				{waiting?"正在发送…":names.length===1?"发送给 @"+names[0]:names.length?"发送给 "+names.length+" 位合作者":"发送审阅请求"}</button>
				<small>{draft?"在草稿下提及所选合作者，仅请求安排独审":pr?"在 PR 下发布说明并请求审阅":"在仓库中创建议题并指派给所选账号"}</small></div>
			</>:<p>没有其他可邀请的合作者。{pr?"已排除自己、PR 作者和已收到请求的账号。":"请先在 GitHub 为合作者开通仓库权限。"}</p>}
		</>}
		{error&&<p role="alert" className="alert">{error}</p>}
	</div>
}
