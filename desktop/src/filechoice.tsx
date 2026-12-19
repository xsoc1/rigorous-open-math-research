import {useState} from "react"
import {FileSearch,ChevronLeft,ChevronRight} from "lucide-react"
import {Actions,Document,leaf} from "./model"
import {Modal} from "./read"

// Mount only the current page of paths. A large project can have tens of thousands of files.
export function FileChoice({api,label,placeholder,items,choose,disabled=false}:{
	api:Actions,label:string,placeholder:string,items:()=>({path:string,related?:Document["related"]})[],choose:(f:string)=>void,disabled?:boolean
}){
	const [open,show]=useState(false),[query,input]=useState(""),[index,pick]=useState(0)
	const text=query.trim().toLowerCase()
	const options=open&&api.directory?items().filter(f=>!text||(f.path+" "+(f.related?.title||"")).toLowerCase().includes(text)):[]
	const size=40,start=Math.min(index,Math.max(0,Math.ceil(options.length/size)-1))*size
	const dismiss=()=>{show(false);pick(0);input("")}
	return <div className="file-choice">
		<span>{label}</span>
		<button className="input" type="button" disabled={disabled||!api.directory} onClick={()=>show(true)}>
			<FileSearch/><span>{api.directory?placeholder:api.directoryError||"正在读取材料目录…"}</span>
		</button>
		{open&&<Modal title={label} wide close={dismiss}>
			<div className="bar"><input type="search" value={query} aria-label="筛选文件" placeholder="输入题名或路径"
				onKeyDown={e=>{if(e.key==="Enter")e.preventDefault()}}
				onChange={e=>{pick(0);input(e.target.value)}}/>
				<button type="button" aria-label="前一页文件" disabled={!start} onClick={()=>pick(start/size-1)}><ChevronLeft/></button>
				<small>{options.length?start+1+"–"+Math.min(start+size,options.length)+" / ":""}{options.length} 份</small>
				<button type="button" aria-label="后一页文件" disabled={start+size>=options.length} onClick={()=>pick(start/size+1)}><ChevronRight/></button>
			</div>
			<div className="file-options" key={start+query}>
				{options.slice(start,start+size).map(f=><button type="button" className="asset" key={f.path} onClick={()=>{choose(f.path);dismiss()}}>
					<div><strong>{f.related?.title||leaf(f.path)}</strong><small>{f.path}</small></div>
				</button>)}
				{!options.length&&<p>没有符合条件的文件。</p>}
			</div>
		</Modal>}
	</div>
}
