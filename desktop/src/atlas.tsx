import {Purpose,Relations,Review} from "./outcome"
import {ReactNode,useContext,useEffect,useMemo,useRef,useState} from "react"
import {ArrowLeft,ArrowRight,ArrowUpRight,ChevronsLeftRight,Focus,Maximize,Minimize,Minus,Network,Plus,Search,X} from "lucide-react"
import {Actions,Data,kinds} from "./model"
import {Direction,layout,neighborhood,network,path_nodes,Scene,Vertex,scope_rows} from "./topology"
import {Proposition,OpenClaim} from "./links"
import {Markdown} from "./read"
import {graph_canvas,MapPoint} from "./notes-map.js"
import {Counterexamples,Trace} from "./routes"
import "./atlas.css"

const categories=[
	{label:"问题",tone:"blue",color:"#558ce4",types:["question","open"]},
	{label:"命题",tone:"gold",color:"#eca938",types:["result","lemma","counterexample"]},
	{label:"其他",tone:"other",color:"#96a0ba",types:[]}
]
const category=(n:Vertex)=>categories.find(c=>c.types.includes(n.row.kind))||categories.at(-1)!
const name_of=(n:Vertex)=>kinds[n.row.kind]||"记录"
function reading_graph(data:Data,showContext=false,scope="main")
{
	const rows=data.claims.filter(r=>r.kind!=="handoff"||data.claims.length===1)
	const seeds=scope==="front"?data.research?.frontier:scope==="main"?data.research?.main:[]
	return network(scope_rows(rows,seeds||[],scope==="front").map(row=>({...row,title:data.reading[row.id].title})),showContext)
}

function Canvas({view,dir,selected,choose,mini=false,gaps,back}:{view:Scene,dir:Direction,selected?:Vertex,choose:(n:Vertex)=>void,mini?:boolean,gaps?:string[],back?:()=>void})
{
	const show=useContext(OpenClaim)
	const holder=useRef<HTMLCanvasElement>(null)
	const engine=useRef<ReturnType<typeof graph_canvas>|null>(null)
	const anchor=useRef<HTMLSpanElement>(null)
	const callbacks=useRef({show,choose,back})
	callbacks.current={show,choose,back}
	useEffect(()=>{
		const pin=anchor.current!
		const map=engine.current=graph_canvas(holder.current!,mini,(p,read)=>{
			const {show,choose,back}=callbacks.current
			if(!p)back?.()
			else if(read)show(p.id)
			else choose(p.vertex)
		},(p,event)=>{
			if(!p||!event){
				pin.dispatchEvent(new CustomEvent("map-preview",{detail:null,bubbles:true}))
				return
			}
			pin.style.left=event.clientX+"px"
			pin.style.top=event.clientY+"px"
			pin.dispatchEvent(new CustomEvent("map-preview",{detail:p.id,bubbles:true}))
		})
		return ()=>{map.dispose();engine.current=null}
	},[mini])
	useEffect(()=>{
		const points=new Map<Vertex,MapPoint>()
		const bounds=layout(view,1000,620)
		const pending=new Set(gaps)
		for(const n of view.nodes)points.set(n,{
			...bounds.get(n)!,id:n.row.id,vertex:n,n:n.row,tone:category(n).tone,
			gap:pending.has(n.row.id),near:new Set(),context:new Set()
		})
		const at=(n:Vertex)=>points.get(n)!
		for(const [n,p] of points)for(const q of n[dir])if(points.has(q))p.near.add(at(q))
		const edges=view.edges.map(([a,b]):[MapPoint,MapPoint]=>{
			if(!a.down.includes(b))at(a).context.add(at(b))
			return dir==="up"?[at(b),at(a)]:[at(a),at(b)]
		})
		const layers=view.rings.length?view.rings.map(ring=>ring.map(at)):undefined
		const ordered=[...points.values()].sort((a,b)=>b.near.size-a.near.size)
		engine.current!.display(ordered,edges,{
			layers,direction:dir==="up"?"in":dir==="down"?"out":"both",
			home:layers?undefined:view,pins:!layers&&selected&&points.has(selected)?[at(selected)]:[],
			paths:layers?(p:MapPoint)=>new Set([...path_nodes(view,dir,p.vertex)].map(at)):undefined
		})
	},[view,dir,selected,gaps])
	return <div className={"atlas-field"+(mini?" miniature":"")}>
		<canvas ref={holder} className="notes-map" aria-label="研究关系图：单击节点查看关系，单击标题阅读原文"/>
		<span ref={anchor} className="map-anchor" aria-hidden="true"/>
		{!view.nodes.length&&<div className="center muted">还没有登记数学条目</div>}
		{!mini&&<div className="atlas-zoom floating">
			<button title="放大" aria-label="放大" onClick={()=>engine.current?.scale(1.4)}><Plus/></button>
			<button title="缩小" aria-label="缩小" onClick={()=>engine.current?.scale(1/1.4)}><Minus/></button>
			<button title="适应窗口" aria-label="适应窗口" onClick={()=>engine.current?.reset()}><Focus/></button>
		</div>}
	</div>
}

