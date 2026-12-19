// Canvas, gestures, branch layout and label placement adapted from
// xsoc1/math-notes @ 46e9960, .github/pages/{graph,atlas}.js.
// The reader supplies project edges and all-path tracing, not website routes.
export function motion_tile(cache,points,edges,width,height,zoom,ox,oy,color,center)
{
	const k=zoom/(cache?.zoom||1);
	const dx=cache?ox-cache.x*k:0,dy=cache?oy-cache.y*k:0;
	if(cache && k<1.75 && dx<=0 && dy<=0 && dx+cache.bitmap.width*k>=width && dy+cache.bitmap.height*k>=height)
		return {...cache,k,dx,dy};
	const bitmap=cache?.bitmap||document.createElement("canvas");
	bitmap.width=Math.ceil(width*1.6);bitmap.height=Math.ceil(height*1.6);
	const x=ox+width*.3,y=oy+height*.3,ctx=bitmap.getContext("2d");
	ctx.translate(width*.3,height*.3);
	ctx.strokeStyle=color("wire");ctx.lineWidth=.8;ctx.globalAlpha=.5;
	ctx.beginPath();
	let n=0;
	for(const [p,q] of edges)
	{
		if(outside(p,q,-width*.3,-height*.3,width*1.3,height*1.3)) continue;
		ctx.moveTo(p.sx,p.sy);ctx.lineTo(q.sx,q.sy);
		if(++n%192===0) {ctx.stroke();ctx.beginPath();}
	}
	ctx.stroke();ctx.globalAlpha=1;
	for(const key of ["other","blue","gold"])
	{
		ctx.fillStyle=color(key);ctx.beginPath();
		for(const p of points) if(p.tone===key)
		{
			ctx.moveTo(p.sx+p.r,p.sy);ctx.arc(p.sx,p.sy,p.r,0,Math.PI*2);
		}
		ctx.fill();
	}
	if(center)
	{
		ctx.fillStyle=color("accent");ctx.beginPath();
		ctx.arc(center.sx,center.sy,center.r+3,0,Math.PI*2);ctx.fill();
	}
	return {bitmap,zoom,x,y,dx:ox-x,dy:oy-y,k:1};
}

export function outside(a,b,left,top,right,bottom)
{
	return a.sx<left&&b.sx<left || a.sy<top&&b.sy<top ||
		a.sx>right&&b.sx>right || a.sy>bottom&&b.sy>bottom;
}

// Place the most important labels first. A nearby arrow costs more than a
// wire; never cover another label or the graph controls.
export function label_position(p,w,above,screen,labels,marks,priority,preferred)
{
	const {width,height,reserved,wires}=screen;
	const half=w/2,dy=p.r+16,dx=p.r+half+7;
	const x=Math.min(width-half-5,Math.max(half+5,p.sx));
	const candidates=[[x,p.sy-dy],[x,p.sy+dy]];
	if(!above) candidates.reverse();
	candidates.push([p.sx+dx,p.sy],[p.sx-dx,p.sy]);
	if(preferred) candidates.unshift([preferred.x,preferred.y-4]);
	let best,cost=Infinity;
	for(const [u,v] of candidates)
	{
		if(u<half+3 || u>width-half-3 || v<12 || v>height-13) continue;
		if(reserved.some(r=>u+half>r.left && u-half<r.right && v+13>r.top && v-13<r.bottom)) continue;
		if(labels.some(b=>Math.abs(u-b.x)<half+b.w/2+4 && Math.abs(v-b.y+4)<25)) continue;
		let hits=0;
		for(const m of marks)
		{
			if(Math.abs(u-m.x)<half+m.r && Math.abs(v-m.y)<11+m.r) hits+=1000;
			if(hits>=cost) break;
		}
		if(hits>=cost) continue;
		if(wires) for(const [a,b] of wires)
		{
			if(outside(a,b,u-half,v-11,u+half,v+11)) continue;
			const dx=b.sx-a.sx,dy=b.sy-a.sy;
			if(Math.abs(dy*(u-a.sx)-dx*(v-a.sy))<=half*Math.abs(dy)+11*Math.abs(dx)) hits++;
		}
		if(hits<cost)
		{
			best={p,x:u,y:v+4,w,half:11};cost=hits;
			if(!cost) break;
		}
	}
	if(!priority && cost>=1000) return;
	return best;
}

