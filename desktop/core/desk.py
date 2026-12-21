"""Fixed local operations for MathDesk. Never imports anything from a project."""
from datetime import datetime
import json
import re
from pathlib import Path
import sys
import uuid

import claims
import project_modules as modules
import library
import math_harness as harness
import start_project
import versions


def research(Root, Data, Full):
	import lean_step
	import research_notes as notes
	Rows = Data["claims"]
	try:
		_,Index = notes.load(Root)
		ById = {R["id"]:R for R in Rows}
		Info = Data["research"] = notes.outline(Root,Index,ById)
		if(any("route" in R or R.get("challenges") for R in Rows)):
			import research_routes
			Routes = Info["routes"] = research_routes.outline(Rows,Info["affected"])
			Info["goals"] = research_routes.roots(Routes,Info["frontier"])
			Info["counterexamples"] = list(research_routes.objections(Rows,Info["affected"]))
		if(any(R.get("assembly") for R in Rows)):
			import proof_assembly
			Info["assemblies"] = proof_assembly.outline(Root,Rows,Info["affected"])
			Info["goals"] = list(dict.fromkeys([*Info.get("goals",[]),*(A["goal"] for A in Info["assemblies"])]))
		# Raw discovery candidates stay with the agent. Keep the researcher's own citations.
		Info["sources"] = {K:V for K,V in Info["sources"].items() if not (V.get("lead") and V["status"]=="lead")}
		Info["revisit"] = []
		if(Info["hasSurvey"] or Index.get("baseline")):
			Book = notes.survey(Root,Index,notes.claims(Root))
			if(Book):
				Info["revisit"] = [S["title"] for S in Book["sections"] if S["issues"]]
				if(Full):
					# Git shares section baselines, not machine-local snapshot archives.
					Book["history"] = [H for H in Book["history"] if re.fullmatch(r"[a-f0-9]{32}",H["key"])
						and notes.local(Root,notes.ARCHIVE+H["key"]+".json").is_file()]
					Data["survey"] = Book
	except (ValueError,OSError,TypeError,KeyError,AttributeError) as Error:
		Data.pop("research",None)
		Data["warnings"].append("研究综述或索引无法读取: "+str(Error))
	# Compilation metadata is local. Do not send full Lean types with the reading index.
	for Row in Rows:
		Row.get("check",{}).pop("piece",None)
	try:
		Lean = lean_step.brief(Root,Main=Data.get("research",{}).get("main",[]),Checked=Rows)
		Debt = []
		from collections import Counter
		Uses = Counter(K for R in Rows for K in R.get("needs",[]))
		for R in Rows:
			if(R["kind"] in ("result","method","counterexample","lemma") and R.get("check",{}).get("code") not in ("strict","external")):
				Debt.append(dict(id=R["id"],uses=Uses[R["id"]]))
		Lean["debt"] = sorted(Debt,key=lambda D:-D["uses"])
		Data["lean"] = Lean
	except (ValueError,OSError,TypeError,KeyError,AttributeError) as Error:
		Data["warnings"].append("无法读取核验进度: "+str(Error))


def introduction(Root, Files, Rows, Warnings):
	"""Only explicitly authored sections; never guess a goal from the first result."""
	Headings = {"研究目标":"goal","研究目的":"goal","research goal":"goal","goal":"goal",
		"数学背景":"background","研究背景":"background","background":"background","mathematical background":"background"}
	for Name in ("state/overview.md","README.md"):
		if(Name not in Files):
			continue
		try:
			Body = library.read(Root,Name)
		except (OSError,ValueError) as Error:
			Warnings.append("总览读取失败: "+str(Error))
			continue
		Sections = re.split(r"(?m)^#{1,2}[ \t]+([^\r\n]+)\r?$",Body)
		Text = {}
		for Title, Content in zip(Sections[1::2],Sections[2::2]):
			Key = Headings.get(Title.strip().casefold())
			if(Key and Content.strip()):
				Text.setdefault(Key,Content.strip())
		if("goal" in Text):
			# Reader selection belongs to the overview, not to a theorem or its seal.
			Focus = re.search(r"(?m)^<!-- focus: ([\w.-]{1,72}) -->\s*$", Sections[0])
			if(Focus and any(R["id"]==Focus[1] and R["kind"] not in ("handoff","withdrawn") for R in Rows)):
				Text["focus"] = Focus[1]
			return dict(path=Name,**Text)
		if(Name=="state/overview.md"):
			Warnings.append("state/overview.md 缺少“## 研究目标”正文")
	Question = next((R for R in Rows if R["id"]=="Q1" and R["kind"]=="question" and R["text"]),None)
	return dict(goal=Question["text"]) if Question else None


