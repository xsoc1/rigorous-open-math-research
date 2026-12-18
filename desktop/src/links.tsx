import {createContext,ReactNode,useContext} from "react"

export const OpenClaim=createContext<(id:string)=>void>(()=>{})

export function Proposition({id,children,className=""}:{id:string,children:ReactNode,className?:string})
{
	const show=useContext(OpenClaim)
	return <button type="button" className={"proposition "+className} data-claim={id} onClick={()=>show(id)}>{children}</button>
}
