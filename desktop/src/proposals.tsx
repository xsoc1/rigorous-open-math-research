import {useEffect,useState} from "react"
import {ArrowUpRight,Check,CircleDashed,GitBranch,Plus,Send} from "lucide-react"
import {Actions,Assembly,call,Claim,Route,RouteCredit} from "./model"
import {Markdown,Modal} from "./read"
import {Proposition} from "./links"
import "./proposals.css"

type GitCredit={commit?:string,author?:string,at?:string,url?:string}
export type Invitation=(title:string,body:string)=>void
const states:Record<string,string>={proposed:"已提出",adopted:"已采纳",parked:"已搁置",replaced:"已取代"}
const short=(at?:string)=>at?.slice(0,10)
function tag(p:RouteCredit){return p.stale?"条件已变，待重评":p.caption}

export function Attribution({api,row}:{api:Actions,row:Claim})
{
	const [git,read]=useState<GitCredit>()
	const p=row.proposal!
	useEffect(()=>{
		let active=true
		read(undefined)
		if(api.data.git)call<GitCredit>(api.root,"route-origin",{claim:row.id}).then(r=>{if(active)read(r)}).catch(()=>{if(active)read({})})
		return ()=>{active=false}
	},[api.root,row.id,p.revision,api.data.git])
	const link=p.url||git?.url
	return <div className="idea-byline">
		<span className={"idea-state "+p.state}>{tag(p)}</span>
		{p.by?<span>提出者 · {p.by}</span>:git?.author?<span>提交者 · {git.author}</span>:null}
		{(git?.at||p.at)&&<span>{git?.at?"首次提交":"登记"} · {short(git?.at||p.at)}</span>}
		{link&&<button className="link" onClick={()=>call(api.root,"source-url",{url:link}).catch(e=>api.notify(String(e)))}>
			{link.includes("/pull/")?"原始 PR":link.includes("/issues/")?"讨论":"原始提交"}<ArrowUpRight/></button>}
	</div>
}

function ProposalForm({api,done,close}:{api:Actions,done:(id:string)=>void,close:()=>void})
{
	const rows=api.data.claims.filter(r=>!r.proposal&&!["handoff","map","withdrawn"].includes(r.kind)&&r.text.trim())
	const [goal,pick]=useState(rows.find(r=>r.id==="Q1")?.id||rows.find(r=>r.kind==="question")?.id||"")
	const [ask,query]=useState(""),[conditions,setConditions]=useState<string[]>([])
	const [busy,wait]=useState(false),[error,fail]=useState("")
	const available=rows.filter(r=>r.id!==goal&&!conditions.includes(r.id)&&
		(api.data.reading[r.id]?.title+" "+r.text).toLowerCase().includes(ask.trim().toLowerCase()))
	return <Modal wide title="提出一条研究路线" close={close} locked={busy}>
		<form className="idea-form" onSubmit={async e=>{
			e.preventDefault()
			const f=new FormData(e.currentTarget),get=(k:string)=>String(f.get(k)||"").trim()
			const claim="plan-"+crypto.getRandomValues(new Uint32Array(2)).join("-")
			const questions=get("new").split("\n").map(s=>s.trim()).filter(Boolean).map((text,i)=>({
				id:claim+"-q"+(i+1),title:text.length>70?text.slice(0,69)+"…":text,text}))
			if(!conditions.length&&!questions.length){fail("请写下至少一个待证条件，或选择已有命题。");return}
			const proposal={title:get("title"),idea:get("idea"),by:get("by")||undefined,url:get("url")||undefined,questions}
			const route={goal,conditions:[...conditions,...questions.map(q=>q.id)],test:get("test")}
			wait(true);fail("")
			try{
				await call(api.root,"route-update",{map:{claim,proposal,route}})
				await api.refresh();done(claim)
			}catch(err){fail(String(err))}finally{wait(false)}
		}}>
			<div className="idea-fields">
				<div className="idea-pair"><label>目标问题<select required title={api.data.reading[goal]?.title} value={goal} onChange={e=>{pick(e.target.value);setConditions(conditions.filter(k=>k!==e.target.value))}}>
					<option value="">选择已有问题或命题</option>
					{rows.map(r=><option value={r.id} key={r.id}>{api.data.reading[r.id]?.title||r.title}</option>)}
				</select></label>
				<label>路线题名<input name="title" required maxLength={140} placeholder="用什么方法，解决什么问题？"/></label></div>
				<label>核心思路<textarea name="idea" required maxLength={12000} placeholder="解释关键一步为什么可能奏效。可以使用数学公式。"/></label>
				<label>所需条件<textarea name="new" placeholder="一行一个完整陈述。这些条件需要同时成立。"/></label>
				{conditions.map(k=><button type="button" key={k} className="link" onClick={()=>setConditions(conditions.filter(c=>c!==k))}>
					<Check/>{api.data.reading[k]?.title||k} · 移除</button>)}
				<details><summary>从项目中选择已有条件</summary>
					<input aria-label="查找已有条件" type="search" value={ask} placeholder="按题名或陈述查找" onChange={e=>query(e.target.value)}/>
					<div className="idea-options">{available.slice(0,30).map(r=><button key={r.id} type="button" onClick={()=>setConditions([...conditions,r.id])}>
						<Plus/>{api.data.reading[r.id]?.title||r.title}</button>)}</div>
				</details>
				<label>首个检验点<input name="test" maxLength={1000} required placeholder="先试哪个情形？什么现象会否定这一步？"/></label>
				<div className="idea-pair"><label>提出者（可选）<input name="by" maxLength={120} placeholder="个人或团队署名"/></label>
					<label>讨论来源（可选）<input name="url" type="url" placeholder="GitHub PR 或议题链接"/></label></div>
				{error&&<div className="alert" role="alert">{error}</div>}
			</div>
			<div className="bar"><small>只保存到当前项目。共享时提交工作分支的 PR。</small><button className="primary" disabled={busy}>保存提案</button></div>
		</form>
	</Modal>
}