function tip(x,y,u,v,r,size)
{
	const len=Math.hypot(u-x,v-y);
	const dx=(u-x)/len,dy=(v-y)/len;
	u-=dx*(r+2);v-=dy*(r+2);
	const a=u-dx*size,b=v-dy*size,w=size*.48;
	return [u,v,a-dy*w,b+dx*w,a+dy*w,b-dx*w];
}
// Order pairs by traversal, even when following the arrows backwards.
// Keep every parent in the preceding ring, not just the first to reach a note.
export function layer_edges(rings)
{
	const edges=[];
	for(let i=1;i<rings.length;i++)
	{
		const next=new Set(rings[i]);
		for(const p of rings[i-1]) for(const q of p.near)
		{
			if(next.has(q)) edges.push([p,q]);
		}
	}
	return edges;
}
// Keep branches sharing a deeper note next to each other. This avoids
// sending the extra parent links across the center of the diagram.
function branch_order(center,edges)
{
	const roots=new Map(),links=new Map();
	for(const [p,q] of edges)
	{
		if(p===center)
		{
			roots.set(q,q);links.set(q,new Map());
			continue;
		}
		const a=roots.get(p),b=roots.get(q);
		if(!b) roots.set(q,a);
		else if(a!==b)
		{
			for(const [x,y] of [[a,b],[b,a]]) links.get(x).set(y,(links.get(x).get(y)||0)+1);
		}
	}
	const order=new Set();
	for(let p of [...links.keys()].sort((a,b)=>links.get(a).size-links.get(b).size))
	{
		while(p && !order.has(p))
		{
			order.add(p);
			const ranked=[...links.get(p)].sort((a,b)=>b[1]-a[1]);
			p=ranked.find(([q])=>!order.has(q))?.[0];
		}
	}
	return order;
}

// Give each branch a sector proportional to its leaf count. A shared node
// uses its first parent for placement only; its other edges stay visible.
function branch_angles(center,edges)
{
	let parent=new Map();
	const leaves=new Map(),angles=new Map([[center,0]]);
	for(const [p,q] of edges) if(!parent.has(q)) parent.set(q,p);
	if(edges.length>parent.size)
	{
		const order=branch_order(center,edges);
		const sorted=new Map();
		for(const q of order) sorted.set(q,center);
		for(const [q,p] of parent) sorted.set(q,p);
		parent=sorted;
	}
	for(const [q,p] of [...parent].reverse())
		leaves.set(p,(leaves.get(p)||0)+(leaves.get(q)||1));
	const step=2*Math.PI/(leaves.get(center)||1);
	const start=new Map([[center,-Math.PI/2-step/2]]);
	for(const [q,p] of parent)
	{
		const left=start.get(p),span=step*(leaves.get(q)||1);
		angles.set(q,left+span/2);
		start.set(q,left);
		start.set(p,left+span);
	}
	return angles;
}

