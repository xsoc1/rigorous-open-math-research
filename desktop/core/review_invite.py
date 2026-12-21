"""GitHub invitations link to published proofs; local files never become message text."""
import re
from urllib.parse import quote

import agent_review as review
from agent_review import ensure
import github_board as board
import pr_review as gh
import review_queue as queue

RULES = {
	"research":"核对完整证明、前提和引文。接受独立文字复核或整项 Lean 复核。",
	"formal":"核对整项 Lean 复核范围，逐一检查外部公理及其出处。",
	"strict":"核对整项 Lean 复核及公理清单，确认没有额外数学公理。",
}
WRITE = ("ADMIN","MAINTAIN","WRITE")


def participants(Config, Number, Draft=False):
	"""Use repository members for a PR, and GitHub's assignable users for an issue."""
	ensure(type(Number)==int and Number>=0,"无效的 PR 编号")
	if(Number):
		Fields = """item:pullRequest(number:"""+str(Number)+"""){__typename number state author{login} isDraft changedFiles """+board.PINS+"""
			reviewRequests(first:100){nodes{requestedReviewer{...on User{login}}} pageInfo{hasNextPage}}}
			people:collaborators(first:100,after:$cursor){pageInfo{hasNextPage endCursor} edges{permission node{login id}}}"""
	else:
		Fields = """hasIssuesEnabled defaultBranchRef{target{oid}}
			people:assignableUsers(first:100,after:$cursor){pageInfo{hasNextPage endCursor} nodes{login id}}"""
	Users,Cursor = {},None
	while True:
		Data = board.verify(Config,Fields,dict(cursor=Cursor),",$cursor:String")
		People = Data["people"]
		Members = [E["node"] for E in People["edges"] if E["permission"] in WRITE] if Number else People["nodes"]
		Users.update({U["login"]:U["id"] for U in Members if re.fullmatch(r"[\w-]+",U["login"],re.ASCII)})
		if(not People["pageInfo"]["hasNextPage"]):
			break
		Cursor = People["pageInfo"]["endCursor"]
	Users.pop(Config["account"],None)
	Pr,Pending = None,[]
	if(Number):
		Item = Data["item"]
		ensure(Item,"当前仓库没有这个 PR")
		Pr = queue.pull(Config,Item)
		ensure(Pr["draft"]==Draft,"草稿与正式审阅分开，请刷新后按本版状态选择")
		ensure(Config["permission"] in WRITE or Config["account"]==Pr["author"],"请由 PR 作者或维护者邀请审阅人")
		Users.pop(Pr["author"],None)
		Requests = Item["reviewRequests"]
		ensure(not Requests["pageInfo"]["hasNextPage"],"已有大量审阅请求，请直接在 GitHub 查看")
		Pending = [R["requestedReviewer"]["login"] for R in Requests["nodes"] if (R["requestedReviewer"] or {}).get("login")]
		for Name in Pending:
			Users.pop(Name,None)
		Head = Pr["head"]
	else:
		ensure(Config["permission"] in WRITE,"请由有写入权限的协作者指派审阅议题")
		ensure(Data["hasIssuesEnabled"],"该仓库没有启用议题，请通过 PR 送审")
		Head = ((Data.get("defaultBranchRef") or {}).get("target") or {}).get("oid","")
		ensure(re.fullmatch("[a-f0-9]{40}",Head),"主线还没有提交，请先同步证明")
	return Head,Pr,Users,Pending


def title(Text):
	# Keep collaborator-supplied titles from pinging third parties or injecting links.
	return re.sub(r"[\x00-\x1f\x7f]", " ", Text.strip()).translate(str.maketrans("@[]<>#\x60\\","＠［］＜＞＃＇＼"))[:160]


def letter(Config, Head, Packet):
	Base = "https://github.com/"+Config["repo"]
	Rows = Packet["claims"]
	Targets = [C for C in Rows if not C["context"]]
	Subject = "审阅请求："+title(Targets[0]["title"])+(" 等 "+str(len(Targets))+" 项" if len(Targets)>1 else "")
	Lines = ["请独立复核以下命题。"+RULES[Packet["goal"]],"",
		"送审版本：["+Head[:10]+"]("+Base+"/commit/"+Head+")"]
	if(Packet["pr"]):
		Lines[-1] += " · 目标分支版本："+Packet["pr"]["base"][:10]
	for Label,Group in (("待审命题",Targets),("所用前提",[C for C in Rows if C["context"]])):
		if(not Group):
			continue
		Lines.extend(["","### "+Label,""])
		for C in Group:
			Links = []
			for F in C["anchors"]:
				Name = {"proof":"证明","source":"来源","axioms":"公理","lean":"Lean","build":"核验","note":"说明","data":"数据"}[F["role"]]
				File = F["path"].rsplit("/",1)[-1]
				Name = {"LEAN.json":"公理与声明","targets.json":"目标类型","brief.json":"复核清单"}.get(File,Name)
				Url = Base+"/blob/"+Head+"/"+quote(F["path"],safe="/")
				Loc = F["locator"]
				if(re.fullmatch(r"L[1-9]\d*(?:-L[1-9]\d*)?",Loc)):
					Url += "#"+Loc
				if(any(L.startswith("["+Name+"](") for L in Links)):
					Name += " · "+title(File)
				Links.append("["+Name+"]("+Url+")")
			Lines.append("- "+title(C["title"])+"　"+" · ".join(Links))
	Lines.extend(["","请在这里回复结论和理由。若需修订，请指出具体命题、位置和缺少的依据。请以链接中的版本为准。"])
	Body = "\n".join(Lines)
	ensure(len(Body)<60000,"原件链接过多，请分批送审")
	return Subject,Body