export function ProposalControls({api,row,reviewer}:{api:Actions,row:Claim,reviewer?:string})
{
	const p=row.proposal!
	const [mode,edit]=useState(""),[error,fail]=useState(""),[busy,wait]=useState(false)
	const route=api.data.research?.routes?.find(r=>r.via===row.id)
	const alternatives=api.data.research?.routes?.filter(r=>r.goal===route?.goal&&r.via!==row.id)||[]
	const papers=api.data.claims.filter(r=>["lemma","result","method","counterexample"].includes(r.kind)&&
		!p.uses.some(c=>c.id===r.id))
	const name=(k:string)=>api.data.reading[k]?.title||k
	const item=(k:string)=><Proposition id={k}>{name(k)}</Proposition>
	const ending=p.decisions?.at(-1)
	function action(k:string){fail("");edit(mode===k?"":k)}
	return <div className="idea-controls">
		{ending&&!p.stale&&<p>{ending.reason} {ending.replacement&&item(ending.replacement)}</p>}
		{p.uses.length>0&&<div className="idea-used"><strong>后续引用</strong>
			{p.uses.map(c=><div key={c.id}>{item(c.id)}{c.historical&&<small>引用较早版本</small>}</div>)}</div>}
		<div className="bar">
			{(p.state!=="adopted"||p.stale)&&<button className="outline" onClick={()=>action("adopted")}>采纳</button>}
			{p.state!=="parked"&&<button className="link" onClick={()=>action("parked")}>搁置</button>}
			{alternatives.length>0&&<button className="link" onClick={()=>action("replaced")}>指定替代路线</button>}
			{papers.length>0&&<button className="link" onClick={()=>action("use")}>登记引用</button>}
			{!!p.decisions?.length&&<button className="link" onClick={()=>action("history")}>处理记录</button>}
		</div>
		{mode==="history"?<div className="idea-log">{p.decisions?.map((e,i)=><p key={i}>
			<small>{short(e.at)} · {states[e.state]}{e.by?" · "+e.by:""}{e.version!==p.version?" · 旧版":""}</small>
			{e.reason} {e.replacement&&item(e.replacement)}</p>)}</div>:
		mode&&<form key={mode} className="idea-form" onSubmit={async e=>{
			e.preventDefault()
			const f=new FormData(e.currentTarget)
			const map=mode==="use"?{claim:f.get("paper"),credit:row.id,revision:p.revision}:{claim:row.id,revision:p.revision,decision:{
				state:mode,reason:f.get("reason"),by:reviewer||undefined,replacement:f.get("replacement")||undefined}}
			wait(true);fail("")
			try{await call(api.root,"route-update",{map});await api.refresh();edit("");api.notify("已保存到本地项目")}
			catch(err){fail(String(err))}finally{wait(false)}
		}}>
			{mode==="use"?<label>使用这条思路的成果<select name="paper" required defaultValue="">
				<option value="">选择实际使用者</option>{papers.map(r=><option key={r.id} value={r.id}>{name(r.id)}</option>)}
			</select></label>:<>
				{mode==="replaced"&&<label>替代路线<select name="replacement" required>
					{alternatives.map(r=><option key={r.via} value={r.via}>{name(r.via)}</option>)}</select></label>}
				<label>处理理由<input required name="reason" maxLength={1000} placeholder="说明这次判断的依据"/></label></>}
			{error&&<div role="alert" className="alert">{error}</div>}
			<div className="bar"><small>仅更新本地记录。合入项目请提交 PR，证明等级不变。</small>
				<button className="outline" type="button" onClick={()=>edit("")}>取消</button>
				<button disabled={busy} className="primary">{mode==="use"?"确认引用":"保存决定"}</button></div>
		</form>}
	</div>
}

