import {useEffect,useState} from "react"
import {CheckCircle2,ChevronDown,ClipboardList,FileArchive,GitBranch,GitCompare,GitPullRequest,PackageCheck,Send,Upload} from "lucide-react"
import type {Config} from "./board"
import {ChapterEdits,type ChapterEdit,flow,Receive,title,useTransfer} from "./flow"
import {Actions,call,ReviewNote,Verification} from "./model"
import {Feedback} from "./feedback"
import {Proposition} from "./links"
import {Markdown} from "./read"

type Appendix={key:string,label:string,meaning?:string,owners:string[],options:string[],explicit:boolean,optional?:boolean,known?:string[],required?:string[]}
type Reference={path?:string,line?:number,target:string,reason:string,kind:string,include?:string}
type Group={advice?:Reference[],references?:Reference[],appendix?:Appendix[],includedIn?:string[],articles?:number,survey?:ChapterEdit[],verification?:Verification,id:string,title:string,state:string,claims?:string[],required?:string[],declarations:number,parts?:string[],
	external?:string[],reason?:string,blocked?:string[],local?:number,listed?:number,missing?:string[],successor?:string,
	migrations?:Record<string,string>,return?:ReviewNote,owner?:string[]}
type Joint={advice?:Reference[],appendix?:Appendix[],roots:string[],claims:string[],required:string[],survey?:ChapterEdit[],articles:number,external:string[]}
type Plan={base:string,joint?:Joint[],jointIssues?:{roots:string[],reason:string}[],handoffs?:{count?:number,topic?:string,actor?:string,warning?:string},groups:Group[],changed:number,registered:number,unlisted:string[],invalid:string[],conflicts:string[]}
type Fact={root:string,id?:string,statement:string,declaration:string,needs:string[],premisesChecked?:boolean,status:string,occupied:boolean,locators:Record<string,string>}
type Coverage={returnNote?:ReviewNote,entries:Fact[],offers:Fact[],main:string,blockers:string[],editorial:string[]}
type Change={id:string,title:string,tags:string[],action:string,downstream:string[],causes:string[],before?:string,after?:string}

const suggestions:Record<string,string>={display:"仅展示变化",compare:"对照修订前后的证明，按需复审",hold:"暂停复用，先核对异议或撤回",recheck:"重核受影响的目标和前提",inspect:"核对本次交付范围"}
const marks:Record<string,string>={listed:"已列目标",missing:"尚未登记",conflict:"目标清单冲突",covered:"有独立记录",check:"请核对版本"}
function Names({api,ids}:{api:Actions,ids:string[]}){
	return <>{ids.map((id,i)=><span key={id}>{i>0?"、":""}<Proposition id={id}>{title(api,id)}</Proposition></span>)}</>
}
function Part({api,paper,fact}:{api:Actions,paper:string,fact:Fact}){
	const [name,setName]=useState(""),[key,setKey]=useState(fact.occupied?"":fact.root)
	const t=useTransfer(api)
	return <details className="flow-part"><summary>将这条引理单独登记，便于引用</summary>
		<p>保留整稿原件及已核对范围。题名只用于阅读，不能替换原陈述。</p>
		<div className="flow-link"><input placeholder="引理短题名" aria-label="引理短题名" value={name} onChange={e=>setName(e.target.value)}/>
			<input placeholder="未用的登记编号" aria-label="分项登记编号" value={key} onChange={e=>setKey(e.target.value)}/></div>
		{fact.needs.length>0&&<p>已核对的前提：<Names api={api} ids={fact.needs}/></p>}
		<button className="outline" disabled={!name.trim()||!key.trim()||t.busy}
			onClick={()=>t.run({operation:"part",claims:[paper],root:fact.root,as:key.trim(),title:name.trim(),needs:fact.needs})}>预览登记</button>
		{t.dialog}
	</details>
}

