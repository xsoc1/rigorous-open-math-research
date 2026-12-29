"""Opt-in GitHub collaboration. Never executes project or pull request code."""
from pathlib import Path
import re
import time

import agent_review as review
from agent_review import ensure, state
import pr_review as gh
import versions
import start_project

IDENTITY = "id databaseId nameWithOwner visibility viewerPermission defaultBranchRef{name}"
COMMON = """number title url state updatedAt author{login} assignees(first:12){nodes{login}} labels(first:10){nodes{name}}"""
PINS = "headRefOid baseRefOid baseRefName baseRef{target{oid}}"
PR = PINS+""" isDraft headRefName changedFiles reviewDecision mergedAt
	commits(last:1){totalCount nodes{commit{oid messageHeadline statusCheckRollup{state}}}}
	reviewRequests(first:10){nodes{requestedReviewer{... on User{login}}}}
	latestReviews(first:10){nodes{state author{login} commit{oid}}}"""
DISCUSSION = """body comments(last:25){totalCount nodes{body createdAt author{login} url}}"""
EXTRA = """reviews(last:15){totalCount nodes{body state submittedAt author{login} commit{oid} url}}
	files(first:60){nodes{path additions deletions changeType}}"""


def repo_name(Value):
	M = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)?([a-z0-9][\w-]*/[\w.-]+?)(?:\.git)?/?",Value.strip(),re.ASCII|re.I)
	ensure(M and M[1].split("/")[-1] not in (".",".."),"请输入 owner/repo 或 GitHub 仓库地址")
	return M[1]


def suggestion(Root):
	try:
		return repo_name(versions.git(Root,"config","--get","remote.origin.url"))
	except (ValueError,OSError):
		return ""


def graph(Repo, Fields, Variables=None, Definitions=""):
	Owner,Name = repo_name(Repo).split("/")
	Query = "query($owner:String!,$name:String!"+Definitions+"){viewer{login} repository(owner:$owner,name:$name){"+IDENTITY+" "+Fields+"}}"
	Res = gh.api("graphql",dict(query=Query,variables=dict(owner=Owner,name=Name,**(Variables or {}))))
	ensure(not Res.get("errors") and Res["data"].get("repository"),"无法确认仓库访问权限")
	R = Res["data"]["repository"]
	C = dict(repo=R["nameWithOwner"],repository=R["databaseId"],account=Res["data"]["viewer"]["login"],
		visibility=R["visibility"].lower(),base=(R["defaultBranchRef"] or {}).get("name",""),permission=R["viewerPermission"])
	ensure(C["repository"] and C["repo"].casefold()==Repo.casefold(),"仓库已改名，请重新连接")
	return C,R


def verify(Config, Fields="", Variables=None, Definitions=""):
	C,R = graph(Config["repo"],Fields,Variables,Definitions)
	ensure(C==Config,"账号、默认分支或仓库权限已变，请重新连接")
	return R


def live_item(Item):
	# The base stored on an open PR may predate a different PR's merge.
	# Closed PRs describe history and must retain the recorded base instead.
	if(Item["__typename"]!="PullRequest" or Item["state"]!="OPEN"):
		return Item
	Oid = ((Item.get("baseRef") or {}).get("target") or {}).get("oid")
	ensure(isinstance(Oid,str) and re.fullmatch("[a-f0-9]{40}",Oid),"无法确认 PR 目标分支当前版本，请刷新")
	if(Oid!=Item["baseRefOid"]):
		return dict(Item,baseRefOid=Oid,reportedBase=Item["baseRefOid"])
	return Item