def snapshot(Root, Summary=False):
	Files, Errors = (library.priority(Root),[]) if Summary else library.inventory(Root)
	Warnings = []
	if(Errors):
		Warnings.append(f"有 {len(Errors)} 处路径无法读取: {Errors[0]}")
	Title = Root.name
	try:
		if("README.md" in Files):
			with library.checked(Root,"README.md").open(encoding="utf-8-sig") as Stream:
				Title = Stream.readline(300).strip().lstrip("# ") or Title
	except (OSError,ValueError) as Error:
		Warnings.append(str(Error))
	Report = dict(revision=0, entries=[])
	try:
		Report = harness.history(Root,50)
		while(Report.get("before")):
			Batch = harness.history(Root,50,Report["before"])
			Report["entries"].extend(Batch["entries"])
			Report["before"] = Batch["before"]
		if(Report["entries"]):
			Paths = harness.ledger(Root)
			for Entry in Report["entries"]:
				Row = harness.load_entry(Paths[Entry["note"]["id"]])
				Entry["bindings"] = {K:V["sha256"] for K,V in Row["inputs"].items()}
	except (OSError,AttributeError,ValueError,KeyError,TypeError) as Error:
		Warnings.append("交接记录不完整, 请复查 state/handoffs: "+str(Error))
	Mode, Rows = claims.collect(Root, Files, Report, Warnings)
	Related = {} if Summary else library.reading_links(Root, Files, Rows, Warnings)
	return dict(title=Title, intro=introduction(Root,Files,Rows,Warnings), mode=Mode, modules=modules.enabled(Root), claims=Rows,
		reading=claims.reading_index(Rows), entries=Report["entries"], revision=Report["revision"],
		files=list(library.documents(Files,Rows,Related)), inventoryErrors=Errors,
		warnings=Warnings, git=(Root / ".git").exists())


def catalogue(Root):
	"""Directory metadata only. The current proof and review state always come from a fresh snapshot."""
	Files, Errors = library.inventory(Root)
	Warnings = []
	_, Rows = claims.collect(Root,Files,dict(entries=[]),Warnings,Catalogue=True)
	Related = library.reading_links(Root,Files,Rows,Warnings)
	return dict(files=list(library.documents(Files,Rows,Related)), inventoryErrors=Errors, warnings=Warnings)


def dispatch(Request, Cache):
	if(Request["op"] in ("snapshot","catalogue","search","board-versions","board-reuse")):
		with modules.snapshot():
			return handle(Request,Cache)
	return handle(Request,Cache)


