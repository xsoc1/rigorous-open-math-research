"""Review actions. The project's proof and review state remain read-only."""
from pathlib import Path
import re
import time

import agent_review as review
from agent_review import ensure, state


def checked_id(Value):
	ensure(isinstance(Value,str) and re.fullmatch("[a-f0-9]{64}",Value),"无效的记录标识")
	return Value


def folder(Cache, Root):
	return review.store(Cache,Root)


def history(Store):
	Rows = []
	for File in sorted(Store.glob("*/task.json"),key=lambda F:F.parent.stat().st_mtime,reverse=True):
		Task = review.parse(File.read_bytes())
		Task.pop("versions",None)
		Reports = sorted(File.parent.glob("report-*.json"),key=lambda F:F.stat().st_mtime,reverse=True)
		Rows.append(dict(Task,count=len(Reports),latest=Reports[0].stem[7:] if Reports else ""))
	return Rows


def versions(Packet):
	"""Reuse existing bindings, not a second copy of the paper or reviewer output."""
	return {C["id"]:dict(version=C["version"],needs=C["needs"],
		proof=[(Packet["inputs"][A["path"]]["sha256"]+":"+A["locator"]) for A in C["anchors"] if A["role"]=="proof"],
		attachments={A["path"]:Packet["inputs"][A["path"]]["sha256"] for A in C["anchors"] if A["role"]!="proof"})
		for C in Packet["claims"]}


def changes(Old, Packet):
	if(not Old):
		return ["早期委托未保留分项快照，无法区分改动位置。"]
	New = versions(Packet)
	Reasons = []
	if(Old.keys()!=New.keys() or any(Old[K]["needs"]!=New[K]["needs"] for K in New)):
		Reasons.append("直接前提或依赖关系已变更")
	for C in Packet["claims"]:
		K = C["id"]
		if(K not in Old or Old[K]==New[K]):
			continue
		Parts = [Title for Field,Title in (("proof","证明正文或位置"),("attachments","附件"))
			if Old[K][Field]!=New[K][Field]]
		Reasons.append(("前提 · " if C["context"] else "")+C["title"]+" · "+("、".join(Parts) or "陈述、范围或登记版本")+"已变更")
	return Reasons or ["送审信息已变更"]


def recall(Root, Store, Request):
	TaskDir = Store/checked_id(Request["packet"])
	Data = review.parse((TaskDir/"task.json").read_bytes())
	ensure(Data["packet"]==Request["packet"],"委托记录与版本不符")
	Old = Data.pop("versions",None)
	Files = sorted(TaskDir.glob("report-*.json"),key=lambda F:F.stat().st_mtime_ns,reverse=True)
	Name = checked_id(Request.get("reportId") or Files[0].stem[7:]) if Files or Request.get("reportId") else ""
	Reports,Raw = [],""
	for F in Files:
		Body = review.read(F,review.REPORT_LIMIT)
		ensure(F.stem=="report-"+state.digest(Body),"历史报告已变更")
		R = review.parse(Body)
		ensure(R["packet_sha256"]==Data["packet"],"报告与委托版本不符")
		Reports.append(dict(id=F.stem[7:],verdict=R["verdict"]))
		if(Name==F.stem[7:]):
			Raw = Body.decode("utf-8-sig")
	ensure(not Name or Raw,"所选报告已不在工作区，请重新选择")
	Match,Reasons,Blocks,Gaps = False,[],[],[]
	try:
		Catalog = review.claims(Root)
		P = review.bind_files(Root,Catalog,Data["selected"],Data["goal"],Data["pr"])[0]
		Match = review.identity(P)==Request["packet"]
		if(not Match):
			Reasons = changes(Old,P)
		else:
			# Blind readbacks and earlier opinions stay out of a review packet. Check them separately.
			for Row in review.results.checked_rows(Root,Catalog,Data["selected"]):
				Blocks.extend(Row["issues"]+Row["check"].get("appendix",{}).get("missing",[]))
				for F in Row["files"]:
					if(F["state"] not in ("same","unbound") and len(Gaps)<3):
						Gaps.append(dict(title=Row["title"],role=F["role"],state=F["state"]))
				if(Row["id"] in Data["selected"] and P["goal"]!="research" and
					Row["check"]["code"] not in (("strict",) if P["goal"]=="strict" else ("strict","external"))):
					Blocks.append(Row["title"]+" · 未达到本次形式核验要求")
	except (ValueError,KeyError,OSError,TypeError,AttributeError) as Error:
		Match,Reasons = False,["无法核对当前原件："+str(Error)]
	return dict(task=Data,current=Match,reports=Reports,raw=Raw,reportId=Name,changes=Reasons,
		gaps=Gaps,blocks=list(dict.fromkeys(Blocks))[:5])


