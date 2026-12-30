import {useEffect,useState} from "react"
import {BookOpen,Box,ChevronDown,FileCode2,History,Search} from "lucide-react"
import {Actions,Catalog,kinds,project_name,Verification} from "./model"
import {flow,useTransfer,SourceList,type SourceDetail} from "./flow"
import {Markdown} from "./read"
import {Proposition} from "./links"

type Asset={
	id:string,sourceDetails?:SourceDetail[],premiseSources?:number,search?:string,family:string,title:string,kind:string,mode:"reading"|"verified"|"conditional"|"reported",verification?:Verification,status:string,needs:string[],
	pin?:string,versions:{id:string,title:string,status:string,changed:boolean}[],parts:string[],parents:string[],uses:string[],
	blockers:{id:string,reason:string}[],scope?:string,text?:string,purpose?:string,assumptions?:Record<string,string>,
	borrowed?:{repository:string,commit:string},history?:{id:string,url?:string,commit?:string,path?:string,sameProof?:boolean}[],proof?:{path:string,locator:string}[]
}
type Pins={title:string,id:string,status:string,reason:string,tags:string[],downstream:string[]}
type Group={root:string,assets:Asset[],pins:Pins[],error?:string}
const grades:Record<string,string>={reported:"作者登记",strict:"Lean 严格核验",external:"含外引公理",partial:"局部 Lean 复核",stale:"版本待核对",withdrawn:"已撤回"}
const pinText:Record<string,string>={current:"同版",compare:"有后继版本，核对条件后再升级",inspect:"需要判断版本关系",hold:"暂停复用"}
type Jump=(r:string,p:string,offset?:number)=>void

function Details({api,group,item,jump}:{api:Actions,group:Group,item:Asset,jump:Jump}){
	const [id,pick]=useState(item.id),[entry,set]=useState<Asset>(),[problem,fail]=useState("")
	const peer=group.root===api.root?undefined:group.root
	const transfer=useTransfer(api)
	useEffect(()=>{
		let live=true
		set(undefined);fail("")
		flow<{items:Asset[]}>(api.root,{operation:"assets",claims:[id]},{peer})
			.then(r=>{if(live&&r)set(r.items[0])}).catch(e=>{if(live)fail(String(e))})
		return ()=>{live=false}
	},[group,id,peer,api.root])
	if(problem)return <p className="alert">{problem}</p>
	if(!entry)return <p role="status">正在核对所选版本…</p>
	const asset=entry
	function names(ids:string[]){
		return ids.map((k,i)=>{
			const row=group.assets.find(a=>a.id===k),text=row?.title||asset.versions.find(r=>r.id===k)?.title||k
			return <span key={k}>{i>0?"、":""}{peer?<button className="link" onClick={()=>jump(group.root,"@"+k)}>{text}</button>:<Proposition id={k}>{text}</Proposition>}</span>
		})
	}
	return <div className="flow-inspect">
		{asset.versions.length>1&&<label className="flow-version"><History/>版本历史<select value={id} onChange={e=>pick(e.target.value)}>
			{asset.versions.map(r=><option key={r.id} value={r.id}>{r.title} · {grades[r.status]||"研究稿"}{r.id===asset.family?" · 当前":r.changed?" · 陈述有变化":""}</option>)}</select></label>}
		{asset.versions.some(v=>v.changed)&&<p className="flow-caption">此修订链中有不同陈述。请对照假设和结论；各版复核范围单列。</p>}
		{asset.text&&<Markdown text={asset.text}/>}
		{asset.purpose&&<Markdown text={asset.purpose}/>}
		{asset.scope&&asset.scope!==asset.text&&<details><summary>核验范围</summary><Markdown text={asset.scope}/></details>}
		{Object.entries(asset.assumptions||{}).map(([key,text])=><p key={key}>外引依据：{text}</p>)}
		{!!asset.needs.length&&<p>直接前提：{names(asset.needs)}</p>}
		{!!asset.premiseSources&&<p className="flow-caption">本篇无 Lean 源码。前提中已登记 {asset.premiseSources} 份源码。</p>}
		<SourceList items={asset.sourceDetails}/>
		{!!asset.parts.length&&<p>可引用的分项：{names(asset.parts)}</p>}
		{!!asset.parents.length&&<p>所属整稿：{names(asset.parents)}</p>}
		{!!asset.uses.length&&<p>直接引用本项：{names(asset.uses)}</p>}
		{asset.borrowed&&<p>来自 {asset.borrowed.repository}　{asset.borrowed.commit?.slice(0,9)}</p>}
		{asset.pin&&<small>锁定版本：{asset.pin.slice(0,12)}</small>}
		{!!asset.history?.length&&<details><summary>来源稿</summary>{asset.history.map((h,i)=>
			h.sameProof?<p key={i}>与所收原稿的命题、正文和证明位置一致。</p>:h.url?<Markdown key={i} text={"[查看历史原件]("+h.url+")"}/>:<p key={i}>研究仓库 {h.commit?.slice(0,12)} · {h.path}</p>)}</details>}
		{!!asset.blockers.length&&<p className="flow-caption">仅作阅读线索：{[...new Set(asset.blockers.map(i=>i.reason))].join("；")}</p>}
		<div className="inline">
			{asset.proof?.map(f=><button className="action" key={f.path} onClick={()=>jump(group.root,f.path)}><BookOpen/>读证明 {f.locator}</button>)}
			{asset.verification&&<button className="action" onClick={()=>jump(group.root,asset.verification!.path)}><BookOpen/>核验说明</button>}
			{asset.mode!=="reading"&&(peer?
				<button className="primary" onClick={()=>transfer.run({operation:"borrow",claims:[id]},{peer})}><Box/>引入当前项目</button>:
				(!asset.verification||asset.verification.sources>0||!!asset.premiseSources)&&<button className="outline" onClick={()=>transfer.run({operation:"sources",claims:[id]})}><FileCode2/>{asset.premiseSources?"导出前提源码":"导出同版源码"}</button>)}
		</div>
		{transfer.dialog}
	</div>
}

