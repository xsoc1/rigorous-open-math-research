import type {Root,RootContent,Table} from "mdast"
import type {Claim,Reading,Document} from "./model"

export function instructions(path:string)
{
	if(/\.(?:tex|texpart|bib|typ|pdf)$/i.test(path))return false
	if(/(?:\.(?:lean|olean|jsonl?|log|toml|lock|stdout|stderr|sha256|fls|fdb_latexmk|aux|xdv|toc|err|out)$|(?:^|\/)(?:lean|lean-proof|state\/history|prompts?|subagents|agent-prompts?)\/|(?:^|\/)research\/artifacts\/(?:.*\/)?report\.md$)/i.test(path.replaceAll("\\","/")))return true
	const file=path.split(/[\\/]/).at(-1)||""
	if(/^(?:lean-toolchain|.*(?:stdout|stderr|expected-type)\.txt|(?:.*[-_])?agents(?:_session_log|_history)?(?:[.][^\/]*)?[.](?:md|txt|before|snapshot|bak|pre)|(?:frozen_)?task\.md|handoff\.md|(?:.*[-_])?agents|.*(?:\bprompt|[_-]prompt|[-_]packet|_instructions).*\.(?:md|txt|py))$/i.test(file))return true
	return /^(?:agents(?:\.override)?|claude|gemini|skill|contributing|research[-_]standards|research[-_]hints(?:\.[\w-]+)?)\.md$/i.test(file)
}

const sections=new Map([
	["docs/living-survey.md","研究综述"],
	["README.md","项目首页"],["problems/README.md","问题地图"],["research_map.md","研究地图"],
	["state/overview.md","研究目标与数学背景"],["state/RESUME.md","接续记录"],["literature/survey.md","文献调研"],["formal/README.md","形式化说明"]
])

// A collection with several proofs has no single proposition for a title.
export function document_ids(rows:Claim[])
{
	const ids=new Map<string,string>()
	for(const row of rows)
	{
		for(const file of row.files)
		{
			if(file.role!=="proof"||sections.has(file.path))continue
			ids.set(file.path,ids.has(file.path)?"":row.id)
		}
	}
	return ids
}

export function document_titles(rows:Claim[],names:Reading,ids=document_ids(rows))
{
	const titles=new Map(sections)
	for(const row of rows)for(const file of row.files){
		if(row.check?.verification?.path===file.path)titles.set(file.path,"核验说明 · "+names[row.id].title)
	}
	for(const [path,id] of ids)titles.set(path,id?names[id].title:"")
	return titles
}

// Index every associated title, including separate propositions in a shared paper.
export function material_index(files:Document[],rows:Claim[],names:Reading)
{
	const ids=document_ids(rows),titles=document_titles(rows,names,ids)
	const refs=new Map<string,Set<string>>()
	for(const row of rows){
		if(row.kind==="handoff")continue
		for(const f of row.files){
			if(!refs.has(f.path))refs.set(f.path,new Set())
			refs.get(f.path)!.add(row.id)
		}
	}
	return files.filter(f=>!f.hidden&&!instructions(f.path)).map(f=>{
		const links=[...new Set([...(refs.get(f.path)||[]),...(f.related?.claims||[])])]
		const title=titles.get(f.path)||f.related?.title||""
		const key=[f.path,title,f.related?.usage||"",...links.map(id=>names[id].title)].join(" ").toLowerCase()
		return {...f,title,links,key,claim:ids.get(f.path)||undefined,labels:f.groups||[f.group]}
	})
}

function lookup(names:Reading,key:string)
{
	return Object.hasOwn(names,key)?names[key].title:undefined
}