def check_local(Root, Request, Pr):
	Packet = Request.get("packet")
	if(Packet or not Pr):
		Local,_ = review.prepare(Root,Request["selected"],Request["goal"],Pr)
		ensure(review.identity(Local)==Packet,"已选命题、前提或原件有改动，请刷新后重新选择")


def preview(Root, Config, Request):
	Number = Request.get("number",0)
	Head,Pr,Users,Pending = participants(Config,Number,Request.get("draft") is True)
	if(Pr):
		ensure((Head,Pr["base"])==(Request["head"],Request["base"]),"PR 已有新版本，请刷新")
	check_local(Root,Request,Pr)
	if(not Users):
		return dict(config=Config,users={},pending=Pending)
	from review_snapshot import Originals
	P,_,_ = queue.packet(Config,Pr,Request["selected"],Request["goal"],Revision=Head,Reader=Originals(Root,Config,[Head]))
	if(Request.get("packet")):
		ensure(review.identity(P)==Request["packet"],"GitHub 上的证明或前提与本地不同。请先同步所选材料，或改用离线审阅包。")
	Subject,Body = letter(Config,Head,P)
	if(Pr and Pr["draft"]):
		Body = "请协助安排本版的数学独审，不请求合并批准。接触过正文的会话不能担任类型盲读者。请由协调者将冻结的声明和定义交给全新会话盲读，再由另一独立会话比对整篇。\n\n"+Body
	Plan = dict(config=Config,number=Number,head=Head,pr=Pr,action="inviteReview",title=Subject,body=Body,
		packet=review.identity(P),goal=P["goal"],selected=P["selected"])
	return dict(config=Config,users=Users,pending=Pending,plan=Plan)


def confirm(Config, Request, Result):
	ensure(Result.get("plan"),"没有可用的审阅人，请刷新")
	Plan = Result["plan"]
	ensure(Plan["config"]==Config,"连接已经变化，请重新预览")
	Users = Request["users"]
	ensure(isinstance(Users,dict) and 1<=len(Users)<=10 and all(
		Name in Result["users"] and Result["users"][Name]==Uid for Name,Uid in Users.items()),"请选择仍可接收请求的合作者")
	ensure(Request["confirmed"]==Plan,"账号、版本或审阅范围已变化，请重新预览")
	if((Plan.get("pr") or {}).get("draft")):
		# Only chosen GitHub identities can be mentioned; no repository prose is trusted here.
		Plan = dict(Plan,body=" ".join("@"+Name for Name in sorted(Users))+"\n\n"+Plan["body"])
	return dict(Plan,reviewers=dict(sorted(Users.items())))


def perform(Plan):
	Config,Number = Plan["config"],Plan["number"]
	Names = list(Plan["reviewers"])
	Repo = "repos/"+Config["repo"]
	Issue = Repo+"/issues"
	if(Number):
		Route = Issue+"/"+str(Number)+"/comments"
		Payload = dict(body=Plan["body"])
	else:
		Route = Issue
		Payload = dict(title=Plan["title"],body=Plan["body"],assignees=Names)
	Sent = gh.api(Route,Payload)
	Path = Issue+"/comments/"+str(int(Sent["id"])) if Number else Issue+"/"+str(int(Sent["number"]))
	Read = gh.api(Path)
	ensure(Read["user"]["login"]==Config["account"] and Read["body"].replace("\r\n","\n")==Plan["body"],
		"送审说明回读不符，停止后续操作")
	Receipt = dict(action="inviteReview",number=Number or Read["number"],url=Read["html_url"])
	if((Plan.get("pr") or {}).get("draft")):
		# A request for coordination, not a GitHub review or an independent verdict.
		return dict(Receipt,reviewers=Names,discussion=True)
	if(Number):
		try:
			_,Pr,Users,_ = participants(Config,Number)
			ensure(Pr==Plan["pr"] and all(Users.get(N)==Plan["reviewers"][N] for N in Names),"PR 或合作者已变化")
			Pull = gh.route(Pr)
			gh.api(Pull+"/requested_reviewers",dict(reviewers=Names))
			Verified = gh.api(Pull)
			ensure(Verified["head"]["sha"]==Pr["head"] and Verified["state"]=="open" and not Verified["draft"]
				and gh.live_base(Pr["repo"],Verified["base"])==Pr["base"],"PR 已更新")
			Recipients = Verified["requested_reviewers"]
		except (ValueError,OSError,KeyError) as Error:
			return dict(Receipt,warning="已发布送审说明，未能确认审阅请求。请在 PR 中核对："+str(Error))
	else:
		ensure(Read["title"]==Plan["title"],"审阅议题标题已变更")
		Recipients = Read["assignees"]
	Remaining = set(Names)-{R["login"] for R in Recipients if R.get("node_id")==Plan["reviewers"].get(R["login"])}
	if(Remaining):
		return dict(Receipt,warning="已发布送审说明，请在 GitHub 核对未确认的账号："+", ".join(sorted(Remaining)))
	return dict(Receipt,reviewers=Names)