function gestures(canvas,pan,scale,hit,hover,click)
{
	const fingers=new Map();
	let tap;
	function location(e)
	{
		const box=canvas.getBoundingClientRect();
		return {x:e.clientX-box.left,y:e.clientY-box.top};
	}
	const distance=(p,q)=>Math.hypot(p.x-q.x,p.y-q.y);
	canvas.onwheel=e=>
	{
		e.preventDefault();
		scale(Math.exp(-e.deltaY*.0016),e.offsetX,e.offsetY);
	};
	canvas.onpointerdown=e=>
	{
		if(e.button!==0) return;
		canvas.setPointerCapture(e.pointerId);
		const point=location(e);
		fingers.set(e.pointerId,point);
		tap=fingers.size===1?{...point,target:hit(point)}:null;
		hover(null);
	};
	canvas.onpointermove=e=>
	{
		const a=fingers.get(e.pointerId),b=location(e);
		if(!a)
		{
			if(!fingers.size && !e.buttons && e.pointerType!=="touch") hover(hit(b),e);
			return;
		}
		if(tap && distance(tap,b)>=5)
		{
			tap=null;
			hover(null);
		}
		if(tap && e.pointerType==="touch") return;
		fingers.set(e.pointerId,b);
		if(fingers.size===1) pan(b.x-a.x,b.y-a.y);
		if(fingers.size!==2) return;
		// Anchor the world point under the old midpoint to the new midpoint.
		const other=[...fingers.values()].find(p=>p!==b);
		const before=distance(a,other),after=distance(b,other);
		if(before>1 && after>1) scale(after/before,(a.x+other.x)/2,(a.y+other.y)/2);
		pan((b.x-a.x)/2,(b.y-a.y)/2);
	};
	// A touch pointer leaves automatically on lift. Its held path stays
	// visible while the reader uses the preview or saves the note.
	canvas.onpointerleave=e=>{if(e.pointerType!=="touch") hover(null);};
	canvas.onpointercancel=canvas.onlostpointercapture=e=>
	{
		if(fingers.delete(e.pointerId)) tap=null;
	};
	canvas.onpointerup=e=>
	{
		if(!fingers.delete(e.pointerId)) return;
		const end=location(e);
		if(tap && distance(tap,end)<5) click(tap.target);
		tap=null;
	};
}

// Resizing the bitmap or restoring a lost context resets the transform.
// Clear in device pixels, then draw and hit-test in CSS pixels.
export function begin_frame(ctx,width,height,ratio)
{
	const canvas=ctx.canvas,w=Math.round(width*ratio),h=Math.round(height*ratio);
	if(canvas.width!==w) canvas.width=w;
	if(canvas.height!==h) canvas.height=h;
	ctx.resetTransform();
	ctx.clearRect(0,0,w,h);
	ctx.setTransform(w/width,0,0,h/height,0,0);
}

