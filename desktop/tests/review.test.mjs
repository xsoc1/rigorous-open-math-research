import test from "node:test"
import assert from "node:assert/strict"
import {first_path,level,review_status,select_items,stage} from "../src/review.ts"

const draft={id:"n",title:"级数",section:"收敛",lean:"none",audited:false,paths:{source:"paper.md"},issues:[]}
const revised={...draft,id:"p",paperTitle:"幂级数收敛半径",audited:true,steps:48,decision:"blocked",
	paths:{...draft.paths,paper:"radius.md",audit:"audit.md",report:"gap.md"}}

test("A rewrite can still need a repair, and local checks and author decisions are not seals",()=>{
	for(const f of ["audited","rewritten","blocked"])assert.equal(stage(revised,f),true)
	assert.equal(stage(revised,"waiting"),false)
	assert.equal(level(revised),"local")
	assert.equal(review_status(revised),"仍有缺口")
	assert.equal(stage({...revised,decision:"covered"},"full"),false)
	for(const lean of ["strict","external","partial","pending","stale","none"]){
		assert.equal(stage({...draft,lean},"full"),["strict","external"].includes(lean))
	}
	assert.equal(level({...revised,lean:"stale"}),"stale")
	assert.equal(stage({...draft,decision:"archive"},"archive"),false)
	assert.equal(stage({...draft,decision:"archive",audited:true,paths:{report:"why.md"}},"archive"),true)
})

test("Search is scoped, active and blocked come first, and readers prefer the latest paper",()=>{
	const active={...draft,id:"Z",active:true,section:"比较"}
	const items=[draft,revised,active]
	assert.deepEqual(select_items(items,"all","","",""),[active,revised,draft])
	assert.deepEqual(select_items(items,"rewritten","收敛","local","半径"),[revised])
	assert.deepEqual(select_items(items,"full","","","radius"),[])
	assert.deepEqual(select_items(items,"waiting","比较","","z"),[active])
	assert.deepEqual(items,[draft,revised,active])
	assert.equal(first_path(revised),"paper")
	assert.equal(first_path(revised,"audit"),"audit")
	assert.equal(first_path(draft,"paper"),"source")
})
