import type {Claim} from "./model"

export type Vertex={row:Claim,up:Vertex[],down:Vertex[],both:Vertex[]}
export type Direction="up"|"down"|"both"
export type Edge=[Vertex,Vertex]
export type Point={x:number,y:number}
export type Scene={nodes:Vertex[],edges:Edge[],rings:Vertex[][],more:boolean}

export function scope_rows(rows:Claim[],seeds:string[],front:boolean)
{
	const ids=new Set(seeds)
	if(front)for(const row of rows){
		if(seeds.includes(row.id))for(const neighbor of row.context||[])ids.add(neighbor.id)
		if(row.needs.some(k=>seeds.includes(k))||row.context?.some(n=>seeds.includes(n.id)))ids.add(row.id)
	}
	const byId=new Map(rows.map(r=>[r.id,r]))
	for(const id of ids)for(const parent of byId.get(id)?.needs||[])ids.add(parent)
	const selected=rows.filter(r=>ids.has(r.id))
	return selected.length?selected:rows
}

export function network(rows:Claim[],showContext=false)
{
	const nodes:Vertex[]=rows.map(row=>({row,up:[],down:[],both:[]}))
	const index=new Map(nodes.map(n=>[n.row.id,n]))
	const edges:Edge[]=[]
	for(const node of nodes)
	{
		for(const key of new Set(node.row.needs))
		{
			const source=index.get(key)
			if(!source||source===node)continue // Missing and cyclic references remain in the inspector.
			source.down.push(node)
			node.up.push(source)
			edges.push([source,node])
		}
	}
	for(const n of nodes)n.both=[...new Set([...n.up,...n.down])]
	if(showContext)for(const node of nodes)for(const link of node.row.context||[])
	{
		const other=index.get(link.id)
		if(!other||node===other||node.both.includes(other))continue
		node.both.push(other)
		other.both.push(node)
		edges.push([node,other])
	}
	return {nodes,index,edges}
}

export function neighborhood(graph:ReturnType<typeof network>,center:Vertex|undefined,dir:Direction,depth:number,linked=false):Scene
{
	if(!center)return {nodes:linked?graph.nodes.filter(n=>n.both.length):graph.nodes,edges:graph.edges,rings:[],more:false}
	const seen=new Set([center]),rings=[[center]]
	while(rings.length<=depth)
	{
		const next:Vertex[]=[]
		for(const p of rings.at(-1)!)for(const q of p[dir])
		{
			if(seen.has(q))continue
			seen.add(q)
			next.push(q)
		}
		if(!next.length)break
		rings.push(next)
	}
	// Never reverse the underlying arrow when tracing prerequisites.
	const edges=graph.edges.filter(([a,b])=>seen.has(a)&&seen.has(b))
	const more=rings.at(-1)!.some(p=>p[dir].some(q=>!seen.has(q)))
	return {nodes:[...seen],edges,rings,more}
}

// In the undirected view a path can detour through a block, but cannot
// visit a side branch if that requires using its cut vertex twice.
export function path_nodes(view:Scene,dir:Direction,target:Vertex)
{
	const center=view.rings[0]?.[0]
	if(!center||target===center)return new Set([target,...target.both])
	const visible=new Set(view.nodes)
	if(dir!=="both")
	{
		// All vertices here are reachable from the center. Trace back from
		// the target to include parallel routes, including longer ones.
		const found=new Set([target])
		for(const p of found)if(p!==center)for(const q of p[dir==="up"?"down":"up"])
			if(visible.has(q))found.add(q)
		return found
	}

	const order=new Map<Vertex,number>(),stack:Vertex[]=[]
	const blocks=new Map<Vertex,{parent:Vertex,members:Vertex[]}>()
	function visit(p:Vertex,parent?:Vertex):number
	{
		const time=order.size
		order.set(p,time)
		let low=time
		for(const q of p.both)
		{
			if(q===parent||!visible.has(q))continue
			if(order.has(q)){low=Math.min(low,order.get(q)!);continue}
			const start=stack.length
			stack.push(q)
			const back=visit(q,p)
			low=Math.min(low,back)
			if(back>=time)
			{
				const block={parent:p,members:stack.splice(start)}
				for(const n of block.members)blocks.set(n,block)
			}
		}
		return low
	}
	visit(center)
	const found=new Set([center])
	for(let b=blocks.get(target);b;b=blocks.get(b.parent))for(const n of b.members)found.add(n)
	return found
}

// A shared child needs one sector for positioning, not one per parent.
function radial(rings:Vertex[][],width:number,height:number)
{
	const positions=new Map<Vertex,Point>()
	const children=new Map<Vertex,Vertex[]>(),weight=new Map<Vertex,number>()
	for(const [i,ring] of rings.entries())
	{
		const previous=new Set(rings[i-1])
		for(const n of ring)
		{
			const parent=n.both.find(p=>previous.has(p))
			if(parent)children.get(parent)!.push(n)
			children.set(n,[])
		}
	}
	for(const [n,list] of [...children].reverse())
		weight.set(n,list.reduce((s,p)=>s+weight.get(p)!,0)||1)
	const levels=rings.length-1
	const sectors=new Map([[rings[0][0],{start:-Math.PI,end:Math.PI}]])
	for(const [i,ring] of rings.entries())for(const n of ring)
	{
		const {start,end}=sectors.get(n)!
		const angle=(start+end)/2
		const radius=i/Math.max(1,levels)
		positions.set(n,{x:Math.cos(angle)*width*radius,y:Math.sin(angle)*height*radius})
		const list=children.get(n)!
		let a=start
		for(const p of list)
		{
			const b=a+(end-start)*weight.get(p)!/weight.get(n)!
			// Even the two-neighbor case should spread horizontally.
			const offset=i===0&&list.length===2?-Math.PI/2:0
			sectors.set(p,{start:a+offset,end:b+offset})
			a=b
		}
	}
	return positions
}