function PriorReview({api,id}:{api:Actions,id:string}){
	const [report,show]=useState<Coverage>(),[error,fail]=useState("")
	useEffect(()=>{
		let live=true
		flow<Coverage>(api.root,{operation:"coverage",claims:[id]}).then(r=>{if(live&&r)show(r)}).catch(e=>{if(live)fail(String(e))})
		return ()=>{live=false}
	},[api.root,id,api.data])
	if(error)return <p className="alert">{error}</p>
	if(!report)return <p role="status">正在读取原有复核记录…</p>
	const rows=report.entries
	const issues=report.blockers.filter(b=>!report.returnNote||b!=="当前版本有独立退回记录")
	return <div className="flow-coverage">
		{report.returnNote&&<Feedback api={api} note={report.returnNote}/>}
		{issues.length>0&&<p className="alert">{issues.join("；")}</p>}
		{rows.length>0&&<details open={rows.length<=2}><summary>{report.returnNote?"送审范围 · "+rows.length+" 条声明，尚未封装":"原记录 · "+rows.filter(r=>r.status==="covered").length+" / "+rows.length+" 条有独审依据"}</summary>
			{rows.map(r=><div key={r.root} className="flow-fact">
				<div className="bar"><strong>{r.root===report.main?"主结论":r.id?title(api,r.id):"分项"}</strong><small>{marks[r.status]}</small></div>
				{r.statement?<Markdown text={r.statement}/>:<code>{r.declaration}</code>}
				{Object.values(r.locators).map((s,i)=><small key={i}>证明位置：{s}</small>)}
				{r.status==="covered"&&!r.id&&!r.premisesChecked&&<p className="flow-caption">旧版只记录了整稿的前提，引用这条声明时请对照原文。</p>}
				{r.status==="covered"&&r.id&&r.premisesChecked&&!!r.needs.length&&<p>直接前提：<Names api={api} ids={r.needs}/></p>}
				{report.offers.some(o=>o.root===r.root)&&<Part api={api} paper={id} fact={r}/>}
			</div>)}</details>}
		{report.editorial.length>0&&<details><summary>编辑建议 · 不影响交付</summary>
			{report.editorial.map((s,i)=><p key={i}>{s}</p>)}</details>}
	</div>
}
function References({api,row}:{api:Actions,row:Group}){
	if(!row.references?.length)return null
	const sync=row.references.some(r=>r.kind==="sync")
	return <div className="flow-references">
		{row.references.map((r,i)=><div key={i}>
			{r.path&&<button className="link" onClick={()=>api.open(r.path!)}>{r.path} · 第 {r.line} 行</button>}
			{r.include?<p>请与 <Proposition id={r.include}>{title(api,r.include)}</Proposition> 一同提交，或先同步它的原件。</p>:<p>{r.reason}</p>}
		</div>)}
		{sync&&<div>请对照上游变动，合稿后重新比较。
			<button className="link" onClick={()=>api.go("workspace")}>本地与 GitHub</button></div>}
	</div>
}

