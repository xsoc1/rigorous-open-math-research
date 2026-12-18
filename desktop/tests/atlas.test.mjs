import {test} from "node:test"
import assert from "node:assert/strict"
import {network,neighborhood,layout,path_nodes,scope_rows} from "../src/topology.ts"

const rows=entries=>Object.entries(entries).map(([id,needs])=>({id,needs}))
const ids=vertices=>[...vertices].map(p=>p.row.id).sort()
const graph=network(rows({A:[],B:["A"],C:["A"],D:["B","C"],E:["B"],F:["E"],Z:["missing"]}))
const node=id=>graph.index.get(id)

test("Main includes premises; frontier includes nearby questions, never invents an edge",()=>{
	const data=rows({a:[],b:["a"],c:["b"],q:[],x:[]})
	data[1].context=[{id:"q"}]
	assert.deepEqual(scope_rows(data,["c"],false).map(n=>n.id),["a","b","c"])
	const selected=scope_rows(data,["q"],true)
	assert.deepEqual(selected.map(n=>n.id),["a","b","q"])
	assert.equal(network(selected).edges.length,1)
	assert.equal(scope_rows(data,["missing"],false),data)
})

test("Only declared edges, always pointing from premise to user",()=>{
	const view=neighborhood(graph,node("D"),"up",1)
	assert.deepEqual(ids(view.nodes),["B","C","D"])
	assert.deepEqual(view.edges.map(([p,q])=>p.row.id+q.row.id),["BD","CD"])
	assert.equal(view.more,true)
	assert.deepEqual(ids(neighborhood(graph,node("B"),"down",1).nodes),["B","D","E"])
	assert.equal(neighborhood(graph,node("Z"),"both",2).more,false)
	assert.equal(neighborhood(graph,undefined,"both",1,true).nodes.length,6)
	assert.deepEqual(ids(node("Z").both),[])
})

test("Hover keeps both branches of a diamond but excludes a side block",()=>{
	for(const [start,dir,end] of [["A","both","D"],["A","down","D"],["D","up","A"]])
	{
		const view=neighborhood(graph,node(start),dir,3)
		assert.deepEqual(ids(path_nodes(view,dir,node(end))),["A","B","C","D"])
	}
	const view=neighborhood(graph,node("A"),"both",3)
	assert.deepEqual(ids(path_nodes(view,"both",node("F"))),["A","B","C","D","E","F"])
	assert.deepEqual(ids(path_nodes(view,"both",node("B"))),["A","B","C","D"])
})

test("Shared targets preserve longer routes as well as shortcuts",()=>{
	const g=network(rows({A:[],B:["A"],C:["B"],D:["A","C","C"]}))
	const view=neighborhood(g,g.index.get("A"),"down",2)
	assert.equal(view.edges.length,4)
	assert.deepEqual(ids(path_nodes(view,"down",g.index.get("D"))),["A","B","C","D"])
	const coords=layout(view,600,420)
	assert.equal(coords.get(g.index.get("A")).x,0)
	assert.equal(new Set([...coords.values()].map(p=>p.x+","+p.y)).size,4)
})

test("A chain reads left to right, even when inspected from the conclusion",()=>{
	const g=network(rows({A:[],B:["A"],C:["B"]}))
	for(const [id,dir] of [["A","down"],["C","up"],["B","both"]])
	{
		const view=neighborhood(g,g.index.get(id),dir,2)
		const positions=layout(view,580,360)
		for(const [a,b] of g.edges)assert.ok(positions.get(a).x<positions.get(b).x)
	}
})

test("Loose entries stay clear of a three-way dependency fork",()=>{
	const g=network(rows({Q1:["S1"],A:["S1"],B:["S1"],S1:[],R8:[],R9:[]}))
	const p=layout(neighborhood(g,undefined,"both",1),675,390)
	for(const n of g.nodes.filter(n=>!n.both.length))for(const [a,b] of g.edges)
	{
		const x=p.get(n).x-p.get(a).x,y=p.get(n).y-p.get(a).y
		const dx=p.get(b).x-p.get(a).x,dy=p.get(b).y-p.get(a).y
		const t=Math.min(1,Math.max(0,(x*dx+y*dy)/(dx*dx+dy*dy)))
		assert.ok(Math.hypot(x-t*dx,y-t*dy)>22)
	}
})

test("No 7/120 cutoff, deterministic placement, missing, duplicate and cyclic references terminate",()=>{
	const g=network([...rows({A:["A","B","B"],B:["A","unknown"]}),
		...Array.from({length:130},(_,i)=>({id:"n"+i,needs:[]}))])
	assert.equal(g.edges.length,2)
	assert.equal(neighborhood(g,g.nodes[0],"up",3).nodes.length,2)
	const view=neighborhood(g,undefined,"both",1)
	const first=layout(view,760,420)
	assert.equal(first.size,132)
	assert.deepEqual(first,layout(view,760,420))
	for(const {x,y} of first.values())assert.ok(Math.abs(x)<=380&&Math.abs(y)<=210)
})

test("Reading context is optional and never creates directed premises",()=>{
	const entries=rows({question:[],A:[],B:["A"]})
	entries[1].context=[{id:"question",label:"所属问题"}]
	entries[0].context=[{id:"A",label:"相关工作"}]
	const g=network(entries,true),a=g.index.get("A")
	assert.equal(network(entries).edges.length,1)
	assert.equal(g.edges.length,2)
	assert.deepEqual(ids(a.both),["B","question"])
	assert.deepEqual(ids(a.up),[])
	assert.deepEqual(ids(a.down),["B"])
	assert.deepEqual(ids(neighborhood(g,a,"both",1).nodes),["A","B","question"])
})
