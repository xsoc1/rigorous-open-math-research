import {useState} from "react"
import {createPortal} from "react-dom"
import {FileText} from "lucide-react"
import {Actions,call,leaf,ReviewNote,ReviewSpot} from "./model"
import {Modal} from "./read"

export function Feedback({api,note}:{api:Actions,note:ReviewNote})
{
	const [source,show]=useState<{spot:ReviewSpot,start:number,lines:string[]}>()
	const [error,fail]=useState(""),[busy,reading]=useState(false)
	async function open(spot:ReviewSpot)
	{
		const start=Math.max(1,spot.line-3)
		fail("");reading(true)
		try{
			const body=await call<{text:string}>(api.root,"read",{path:spot.path,proofDigest:spot.digest,proofLine:start})
			const lines=body.text.split(/\r?\n/).slice(0,spot.line-start+4)
			if(lines.length<=spot.line-start)throw Error("行号超出送审原文")
			show({spot,start,lines})
		}catch(e){fail("不能定位到送审版本："+String(e))}
		finally{reading(false)}
	}
	const findings=note.findings||[]
	const reasons=note.reasons||[]
	const limits=note.limitations||[]
	if(!findings.length&&!reasons.length&&!limits.length)return <p className="alert">{note.reason}</p>
	return <section className="review-feedback">
		{findings.map(({label,change,problem,location},i)=><div key={i}>
			<div className="feedback-row">
				<strong>{note.verdict==="INCOMPLETE"?"待补材料":"修改意见"}{findings.length>1?" "+(i+1):""}</strong>
				{location?<button className="action" title={location.path} disabled={busy} onClick={()=>open(location)}>
					<FileText/>{leaf(location.path)} · 第 {location.line} 行</button>:label&&<span>{label}</span>}
			</div>
			<p>{change||problem}</p>
			{problem&&change&&problem!==change&&<details><summary>查看理由与原文</summary><p>{problem}</p></details>}
		</div>)}
		{!!reasons.length&&<details className="review-reasons" open={!findings.length}>
			<summary>逐项审阅意见 · {reasons.length}</summary>
			{reasons.map(({claim,reason},i)=><div key={i}>
				<strong>{claim==="coverage"?"原核验范围":claim.startsWith("premises:")?"直接前提":claim.startsWith("scope:")?"量词与条件":"命题核对"}</strong>
				{claim!=="coverage"&&<small>　{claim.split(":").pop()}</small>}<p>{reason}</p>
			</div>)}
		</details>}
		{!!limits.length&&<details className="review-reasons" open={note.verdict==="INCOMPLETE"}>
			<summary>审阅范围与待补材料 · {limits.length}</summary>
			{limits.map((text,i)=><p key={i}>{text}</p>)}
		</details>}
		{error&&<p role="alert" className="bad">{error}</p>}
		{source&&createPortal(<Modal wide title={leaf(source.spot.path)+" · 第 "+source.spot.line+" 行"} close={()=>show(undefined)}>
			<p className="review-path">{source.spot.path}</p>
			<pre className="review-excerpt">{source.lines.map((line,i)=><span key={i}
				aria-current={source.start+i===source.spot.line?"location":undefined}><b>{source.start+i}</b><code>{line}</code></span>)}</pre>
		</Modal>,document.body)}
	</section>
}