export function Proposals({api,invite,reviewer}:{api:Actions,invite?:Invitation,reviewer?:string})
{
	const [add,show]=useState(false),[filter,choose]=useState(""),[id,pick]=useState(""),[search,query]=useState("")
	const rows=api.data.claims
	const index=new Map(rows.map(r=>[r.id,r]))
	const name=(key:string)=>api.data.reading[key]?.title||key
	const routes=api.data.research?.routes?.filter(r=>r.proposed&&index.get(r.via)?.proposal)||[]
	const available=routes.filter(r=>{
		const a=index.get(r.via)!,p=a.proposal!
		return (!filter||(filter==="used"?p.uses.length>0:p.state===filter))&&
			[name(r.via),name(r.goal),a.text,p.by].join(" ").toLowerCase().includes(search.trim().toLowerCase())
	})
	const current=available.find(r=>r.via===id)||available[0]
	const row=current&&index.get(current.via)
	const link=(key:string)=><Proposition id={key}>{name(key)}</Proposition>
	const ask=(r:Route,k:string)=>{
		const title="协作："+name(k)
		const body=["## 待核对的条件",index.get(k)?.text,"## 所属问题",name(r.goal),"## 提案",name(r.via),
			r.test||"", "请在此讨论或认领这一步，提交证明、反例或未闭合的具体环节。"].filter(Boolean).join("\n\n")
		if(invite)invite(title,body.replace(/@/g,"＠"))
		else navigator.clipboard.writeText(body).then(()=>api.notify("已复制条件和检验点")).catch(e=>api.notify(String(e)))
	}
	return <>
		<div className="idea-toolbar">
			<input aria-label="查找路线提案" type="search" value={search} onChange={e=>query(e.target.value)} placeholder="查找路线、目标或提出者"/>
			<select aria-label="按采纳状态筛选" value={filter} onChange={e=>choose(e.target.value)}>
				<option value="">全部状态</option>{Object.entries(states).map(([k,v])=><option key={k} value={k}>{v}</option>)}<option value="used">已有引用</option>
			</select>
			<button className="primary" disabled={api.data.mode!=="claims"} onClick={()=>show(true)}><Plus/>提出路线</button>
		</div>
		{current&&row?<div className="idea-reader">
			<nav aria-label="路线提案">{available.map(r=><button key={r.via} aria-pressed={r===current} className="idea-select" onClick={()=>pick(r.via)}>
				<b>{name(r.via)}</b><small>{tag(index.get(r.via)!.proposal!)} · {name(r.goal)}</small></button>)}</nav>
			<article key={row.id}>
				<div className="idea-for"><GitBranch/>{link(current.goal)}</div>
				<h2>{name(row.id)}</h2>
				<Attribution api={api} row={row}/>
				<Markdown text={row.text}/>
				<h3>需要同时满足的条件</h3>
				{current.conditions.map(k=><div className="idea-condition" key={k}>
					<div className="bar">{link(k)}<button className="link" onClick={()=>ask(current,k)}><Send/>{invite?"邀请协作":"复制条件"}</button></div>
					{index.get(k)?.text!==name(k)&&<Markdown text={index.get(k)?.text||""}/>}
					<small className={current.objections[k]||current.signalsByTarget?.[k]?"idea-objection":""}>{current.objections[k]?"本版条件已有严格反例":current.signalsByTarget?.[k]?"反例指向待核":
						index.get(k)?.check?.tierLabel||"尚未核验"}</small>
				</div>)}
				<h3>{current.example?"适用实例":"首个检验点"}</h3>
				{current.example?link(current.example):<Markdown text={current.test||""}/>}
				<ProposalControls api={api} row={row} reviewer={reviewer}/>
			</article>
		</div>:<p className="muted">{routes.length?"没有符合条件的提案。":"选一个问题，写明思路、需要的条件和第一项检验。想法可以先提交，再由其他人继续论证。"}</p>}
		{add&&<ProposalForm api={api} close={()=>show(false)} done={k=>{pick(k);show(false);query("");choose("");api.notify("已登记本地提案")}}/>}
	</>
}

