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
	return Cache/"agent-reviews"/state.digest(str(Root.resolve()).casefold().encode())


def history(Store):
	Rows = []
	for File in sorted(Store.glob("*/task.json"),key=lambda F:F.parent.stat().st_mtime,reverse=True):
		Task = review.parse(File.read_bytes())
		Reports = sorted(File.parent.glob("report-*.json"),key=lambda F:F.stat().st_mtime,reverse=True)
		Rows.append(dict(Task,count=len(Reports),latest=Reports[0].stem[7:] if Reports else ""))
	return Rows


def dispatch(Root, Request, Cache):
	Op = Request["op"][7:]
	Store = folder(Cache,Root)
	if(Op=="list"):
		return history(Store)
	if(Op=="history"):
		TaskDir = Store/checked_id(Request["packet"])
		Data = review.parse((TaskDir/"task.json").read_bytes())
		Reports = []
		for F in sorted(TaskDir.glob("report-*.json"),key=lambda F:F.stat().st_mtime,reverse=True):
			Raw = review.read(F,review.REPORT_LIMIT)
			ensure(F.stem=="report-"+state.digest(Raw),"历史报告已变更")
			Reports.append(dict(id=F.stem[7:],verdict=review.parse(Raw)["verdict"]))
		try:
			Match = review.identity(review.prepare(Root,Data["selected"],Data["goal"],Data["pr"])[0])==Request["packet"]
		except (ValueError,KeyError,OSError):
			Match = False
		Raw = ""
		if(Reports):
			Name = checked_id(Request.get("reportId") or Reports[0]["id"])
			Raw = (TaskDir/("report-"+Name+".json")).read_text(encoding="utf8")
		return dict(task=Data,current=Match,reports=Reports,raw=Raw)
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
		titles=[C["title"] for C in P["claims"] if not C["context"]])
	if(Op=="preview"):
		Index = {R["id"]:R for R in review.results.records(review.claims(Root))}
		return dict(Task,inputs=list(P["inputs"]),size=sum(map(len,Files.values())),needs=len(P["claims"])-len(P["selected"]),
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
				state.preserve_blob(Here/"task.json",state.json_bytes(dict(Task,created=int(time.time()))))
			if(Op=="import"):
				state.preserve_blob(Here/("report-"+Result["reportId"]+".json"),Raw)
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
