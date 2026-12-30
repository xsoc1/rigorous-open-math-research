"""Same original materials, dependency closure and evidence in the CLI and the reader."""

import re

import claims
import library
import math_harness as harness
import project_modules as modules


def research(Root, Data, Full, Cache=None):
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
		Lean = lean_step.brief(Root,Main=Data.get("research",{}).get("main",[]),Checked=Rows,Cache=Cache)
		Debt = []
		from collections import Counter
		Uses = Counter(K for R in Rows for K in R.get("needs",[]))
		for R in Rows:
			if(R["kind"] in ("result","method","counterexample","lemma") and R.get("check",{}).get("code") not in ("strict","external")
				and R["id"] not in Lean.get("corrections",{})):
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


def snapshot(Root, Summary=False, *, Recovery=None):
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
			Warnings.extend(harness.import_warnings(Report["entries"][0]))
			Paths = harness.ledger(Root)
			for Entry in Report["entries"]:
				Row = harness.load_entry(Paths[Entry["note"]["id"]])
				Entry["bindings"] = {K:V["sha256"] for K,V in Row["inputs"].items()}
	except (OSError,AttributeError,ValueError,KeyError,TypeError) as Error:
		Warnings.append("交接记录不完整, 请复查 state/handoffs: "+str(Error))
	Mode, Rows = claims.collect(Root, Files, Report, Warnings,Recovery=Recovery)
	if(Summary and Recovery is not None and Warnings):
		Files.update(library.priority(Root, {F["path"] for R in Rows for F in R["files"]}))
	Related = {} if Summary else library.reading_links(Root, Files, Rows, Warnings)
	return dict(title=Title, intro=introduction(Root,Files,Rows,Warnings), mode=Mode, modules=modules.enabled(Root), claims=Rows,
		reading=claims.reading_index(Rows), entries=Report["entries"], revision=Report["revision"],
		files=list(library.documents(Files,Rows,Related)), inventoryErrors=Errors,
		warnings=Warnings, git=(Root / ".git").exists())


def catalogue(Root):
	"""Directory metadata only. The current proof and review state always come from a fresh snapshot."""
	Files, Errors = library.inventory(Root,IncludeSources=True)
	Warnings = []
	with modules.snapshot() as Cache:
		_, Rows = claims.collect(Root,Files,dict(entries=[]),Warnings,Catalogue=True,Recovery=Cache)
		Related = library.reading_links(Root,Files,Rows,Warnings)
	return dict(files=list(library.documents(Files,Rows,Related)), inventoryErrors=Errors, warnings=Warnings)


def read(Root, Cache=None, *, Summary=False, Survey=False, Reviews=False):
	# A partially readable catalogue must not escape into a write, review or export.
	with modules.snapshot() as View:
		Data = snapshot(Root,Summary,Recovery=View)
		research(Root,Data,Survey,Cache)
	if(Reviews):
		import review_batch
		Data["reviews"] = review_batch.read(Root,Data,Summary)
	del Data["entries"]
	return Data