def rows(Config, Number=0, Limit=25):
	ensure(isinstance(Limit,int) and 1<=Limit<=100,"单页最多 100 项")
	Fields = ""
	for Key,More in (("issues",""),("pullRequests",PR)):
		Fields += Key+"(first:"+str(Limit)+",orderBy:{field:UPDATED_AT,direction:DESC}){pageInfo{hasNextPage}nodes{__typename "+COMMON+" "+More+"}}\n"
	if(Number):
		ensure(type(Number)==int and Number>0,"无效的事项编号")
		Fields += "item:issueOrPullRequest(number:"+str(Number)+"){__typename ...on Issue{"+COMMON+" "+DISCUSSION+"} ...on PullRequest{"+COMMON+" "+PR+" "+DISCUSSION+" "+EXTRA+"}}"
	else:
		# Fetch just the two possible first details, not 25 full conversations
		# or another round trip for the selected item after loading the list.
		for Alias,Key,More in (("issuePreview","issues",""),("prPreview","pullRequests",PR+" "+EXTRA)):
			Fields += Alias+":"+Key+"(first:1,orderBy:{field:UPDATED_AT,direction:DESC}){nodes{__typename "+COMMON+" "+DISCUSSION+" "+More+"}}\n"
	Data = verify(Config,Fields)
	Groups = [Data["issues"],Data["pullRequests"]]
	Items = sorted([live_item(I) for G in Groups for I in G["nodes"]],key=lambda I:I["updatedAt"],reverse=True)
	Chosen = Data.get("item")
	if(not Number and Items):
		Preview = Data["prPreview" if Items[0]["__typename"]=="PullRequest" else "issuePreview"]["nodes"]
		Chosen = next((I for I in Preview if I["number"]==Items[0]["number"]),None)
	if(Chosen):
		Chosen = live_item(Chosen)
		Chosen["body"] = Chosen["body"][:24000]
		for Key in ("comments","reviews"):
			for C in Chosen.get(Key,{}).get("nodes",[]):
				C["body"] = C["body"][:8000]
	ensure(not Number or Chosen,"该事项不存在或无权查看")
	return dict(items=Items,more=any(G["pageInfo"]["hasNextPage"] for G in Groups),detail=Chosen,at=int(time.time()))


def activity(Data):
	"""Summarize only observable events. An open problem alone is not work in progress."""
	Sections = {K:[] for K in ("decision","review","work","merged")}
	for I in Data["items"]:
		N = I["number"]
		Job = Data.get("jobs",{}).get(N) or {}
		Review = (Job.get("report") or {}).get("verdict")
		Action = ""
		if(I["state"]=="MERGED"):
			Group,Reason = "merged","已合入"
		elif(I["state"]!="OPEN"):
			continue
		elif(I["__typename"]=="Issue"):
			Names = {L["name"].casefold() for L in I.get("labels",{}).get("nodes",[])}
			if(I["title"].casefold().startswith(("研究提案：","研究提案:","research proposal:","[rfc]","[决策]","待决策："))
				or Names & {"rfc","proposal","decision","decision-needed","待决策","研究提案"}):
				Group,Reason = "decision","路线待定"
			elif(I["title"].startswith("审阅请求：") and I["assignees"]["nodes"]):
				Group,Reason = "review","已指派审阅"
			elif(I["assignees"]["nodes"]):
				Group,Reason = "work","已认领"
			else:
				continue
		else:
			Commits = I.get("commits",{}).get("nodes",[])
			CI = ((Commits[-1]["commit"].get("statusCheckRollup") or {}).get("state") if Commits else None)
			if(I.get("reviewDecision")=="CHANGES_REQUESTED" or Review=="CHANGES_REQUIRED"):
				Group,Reason,Action = "decision","退修待处理","review" if Review=="CHANGES_REQUIRED" else "chat"
			elif(I.get("reportedBase")):
				# The rollup is attached to the head commit, not necessarily to this base.
				Group,Reason,Action = "decision","目标分支已更新","checks"
			elif(CI in ("FAILURE","ERROR")):
				Group,Reason,Action = "decision","检查未通过","checks"
			elif(Job.get("problem") or Review=="INCOMPLETE"):
				Group,Reason,Action = "decision","审阅受阻","review"
			elif(I["isDraft"]):
				Group,Reason = "work","草稿"
			elif(I.get("reviewDecision")=="APPROVED" or Review=="APPROVED"):
				Group,Reason,Action = "decision","是否合入","review" if Review else "chat"
			else:
				Pending = I.get("reviewRequests",{}).get("nodes")
				Group,Reason,Action = "review","已邀请合作者" if Pending else "已委托" if Job.get("packet") else "待审阅","chat" if Pending else "review"
		Sections[Group].append(dict(number=N,reason=Reason,tab=Action or "overview"))
	Times = {I["number"]:I.get("mergedAt") or I.get("updatedAt","") for I in Data["items"]}
	Sections["merged"].sort(key=lambda R:Times[R["number"]],reverse=True)
	return Sections


