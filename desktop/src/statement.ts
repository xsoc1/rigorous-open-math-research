import type {Claim,Material} from "./model"
import {instructions} from "./reading.ts"

export function proof_of(row:Claim)
{
	return row.files.find(f=>f.role==="proof"&&["same","unbound"].includes(f.state)&&!instructions(f.path))
}

export function is_proof(row:Claim,file?:Material)
{
	return file?.role==="proof"&&!["open","question","withdrawn"].includes(row.kind)
}

export function source_of(row:Claim)
{
	return proof_of(row)||row.files.find(f=>["source","note"].includes(f.role)&&
		["same","unbound"].includes(f.state)&&!instructions(f.path))
}

export function markdown_path(path:string)
{
	return /\.(md( [a-z0-9_-]{1,32})?|markdown)$/i.test(path)
}

// Older research manuscripts also use the LaTeX delimiters \(...\) and \[...\].
// Keep code fences and inline literals verbatim.
export function delimiters(text:string)
{
	return text.replace(/^(?:~~~|```)[\s\S]*?^(?:~~~|```)[ \t]*$|`[^`\n]*`|\\\((.+?)\\\)|\\\[([\s\S]+?)\\\]/gm,
		(s,inline,display)=>inline!==undefined?"$"+inline+"$":display!==undefined?"$$"+display+"$$":s)
}

type Passage={line:number,body:string,label:string}
const section=/^#{2,6}\s+(?:§\s*)?(\d+)(?:[.、．:：\s]|$)/
const assertion=/^(?:#{1,6}\s+|\*\*)(?:定理|主张|结论|命题|推论|引理|反例|判据|Theorem|Lemma|Proposition)/
const proof=/^(?:#{1,6}\s+|\*\*|__)(?:证明|证法|Proof)(?=[\s。.:：*_]|$)/i

function tex_source(lines:string[],start:number):Passage
{
	const text=lines.slice(start).join("\n")
	const blocks=[...text.matchAll(/^\\begin\{(theorem|proposition|corollary|thm)\}(\[[^\]\n]*\])?([\s\S]*?)\\end\{\1\}/gm)]
	if(!blocks.length)
	{
		const i=lines.findIndex((s,n)=>n>=start&&/^\\section\*?\{.*(?:结论|定理|陈述)/.test(s))
		if(i<0)return {line:start+1,body:"",label:""}
		const j=lines.findIndex((s,n)=>n>i&&/^\\section\*?\{/.test(s))
		const src=lines.slice(i+1,j<0?undefined:j).join("\n").replace(/\\textbf\{([^{}]+)\}/g,"**$1**")
		return {line:i+1,body:delimiters(src.trim()),label:"原稿定理"}
	}
	const main=blocks.find(b=>/\\label\{(?:thm:)?main\}/.test(b[3]))
	const found=main?[main]:blocks
	const body=found.map(b=>{
		const caption=b[2]?"**"+b[2].slice(1,-1)+"**\n\n":""
		return caption+delimiters(b[3].replace(/\\label\{[^}]*\}/g,"").trim())
	}).join("\n\n")
	const line=start+text.slice(0,found[0].index).split("\n").length
	return {line,body,label:"原稿定理"}
}

// Resolve only explicit line / section anchors. An unmarked paper may interleave
// assumptions, assertions and arguments; show that text as source, not a new theorem.
export function passage(file:Material,text:string):Passage
{
	const lines=text.split(/\r?\n/)
	const at=Number(/(?:^|[\s·])L(\d+)\b/.exec(file.locator)?.[1])-1
	let start=at>=0&&at<lines.length?at:0
	if(/\.tex$/i.test(file.path)){
		const found=tex_source(lines,start)
		return at===start?{...found,line:start+1}:found
	}
	if(!markdown_path(file.path))return {line:start+1,body:"",label:""}
	const revision=/^([A-Za-z]+\d*-\d+)\s*[,·，]/.exec(file.locator)
	if(!start&&revision)
	{
		const i=lines.findIndex(s=>s.startsWith("## "+revision[1]+" "))
		if(i>0)start=i
	}
	const span=/§\s*(\d+)(?:\s*[-–—]\s*(\d+))?/.exec(file.locator)
	const named=/(命题|定理|引理)\s*(\d+)/.exec(file.locator)
	let end=lines.length
	if(span&&at!==start)
	{
		const i=lines.findIndex(line=>section.exec(line)?.[1]===span[1])
		if(i>=0)
		{
			start=i
			const next=lines.findIndex((s,j)=>j>i&&Number(section.exec(s)?.[1])>Number(span[2]||span[1]))
			if(next>0)end=next
		}
	}
	else if(named&&at!==start)
	{
		const i=lines.findIndex(line=>assertion.test(line)&&line.replace(/\s/g,"").includes(named[1]+named[2]))
		if(i>=0)start=i
	}
	if(start>0&&!span&&/^## /.test(lines[start]))
	{
		const next=lines.findIndex((s,i)=>i>start&&/^## /.test(s))
		if(next>0)end=next
	}
	const area=lines.slice(start,end)
	const first=area.findIndex(s=>assertion.test(s))
	const until=area.findIndex((s,i)=>i>Math.max(first,0)&&proof.test(s))
	const next=area.findIndex((s,i)=>i>first&&/^#{2,6} /.test(s))
	const heading=first>=0&&/^#+ /.test(area[first])
	const from=heading?first+1:0
	const stop=until>0?until:first>=0&&next>first?next:undefined
	let fragment=area.slice(from,stop)
	if(!from&&/^# /.test(fragment[0]))fragment=fragment.slice(1)
	// One section may contain several assertions and intervening proofs.
	if(!named&&(span||area.slice((stop??area.length)+1).some(s=>/^(?:## |\*\*)(?:定理|命题|推论|主张)/.test(s))))fragment=area
	const label=span&&start>0?"原文 · "+span[0]:stop&&fragment!==area?"原文陈述":"对应原文"
	return {line:start+1,body:delimiters(fragment.join("\n").trim()),label}
}

export function place_preview(rect:{left:number,right:number,top:number,bottom:number},width:number,height:number)
{
	const edge=14,gap=8,preferred=Math.min(516,width-edge*2)
	const right=width-rect.right-edge-gap,left=rect.left-edge-gap
	const side=Math.max(right,left)>=Math.min(preferred,384)
	const size=side?Math.min(preferred,Math.max(right,left)):preferred
	const x=side?(right>=left?rect.right+gap:rect.left-size-gap):rect.left-12
	const above=rect.top-edge-gap,below=height-rect.bottom-edge-gap
	const room=Math.min(560,Math.floor(height*.75),side?height-edge*2:Math.max(above,below))
	const y=Math.min(height-edge-room,Math.max(edge,rect.top-45))
	return {width:size,left:Math.max(edge,Math.min(width-size-edge,x)),maxHeight:room,
		...(side?{top:y}:below>=above?{top:rect.bottom+gap}:{bottom:height-rect.top+gap})}
}
