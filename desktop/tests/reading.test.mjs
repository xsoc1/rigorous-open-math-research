import test from "node:test"
import assert from "node:assert/strict"
import {material_index,document_titles,heading,instructions,reading_markdown,reference} from "../src/reading.ts"

import {delimiters,passage,place_preview,proof_of,source_of} from "../src/statement.ts"

const names={R1:{title:"稠密窗口"},R2:{title:"临界迹"},R3:{title:"有限约束"},R5:{title:"高阶投影"},
	J12:{title:"互异三单位分数"},B12:{title:"权重一的解"},"A3-KREIN-FINITE":{title:"有限维分类"}}

test("Only complete, identified groups of propositions are expanded",()=>{
	assert.equal(reference("R1–3,5",names),"稠密窗口、临界迹、有限约束、高阶投影")
	assert.equal(reference("A3-KREIN-FINITE",names),"有限维分类")
	for(const s of ["R1–4","R2–1","1–3","R2、Z5","__proto__"])assert.equal(reference(s,names),undefined)
	assert.equal(heading("R2 · 临界点的反例",names),"临界点的反例")
	assert.equal(heading("继续读 R2 · 临界迹",names),"继续读 临界迹")
	assert.equal(heading("R1 的证明",names),"“稠密窗口”的证明")
	assert.equal(heading("ED2 相容性",names),"ED2 相容性")
})

test("Reading tables and headings change labels, never destinations, math or examples",()=>{
	const text=value=>({type:"text",value})
	const row=(...items)=>({type:"tableRow",children:items.map(child=>({type:"tableCell",children:[child]}))})
	const label=text("节点"),proof=text("J12、B12"),deps=text("R1–2")
	const link={type:"link",url:"notes/proof.md#J12",children:[proof]}
	const formula={type:"inlineMath",value:"R1-3"}
	const code={type:"code",value:"R1"}
	const body=text("见 R2 及 R3")
	const name=text("R2"),prefix=text("R1 · ")
	const root={type:"root",children:[
		{type:"heading",children:[name]},{type:"heading",children:[prefix,formula]},
		{type:"table",children:[row(label,text("依赖")),row(link,deps)]},
		{type:"paragraph",children:[body]},code
	]}
	reading_markdown(root,names)
	assert.equal(name.value,"临界迹")
	assert.equal(prefix.value,"")
	assert.equal(label.value,"命题")
	assert.deepEqual(JSON.parse(root.children[2].children[1].children[0].data.hProperties["data-claims"]),["J12","B12"])
	assert.equal(proof.value,"互异三单位分数\n权重一的解")
	assert.equal(deps.value,"稠密窗口\n临界迹")
	assert.equal(link.url,"notes/proof.md#J12")
	assert.deepEqual([formula.value,code.value,body.value],["R1-3","R1","见 R2 及 R3"])
})

test("The document list names dedicated proofs without relabelling shared sources",()=>{
	const proof=path=>({path,role:"proof"})
	const titles=document_titles([{id:"R1",files:[proof("proof.md"),proof("shared.md")]},
		{id:"R2",files:[proof("shared.md")]}],names)
	assert.equal(titles.get("proof.md"),"稠密窗口")
	assert.equal(titles.get("shared.md"),"")
	assert.equal(titles.get("problems/README.md"),"问题地图")
})

test("Operational prompt files are distinct from research notes",()=>{
	for(const file of ["AGENTS.md","sub/Agents.override.md","a\\research_hints.md","research-hints.zh.md","SKILL.md"])
		assert.equal(instructions(file),true)
	for(const file of ["notes/agent-estimates.md","notes/agents.md.tex","research_map.md","literature/survey.md"])
		assert.equal(instructions(file),false)
})

test("Two links in one cell retain three independent destinations and both source links",()=>{
	const link=(url,value)=>({type:"link",url,children:[{type:"text",value}]})
	const left=link("first.md","R1、R2"),right=link("second.md","R3")
	const row=children=>({type:"tableRow",children:[{type:"tableCell",children}]})
	const group=row([left,{type:"text",value:"、"},right])
	reading_markdown({type:"root",children:[{type:"table",children:[row([{type:"text",value:"节点"}]),group]}]},names)
	assert.deepEqual(JSON.parse(group.children[0].data.hProperties["data-claims"]),["R1","R2","R3"])
	assert.deepEqual([left.url,right.url],["first.md","second.md"])
})

test("Follow the declared proof, not the first file, stale copy or agent instruction",()=>{
	const original={path:"source.md",role:"source",state:"same"}
	const proof={path:"proof.md",role:"proof",state:"unbound"}
	const files=[original,{...proof,state:"changed"},{...proof,path:"AGENTS.md"}]
	assert.equal(source_of({files}),original)
	assert.equal(proof_of({files}),undefined)
	assert.equal(proof_of({files:[...files,proof]}),proof)
})