export function Preview({api}:{api:Actions})
{
	const graph=useMemo(()=>reading_graph(api.data),[api.data])
	const view=useMemo(()=>neighborhood(graph,undefined,"both",1),[graph])
	return <>
		<Canvas view={view} selected={graph.index.get(api.claim?.id||"")} dir="both" choose={n=>api.pick(n.row.id)} mini/>
		<small>{graph.nodes.length} 个条目 · {graph.edges.length} 条{api.data.mode==="legacy"?"原图连线":"直接依赖"}</small>
	</>
}

function Locate({nodes,choose}:{nodes:Vertex[],choose:(n:Vertex)=>void})
{
	const [query,type]=useState(""),[show,toggle]=useState(false),[index,highlight]=useState(0)
	const key=query.trim().toLowerCase()
	const matches=nodes.filter(n=>(n.row.id+" "+n.row.title+" "+n.row.text).toLowerCase().includes(key))
		.sort((a,b)=>Number(b.row.id.toLowerCase()===key)-Number(a.row.id.toLowerCase()===key))
	const list=useRef<HTMLDivElement>(null)
	useEffect(()=>{list.current?.children[index]?.scrollIntoView({block:"nearest"})},[index,query,show])
	function select(n:Vertex)
	{
		choose(n);toggle(false);type("");highlight(0)
	}
	return <div className="atlas-find floating" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))toggle(false)}}>
		<Search/>
		<input placeholder="搜索命题…" aria-label="定位命题" title="可输入标题或编号" value={query}
			onFocus={()=>toggle(true)} onClick={()=>toggle(true)}
			onChange={e=>{type(e.target.value);highlight(0);toggle(true)}}
			onKeyDown={e=>{
				if(e.nativeEvent.isComposing)return
				if(e.key==="Escape"){e.stopPropagation();e.currentTarget.blur()}
				if(e.key==="Enter"&&matches[index]){select(matches[index]);e.currentTarget.blur()}
				if(e.key==="ArrowUp"||e.key==="ArrowDown")
				{
					e.preventDefault();toggle(true)
					highlight(Math.max(0,Math.min(index+(e.key==="ArrowDown"?1:-1),matches.length-1)))
				}
			}}/>
		{show&&<div className="atlas-hits floating" ref={list}>
			{matches.map((n,i)=><button key={n.row.id} data-claim={n.row.id} className={i===index?"hit":""} onClick={()=>select(n)}>
				<i style={{background:category(n).color}}/>
				<span>{n.row.title}</span>{n.row.issues.length>0&&<small className="bad">待核对</small>}
			</button>)}
			{!matches.length&&<small>未找到相关条目</small>}
		</div>}
	</div>
}