function Advice({api,items}:{api:Actions,items?:Reference[]}){
	return <>{items?.map((r,i)=><p className="flow-caption" key={i}>
		<button className="link" onClick={()=>r.path&&api.open(r.path)}>{r.path} · 第 {r.line} 行</button>　{r.reason}
	</p>)}</>
}
function Branch({api,claims,hold,config,base,appendix=[]}:{api:Actions,claims:string[],hold?:string,config?:Config,base:string,appendix?:Appendix[]}){
	const transfer=useTransfer(api)
	const [branch,edit]=useState("codex/"+(claims.length>1?"joint-":"result-")+claims[0].replace(/[^a-zA-Z0-9._-]/g,"-").toLowerCase())
	const [chosen,setOwners]=useState<Record<string,string[]>>({})
	const [joint,setJoint]=useState(false)
	const transferOptions=joint?{withSurvey:true}:{}
	const options=appendix.filter(a=>!a.explicit&&(a.optional||a.options.length>1))
	const complete=options.every(a=>a.optional||(chosen[a.key]||a.owners).length>0)
	const placement=Object.keys(chosen).length?{owners:chosen}:{}
	const canStage=base&&!hold
	const send=(operation:"publish"|"share")=>transfer.run({operation,claims,repository:config?.repo,branch:operation==="share"?branch.trim()+"-package":branch.trim(),
		...placement,...(operation==="publish"?{base}:transferOptions)},{config})
	return <div className="flow-branch">
		{!hold&&options.length>0&&<details className="appendix-owners" open>
			<summary>附录随哪些稿件提交？</summary>
			{options.map(a=>{
				const picked=chosen[a.key]||a.owners
				return <div key={a.key}>
					<Markdown text={a.meaning?a.label+" · "+a.meaning:a.label}/>
					{a.optional&&<small>已关联：{a.known?.map(k=>title(api,k)).join("、")}。不勾选则不新增关联。</small>}
					{a.options.map(k=><label key={k}><input type="checkbox" disabled={a.required?.includes(k)} checked={picked.includes(k)}
						onChange={e=>setOwners({...chosen,[a.key]:e.target.checked?[...picked,k]:picked.filter(i=>i!==k)})}/>
						{title(api,k)}</label>)}
					{!a.optional&&!picked.length&&<small role="alert">请至少选择一篇稿件。</small>}
				</div>
			})}
		</details>}
		{api.data.modules&&api.data.research?.hasSurvey&&<label className="flow-check joint-chapters">
			<input type="checkbox" checked={joint} onChange={e=>setJoint(e.target.checked)}/>
			导出或分享成果包时，附上本稿的独立综述小节
		</label>}
		{(canStage||config)&&<label>新分支<input value={branch} onChange={e=>edit(e.target.value)} spellCheck={false}/></label>}
		<div className="inline">
			{config&&canStage&&<button className="primary" disabled={transfer.busy||!branch.trim()||!complete} onClick={()=>send("publish")}><GitPullRequest/>准备草稿 PR</button>}
			{canStage&&<button className={config?"outline":"primary"} disabled={transfer.busy||!branch.trim()||!complete} onClick={()=>transfer.run({operation:"stage",claims,base,branch:branch.trim(),...placement})}><GitBranch/>预检本地分支</button>}
			<button className="outline" disabled={transfer.busy||!complete} onClick={()=>transfer.run({operation:"pack",claims,...placement,...transferOptions})}><FileArchive/>导出成果包</button>
			{config&&<button className="outline" disabled={transfer.busy||!branch.trim()||!complete} onClick={()=>send("share")}><Send/>生成回传链接</button>}
			{!config&&api.data.git&&<button className="link" onClick={()=>api.go("board")}>连接 GitHub</button>}
		</div>
		<small>{hold?"先核对"+hold+"，再准备 PR。仍可单独分享成果包。":base?"预检在独立目录进行，不修改研究分支。":"接收方从相同原稿接入。若要准备 PR，请先指定主线。"}{config?" 推送前还需确认。":""}</small>
		{transfer.dialog}
	</div>
}
function Inspect({api,row,config,base}:{api:Actions,row:Group,config?:Config,base:string}){
	const [newId,change]=useState(row.id+"Checked")
	const t=useTransfer(api)
	const alternatives=Object.values(row.migrations||{})
	const stand=api.data.claims.find(r=>r.id===row.id)
	return <div className="flow-inspect">
		<References api={api} row={row}/>
		<Advice api={api} items={row.advice}/>
		{stand?.text&&<Markdown text={stand.text}/>}
		{row.verification&&<><Markdown text={row.verification.scope}/>
			<button className="link" onClick={()=>api.open(row.verification!.path)}>查看核验说明</button></>}
		{!!row.claims?.length&&row.claims.length>1&&<p>随本批交付：<Names api={api} ids={row.claims.filter(k=>k!==row.id)}/></p>}
		{!!row.required?.length&&<p>沿用主线同版前提：<Names api={api} ids={row.required}/></p>}
		{!!row.blocked?.length&&<p>待核对前提：<Names api={api} ids={row.blocked}/></p>}
		{!!row.external?.length&&<p>有外引公理：<Names api={api} ids={row.external}/></p>}
		{!!row.missing?.length&&<p className="alert">补齐目标：{row.missing.join("、")}</p>}
		{row.return&&<PriorReview api={api} id={row.id}/>}
		{(row.successor||alternatives.length>0)&&<p>核对后继版本：<Names api={api} ids={row.successor?[row.successor]:alternatives}/></p>}
		{!!row.survey?.length&&<ChapterEdits api={api} items={row.survey} open={api.open}/>}
		{row.claims?<Branch api={api} claims={[row.id]} appendix={row.appendix} hold={row.references?.length?"引用":row.state==="survey"?"综述":undefined} config={config} base={base}/>:null}
		{(!row.claims||row.verification)&&<div className="flow-branch">
			<button className="outline" onClick={()=>{api.pick(row.id);api.go("collab")}}><Send/>按需复审</button>
			{stand&&!stand.origin&&stand.files.some(f=>f.role==="proof")&&row.state!=="history"&&<details open={row.state==="bind"}>
				<summary>接入已有的独立复核记录</summary>
				<div className="flow-link"><input aria-label="新版本编号" value={newId} onChange={e=>change(e.target.value)}/>
					<button className="outline" disabled={t.busy||!newId.trim()} onClick={()=>t.run({operation:"register",claims:[row.id],as:newId.trim()})}><Upload/>选择 registration.json</button></div>
			</details>}
		</div>}
		{!row.return&&stand?.check?.tier==="lean"&&<PriorReview api={api} id={row.id}/>}
		{t.dialog}
	</div>
}

