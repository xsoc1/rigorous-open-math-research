import {useEffect,useState} from "react"
import {ArrowRight,BookMarked,CheckCheck,CircleAlert,ChevronRight,GitMerge,GitPullRequest,MessageCircleQuestion,UsersRound} from "lucide-react"
import {type Actions,call} from "./model"
import {type Feed,type Item} from "./board"
import "./activity.css"

const groups=[
	["decision","需要你决定",MessageCircleQuestion,"暂无待处理的提案或退修"],
	["review","等待审阅",GitPullRequest,"暂无待审贡献"],
	["work","正在研究",UsersRound,"还没有已认领的问题或草稿"],
	["merged","最近合入",GitMerge,"没有近期合入记录"]
] as const
type Task={titles:string[],selected:string[],packet:string,count:number}
type Props={api:Actions,feed?:Feed,jump:(item:Item,tab:string)=>void,more:()=>void,limit:number,busy:boolean}

function Local({api}:{api:Actions})
{
	const [tasks,show]=useState<Task[]>([]),[error,fail]=useState("")
	const {data}=api
	useEffect(()=>{
		let current=true
		call<Task[]>(api.root,"review-list").then(list=>{
			if(current){show(list.filter(t=>!t.count).slice(0,4));fail("")}
		}).catch(e=>{if(current)fail(String(e))})
		return ()=>{current=false}
	},[api.root,data.revision])
	const latest=data.claims.find(c=>c.kind==="handoff"),reply=data.lean?.review_return,queue=data.lean?.delivery
	const changed=data.claims.filter(c=>c.check?.code==="stale")
	const focus=(id:string)=>{api.pick(id);api.go("home")}
	if(!latest&&!reply&&!queue&&!tasks.length&&!error&&!changed.length)return null
	return <section className="ac-local">
		<h2><BookMarked/>本地接续</h2>
		{reply&&<button className="ac-entry" onClick={()=>{api.pick(reply.claim);api.go("delivery")}}><span>已退回</span><strong>{data.reading[reply.claim]?.title||reply.claim}</strong><ChevronRight/></button>}
		{queue&&!reply&&<button className="ac-entry" onClick={()=>api.go("delivery")}><span>复核交接 · {queue.pending}</span>
			<strong>{queue.next} · {data.reading[queue.claims[0]]?.title||queue.claims[0]}</strong><ChevronRight/></button>}
		{changed.length>0&&<button className="ac-entry" onClick={()=>focus(changed[0].id)}><span>登记材料有变化</span>
			<strong>{data.reading[changed[0].id]?.title}{changed.length>1&&" 等 "+changed.length+" 项"}</strong><ChevronRight/></button>}
		{latest&&<button className="ac-entry" onClick={()=>focus(latest.id)}><span>最近交接</span>
			<strong>{data.reading[latest.id]?.title||latest.title}</strong><ChevronRight/></button>}
		{tasks.map(t=><button className="ac-entry" key={t.packet} onClick={()=>api.go("collab")}><span>尚无回传</span>
			<strong>{t.titles.join("、")}</strong><ChevronRight/></button>)}
		{error&&<p className="alert">本地委托记录暂不可读：{error}</p>}
	</section>
}

export function Activity({api,feed,jump,more,limit,busy}:Props)
{
	const [all,show]=useState<string[]>([])
	const index=new Map(feed?.items.map(i=>[i.number,i]))
	return <div className="ac-feed">
		{feed&&<div className="ac-groups">
			{groups.map(([key,title,Icon,empty])=>{
				const rows=feed.activity?.[key]||[]
				const open=all.includes(key)
				return <section key={key} className={"ac-"+key+(rows.length?"":" ac-none")}>
					<h2><Icon/>{title}<small>{rows.length}</small></h2>
					{!rows.length?<p className="ac-quiet">{empty}</p>:rows.slice(0,open?undefined:4).map(r=>{
						const i=index.get(r.number)
						if(!i)return null
						const who=i.assignees.nodes.map(n=>n.login).join("、")||i.author?.login
						const date=new Date(i.mergedAt||i.updatedAt)
						return <button className="ac-line" key={i.number} disabled={busy} onClick={()=>jump(i,r.tab)}>
							<span><strong>{i.title}</strong><small><b>{r.reason}</b> · {who&&who+" · "}#{i.number} · {date.toLocaleDateString("zh-CN",{month:"numeric",day:"numeric"})}</small></span><ArrowRight/>
						</button>
					})}
					{rows.length>4&&<button className="action" onClick={()=>show(open?all.filter(i=>i!==key):[...all,key])}>{open?"收起":"另有 "+(rows.length-4)+" 项"}</button>}
				</section>
			})}
		</div>}
		{feed?.more&&<p className="muted">按最近更新的 {limit} 条议题和 {limit} 份 PR 汇总。{limit<100&&<button className="link" onClick={more}>读取更多</button>}</p>}
		<Local api={api}/>
	</div>
}

export type Checks={state:string,url?:string,more?:number,annotations:{path:string,line:number,message:string,level:string}[]}
const states:Record<string,string>={success:"检查通过",failure:"需修改",cancelled:"已取消",timed_out:"检查超时",queued:"排队中",pending:"等待执行",in_progress:"正在核对",unmatched:"没有与这次提交和当前基线同时匹配的记录",missing:"这次提交没有研究交付检查记录"}
export function CheckResults({api,result,open}:{api:Actions,result:Checks,open:(path:string,loc:string)=>void})
{
	const groups=new Map<string,typeof result.annotations>()
	for(const row of result.annotations){
		const key=row.path+":"+row.line
		if(!groups.has(key))groups.set(key,[])
		groups.get(key)!.push(row)
	}
	const done=result.state==="success",failed=result.state==="failure"
	return <div className="ac-check">
		<div className="bar"><h3>{done?<CheckCheck/>:failed?<CircleAlert/>:<GitPullRequest/>}数学交付 · {states[result.state]||result.state}</h3>
			{result.url&&<button className="action" onClick={()=>call(api.root,"source-url",{url:result.url}).catch(e=>api.notify(String(e)))}>查看运行记录</button>}</div>
		{result.state==="success"&&<p>已核对本次变更与受影响的原件。独立数学意见请看审阅任务。</p>}
		{result.state==="unmatched"&&<p>请更新工作分支后重新检查。旧版本的结果不能用于这次合入。</p>}
		{failed&&!groups.size&&<p>本次运行未返回具体位置，请打开运行记录核对原因。</p>}
		{Array.from(groups,([key,rows])=>{
			const s=rows[0]
			return <div key={key}>
				{rows.map((r,i)=><p key={i}><b>{r.level==="warning"?"需判断":"需核对"}</b>　{r.message}</p>)}
				{s.path&&<button className="link" title={s.path} onClick={()=>open(s.path,"L"+s.line)}>
					{s.path.endsWith("/proof.md")?"查看对应证明":s.path} · 第 {s.line} 行 <ChevronRight/></button>}
			</div>
		})}
		{!!result.more&&<small>另有 {result.more} 项，见运行记录。</small>}
	</div>
}
