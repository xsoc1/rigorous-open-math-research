import {useEffect,useRef,useState} from "react"
import {call,type Directory} from "./model"

// A full file walk must never delay opening a project or supply proof status.
// Only the current project's latest walk may replace its list.
export function use_directory(root:string,visible:boolean,paused:boolean)
{
	const [state,set]=useState<{root:string,data?:Directory,error?:string}>()
	const last=useRef(0),pending=useRef(""),generation=useRef(0)
	async function scan(force=false)
	{
		if(!root||!force&&(pending.current===root||Date.now()-last.current<12000))return
		const token=++generation.current
		pending.current=root
		last.current=Date.now()
		try{
			const next=await call<Directory>(root,"catalogue")
			if(token!==generation.current)return false
			set(old=>old?.root===root&&old.data&&JSON.stringify(old.data)===JSON.stringify(next)?old:{root,data:next})
			return true
		}catch(e){
			if(token===generation.current)set({root,error:"目录读取失败："+String(e)})
			return false
		}finally{if(token===generation.current)pending.current=""}
	}
	useEffect(()=>{
		last.current=0
		scan()
		return ()=>{generation.current++;pending.current=""}
	},[root])
	useEffect(()=>{
		if(!visible||paused||!root)return
		const update=()=>{if(!document.hidden)scan()}
		update()
		const timer=setInterval(update,15000)
		document.addEventListener("visibilitychange",update)
		return ()=>{clearInterval(timer);document.removeEventListener("visibilitychange",update)}
	},[visible,paused,root])
	return {directory:state?.root===root?state.data:undefined,problem:state?.root===root?state.error:"",scan}
}