function Impact({api,base}:{api:Actions,base:string}){
	const [changes,set]=useState<Change[]>(),[err,fail]=useState("")
	useEffect(()=>{let live=true
		flow<{items:Change[]}>(api.root,{operation:"impact",base}).then(d=>{if(live&&d)set(d.items)}).catch(e=>{if(live)fail(String(e))})
		return ()=>{live=false}
	},[api.data,api.root,base])
	if(err)return <p className="alert">{err}</p>
	if(!changes)return <p role="status">正在比对新旧版本…</p>
	return <section className="flow-changes">{changes.length===0?<p>与这条基线相比，没有会影响命题复用的变化。</p>:changes.map(row=>
		<details key={row.id}><summary>{row.title}　<small>{row.tags.join("、")||"前提变动"}</small></summary>
			<p>{suggestions[row.action]}</p>
			{!!row.causes.length&&<p>来源：<Names api={api} ids={row.causes}/></p>}
			{!!row.downstream.length&&<p>后续引用：<Names api={api} ids={row.downstream}/></p>}
			{row.before&&<><strong>修改前</strong><Markdown text={row.before}/><strong>当前</strong><Markdown text={row.after||"本版已移除"}/></>}
		</details>)}</section>
}

function JointBatch({api,batch,config,base}:{api:Actions,batch:Joint,config?:Config,base:string}){
	const [open,toggle]=useState(false)
	const shared=batch.claims.filter(id=>!batch.roots.includes(id))
	return <div className={"flow-row flow-bundle"+(open?" selected":"")}>
		<div className="flow-summary">
			<div><strong>{batch.roots.map(id=><Proposition key={id} id={id}>{title(api,id)}</Proposition>)}</strong>
				{!!shared.length&&<p>一并交付：<Names api={api} ids={shared}/></p>}
				<small>合稿交付{batch.required.length>0&&" · 沿用 "+batch.required.length+" 项主线前提"}</small>
			</div>
			<button className={open?"outline":"primary"} aria-expanded={open} onClick={()=>toggle(!open)}>
				{open?"收起":"预览 "+batch.articles+" 篇合稿"}<ChevronDown/></button>
		</div>
		{open&&<div className="flow-inspect">
			{!!batch.required.length&&<details className="chapter-edits">
				<summary>沿用主线的前提 · {batch.required.length}</summary><p><Names api={api} ids={batch.required}/></p>
			</details>}
			{!!batch.external.length&&<p>有外引公理：<Names api={api} ids={batch.external}/></p>}
			{!!batch.survey?.length&&<ChapterEdits api={api} items={batch.survey} open={api.open}/>}
			<Advice api={api} items={batch.advice}/>
			<Branch api={api} claims={batch.roots} appendix={batch.appendix} config={config} base={base}/>
		</div>}
	</div>
}