def branch(Root):
	try:
		return dict(name=versions.git(Root,"branch","--show-current").strip(),head=versions.git(Root,"rev-parse","HEAD").strip())
	except (ValueError,OSError):
		return dict(name="",head="")


def validate_ref(Name):
	ensure(isinstance(Name,str) and re.fullmatch(r"[A-Za-z0-9_][\w./-]{0,199}",Name,re.ASCII) and
		all(not S.startswith(".") and S and ".." not in S and not S.endswith((".",".lock")) for S in Name.split("/")),"无效的分支名")
	return Name


def change(Root, Config, Form):
	Action = Form["action"]
	Number = Form.get("number",0)
	ensure(type(Number)==int and Number>=0,"无效事项")
	Title = Form.get("title","").strip()
	Body = Form.get("body","").strip()
	ensure(len(Title)<=230 and len(Body)<60000,"请缩短标题或正文")
	ensure(Action in ("issue","draft","comment","claim","close","reopen","ready"),"未知操作")
	Plan = dict(config=Config,action=Action,number=Number)
	if(Action in ("issue","draft")):
		ensure(Title and not Number,"请填写标题")
		Plan.update(title=Title,body=Body)
		if(Action=="draft"):
			Who,Separator,Ref = Form["ref"].strip().rpartition(":")
			validate_ref(Ref)
			Source = Config["repo"]
			if(Separator):
				ensure(re.fullmatch("[A-Za-z0-9][a-zA-Z0-9-]*",Who),"Fork 用 owner:branch 指明来源")
				Source = Who+"/"+Config["repo"].split("/")[1]
			Base = validate_ref(Config["base"])
			ensure(Base!=Ref or Source.casefold()!=Config["repo"].casefold(),"用非主线的已推送分支发起草稿")
			Info = verify(Config,"candidate:ref(qualifiedName:$candidate){target{oid}} baseline:ref(qualifiedName:$baseline){target{oid}} "
				"active:pullRequests(first:50,states:OPEN,headRefName:$topic,baseRefName:$base){nodes{number headRepository{nameWithOwner}} pageInfo{hasNextPage}}",
				dict(candidate="refs/heads/"+Ref,baseline="refs/heads/"+Base,topic=Ref,base=Base),
				",$candidate:String!,$baseline:String!,$topic:String!,$base:String!")
			Active = Info["active"]
			for PR in Active["nodes"]:
				if((PR.get("headRepository") or {}).get("nameWithOwner","").casefold()==Source.casefold()):
					raise ValueError("该分支已有 PR #"+str(PR["number"])+"，推送新提交即可更新原 PR")
			ensure(not Active["pageInfo"]["hasNextPage"],"同名来源过多，请在 GitHub 核对已有 PR")
			if(Separator):
				_,Fork = graph(Source,"parent{databaseId} candidate:ref(qualifiedName:$ref){target{oid}}",
					dict(ref="refs/heads/"+Ref),",$ref:String!")
				ensure((Fork.get("parent") or {}).get("databaseId")==Config["repository"],"请使用直接从目标仓建立的同名 Fork")
				Info["candidate"] = Fork["candidate"]
			ensure(Info["candidate"] and Info["baseline"],"请先将候选分支推送到当前仓库，再创建草稿")
			Plan.update(head=Info["candidate"]["target"]["oid"],base=Info["baseline"]["target"]["oid"],ref=Form["ref"].strip(),source=Source)
			Local = branch(Root)
			ensure(Local["name"]!=Ref or Local["head"]==Plan["head"],"本地与远端分支不一致，请先核对并推送")
			ensure(Plan["head"]!=Plan["base"],"两个分支指向同一提交")
		else:
			verify(Config)
	else:
		ensure(Number,"请选择事项")
		Delegate = Action=="claim" and Form.get("handoff") is True
		More = " body" if Delegate else ""
		Item = verify(Config,"item:issueOrPullRequest(number:"+str(Number)+"){__typename ...on Issue{id title state updatedAt"+More+"} ...on PullRequest{id title state updatedAt "+PINS+" isDraft}}")["item"]
		ensure(Item,"找不到所选事项")
		Plan.update(target=live_item(Item))
		if(Delegate):
			ensure(Item["updatedAt"]==Form["updatedAt"],"议题已变化，请刷新后重新认领")
			Plan["handoff"] = True
			if(Form.get("focus")):
				import issue_assignments
				issue_assignments.check_focus(Root,Form["focus"])
				Plan["focus"] = Form["focus"]
		if(Action=="comment"):
			ensure(Body,"请填写评论")
			Plan.update(body=Body)
		elif(Action=="ready"):
			ensure(Item.get("isDraft") and Item["state"]=="OPEN","请选择开放的草稿 PR")
		else:
			ensure(Item["__typename"]=="Issue" and Item["state"]==("CLOSED" if Action=="reopen" else "OPEN"),"议题状态已变化")
	return Plan