const assemblyLabel:Record<Assembly["state"],string>={
	ready:"可组装",prepared:"已准备",draft:"已有草稿",sealed:"已整篇核验",blocked:"需核对",
}

export function AssemblyLine({api,item}:{api:Actions,item:Assembly})
{
	const [busy,wait]=useState(false),[error,fail]=useState("")
	const [written,remember]=useState(false)
	const title=(k:string)=>api.data.reading[k]?.title||k
	const route=api.data.claims.find(c=>c.id===item.goal)?.assembly?.via
	const blocked=item.state==="blocked"
	const saved=item.state==="prepared"||written&&item.state==="ready"
	const completed=item.state==="draft"||item.state==="sealed"
	const note=saved?"候选已准备，待核验":completed?assemblyLabel[item.state]:
		blocked?"暂不能组装":item.relative.length?"可准备相对证明":"可组装"
	async function prepare(){
		wait(true);fail("")
		try{
			const result=await call<{state:string}>(api.root,"assembly-prepare",{claim:item.goal,version:item.version})
			remember(result.state==="prepared");await api.refresh()
		}catch(e){fail(String(e))}finally{wait(false)}
	}
	return <div className="assembly">
		<div className="bar"><strong>{note}</strong>
			{completed&&<Proposition id={item.result}>{title(item.result)}</Proposition>}
			{!completed&&!blocked&&!saved&&<button className="primary" disabled={busy} onClick={prepare}>{busy?"正在准备…":"准备组装证明"}</button>}
		</div>
		{item.inputs.map(k=><div className="assembly-row" key={k}><Check/>{k===route&&<small>所选归约</small>}<Proposition id={k}>{title(k)}</Proposition></div>)}
		{item.missing.map(m=><div className="assembly-row missing" key={m.id}><CircleDashed/>
			{api.data.reading[m.id]?<Proposition id={m.id}>{title(m.id)}</Proposition>:title(m.id)}
			<span>{m.reason}</span></div>)}
		{!!item.relative.length&&<p>须复核外部公理：{item.relative.join("、")}</p>}
		{saved&&<small>已保存到本机，接续研究时可核验。通过独审并封装后才计入成果。</small>}
		{item.state==="draft"&&<small>本次只登记了证明稿。请在交付核对中查看独审和封装进度。</small>}
		{error&&<p className="alert">{error}</p>}
	</div>
}

export function AssemblyQueue({api}:{api:Actions})
{
	const plans=api.data.research?.assemblies
	if(!plans?.length)return null
	return <section className="assembly-list"><h3>证明组装</h3>{plans.map(p=>
		<details key={p.version} className="paper-row" open={p.state==="ready"||p.state==="prepared"}>
			<summary>{api.data.reading[p.goal]?.title||p.goal}<span> · {assemblyLabel[p.state]}</span></summary>
			<AssemblyLine key={p.version} api={api} item={p}/>
		</details>)}</section>
}
