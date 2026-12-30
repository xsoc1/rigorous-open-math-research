import { invoke } from "@tauri-apps/api/core"

export type ReviewSpot = {path:string,line:number,digest:string}
export type ReviewNote = {claim:string,verdict:string,reason:string,count?:number,limitations?:string[],reasons?:{claim:string,reason:string}[],
	findings?:{label:string,problem:string,change:string,location?:ReviewSpot}[]}
export type Material = {path:string, role:string, state:string, locator:string}
export type Citation = {title:string,locator:string,path:string,source:string,url:string,detail:string}
export type ProofEntry={statement:string,locator:string,path:string,digest:string,current:boolean,external:string[]}
export type Appendix = {quantifiers?:{total:number,exists:number,premises:number,reason:string},coverage?:ProofEntry[],reviews:Citation[],limits:string[],reports:Citation[],sources:Citation[],runs:Citation[],
	standard:Record<string,string>,axioms:Record<string,Citation>,missing:string[],local:boolean}
type Reference={id:string,text:string}
export type Reduction={goal:Reference,conditions:Reference[],example?:Reference}
export type RouteCredit={by?:string,at?:string,url?:string,version:string,revision:string,state:string,caption:string,stale:boolean,
	decisions?:{at:string,state:string,reason:string,replacement?:string,by?:string,version:string}[],
	uses:{id:string,historical:boolean}[]}
export type Assembly={goal:string,result:string,inputs:string[],relative:string[],version:string,
	state:"ready"|"prepared"|"blocked"|"draft"|"sealed",missing:{id:string,reason:string}[]}
export type Route={goal:string,via:string,conditions:string[],example?:string,test?:string,verified:boolean,
	missing:string[],objections:Record<string,string[]>,sample:boolean,signals:string[],signalsByTarget?:Record<string,string[]>,proposed?:boolean,contribution?:{state:string,stale:boolean,uses:number},exampleIssues:string[]}
export type StatementParts={inputs:string[],output:string}
export type LocalSources={total:number,recorded?:"strict"|"external"|"partial",problems:{file:string,path:string,state:string,chain?:string[]}[]}
export type Verification = {path:string,status:string,scope:string,build:"none"|"unbuilt"|"compiled"|"passed"|"partial"|"failed",compilation:string,sources:number}
export type Claim = {local_only?:boolean,assembly?:{via?:string},proposal?:RouteCredit,interface?:StatementParts,id:string, title:string,text:string,purpose?:string,kind:string,gap:string,next:string,needs:string[],closure:string[],issues:string[],files:Material[],origin?:string,check?:{verification?:Verification,localSources?:LocalSources,label:string,code:string,analysis:string,tier?:string,tierLabel?:string,natural?:boolean,appendix?:Appendix,scope?:string,assumptions?:string[]},context?:{id:string,label:string}[]}
export type Document = {path:string, related?:{claims:string[],title:string,usage:string,group:string}, group:string, groups?:string[], external?:boolean, hidden?:boolean, stamp:string, size:number}
export type Reading = Record<string,{title:string,alerts:string[]}>
export type ReviewPath = "source"|"original"|"audit"|"paper"|"report"
export type ReviewItem = {id:string,title:string,paperTitle:string,section:string,claim:string,registered:string,
	paths:Partial<Record<ReviewPath,string>>,active:boolean,audited:boolean,decision:string,lean:string,
	steps:number,targets:number,pending:boolean,issues:string[]}
export type Batch = {title:string,implicit:boolean,items:ReviewItem[]}
export type Source = {title:string,claims:string[],status:string,impact:string,url?:string,path?:string,version?:string,locator?:string}
export type Survey = {sections:{title:string,text:string,issues:string[]}[],symbols:Record<string,{name:string,meaning:string}>,
	sources:Record<string,Source>,updated:string,synced?:string,history:{key:string,date:string}[]}
export type Research = {assemblies?:Assembly[],routes?:Route[],goals?:string[],counterexamples?:{id:string,targets:string[],verified:boolean}[],main:string[],frontier:string[],affected:string[],revisit:string[],hasSurvey:boolean,
	sources:Record<string,Source>,topics:Record<string,{title:string,path:string,claims:string[],obstacle?:string,revisit?:string}>}
type CurrentEvidence={focus:string,start?:string,next?:string,state?:string,successor?:string,migrations?:Record<string,string>,missing_targets?:string[],inspect?:string,omitted?:number,chain?:{total:number,strict:number,external:number,reported?:number,needs_check:number},closure:Record<string,{
	code:string,same?:number,files?:number,localSources?:{total:number,unavailable:number},unbound?:number,issue?:string,other?:{role:string,state:string,path:string}[]}>}
export type Data = {title:string, mode:string, modules?:boolean, git:boolean, files:Document[], claims:Claim[], reading:Reading, warnings:string[], inventoryErrors?:string[], revision:number,
	reviews?:Batch|{error:string},
	survey?:Survey,research?:Research,lean?:{desk_now?:CurrentEvidence,delivery?:{pending:number,claims:string[],next:string,state:string,items?:{id:string,state:string,action:string}[]},corrections?:Record<string,string>,review_return?:ReviewNote,current?:{claim:string,status:string,progress?:{phase:"sources"|"verify"|"recheck"|"evidence",done:number,total:number},proof?:string},suspended?:{claim:string,reason:string,kind:string,until:string}[],debt:{id:string,uses:number}[]},
	intro?:{goal:string,background?:string,path?:string,focus?:string}|null}
export type Observation = {alias:string, at:string, status:string, summary:string, links:{label:string,path:string,stamp:string}[]}
export type Catalog = {roots:string[], example:string, workspace?:string, launch?:string|null, lastProject?:string|null, preview?:boolean|null, warning?:string, observations?:Record<string,Observation>}
export function observation(catalog:Catalog,root:string)
{
	const entry=catalog.observations?.[root]
	if(entry&&[entry.alias,entry.at,entry.status,entry.summary].every(s=>typeof s==="string"&&s.trim())
		&&Array.isArray(entry.links)&&entry.links.every(l=>l&&[l.label,l.path,l.stamp].every(s=>typeof s==="string")))
		return entry
}
export function project_name(catalog:Catalog,root:string)
{
	if(root===catalog.example&&root)return "内置示例"
	return observation(catalog,root)?.alias||leaf(root)
}
export type Directory = {files:Document[], inventoryErrors:string[], warnings:string[]}
export type Actions = {
	directory?:Directory, directoryError?:string,
	preview:boolean, data:Data, root:string, claim:Claim|undefined, pick:(id:string)=>void, go:(p:string)=>void,
	open:(path:string)=>void, note:()=>void, refresh:()=>Promise<Data|undefined>, notify:(s:string)=>void
}
export const stateNames:Record<string,string>={unbound:"未绑定版本",same:"与登记一致",changed:"已更改",empty:"空文件",missing:"缺少原件",unavailable:"缺失或不可读"}
export const roles:Record<string,string>={proof:"证明",source:"来源",lean:"Lean 源码",build:"编译回执",review:"独立复核",note:"原文",data:"实验",axioms:"外引说明",readback:"类型盲读"}
export const kinds:Record<string,string>={result:"研究结论",lemma:"引理",question:"问题",map:"地图索引",open:"待研究",method:"方法",handoff:"交接草稿",counterexample:"反例",withdrawn:"已撤回"}
export function call<T>(root:string,op:string,params:object={}):Promise<T>
{
	return invoke<T>("desk_call",{request:{...params,root,op}})
}

export function leaf(name:string)
{
	return name.split(/[\\/]/).pop()||name
}