// Only expand complete, unambiguous groups. Never manufacture a name for
// a missing entry or reinterpret mathematical ranges in ordinary prose.
export function reference_keys(label:string,names:Reading)
{
	const exact=lookup(names,label)
	if(exact)return [label]
	let prefix=""
	const keys:string[]=[]
	for(const part of label.split(/[、,，]\s*/))
	{
		const group=/^([A-Za-z]*)(\d{1,6})(?:[–-](\d{1,6}))?$/.exec(part)
		if(!group)
		{
			const title=lookup(names,part)
			if(!title)return
			keys.push(part)
			continue
		}
		prefix=group[1]||prefix
		const first=Number(group[2]),last=Number(group[3]||group[2])
		if(!prefix||last<first||last-first>500)return
		for(let k=first;k<=last;k++)
		{
			const title=lookup(names,prefix+k)
			if(!title)return
			keys.push(prefix+k)
		}
	}
	return keys
}

export function reference(label:string,names:Reading,separator="、")
{
	return reference_keys(label,names)?.map(id=>names[id].title).join(separator)
}

export function heading(text:string,names:Reading)
{
	const head=/^(继续读\s+)?([\w.-]+)(?:\s*[·:：—|]\s*|\s+-\s+)(?=\S)/.exec(text)
	if(head&&lookup(names,head[2]))return (head[1]||"")+text.slice(head[0].length)
	const possessive=/^([A-Za-z]+\d+)\s+的(.+)$/.exec(text)
	if(possessive&&lookup(names,possessive[1]))return "“"+names[possessive[1]].title+"”的"+possessive[2]
	return reference(text,names)||text
}

function table_labels(table:Table,names:Reading)
{
	const [header,...rows]=table.children
	if(!header||!rows.length)return
	for(const [i,cell] of header.children.entries())
	{
		const node=cell.children[0]
		if(cell.children.length!==1||node.type!=="text"||!/^(编号|序号|节点|id|problem id|直接前提|前提|依赖)$/i.test(node.value))continue
		let expanded=false
		for(const row of rows)
		{
			const target=row.children[i]
			if(!target)continue
			const ids:string[]=[]
			let complete=true
			for(const entry of target.children)
			{
				// Keep the link itself, not just its label.
				const part=entry.type==="link"&&entry.children.length===1?entry.children[0]:entry
				if(part.type!=="text"&&part.type!=="inlineCode"){complete=false;continue}
				if(/^[、,，\s]+$/.test(part.value))continue
				const keys=reference_keys(part.value,names)
				if(!keys){complete=false;continue}
				ids.push(...keys)
				part.type="text"
				part.value=keys.map(id=>names[id].title).join("\n")
				expanded=true
			}
			if(complete&&ids.length)
			{
				target.data={...target.data,hProperties:{"data-claims":JSON.stringify(ids)}}
				for(const item of target.children)
				{
					if(item.type==="link")item.data={...item.data,hProperties:{"data-original":target.children.length===1?"原表链接":item.url.split("/").pop()}}
				}
			}
		}
		if(expanded&&/^(编号|序号|节点|id|problem id)$/i.test(node.value))node.value="命题"
	}
}

export function reading_markdown(root:Root,names:Reading)
{
	function visit(node:RootContent)
	{
		if(node.type==="table")table_labels(node,names)
		if(node.type==="heading"||node.type==="link")
		{
			const first=node.children[0]
			if(first?.type==="text"&&node.children.length===1)
			{
				const key=/^([\w.-]+)(?=$|\s+的|\s*[·:：—])/.exec(first.value)?.[1]
				if(node.type==="link"&&key&&lookup(names,key))node.data={...node.data,hProperties:{"data-claim":key}}
				first.value=heading(first.value,names)
			}
			else if(first?.type==="text"&&node.type==="heading")
			{
				const prefix=/^([\w.-]+)(?:\s*[·:：—|]\s*|\s+-\s+)$/.exec(first.value)
				first.value=prefix&&lookup(names,prefix[1])?"":heading(first.value,names)
			}
		}
		// Literal examples, formulas, raw source and link destinations stay intact.
		if("children" in node)node.children.forEach(visit)
	}
	root.children.forEach(visit)
}
