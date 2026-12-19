"""Human-confirmed changes on GitHub. Do not check out PR contents."""
from concurrent.futures import ThreadPoolExecutor
import re

import github_board as board
import pr_review as gh
import review_queue
from agent_review import ensure, state


def inspect(Config, Number, Form, Store):
	ensure(type(Number)==int and 0<Number<10**10,"请选择开放的 PR")
	ensure(Config["permission"] in ("ADMIN","MAINTAIN","WRITE"),"当前账号没有写入权限")
	Fields = """isArchived mergeCommitAllowed squashMergeAllowed
		checker:object(expression:"HEAD:.github/workflows/mathdesk.yml"){oid}
		item:pullRequest(number:"""+str(Number)+"""){__typename id number title state updatedAt
			headRepository{nameWithOwner} mergeStateStatus mergeable """+board.PR+""" author{login}}"""
	Data = board.verify(Config,Fields)
	ensure(not Data["isArchived"] and Data["item"],"仓库已归档或 PR 已不存在")
	Item = board.live_item(Data["item"])
	Pr = review_queue.pull(Config,Item)
	ensure(Item["baseRefName"]==Config["base"],"只支持合入已连接的默认分支")
	ensure(Pr["head"]==Form["head"] and Pr["base"]==Form["base"],"候选或目标已更新，请刷新后重新核对")
	Source = (Item.get("headRepository") or {}).get("nameWithOwner")
	ensure(Source and Item["headRefName"],"候选分支已不可用")
	Plan = dict(action=Form["action"],number=Number,config=Config,head=Pr["head"],base=Pr["base"],
		source=Source,ref=Item["headRefName"],title=Item["title"],updated=Item["updatedAt"],files=Pr["count"])
	ensure(Item["mergeable"]!="CONFLICTING" and Item["mergeStateStatus"]!="DIRTY","有合并冲突，请先在工作分支解决并推送")
	Compare = "repos/"+Config["repo"]+"/compare/"+Pr["base"]+"..."+Pr["head"]+"?per_page=1"
	if(Plan["action"]=="updateBranch"):
		ensure(Source==Config["repo"] and Plan["ref"]!=Config["base"],"只能更新同仓库的候选分支")
		Behind = gh.api(Compare)["behind_by"]
		ensure(Behind>0,"候选分支已包含当前主线，无需更新")
		return dict(Plan,behind=Behind)

	ensure(not Item["isDraft"],"请先将草稿标记为可审阅")
	ensure(Item["mergeable"]=="MERGEABLE","GitHub 仍在计算合并结果，请稍后重试")
	Decision = Item["reviewDecision"]
	ensure(Decision not in ("REVIEW_REQUIRED","CHANGES_REQUESTED") and
		not any(R["state"]=="CHANGES_REQUESTED" for R in Item["latestReviews"]["nodes"]),
		"仍有必需审阅或未解决的退修，请先查看讨论")
	Rollup = (Item["commits"]["nodes"][-1]["commit"].get("statusCheckRollup") or {}).get("state")
	ensure(Rollup in (None,"SUCCESS"),"GitHub 检查未通过或尚未完成，请查看交付检查")
	ensure(Item["mergeStateStatus"]!="BEHIND","候选分支落后，请先更新 PR 分支")
	ensure(Item["mergeStateStatus"]=="CLEAN","GitHub 暂不允许直接合并，请核对分支规则与检查状态")
	Methods = []
	if(Data["mergeCommitAllowed"]):
		Methods.append("merge")
	if(Data["squashMergeAllowed"]):
		Methods.append("squash")
	ensure(Methods,"此仓库不接受合并提交或压缩合并，请在 GitHub 核对合并方式")
	Method = Form.get("method") or Methods[0]
	ensure(Method in Methods,"仓库不允许该合并方式")
	with ThreadPoolExecutor(max_workers=2) as Pool:
		Checks = Pool.submit(review_queue.checks,Pr)
		Compared = gh.api(Compare)
		CI = Checks.result()["state"]
	ensure(Compared["behind_by"]==0,"主线已前进，请先更新 PR 分支并重新审阅")
	ensure(Compared["ahead_by"]>0,"当前主线已包含候选提交")
	ensure(CI=="success" or CI=="missing" and not Data["checker"],"没有匹配两端当前提交的已通过交付检查，请先查看交付检查")
	Job = review_queue.status(Store/"queue"/str(Number))
	Verdict = None
	if(Job and not Job.get("paused")):
		ensure(Job.get("pr")==Pr and not Job.get("problem"),"委托版本已变或报告不可用，请先刷新并核对审阅任务")
		Verdict = (Job.get("report") or {}).get("verdict")
		ensure(Verdict=="APPROVED" or Job.get("unchanged"),"审阅任务尚未通过，请先处理待审或退修内容")
	return dict(Plan,method=Method,methods=Methods,check=CI,review=Verdict,decision=Decision)


def perform(Plan):
	Base = "repos/"+Plan["config"]["repo"]+"/"
	Route = Base+"pulls/"+str(Plan["number"])
	Merge = Plan["action"]=="merge"
	Body = dict(sha=Plan["head"],merge_method=Plan["method"]) if Merge else dict(expected_head_sha=Plan["head"])
	Answer = gh.github(["api","--hostname","github.com",Route+("/merge" if Merge else "/update-branch"),
		"--method","PUT","--input","-"],state.json_bytes(Body))
	Read = gh.api(Route)
	Result = dict(number=Plan["number"],action=Plan["action"],url=Read["html_url"])
	ensure(Read["base"]["ref"]==Plan["config"]["base"] and Read["number"]==Plan["number"],"PR 目标已变化")
	if(not Merge):
		# GitHub accepts an update asynchronously. Do not present acceptance as a new head.
		return dict(Result,requested=True)
	Oid = Answer.get("sha","")
	ensure(Answer.get("merged") and re.fullmatch("[0-9a-f]{40}",Oid) and Read.get("merged") and
		Read["head"]["sha"]==Plan["head"] and Read["merge_commit_sha"]==Oid,"未能确认该版本已合入")
	# The merge API checks the head atomically, not the base. Detect a concurrent change.
	Parents = [P["sha"] for P in gh.api(Base+"commits/"+Oid)["parents"]]
	Expected = [Plan["base"],Plan["head"]] if Plan["method"]=="merge" else [Plan["base"]]
	return dict(Result,merged=Oid,baseChanged=Parents!=Expected)
