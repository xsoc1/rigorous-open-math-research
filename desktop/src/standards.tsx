import {ChevronDown,GitCompareArrows,GitPullRequest,History,Send,Activity,CircleDot} from "lucide-react"
import {type Actions} from "./model"
import "./standards.css"

const routes=[
	["git","版本历史",History,"保存选中的修改，或与旧稿比较。提交只保存在这台电脑上。"],
	["workspace","本地与 GitHub",GitCompareArrows,"核对文件去向、两版综述和线上差异。需要合并时再交给助手。"],
	["activity","协作动态",Activity,"先看需要判断的路线、等待审阅的证明和新合入的成果。"],
	["issues","研究问题",CircleDot,"讨论研究提案、认领问题或补充依据。"],
	["board","研究贡献",GitPullRequest,"比较数学陈述、检查报告和证明，跟进草稿 PR。"],
	["collab","审阅与讨论",Send,"把指定版本交给独立审阅人，收到报告后核对覆盖的命题。"]
] as const
export function PurposeLine({api,here,children}:{api:Actions,here:string,children:React.ReactNode})
{
	return <div className="role-line">
		<div>{children}</div>
		<details onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false}}
			onKeyDown={e=>{if(e.key==="Escape"){e.currentTarget.open=false;e.currentTarget.querySelector("summary")?.focus()}}}>
			<summary>如何协作<ChevronDown/></summary>
			<div className="role-choices">
				{routes.map(([id,label,Icon,hint])=><button key={id} aria-current={id===here?"page":undefined}
					disabled={id===here} onClick={()=>api.go(id)}><Icon/><span><strong>{label}</strong>{hint}</span></button>)}
			</div>
		</details>
	</div>
}