def perform(Plan):
	if(Plan["action"]=="inviteReview"):
		import review_invite
		return review_invite.perform(Plan)
	if(Plan["action"] in ("merge","updateBranch")):
		import pr_actions
		return pr_actions.perform(Plan)
	Config = Plan["config"]
	Repo = Config["repo"]
	Action = Plan["action"]
	Number = Plan["number"]
	Account = Config["account"]
	Base = "repos/"+Repo+"/"
	Issue = Base+"issues/"+str(Number)
	if(Action in ("draft","issue")):
		IsPr = Action=="draft"
		Endpoint = Base+("pulls" if IsPr else "issues")
		Payload = dict(title=Plan["title"],body=Plan["body"])
		if(IsPr):
			Payload.update(head=Plan["ref"],base=Config["base"],draft=True)
		Sent = gh.api(Endpoint,Payload)
		Number = int(Sent["number"])
		Read = gh.api(Endpoint+"/"+str(Number))
		ensure(Read["user"]["login"]==Account and Read["title"]==Plan["title"] and
			(Read["body"] or "").replace("\r\n","\n")==Plan["body"].replace("\r\n","\n"),"远端回读与发起人、标题或正文不符")
		if(IsPr):
			ensure(Read["draft"] and Read["head"]["sha"]==Plan["head"] and Read["base"]["ref"]==Config["base"]
				and gh.live_base(Repo,Read["base"])==Plan["base"]
				and Read["head"]["repo"]["full_name"].casefold()==Plan["source"].casefold(),"分支在创建期间变更，请核对已有 PR")
	elif(Action=="comment"):
		Sent = gh.api(Issue+"/comments",dict(body=Plan["body"]))
		Read = gh.api(Base+"issues/comments/"+str(int(Sent["id"])))
		ensure(Read["user"]["login"]==Account and Read["body"].replace("\r\n","\n")==Plan["body"].replace("\r\n","\n"),"评论回读不一致")
	elif(Action=="claim"):
		gh.api(Issue+"/assignees",{"assignees":[Account]})
		Read = gh.api(Issue)
		ensure(Account in [A["login"] for A in Read["assignees"]],"认领未生效，请检查分配权限")
	elif(Action=="ready"):
		gh.api("graphql",dict(query="mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){pullRequest{isDraft}}}",
			variables=dict(id=Plan["target"]["id"])))
		Read = gh.api(Base+"pulls/"+str(Number))
		ensure(not Read["draft"] and Read["head"]["sha"]==Plan["target"]["headRefOid"] and
			Read["base"]["ref"]==Plan["target"]["baseRefName"] and gh.live_base(Repo,Read["base"])==Plan["target"]["baseRefOid"],"PR 版本或状态不符")
	else:
		Status = "closed" if Action=="close" else "open"
		gh.github(["api","--hostname","github.com",Issue,"--method","PATCH","--input","-"],state.json_bytes(dict(state=Status)))
		Read = gh.api(Issue)
		ensure(Read["state"]==Status,"议题状态未更新")
	return dict(number=Number,url=Read["html_url"],action=Action)