def handle(Request, Cache):
	Op = Request["op"]
	if(Op=="app-update"):
		import desktop_release
		return desktop_release.latest(Request.get("confirm") is True)
	Root = Path(Request["root"])
	if(not Root.is_absolute() or not Root.is_dir()):
		raise ValueError("项目位置不可访问. 请选择本地文件夹.")
	if(Op=="route-origin"):
		return versions.proposal_origin(Root,Request["claim"])
	if(Op=="route-update"):
		import research_routes
		return research_routes.connect(Root,Request["map"])
	if(Op=="assembly-prepare"):
		import proof_assembly
		harness.require_text(Request["version"],"version",64)
		return proof_assembly.prepare(Root,Request["claim"],Request["version"])
	if(Op.startswith("board-")):
		import github_board
		return github_board.dispatch(Root,Request,Cache)
	if(Op.startswith("review-")):
		import collab
		return collab.dispatch(Root,Request,Cache)
	if(Op == "init"):
		Title = start_project.one_line(Request["title"])
		Question = start_project.one_line(Request["question"])
		Background = Request.get("background","").strip()
		Root = start_project.start_project(Root, start_project.opening_files(Title, Question, "zh",Background=Background))
	if(Op in ("init","snapshot")):
		Reviews = Request.get("reviews") is True
		Summary = Request.get("summary") is True
		Data = snapshot(Root,Summary)
		research(Root,Data,Request.get("survey") is True)
		Lean = Data.get("lean",{})
		if(Lean.get("desk_now") and not Lean.get("review_return")):
			try:
				import agent_review
				Note = agent_review.current_return(Root,Lean["desk_now"]["focus"],Cache)
				if(Note):
					Lean["review_return"] = Note
			except (OSError,ValueError,KeyError,TypeError,AttributeError) as Error:
				Data["warnings"].append("无法读取本机退回意见: "+str(Error))
		if(Reviews):
			import review_batch
			Data["reviews"] = review_batch.read(Root,Data,Summary)
		del Data["entries"]
		return Data
	if(Op=="catalogue"):
		return catalogue(Root)
	if(Op in ("writing-check","writing-select","writing-import","writing-update")):
		import writing
		return writing.dispatch(Cache,Request)
	if(Op=="toolkit"):
		import writing_standard
		Base = Path(__file__).resolve().parents[1]
		Skills = []
		for Name in ("math-research-workflow","manage-math-research-program","lean-verify","rigorous-open-math-research"):
			Plugin = Base/"plugins"/Name
			Meta = json.loads((Plugin/".codex-plugin/plugin.json").read_text(encoding="utf-8"))
			File = (Plugin/"skills"/Name/"SKILL.md").resolve(strict=True)
			Skills.append(dict(id=Name,version=Meta["version"],file=str(File)))
		return dict(folder=str(Base/"plugins"),cli=str(Base/"mathdesk.cmd"),skills=Skills,writing=writing_standard.preview(Cache))
	if(Op=="standards"):
		# One fixed, bundled text shared with the agent; never load project instructions.
		return dict(text=(start_project.REFERENCES/"research-standards.md").read_text(encoding="utf-8"))
	if(Op=="publication"):
		import publication
		return publication.inspect(Root)
	if(Op=="survey-history"):
		import research_notes
		return research_notes.archive(Root,Request["key"])
	if(Op=="source-url"):
		import os
		from urllib.parse import urlsplit
		Url = Request["url"]
		Parts = urlsplit(Url)
		if(not re.fullmatch(r'https?://[^\s"<>\\]+',Url) or not Parts.hostname or Parts.username is not None
			or Parts.password is not None or any(ord(C)<32 for C in Url)):
			raise ValueError("只支持 HTTP(S) 文献地址")
		os.startfile(Url)
		return True
	if(Op=="guide"):
		return start_project.hints("zh")
	if(Op=="read"):
		Name = Request["path"]
		Pathname = library.checked(Root, Name)
		Info = Pathname.stat()
		Body = library.read(Root, Name, Expected=Request.get("proofDigest"))
		if("proofLine" in Request):
			Line = int(Request["proofLine"])
			if(Line<1 or Line>1+Body.count("\n")):
				raise ValueError("证明定位超出原文范围")
			Offset = 0
			for _ in range(Line-1):
				Offset = Body.index("\n",Offset)+1
			return dict(path=Name, text=Body[Offset:Offset+64000], total=len(Body), offset=Offset, stamp=str(Info.st_mtime_ns))
		Offset = int(Request.get("offset",0))
		return dict(path=Name, text=Body[Offset:Offset+64000], total=len(Body), stamp=str(Info.st_mtime_ns))
	if(Op=="reveal"):
		return library.reveal(Root,Request["path"])
	if(Op=="search"):
		Offset = max(0,int(Request.get("offset",0)))
		Hits = []
		Query = harness.require_text(Request["query"],"关键词",180).strip().casefold()
		if((Root/"state/claims.json").is_file() or modules.enabled(Root)):
			Project = snapshot(Root,Summary=True)
			Hits = [dict(path="@"+R["id"],title=Project["reading"][R["id"]]["title"],
				snippet=R["text"][:128],line=0) for R in Project["claims"]
				if R["kind"]!="handoff" and Query in (R["title"]+" "+R["text"]).casefold()]
		Page = Hits[Offset:Offset+50]
		Results = library.search(Root,Cache,Request["query"],max(0,Offset-len(Hits)),50-len(Page))
		Results["results"] = Page+Results["results"]
		Results["more"] |= len(Hits)>Offset+50
		return Results
	if(Op=="annotate"):
		Name = Request["path"]
		Body = harness.require_text(Request["text"],"批注",8000)
		if(str(library.checked(Root, Name).stat().st_mtime_ns) != Request["stamp"]):
			raise ValueError("原文已经变化. 请保留批注并对照新版, 再决定是否写入.")
		Today = datetime.now().astimezone().isoformat(timespec="seconds")
		Dest = "notes/annotations/"+uuid.uuid4().hex[:12]+".md"
		Item = harness.local(Root, Dest)
		Item.parent.mkdir(exist_ok=True,parents=True)
		with Item.open("x",encoding="utf-8",newline="\n") as Out:
			Out.write(f"# 批注 · {Name}\n\n{Today} · 原文时间戳 {Request['stamp']}\n\n{Body.strip()}\n")
		return Dest
	if(Op=="record"):
		return harness.record(Root, Request["note"])
	if(Op=="register"):
		return claims.register(Root,Request)
	if(Op=="history"):
		return versions.history(Root)
	if(Op=="diff"):
		return versions.difference(Root,Request["path"],Request["revision"])
	if(Op=="commit"):
		return versions.save(Root,Request["paths"],Request["message"],Request["base"])
	if(Op=="export"):
		Current = snapshot(Root,Summary=True)
		Row = next((R for R in Current["claims"] if R["id"]==Request["id"]), None)
		if(not Row or [R for R in Current["claims"] if R["id"] in Row["closure"]] != Request["selection"]):
			raise ValueError("所选条目或依赖已有变化, 先刷新并对照")
		return claims.export(Root, Current, Request["id"], Request["output"])
	raise ValueError("未知操作")


if __name__ == "__main__":
	try:
		Reply = dispatch(json.loads(sys.stdin.buffer.read()),Path(sys.argv[1]))
	except Exception as Error:
		Reply = dict(error=str(Error))
	sys.stdout.buffer.write(json.dumps(Reply,ensure_ascii=False).encode("utf-8"))