export function graph_canvas(canvas,mini,select,preview)
{
	const ctx=canvas.getContext("2d");
	const reduced=matchMedia("(prefers-reduced-motion: reduce)");
	let width,height,zoom,ox,oy,hover,frame,center,rings,angles,clicked;
	let ordered=[],edges=[],labels=[],pins=[],direction,trace,trail;
	let home,camera,motion,glow,overlay,tile,settle,preferred;
	function redraw()
	{
		if(!frame) frame=requestAnimationFrame(draw);
	}
	// Store the camera independently of a selection. A change in traversal
	// direction does not change the coordinates of the underlying full map.
	function remember()
	{
		if(home && width) camera={home,zoom,x:ox-width/2,y:oy-height/2};
	}
	function resize(keep=false)
	{
		if(!canvas.clientWidth || !canvas.clientHeight) return;
		const same=width===canvas.clientWidth && height===canvas.clientHeight;
		width=canvas.clientWidth;height=canvas.clientHeight;
		// A disconnected question can land at the lower-right extreme.
		const inset=mini?10:Math.max(100,canvas.parentElement.querySelector(".atlas-zoom")?.offsetHeight||0);
		const space=Math.max(60,height-inset);
		if(!keep || !same)
		{
			zoom=1;ox=width/2;oy=space/2+6;
			if(home && camera?.home===home)
			{
				zoom=camera.zoom;ox=width/2+camera.x;oy=height/2+camera.y;
			}
		}
		if(center)
		{
			const count=Math.max(1,rings.length-1);
			const ry=Math.max(20,space/2-38),rx=Math.min(Math.max(ry*1.65,width*.35),Math.max(30,width/2-68));
			rings.forEach((ring,level)=>ring.forEach((p,i)=>
			{
				p.level=level;
				let angle=angles?angles.get(p):2*Math.PI*i/ring.length-Math.PI/2;
				// A highlighted diameter would look like two links to the center.
				const half=ring.length/2;
				if(trace && !angles && Number.isInteger(half) && p.near.has(ring[(i+half)%ring.length]))
					angle+=(i<half?1:-1)*Math.PI/(3*ring.length);
				p.u=rx*level/count*Math.cos(angle);
				p.v=ry*level/count*Math.sin(angle);
			}));
		}
		else if(ordered.length)
		{
			const x=ordered.map(p=>p.x),y=ordered.map(p=>p.y);
			const left=Math.min(...x),right=Math.max(...x),top=Math.min(...y),bottom=Math.max(...y);
			const fx=(width-64)/(right-left+1),fy=Math.max(40,space-50)/(bottom-top+1);
			const factor=Math.min(fx,fy);
			for(const p of ordered)
			{
				p.u=(p.x-(left+right)/2)*Math.min(fx,factor*1.34);
				p.v=(p.y-(top+bottom)/2)*Math.min(fy,factor*1.25);
			}
		}
		redraw();
	}
	function clear_tile()
	{
		clearTimeout(settle);
		if(tile)
		{
			tile.bitmap.remove();
			tile.bitmap.width=1;
			canvas.style.opacity="";
		}
		settle=tile=null;
	}
	function interact()
	{
		motion=glow=null;
		overlay?.remove();
		if(ordered.length>240)
		{
			clearTimeout(settle);
			settle=setTimeout(()=>{settle=null;redraw();},110);
		}
		redraw();
	}
	// Cross-fade a dense map once on the compositor, rather than redrawing
	// thousands of old edges on each animation frame.
	function dissolve()
	{
		const copy=overlay=document.createElement("canvas");
		copy.width=width;copy.height=height;
		copy.getContext("2d").drawImage(canvas,0,0,width,height);
		copy.style.cssText="position:absolute;inset:0;width:100%;height:100%;pointer-events:none";
		copy.setAttribute("aria-hidden","true");
		canvas.after(copy);
		const effect=copy.animate([{opacity:1},{opacity:0}],{duration:190,easing:"ease-out"});
		effect.onfinish=()=>{copy.remove();if(overlay===copy) overlay=null;};
	}
	function draw(now)
	{
		frame=null;
		if(!width || !canvas.clientWidth) return;
		const style=getComputedStyle(canvas),color=v=>style.getPropertyValue("--"+v).trim();
		const colors={blue:color("blue"),gold:color("gold"),other:color("other")};
		const dense=ordered.length>240 && !center;
		const radius=(mini?.83:1)*Math.min(2.7,Math.sqrt(zoom))*(ordered.length<100?1.35:Math.min(1,Math.max(.62,width/800)))*(dense ? .78 : 1);
		const progress=motion?Math.min(1,Math.max(0,(now-motion.start)/motion.duration)):1;
		const t=1-(1-progress)**3;
		const light=glow?Math.min(1,Math.max(0,(now-glow.start)/180)):1;
		const dim=glow?glow.from+(Number(!!hover)-glow.from)*light:Number(!!hover);
		if(progress<1 || light<1) redraw();
		if(light===1) glow=null;
		for(const p of ordered)
		{
			p.sx=ox+p.u*zoom;p.sy=oy+p.v*zoom;
			const from=motion?.from.get(p.id);
			if(from && t<1)
			{
				p.sx+=(from.x-p.sx)*(1-t);
				p.sy+=(from.y-p.sy)*(1-t);
			}
			p.active=trail?trail.has(p):!hover || p===hover || p===center || pins.includes(p);
			p.r=(2+Math.min(5,Math.sqrt(p.near.size)*.75))*radius*(from?.fresh ? .3+.7*t : 1);
		}
		labels=[];
		if(settle)
		{
			tile=motion_tile(tile,ordered,edges,width,height,zoom,ox,oy,color,center);
			const {bitmap,k,dx,dy}=tile;
			if(!bitmap.isConnected)
			{
				bitmap.className="gesture-layer";
				bitmap.setAttribute("aria-hidden","true");
				canvas.after(bitmap);
				canvas.style.opacity="0";
			}
			bitmap.style.transform="translate3d("+dx+"px,"+dy+"px,0) scale("+k+")";
			return;
		}
		if(tile) clear_tile();
		begin_frame(ctx,width,height,Math.min(devicePixelRatio,2));
		if(progress===1) motion=null;
		if(motion?.leaving.length)
		{
			ctx.globalAlpha=1-t;
			ctx.strokeStyle=color("wire");ctx.lineWidth=1;
			for(const {x,y,parent,r,kind} of motion.leaving)
			{
				const u=x+(parent.sx-x)*t,v=y+(parent.sy-y)*t;
				ctx.beginPath();ctx.moveTo(parent.sx,parent.sy);ctx.lineTo(u,v);ctx.stroke();
				ctx.beginPath();ctx.arc(u,v,r*(1-t),0,Math.PI*2);ctx.fillStyle=colors[kind];ctx.fill();
			}
			ctx.globalAlpha=1;
		}
		const accent=color("accent"),ink=color("ink"),focus=hover||center,directed=direction!=="both";
		const avoid=[];
		for(const active of focus?[false,true]:[false])
		{
			const arrows=[];
			const prominent=active||rings||ordered.length<150;
			const strong=trail && active;
			const sparse=dense && !active && zoom<2.5;
			const cells=new Set(),sizeHint=Math.max(10,26/zoom);
			const opacity=dense?Math.min(.65,.36*zoom):ordered.length<150 ? .91 : .63;
			ctx.strokeStyle=active?accent:color("wire");
			ctx.globalAlpha=strong?1:(active) ? .88 : opacity*(1-.8*dim);
			ctx.lineWidth=strong?2.5:active?1.75:ordered.length<150?1.2:.85;
			let lines=0;
			ctx.beginPath();
			for(const [a,b] of edges)
			{
				const lit=trail?a.active&&b.active:a===focus||b===focus;
				if(lit!==active || outside(a,b,-10,-10,width+10,height+10)) continue;
				if(active) a.active=b.active=true;
				if(a.context.has(b))
				{
					ctx.stroke();ctx.beginPath();ctx.setLineDash([4,5]);
					ctx.moveTo(a.sx,a.sy);ctx.lineTo(b.sx,b.sy);ctx.stroke();
					ctx.setLineDash([]);ctx.beginPath();continue;
				}
				if(strong && directed && light<1 && b.level===a.level+1)
				{
					const out=direction==="out",s=out?a:b,e=out?b:a;
					const layer=out?a.level:hover.level-b.level;
					const amount=Math.max(0,Math.min(1,light*hover.level-layer));
					ctx.moveTo(s.sx,s.sy);ctx.lineTo(s.sx+(e.sx-s.sx)*amount,s.sy+(e.sy-s.sy)*amount);
					if(amount<1) continue;
				}
				else {ctx.moveTo(a.sx,a.sy);ctx.lineTo(b.sx,b.sy);}
				if(++lines%192===0) {ctx.stroke();ctx.beginPath();}
				if(!directed && mini) continue;
				const space=Math.hypot(a.sx-b.sx,a.sy-b.sy)-a.r-b.r;
				if(sparse)
				{
					if(space<32/zoom) continue;
					const target=direction==="in"?a:b;
					const cell=Math.floor(target.sx/sizeHint)+65536*Math.floor(target.sy/sizeHint);
					if(cells.has(cell)) continue;
					cells.add(cell);
				}
				const size=Math.min(trail&&active?10:prominent?8:6,(space-3)/1.5);
				if(size<3) continue;
				if(direction!=="in") arrows.push(tip(a.sx,a.sy,b.sx,b.sy,b.r,size));
				if(direction==="in")
				{
					// Inward branches converge on the same dot. Leave space
					// between their arrowheads and the label at the junction.
					const gap=rings?Math.max(0,space-size-4)*.35:0;
					arrows.push(tip(b.sx,b.sy,a.sx,a.sy,a.r+gap,size));
				}
			}
			ctx.stroke();
			if(!arrows.length) continue;
			ctx.fillStyle=active?accent:color("muted");
			if(!prominent) ctx.globalAlpha*=Math.min(1,zoom*.85);
			ctx.beginPath();
			for(const [x,y,u,v,s,t] of arrows)
			{
				if(prominent && !dense && avoid.length<250) avoid.push({x:(x+u+s)/3,y:(y+v+t)/3,r:5});
				ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.lineTo(s,t);ctx.closePath();
			}
			ctx.fill();
		}
		const visible=ordered.filter(p=>p.sx>=-20 && p.sx<width+20 && p.sy>=-20 && p.sy<height+20);
		for(const p of visible)
		{
			ctx.globalAlpha=p.active ? 1 : 1-(trail ? .8 : .72)*dim;
			const marked=p===focus || p===center || pins.includes(p);
			ctx.fillStyle=marked?accent:colors[p.tone];
			ctx.beginPath();ctx.arc(p.sx,p.sy,p.r,0,Math.PI*2);ctx.fill();
			if(p.gap){ctx.strokeStyle=color("gold");ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(p.sx,p.sy,p.r+5,0,Math.PI*2);ctx.stroke();}
			if(marked || trail && p.active)
			{
				ctx.globalAlpha=.22;ctx.beginPath();ctx.arc(p.sx,p.sy,p.r+(marked?7:5),0,Math.PI*2);ctx.fill();
			}
		}
		ctx.globalAlpha=1;
		ctx.lineJoin="round";ctx.lineWidth=4;
		ctx.strokeStyle=color("panel");ctx.fillStyle=ink;ctx.textAlign="center";
		if(motion && t<.72) return;
		ctx.font=(width<550?"12":"13")+"px system-ui, sans-serif";
		if(focus || pins.length) visible.sort((a,b)=>Number(b===hover)-Number(a===hover)||Number(b===center)-Number(a===center)||Number(pins.includes(b))-Number(pins.includes(a))||Number(b.active)-Number(a.active));
		const reserved=[];
		const box=canvas.getBoundingClientRect();
		for(const element of canvas.closest(".atlas-chart")?.querySelectorAll(".atlas-key,.atlas-zoom")||[])
		{
			const rect=element.getBoundingClientRect();
			if(rect.width) reserved.push({left:rect.left-box.left-5,top:rect.top-box.top-5,right:rect.right-box.left+5,bottom:rect.bottom-box.top+5});
		}
		const screen={width,height,reserved,wires:center && edges.length<=240?edges:null};
		for(const p of visible)
			if(ordered.length<=240 || p===focus || p===center || pins.includes(p) || p.near.size>=10)
				avoid.push({x:p.sx,y:p.sy,r:p.r+1});
		const limit=mini?2:dense?Math.max(4,Math.round(width*height/99000*Math.min(4,zoom))):width*height/34000*radius;
		for(const p of visible)
		{
			if(!p.active && !trail) continue;
			if((!hover || !p.active) && (mini||ordered.length>25) && labels.length>=limit) break;
			const title=p.n.title;
			const text=title.length>20?title.slice(0,19)+"…":title;
			const w=ctx.measureText(text).width+16;
			const key=p===focus || p===center || pins.includes(p);
			const important=key || hover && p.active;
			const above=directed && center && p.sy<center.sy-15;
			const label=label_position(p,w,above,screen,labels,avoid,important,p===hover?preferred:null);
			if(!label) continue;
			const {x,y}=label;
			labels.push(label);
			ctx.globalAlpha=(trail && !p.active?1-.74*dim:1)*(motion?Math.min(1,(t-.72)/.28):1);
			if(key || dense || trail && p.active)
			{
				ctx.beginPath();ctx.roundRect(x-w/2,y-15,w,23,11);
				ctx.fillStyle=p===center?accent:color("bg");ctx.fill();
				ctx.strokeStyle=key?accent:color("border");ctx.lineWidth=1;ctx.stroke();
			}
			else {ctx.strokeStyle=color("panel");ctx.lineWidth=4;ctx.strokeText(text,x,y);}
			ctx.fillStyle=p===center?color("bg"):key?accent:ink;
			ctx.fillText(text,x,y);
		}
		ctx.globalAlpha=1;
	}
	function scale(k,x=width/2,y=height/2)
	{
		preview(null);
		highlight(null);
		const next=Math.max(.35,Math.min(24,k*zoom));
		ox=x-(x-ox)*next/zoom;oy=y-(y-oy)*next/zoom;zoom=next;
		interact();
	}
	function hit({x,y})
	{
		const label=clicked=labels.find(b=>Math.abs(b.x-x)<=b.w/2 && (b.half?Math.abs(y-b.y+4)<=b.half:y>=b.y-13 && y<=b.y+4));
		let best=null,d=Infinity;
		for(const p of ordered)
		{
			const dist=Math.hypot(p.sx-x,p.sy-y);
			if(dist<Math.max(p.r+4,10) && dist<d) {best=p;d=dist;}
		}
		return best || label?.p;
	}
	function highlight(p,paths=trace)
	{
		if(p===hover) return;
		preferred=p && labels.find(b=>b.p===p);
		glow=!reduced.matches && ordered.length<=240?{from:Number(!!hover),start:performance.now()}:null;
		trail=paths && p && p!==center?paths(p):null;
		hover=p;canvas.style.cursor=p?"pointer":"grab";redraw();
	}

	function hover_node(p,event)
	{
		if(p===hover) return;
		highlight(p);
		preview(p,event);
	}
	gestures(canvas,(dx,dy)=>{ox+=dx;oy+=dy;interact();},scale,hit,hover_node,p=>{
		preview(null);
		select(p,p===center || !!p && labels.some(label=>label.p===p && label===clicked));
	});
	if(mini) canvas.onwheel=null;
	canvas.addEventListener("contextrestored",redraw);
	const observer=new ResizeObserver(()=>
	{
		if(!canvas.clientWidth || !canvas.clientHeight) return;
		if(canvas.clientWidth===width && canvas.clientHeight===height) return redraw();
		remember();
		clear_tile();
		motion=null;
		resize();
	});
	observer.observe(canvas);
	function display(nodes,links,{layers,direction:mode,home:key,pins:marked,paths})
	{
		const next=layers?.[0][0];
		const keep=center && next && center.id===next.id;
		remember();
		clear_tile();
		overlay?.remove();
		motion=glow=preferred=null;
		if(width && canvas.clientWidth && ordered.length && !reduced.matches)
		{
			if(home && (mode!==direction || next) || center && key)
				dissolve();
			if(next && nodes.length<=240)
			{
				const from=new Map(),leaving=[];
				for(const p of ordered)
					if(Number.isFinite(p.sx)) from.set(p.id,{x:p.sx,y:p.sy});
				const origin=from.get(next.id)||{x:width/2,y:height/2};
				// New children grow from the previous layer. Retiring children
				// move to their nearest surviving ancestor, not a random sibling.
				const parent=new Map();
				for(const [a,b] of layer_edges(layers)) if(!parent.has(b.id)) parent.set(b.id,a.id);
				for(const p of nodes) if(!from.has(p.id))
					from.set(p.id,{...(from.get(parent.get(p.id))||origin),fresh:true});
				if(keep && rings && ordered.length<=240)
				{
					const retained=new Map(nodes.map(p=>[p.id,p]));
					for(const [a,b] of layer_edges(rings)) if(!retained.has(b.id) && retained.has(a.id))
					{
						const parent=retained.get(a.id);
						retained.set(b.id,parent);
						if(Number.isFinite(b.sx)) leaving.push({x:b.sx,y:b.sy,r:b.r,kind:b.tone,parent});
					}
				}
				motion={from,leaving,start:performance.now(),duration:keep?230:310};
			}
		}
		home=key;ordered=nodes;edges=links;rings=layers;
		direction=mode;pins=marked;
		center=next;
		angles=center && direction!=="both"?branch_angles(center,layer_edges(rings)):null;
		trace=paths;
		hover=trail=null;
		canvas.style.cursor="grab";
		resize(keep);
	}
	function dispose()
	{
		observer.disconnect();
		cancelAnimationFrame(frame);
		clear_tile();
		overlay?.remove();
		canvas.removeEventListener("contextrestored",redraw);
		canvas.onwheel=canvas.onpointerdown=canvas.onpointermove=canvas.onpointerleave=null;
		canvas.onpointercancel=canvas.onlostpointercapture=canvas.onpointerup=null;
	}
	return {display,dispose,scale,reset(){camera=motion=null;clear_tile();resize();}};
}