def recover_draft(Plan):
	"""Read once after an ambiguous write. Never POST another draft."""
	Config = Plan["config"]
	Ref = Plan["ref"].rsplit(":",1)[-1]
	Rows = verify(Config,
		"drafts:pullRequests(first:50,states:OPEN,headRefName:$topic,baseRefName:$base){"
		"pageInfo{hasNextPage} nodes{number url isDraft author{login} title body headRefName "
		"headRepository{nameWithOwner} "+PINS+"}}",
		dict(topic=Ref,base=Config["base"]),",$topic:String!,$base:String!")["drafts"]
	Hits = [R for R in Rows["nodes"] if (R.get("headRepository") or {}).get("nameWithOwner","").casefold()==Plan["source"].casefold()]
	ensure(not Rows["pageInfo"]["hasNextPage"] and len(Hits)==1,"未能唯一定位原草稿")
	R = Hits[0]
	ensure(R["isDraft"] and (R["author"] or {}).get("login")==Config["account"] and
		R["headRefName"]==Ref and R["headRefOid"]==Plan["head"] and R["baseRefName"]==Config["base"]
		and ((R["baseRef"] or {}).get("target") or {}).get("oid")==Plan["base"] and R["baseRefOid"]==Plan["base"]
		and R["title"]==Plan["title"] and (R["body"] or "").replace("\r\n","\n")==Plan["body"].replace("\r\n","\n"),
		"草稿的作者、正文或版本不符")
	return dict(number=R["number"],url=R["url"],action="draft")


def send(Home, Plan):
	Record = Home/"outgoing"/(state.digest(state.json_bytes(Plan))+".json")
	with state.writer_lock(Home/"write.lock"):
		if(Record.exists()):
			Previous = review.parse(Record.read_bytes())
			ensure("url" in Previous,"上次请求结果未确认，请先查 GitHub，不重复发送")
			return Previous
		state.atomic_write(Record,b'{"pending":true}')
		try:
			Result = perform(Plan)
		except (ValueError,OSError,KeyError) as Error:
			if(Plan["action"]!="draft" or "限流" in str(Error)):
				raise ValueError(str(Error)+"；请先在 GitHub 核对实际状态") from Error
			try:
				Result = recover_draft(Plan)
			except (ValueError,OSError,KeyError,TypeError) as Failure:
				raise ValueError(str(Error)+"；未确认同版草稿，请在 GitHub 核对，不重复发送") from Failure
		state.atomic_write(Record,state.json_bytes(Result))
		return Result


def folder(Root, Cache):
	return Cache/"github"/state.digest(str(Root.resolve()).casefold().encode())


