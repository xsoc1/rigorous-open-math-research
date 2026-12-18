import type {Vertex,Point,Scene} from "./topology"

export type MapPoint=Point & {
	id:string,vertex:Vertex,n:Vertex["row"],tone:string,gap:boolean,
	near:Set<MapPoint>,context:Set<MapPoint>
}
export function graph_canvas(canvas:HTMLCanvasElement,mini:boolean,
	select:(p:MapPoint|null,read:boolean)=>void,preview:(p:MapPoint|null,event?:PointerEvent)=>void):{
	display:(nodes:MapPoint[],edges:[MapPoint,MapPoint][],options:{
		layers?:MapPoint[][],direction:"both"|"in"|"out",home?:Scene,pins:MapPoint[],
		paths?:(p:MapPoint)=>Set<MapPoint>
	})=>void,
	dispose:()=>void,scale:(k:number)=>void,reset:()=>void
}