export function Families({api,catalog,jump}:{api:Actions,catalog:Catalog,jump:Jump}){
	const [groups,set]=useState<Group[]>([]),[selected,choose]=useState(api.root)
	const [q,edit]=useState(""),[ready,only]=useState(false),[pending,working]=useState(true)
	const [shown,expand]=useState(""),[size,more]=useState(16)
	const roots=[...new Set([api.root,...catalog.roots])]
	useEffect(()=>{
		let live=true
		set([]);working(true);expand("");more(16)
		async function load(){
			for(const root of selected?[selected]:roots){
				if(!live)return
				const peer=root===api.root?undefined:root
				const group:Group={root,assets:[],pins:[]}
				try{
					const r=await flow<{items:Asset[]}>(api.root,{operation:"assets",fields:"index"},{peer})
					group.assets=r?.items||[]
					if(peer&&api.data.claims.length){
						const check=await flow<{items:Pins[]}>(api.root,{operation:"pins"},{peer})
						group.pins=check?.items||[]
					}
				}catch(e){group.error=String(e)}
				if(live)set(previous=>[...previous,group])
			}
			if(live)working(false)
		}
		load()
		return ()=>{live=false}
	},[selected,api.root,api.data,catalog.roots])
	const needle=q.trim().toLowerCase()
	return <section className="flow-batches families">
		<div className="flow-tools bar">
			<label className="input"><Search/><input aria-label="查找数学成果" value={q} placeholder="检索题名、命题、方法或反例…" onChange={e=>{edit(e.target.value);more(16)}}/></label>
			<select aria-label="资产来源" value={selected} onChange={e=>choose(e.target.value)}>
				{roots.map(r=><option key={r} value={r}>{project_name(catalog,r)}{r===api.root?"（当前）":""}</option>)}
				{roots.length>1&&<option value="">全部工作区项目</option>}
			</select>
			<label className="flow-check"><input type="checkbox" checked={ready} onChange={e=>only(e.target.checked)}/>仅看可引入版本</label>
		</div>
		{groups.map(g=>{
			const hits=g.assets.filter(a=>(!ready||a.mode!=="reading")&&(!needle||[a.search,a.title,a.id,...a.versions.map(v=>v.title)].join(" ").toLowerCase().includes(needle)))
			return <div className="family-group" key={g.root}>
				<h3>{project_name(catalog,g.root)} <small>{hits.length} 项</small></h3>
				{g.error&&<p className="alert">{g.error}</p>}
				{g.pins.length>0&&<details className="flow-pins" open={g.pins.some(p=>p.status!=="current")}>
					<summary>当前项目已引入 {g.pins.length} 项，{g.pins.filter(p=>p.status!=="current").length} 项待核对</summary>
					{g.pins.map(p=><p key={p.id}>{p.title} · {pinText[p.status]}　{p.tags.join("、")}　{p.downstream.length} 项后续引用</p>)}
				</details>}
				{!g.error&&!hits.length&&<p>没有符合条件的成果。</p>}
				{hits.slice(0,size).map(a=>{
					const k=g.root+"#"+a.id
					return <div className={"flow-row"+(shown===k?" selected":"")} key={a.id}>
						<div className="flow-summary">
							<div>{g.root===api.root?<Proposition id={a.id}>{a.title}</Proposition>:<button className="action" onClick={()=>expand(shown===k?"":k)}>{a.title}</button>}
								<small>{[kinds[a.kind]||"阅读材料",a.verification?"作者登记 · "+a.verification.status+" · Lean："+a.verification.compilation:grades[a.status],a.versions.length>1&&a.versions.length+" 个版本",a.parts.length>0&&a.parts.length+" 条分项",a.uses.length>0&&a.uses.length+" 处直接引用"].filter(Boolean).join(" · ")}</small></div>
							<button className="action" aria-expanded={shown===k} onClick={()=>expand(shown===k?"":k)}>{shown===k?"收起":a.mode==="reading"?"查看范围":"查看与复用"}<ChevronDown/></button>
						</div>
						{shown===k&&<Details api={api} group={g} item={a} jump={jump}/>}
					</div>
				})}
				{hits.length>size&&<button className="action" onClick={()=>more(size+30)}>查看更多</button>}
			</div>
		})}
		{pending&&<p role="status">正在核对项目中的原件与版本…</p>}
	</section>
}