export function Batches({api}:{api:Actions}){
	const [config,setConfig]=useState<Config>(),[plan,setPlan]=useState<Plan>()
	const [base,setBase]=useState<string>(),[edit,setEdit]=useState(""),[chooser,setChooser]=useState(false)
	const [chosen,select]=useState(""),[diff,compare]=useState(false),[err,fail]=useState(""),[filter,find]=useState("")
	const t=useTransfer(api)
	useEffect(()=>{
		let live=true
		setPlan(undefined);fail("")
		async function load(){
			const c=api.data.git?(await call<{config:Config|null}>(api.root,"board-status")).config:undefined
			if(!live)return
			setConfig(c||undefined)
			const branch=base??(c?"origin/"+c.base:"")
			setEdit(branch)
			const d=await flow<Plan>(api.root,{operation:"plan",...(branch?{base:branch}:{})})
			if(live&&d)setPlan(d)
		}
		load().catch(e=>{if(live){fail(String(e));setChooser(true)}})
		return ()=>{live=false}
	},[api.root,api.data,base])
	const groups=plan?.groups.filter(r=>!filter.trim()||(r.title+" "+r.id).toLowerCase().includes(filter.trim().toLowerCase()))||[]
	const visible=new Set(groups.map(r=>r.id))
	const roots=new Set(groups.flatMap(g=>g.includedIn||[]))
	const joint=(plan?.joint||[]).filter(b=>b.claims.some(k=>visible.has(k)))
	const completed=plan?.groups.filter(r=>r.claims&&(r.state==="candidate"||r.state==="portable")&&(visible.has(r.id)||roots.has(r.id)))||[]
	const references=groups.filter(r=>r.references?.length&&!r.includedIn)
	const sections=groups.filter(r=>r.state==="survey"&&!r.references?.length&&!r.includedIn)
	const singles=groups.filter(r=>r.includedIn)
	const pending=groups.filter(r=>!r.claims&&r.state!=="history"),history=groups.filter(r=>r.state==="history")
	const batches=joint.length+completed.length
	const singleCount=batches===1?(joint[0]||completed[0])?.articles:undefined
	const branch=base??(config?"origin/"+config.base:"")
	const clear=(s:string)=>{setBase(s);setEdit(s);setChooser(false);select("");compare(false)}
	function list(items:Group[]){
		return items.map(row=><div key={row.id} className={"flow-row"+(chosen===row.id?" selected":"")}>
			<div className="flow-summary">
				<div><Proposition id={row.id}>{row.title}</Proposition>
					<small>{row.references?.length?(row.includedIn?"单独提交需补引用":chosen===row.id?"需核对 "+row.references.length+" 处引用":row.references[0].reason):row.state==="survey"?(row.includedIn?"单独提交时需核对 ":"已登记 · 需核对 ")+row.survey?.filter(i=>i.reason).length+" 节综述":row.verification?[row.articles&&row.articles>1?"本篇":"作者登记",row.verification.status,"Lean："+row.verification.compilation].join(" · "):
						row.claims?[row.claims.length+" 项登记",row.declarations+" 条声明",row.external?.length?"含外引公理":"已有独审记录"].join(" · "):
						[row.local!==undefined?"Lean 已核对 "+row.local+"/"+row.listed:row.listed?row.listed+" 条目标":"",
							row.return&&(row.state==="revise"||row.state==="supply")?(row.return.verdict==="INCOMPLETE"?"待补材料":"退修")+(row.return.count?" "+row.return.count+" 处":""):row.reason,
							row.return&&"有审阅意见"].filter(Boolean).join(" · ")}</small></div>
				<button className={row.claims?"outline":"action"} aria-expanded={row.id===chosen} onClick={()=>select(chosen===row.id?"":row.id)}>
					{row.id===chosen?"收起":row.references?.length?"查看引用":row.state==="survey"?"查看章节":row.claims?"查看交付":"查看详情"}<ChevronDown/></button>
			</div>
			{row.id===chosen&&<Inspect api={api} row={row} config={config} base={branch}/>}
		</div>)
	}
	return <section className="flow-batches">
		<div className="bar flow-tools">
			{api.data.git?<button className="action" title={branch} onClick={()=>setChooser(!chooser)}><GitBranch/>{branch?"对照 "+(/^[a-f0-9]{40}$/i.test(branch)?branch.slice(0,9):branch):"选择主线"}<ChevronDown/></button>:<span>本地核对</span>}
			<div className="inline">
				{plan&&branch&&<button className="action" aria-pressed={diff} onClick={()=>compare(!diff)}><GitCompare/>{diff?"返回批次":"修订影响"}</button>}
				<button className="action" onClick={()=>t.run({operation:"trace"})}><ClipboardList/>分析 Lean 调用</button>
				<Receive api={api}/>
			</div>
		</div>
		{chooser&&api.data.git&&<form className="flow-link" onSubmit={e=>{e.preventDefault();clear(edit.trim())}}>
			<input aria-label="本地主线版本" value={edit} onChange={e=>setEdit(e.target.value)} placeholder="本地已有的目标分支或提交，如 origin/main"/>
			<button className="primary" disabled={!edit.trim()}>比较</button><button type="button" className="outline" onClick={()=>clear("")}>查看本地全部</button></form>}
		{err?<p className="alert" role="alert">{err}</p>:!plan?<p role="status">正在读取本版登记和前提…</p>:
		diff?<Impact api={api} base={branch}/>:<>
			{plan.handoffs?.warning&&<p className="alert">{plan.handoffs.warning}</p>}
			{!!plan.handoffs?.count&&<p className="flow-caption">在研交接 · 新增 {plan.handoffs.count} 条　最近：{plan.handoffs.topic}
				{plan.handoffs.actor&&" · "+plan.handoffs.actor}</p>}
			{plan.groups.length>6&&<input className="flow-filter" placeholder="按题名筛选" aria-label="筛选稿件" value={filter} onChange={e=>find(e.target.value)}/>}
			{(plan.unlisted.length>0||plan.invalid.length>0||plan.conflicts.length>0)&&<p className="alert">请核对目标清单：{[...plan.unlisted,...plan.invalid,...plan.conflicts].join("、")}</p>}
			{!plan.groups.length&&<div className="flow-empty"><PackageCheck/>{branch?"当前工作树没有待交付的新命题。":"还没有已登记的研究稿。"}
				{branch&&<button className="link" onClick={()=>clear("")}>查看全部成果</button>}</div>}
			{!groups.length&&!!plan.groups.length&&<p>没有找到这份稿件。</p>}
			{plan.jointIssues?.filter(e=>e.roots.some(k=>visible.has(k))).map(e=>
				<p key={e.roots.join(":")} className="alert">合稿待核对 · <Names api={api} ids={e.roots}/>：{e.reason}</p>)}
			{!!batches&&<>
				<h3><CheckCircle2/>{branch?"可预检":"可分享"} <small>{branch?batches+" 批"+(singleCount?" · "+singleCount+" 篇":""):batches+" 项"}</small></h3>
				{joint.map(b=><JointBatch key={b.roots.join(":")} api={api} batch={b} config={config} base={branch}/>)}
				{list(completed)}
				{!!singles.length&&<details className="flow-history"><summary>批次内稿件 · 逐篇查看与分享（{singles.length}）</summary>{list(singles)}</details>}
			</>}
			{!!references.length&&<><h3>先核对引用 <small>{references.length} 篇</small></h3>{list(references)}</>}
			{!!sections.length&&<><h3>先核对综述 <small>{sections.length}</small></h3>{list(sections)}</>}
			{!!pending.length&&<><h3>待补齐 <small>{pending.length}</small></h3><p className="flow-caption">随稿附核验说明，写清核验状态、范围和 Lean 编译情况。未编译也可以提交。</p>{list(pending)}</>}
			{!!history.length&&<details className="flow-history"><summary>历史稿件 · {history.length}</summary>{list(history)}</details>}
		</>}
		{t.dialog}
	</section>
}