export function Atlas({api,register,children}:{api:Actions,register:()=>void,children:ReactNode})
{
	const {data,claim}=api
	const [context,toggle]=useState(false)
	const [expanded,expand]=useState(false),[inspecting,inspect]=useState(false),[linked,filter]=useState(false)
	const [dir,orient]=useState<Direction>("both"),[depth,step]=useState(1)
	const enabled=context&&(!inspecting||dir==="both")
	const overview=!!data.research?.routes?.length||!!data.research?.frontier.length&&!!data.research?.main.length
	const [scope,focus]=useState(overview?"trace":"all")
	const compare=scope==="counterexamples"&&!inspecting
	const trace=scope==="trace"&&!inspecting
	const traceable=!!data.research?.routes?.length||!!data.research?.frontier.length||data.claims.some(r=>["question","open"].includes(r.kind))
	const graph=useMemo(()=>reading_graph(data,enabled,scope),[data,enabled,scope])
	const selected=graph.index.get(claim?.id||"")
	const current=inspecting?selected:undefined,center=current?.both.length?current:undefined
	const onlyLinks=linked&&!current&&graph.edges.length>0
	const view=useMemo(()=>neighborhood(graph,center,dir,depth,onlyLinks),[graph,center,dir,depth,onlyLinks])
	const legacy=data.mode==="legacy"
	const doc=data.files.find(f=>f.path==="problems/README.md")||data.files.find(f=>f.path==="research_map.md")
	const colors=categories.filter(c=>view.nodes.some(n=>category(n)===c))
	function choose(node:Vertex)
	{
		api.pick(node.row.id);inspect(true)
		if(!node[dir].length)orient("both")
	}
	function back(){inspect(false);orient("both");step(1)}
	useEffect(()=>{
		function escape(e:KeyboardEvent)
		{
			if(e.key!=="Escape"||document.querySelector("dialog[open]"))return
			if(inspecting)back()
			else expand(false)
		}
		window.addEventListener("keydown",escape)
		return ()=>window.removeEventListener("keydown",escape)
	},[inspecting])
	return <section className={"atlas"+(expanded?" expanded":"")}>
		<div className="atlas-tools">
			{current?<button className="floating" onClick={back}><ArrowLeft/>{scope==="trace"?"返回主问题":scope==="counterexamples"?"返回反例":"全图"}</button>:
			<div className="atlas-segment floating">
				{traceable&&<button aria-pressed={trace} onClick={()=>{focus("trace");filter(false)}}>追踪主问题</button>}
				{!!data.research?.main.length&&<button aria-pressed={scope==="main"} onClick={()=>{focus("main");filter(false)}}>主线</button>}
				{!!data.research?.frontier.length&&<button aria-pressed={scope==="front"} onClick={()=>{focus("front");filter(false)}}>前沿</button>}
				{!!data.research?.counterexamples?.length&&<button aria-pressed={compare} onClick={()=>{focus("counterexamples");filter(false)}}>反例对照</button>}
				<button aria-pressed={scope==="all"&&!onlyLinks} onClick={()=>{focus("all");filter(false)}}><Network/>全部</button>
				{scope==="all"&&!!graph.edges.length&&<button aria-pressed={onlyLinks} onClick={()=>filter(true)}>仅看有连线</button>}
			</div>}
			{center&&<div className="atlas-segment floating">
				<button aria-pressed={dir==="both"} onClick={()=>orient("both")}><ChevronsLeftRight/>双向</button>
				<button aria-pressed={dir==="up"} disabled={!center.up.length} onClick={()=>orient("up")}><ArrowLeft/>{legacy?"上游":"前提"}</button>
				<button aria-pressed={dir==="down"} disabled={!center.down.length} onClick={()=>orient("down")}>下游<ArrowRight/></button>
			</div>}
			{center&&<div className="atlas-step floating">
				<button title="减少一层" disabled={depth<=1} onClick={()=>step(depth-1)}><Minus/></button>
				深度 {depth}
				<button title="展开一层" disabled={!view.more} onClick={()=>step(depth+1)}><Plus/></button>
			</div>}
			<div className="spacer"/>
			<Locate nodes={graph.nodes} choose={choose}/>
			{doc&&<button className="floating secondary" title="查看原图" onClick={()=>api.open(doc.path)}><span>原图</span><ArrowUpRight/></button>}
			<button className="primary secondary" title="登记条目" onClick={register}><Plus/><span>登记条目</span></button>
			<button className="floating" title={expanded?"退出全屏":"全屏地图"} onClick={()=>expand(!expanded)}>{expanded?<Minimize/>:<Maximize/>}</button>
		</div>
		{scope==="trace"&&<Trace api={api} hidden={inspecting} locate={key=>{
			const node=graph.index.get(key)
			if(!node)return
			if(!node.up.length&&node.row.context?.length)toggle(true)
			choose(node)
		}}/>}
		{compare&&<Counterexamples api={api}/>}
		{!trace&&!compare&&<div className="atlas-body">
			<div className="atlas-chart">
				<Canvas view={view} dir={dir} selected={selected} choose={choose} back={back} gaps={scope==="front"?data.research?.frontier:undefined}/>
				<div className="atlas-key floating">
					{scope==="front"&&<span><i style={{background:"#eca938"}}/>待解步骤</span>}
					{(!current||dir==="both")&&data.claims.some(r=>r.context?.length)&&<button className="context-toggle" aria-pressed={enabled}
						onClick={()=>toggle(!context)}>{enabled?"隐藏虚线上下文":"显示上下文"}</button>}
					{colors.map(c=><span key={c.label}><i style={{background:c.color}}/>{c.label}</span>)}
					<small>{view.nodes.length} 个条目 · {view.edges.filter(([a,b])=>a.down.includes(b)).length} 条{legacy?"原图连线":"依赖"}{view.edges.length>0&&!legacy?"　前提 → 使用者":""}</small>
				</div>
			</div>
			{current&&<section key={current.row.id} className="atlas-detail floating">
				<div className="bar"><small><i style={{background:category(current).color}}/>{name_of(current)}</small>
					<button onClick={back} title="关闭详情"><X/></button></div>
				<h2><Proposition id={current.row.id}>{current.row.title}</Proposition></h2>
				<Purpose row={current.row}/>
				{current.row.text&&<Markdown text={current.row.text} names={data.reading} path={current.row.origin} open={api.open}/>}
				<Review api={api} row={current.row}/><Relations row={current.row} api={api} compact contextOnly/>
				{!current.both.length&&!current.row.context?.length&&<p className="muted">{legacy?"原图未标出与其他条目的连线":"没有登记与其他条目的直接依赖"}</p>}
				{(["up","down"] as const).map(key=>current[key].length>0&&<div key={key} className="atlas-links">
					<small>{key==="up"?legacy?"原图上游":"直接前提":"直接下游"} · {current[key].length}</small>
					{current[key].map(n=><div className="relation" key={n.row.id}><Proposition id={n.row.id}>{n.row.title}</Proposition>
						<button aria-label={"在图中定位："+n.row.title} onClick={()=>choose(n)}><ArrowRight/></button></div>)}
				</div>)}
				{data.reading[current.row.id].alerts.map((issue,i)=><div key={i} className="gap">{issue}</div>)}
				{children}
				<button className="action" onClick={()=>api.go("delivery")}>检查完整依赖 <ArrowRight/></button>
			</section>}
		</div>}
	</section>
}