def dispatch(Root, Request, Cache):
	Op = Request["op"][6:]
	Home = folder(Root,Cache)
	Pathname = Home/"connection.json"
	Config = review.parse(Pathname.read_bytes()) if Pathname.exists() else {}
	if(Op=="status"):
		if(Request.get("overview") is True):
			import publication
			return dict(config=Config or None,survey=publication.survey(Root))
		return dict(config=Config or None,suggest=suggestion(Root),branch=branch(Root),cli=bool(gh.cli()),
			template=start_project.collaboration_files("zh")[start_project.PR_TEMPLATE],proposal=start_project.proposal("zh"))
	if(Op=="inspect"):
		return graph(repo_name(Request["repo"]),"")[0]
	if(Op=="connect"):
		ensure(not Config or Request["config"]==Config,"更换仓库前请先断开原连接")
		Choice = Request["config"]
		Verified = graph(repo_name(Choice["repo"]),"")[0]
		ensure(Choice==Verified,"账号或仓库已更改")
		state.atomic_write(Pathname,state.json_bytes(Verified))
		return Verified
	ensure(Config and Config==Request["config"],"项目连接已变，请重新打开协作页")
	Store = Home/state.digest(state.json_bytes(Config))
	if(Op=="review-status"):
		import review_snapshot
		return review_snapshot.status(Root,Config,Request)
	if(Op in ("invite-preview","invite-send")):
		import review_invite
		Options = review_invite.preview(Root,Config,Request)
		if(Op=="invite-preview"):
			return Options
		return send(Store,review_invite.confirm(Config,Request,Options))
	if(Op in ("task-save","task-remove")):
		import issue_handoff
		return issue_handoff.local_action(Root,Config,Request)
	if(Op=="disconnect"):
		import issue_handoff
		issue_handoff.pause(Root,Config)
		for File in (Store/"queue").glob("*/active.json"):
			with state.writer_lock(File.parent/"queue.lock"):
				state.atomic_write(File,b"{}")
		state.atomic_write(Pathname,b"{}")
		return {}
	if(Op in ("versions","file","reuse")):
		import integration
		return integration.dispatch(Root,Config,Request)
	if(Op=="sync"):
		import review_queue
		Data = rows(Config,Request.get("number",0),Request.get("limit",25))
		review_queue.refresh(Store,Config,Data)
		import issue_handoff
		try:
			Data["assignments"] = issue_handoff.refresh(Root,Config,Data)
		except (ValueError,OSError) as Error:
			Data["assignmentError"] = str(Error)
		Data["activity"] = activity(Data)
		return Data
	if(Op in ("upstream","fast-forward")):
		import upstream
		if(Op=="upstream"):
			return upstream.inspect(Root,Config)
		return upstream.apply(Root,Config,Request["confirmed"],Store)
	if(Op in ("plan","send")):
		Form = Request["form"]
		if(Form["action"] in ("merge","updateBranch")):
			import pr_actions
			Plan = pr_actions.inspect(Config,Form["number"],Form,Store)
		else:
			Plan = change(Root,Config,Form)
		if(Form["action"] in ("draft","ready","merge")):
			import review_snapshot
			if(Form["action"]=="ready"):
				Target = Plan["target"]
				review_snapshot.check_registration(Root,Config,Target["baseRefOid"],Target["headRefOid"])
			else:
				review_snapshot.check_registration(Root,Config,Plan["base"],Plan["head"])
		if(Op=="plan"):
			return Plan
		ensure(Plan==Request["confirmed"],"目标、版本或正文已变，请重新预览")
		# Changing the local focus is not a second GitHub assignment.
		Focus = Plan.pop("focus",None)
		Result = send(Store,Plan)
		if(Plan.get("handoff")):
			import issue_handoff
			try:
				Result["assignment"] = issue_handoff.save(Root,Config,Plan["number"],Plan["target"],Focus)
			except (ValueError,OSError) as Error:
				Result["assignmentError"] = str(Error)
		return Result
	import review_queue
	return review_queue.dispatch(Root,Store,Config,Op,Request)