def isolated(Store, Request):
	"""Transport a coordinator-frozen packet unchanged. Only its original receiver can approve it."""
	Base = Store/"isolated"
	Op = Request["op"]
	if(Op=="review-frozen-open"):
		File = Path(Request["frozen"])
		ensure(File.is_absolute() and File.name=="packet.json","请选择由可信复核工具生成的 packet.json")
		P,Files = review.frozen(File)
		ensure(P["kind"] in ("formal-readback","mathematics"),"请选择类型盲读或整篇比对任务")
		Key = checked_id(review.identity(P))
		Place = Base/Key
		with state.writer_lock(Place/"queue.lock"):
			Job = Place/Key
			File = Job/"review.zip"
			if(File.exists()):
				ensure(review.unpack(review.read(File,review.LIMIT+14_000_000))==(P,Files),"离线包与原任务不一致")
			else:
				state.atomic_write(File,review.archive(P,Files))
			state.preserve_blob(Place/"active.json",state.json_bytes(dict(packet=Key,pr=None)))
	else:
		Key = checked_id(Request["packet"])
		Place = Base/Key
		File = review.local(Place,Key+"/review.zip")
		P,_ = review.unpack(review.read(File,review.LIMIT+14_000_000))
		ensure(review.identity(P)==Key and P.get("frozen")==Key,"任务版本不符")
		if(Op=="review-frozen-export"):
			Out = Path(Request["output"])
			ensure(Out.is_absolute() and Out.suffix.lower()==".zip","请选择新的 ZIP 文件")
			review.fresh_file(Out,review.read(File,review.LIMIT+14_000_000))
			return str(Out)
	Status = review.work(Place,[])
	ensure(Status["state"] in ("PENDING","RETURNED") and Status["packet"]==Key,"队列已变化")
	return dict(Status,kind=P["kind"],count=len(P["claims"]),inputs=len(P["inputs"]),queue=str(Place),
		output=str(File.parent/"report.json"))


def dispatch(Root, Request, Cache):
	Op = Request["op"][7:]
	Store = folder(Cache,Root)
	if(Op in ("frozen-open","frozen-status","frozen-export")):
		return isolated(Store,Request)
	if(Op=="list"):
		return history(Store)
	if(Op=="history"):
		return recall(Root,Store,Request)
	if(Op=="refresh"):
		Rows = history(Store)
		Page = dict(rows=Rows)
		if(Request.get("packet")):
			try:
				Page["past"] = recall(Root,Store,Request)
			except (ValueError,KeyError,OSError,TypeError,AttributeError) as Error:
				Page["error"] = "无法刷新所选报告："+str(Error)
		return Page
	Url = Request.get("url","").strip()
	Pr = Request.get("pr")
	if(Op=="pin"):
		import pr_review
		Pinned = pr_review.pin(Url)
		ensure(pr_review.versions.git(Root,"rev-parse","HEAD").strip()==Pinned["head"],"请在对应 PR 最新提交的本地副本中送审")
		return Pinned
	P,Files = review.prepare(Root,Request["selected"],Request["goal"],Pr)
	Id = review.identity(P)
	Task = dict(packet=Id,selected=P["selected"],pr=Pr,goal=P["goal"],
		titles=[next(C["title"] for C in P["claims"] if C["id"]==K) for K in P["selected"]])
	if(Op=="preview"):
		Index = {R["id"]:R for R in review.results.records(review.claims(Root))}
		Excerpts = {A["path"]:A["locator"] for C in P["claims"] for A in C["anchors"]
			if A["role"]=="source" and A["locator"] in review.results.REVIEW_SOURCES.values()}
		return dict(Task,excerpts=Excerpts,inputs=list(P["inputs"]),size=sum(map(len,Files.values())),needs=len(P["claims"])-len(P["selected"]),
			linkOnly=review.packet_links(P),attention=review.context_notes(P,Files),
			authors=all(Index[K].get("author_ids") for K in P["selected"]))
	ensure(Request["packet"]==Id,"送审内容有变化，请重新预览")
	Here = Store/Id
	if(Op in ("export","prompt","import")):
		Raw = Request.get("raw","").encode()
		if(Op=="import"):
			Result = review.assess(Root,P,Raw,Request.get("witness"))
		elif(Op=="prompt"):
			Result = review.prompt(P,Files)
		else:
			Out = Path(Request["output"])
			ensure(Out.suffix.lower()==".zip","请使用新的 .zip 文件名")
			review.fresh_file(Out,review.archive(P,Files))
			Result = str(Out)
		with state.writer_lock(Store/"store.lock"):
			if(not (Here/"task.json").exists()):
				state.preserve_blob(Here/"task.json",state.json_bytes(dict(Task,created=int(time.time()),versions=versions(P))))
			if(Op=="import"):
				Report = Here/("report-"+Result["reportId"]+".json")
				New = not Report.exists()
				state.preserve_blob(Report,Raw)
				if(New):
					review.remember_return(Store,P,Result)
				if(Request.get("witness")):
					Attestation = state.json_bytes(Request["witness"])
					state.preserve_blob(Here/("witness-"+state.digest(Attestation)+".json"),Attestation)
		return Result
	Raw = (Here/("report-"+checked_id(Request["reportId"])+".json")).read_bytes()
	ensure(state.digest(Raw)==Request["reportId"],"报告已变更")
	Result = review.assess(Root,P,Raw,Request.get("witness"))
	if(Op=="natural"):
		Out = Path(Request["output"])
		ensure(Out.suffix.lower()==".json" and Request["claim"] in Result["natural"],"没有可导出的整项自然语言意见")
		review.fresh_file(Out,state.json_bytes(Result["natural"][Request["claim"]]))
		return str(Out)
	if(Op in ("github","publish")):
		import pr_review
		Preview = pr_review.preview(Root,Url,P,Result)
		if(Op=="github"):
			return Preview
		ensure(Request.get("confirmed")==Preview,"账号、版本或审阅内容已变，请重新确认")
		ensure(pr_review.pin(Url)==Pr,"PR 已发生变化，停止提交")
		return pr_review.publish(Cache/"sent-reviews",Preview)
	raise ValueError("未知审稿动作")