test("A long hypothesis, displayed formula and final qualification reach the preview intact",()=>{
	const statement="设 "+ "条件。".repeat(120)+"\n$$\na_n>0\n$$\n允许等号。"
	const result=passage({path:"paper.md ver1",locator:""},"# 名称\n## 定理\n\n"+statement+"\n\n## 证明\n另文")
	assert.equal(result.body,statement)
	assert.equal(result.label,"原文陈述")
})

test("A shared manuscript opens at the assigned section, not a different proof",()=>{
	const text="# 原稿\n## 1. 标题\n第一项\n## 2. 第二项\n**引理。** 假设\n**证明。** 原证\n补充结论\n## 3. 第三项\n不相关"
	const result=passage({path:"paper.md",locator:"D1 · §2 · 未独审"},text)
	assert.equal(result.line,4)
	assert.match(result.body,/补充结论/)
	assert.doesNotMatch(result.body,/第一项|第三项/)
	assert.equal(passage({path:"paper.md",locator:"L8 起"},text).line,8)
	assert.match(passage({path:"paper.md",locator:"§1–2"},text).body,/第一项[\s\S]*补充结论/)
})

test("TeX theorem and statement sections preserve mathematics but not the proof body",()=>{
	const tex={path:"theory.tex",locator:""}
	const result=passage(tex,"原始文件\n\\begin{theorem}[稠密性]\\label{thm:main}\n\\[x=0\\]\n\\end{theorem}\n\\begin{proof}")
	assert.equal(result.line,2)
	assert.equal(result.body,"**稠密性**\n\n$$x=0$$")
	const section=passage(tex,"描述\n\\section*{1. 对象与结论}\n\\textbf{定理.} \\(n>2\\)\n\\section*{2. 证明}\n证明正文")
	assert.equal(section.body,"**定理.** $n>2$")
	assert.equal(delimiters("~~~\n\\(x\\)\n~~~"),"~~~\n\\(x\\)\n~~~")
})

test("A hover card stays in the viewport, leaving the hovered text reachable",()=>{
	for(const rect of [{left:18,right:196,top:16,bottom:50},{left:520,right:874,top:559,bottom:594},{left:186,right:752,top:292,bottom:326}]){
		const p=place_preview(rect,900,600)
		const top=p.top??600-p.bottom-p.maxHeight
		assert.ok(p.left>=0&&p.left+p.width<=900&&top>=0&&top+p.maxHeight<=600)
		assert.ok(p.left>=rect.right||p.left+p.width<=rect.left||top>=rect.bottom||top+p.maxHeight<=rect.top)
	}
})

test("Reading hides machine artifacts and honors the more precise line",()=>{
	for(const path of ["lean/Theorem.lean","layer/LEAN.json","state/claims.json","research/artifacts/x/report.md","logs/build.log"])
		assert.equal(instructions(path),true)
	assert.equal(passage({path:"s.md",locator:"L4 · §1"},"# Title\n## 1. Intro\nClaim\nProof").line,4)
})

test("Shared manuscripts are searchable by every proposition, once per file",()=>{
	const path="notes/shared.md",rows=["R1","R2"].map(id=>({id,kind:"lemma",files:[{path,role:"proof"}]}))
	const names={R1:{title:"上界"},R2:{title:"下界"}}
	const articles=material_index([{path,group:"证明",groups:["证明","文献"]},
		{path:"reports/reading.md",group:"复核"},{path:"prompt.md"},{path:"AGENTS.md.before.txt"},
		{path:"review.lean"},{path:"other.md",hidden:true}],rows,names)
	assert.equal(articles.length,2)
	assert.deepEqual(articles[0].links,["R1","R2"])
	assert.deepEqual(articles[0].labels,["证明","文献"])
	assert.equal(articles[0].claim,undefined)
	assert.match(articles[0].key,/上界 下界/)
	assert.equal(articles[1].group,"复核")
})

test("Reading links give context without claiming a proof",()=>{
	const path="papers/lecture.pdf",names={A:{title:"临界迹"},B:{title:"迹核"}}
	const doc={path,external:true,group:"文献",related:{claims:["A","B"],title:"边界条件",usage:"只作比较"}}
	const rows=[{id:"A",kind:"method",files:[{path,role:"source"}]}]
	const [item]=material_index([doc],rows,names)
	assert.deepEqual(item.links,["A","B"])
	assert.equal(item.claim,undefined)
	assert.equal(item.title,"边界条件")
	assert.match(item.key,/只作比较 临界迹 迹核/)
})