// Deterministic, bounded relaxation. A separate force for loose nodes
// keeps them readable without inventing edges to the connected groups.
export function layout(view:Scene,width:number,height:number)
{
	// One branch needs a left-to-right reading order, not empty half-rings.
	if(view.rings[1]?.length===1)
	{
		const positions=new Map<Vertex,Point>()
		const sign=view.rings[0][0].up.includes(view.rings[1][0])?-1:1
		const levels=view.rings.length-1
		const step=Math.min(.76*width/levels,Math.max(180,.47*width))
		for(const [i,ring] of view.rings.entries())for(const [j,n] of ring.entries())
			positions.set(n,{x:sign*(i-levels/2)*step,y:height*.87*((j+.5)/ring.length-.5)})
		return positions
	}
	if(view.rings.length)return radial(view.rings,width*.39,height*.39)
	const {nodes,edges}=view,count=nodes.length
	if(count<=1||!width||!height)return new Map(nodes.map(n=>[n,{x:0,y:0}]))
	const w=width*.45,h=height*.43
	const spacing=Math.sqrt(4*w*h/Math.max(count,5))
	// Lay out successive branches along a spiral instead of interleaving
	// independent chains in file order. Keep the original order for search.
	const order=new Map<Vertex,number>()
	const pending:Vertex[]=[]
	for(const root of nodes)
	{
		pending.push(root)
		while(pending.length)
		{
			const n=pending.pop()!
			if(order.has(n))continue
			order.set(n,order.size)
			for(let i=n.both.length-1;i>=0;i--)if(!order.has(n.both[i]))pending.push(n.both[i])
		}
	}
	const points=nodes.map(n=>{
		const i=order.get(n)!
		const r=Math.sqrt((i+.5)/count),angle=r*Math.sqrt(count)*2.4
		return {x:r*w*Math.cos(angle),y:r*h*Math.sin(angle),dx:0,dy:0}
	})
	const positions=new Map(nodes.map((n,i)=>[n,points[i]]))
	const links=edges.map(([p,q])=>[positions.get(p)!,positions.get(q)!])
	const steps=Math.min(175,Math.floor(3500000/(count*count)))
	for(let k=0;k<steps;k++)
	{
		for(const [i,p] of points.entries())
		{
			const u=p.x/w,v=p.y/h
			p.dx=-spacing*(.09*u+.31*u**5)
			p.dy=-spacing*(.09*v+.31*v**5)
			for(let j=0;j<i;j++)
			{
				const q=points[j],x=p.x-q.x,y=p.y-q.y
				const d2=Math.max(x*x+y*y,1),d=Math.sqrt(d2)
				const f=.067*spacing*spacing/(d2+spacing*spacing*.02)*spacing/d
				p.dx+=f*x;p.dy+=f*y
				q.dx-=f*x;q.dy-=f*y
			}
		}
		for(const [p,q] of links)
		{
			const x=p.x-q.x,y=p.y-q.y
			const f=.42*(1-.64*spacing/Math.max(1,Math.hypot(x,y)))
			p.dx-=f*x;p.dy-=f*y
			q.dx+=f*x;q.dy+=f*y
			// A point sitting on someone else's arrow looks like a premise.
			// Push the point and segment apart once the groups have settled.
			if(k<steps*.55||links.length>count*3)continue
			for(const other of points)
			{
				if(other===p||other===q)continue
				const t=((other.x-q.x)*x+(other.y-q.y)*y)/(x*x+y*y||1)
				if(t<=0||t>=1)continue
				const ax=other.x-q.x-t*x,ay=other.y-q.y-t*y
				const d2=ax*ax+ay*ay
				if(d2>spacing*spacing*.20)continue
				const force=1.7*(.45*spacing/Math.max(.01,Math.sqrt(d2))-1)
				other.dx+=ax*force;other.dy+=ay*force
				p.dx-=ax*force*t;p.dy-=ay*force*t
				q.dx-=ax*force*(1-t);q.dy-=ay*force*(1-t)
			}
		}
		for(const p of points)
		{
			const scale=Math.min(.55,spacing*.24*(1-k/steps)/Math.max(.01,Math.hypot(p.dx,p.dy)))
			p.x+=p.dx*scale
			p.y+=p.dy*scale
		}
	}
	for(const axis of ["x","y"] as const)
	{
		const bound=axis==="x"?w:h
		const max=points.reduce((s,p)=>Math.max(s,Math.abs(p[axis])),.01)
		for(const p of points)p[axis]*=bound/Math.max(bound,max)
	}
	return positions
}
