"""Read-only research checks. Read the PR as data, never run its code or a theorem prover."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote

if __name__=="__main__":
	# In Actions this directory comes from the pinned base, never the candidate.
	sys.path.insert(0,str(Path(__file__).resolve().parent))
import claim_changes as delta
import project_modules as modules
import public_delivery as delivery
import reading_materials as reading
import research_notes as notes
import research_routes as routes
import research_state as state
import result_record as results
import review_evidence as evidence
import verification_note
import manuscript_checks

CLAIMS = "state/claims.json"
MATERIALS = "state/materials.json"
CHECKS = {"files":"交付材料","links":"前提与引文","lean":"Lean 源码登记（不编译）","review":"核验说明",
	"impact":"下游兼容性","survey":"综述与链接","public":"公开范围"}
ERRORS = (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,RecursionError)


def git(Root, *Args, Input=None):
	Env = {K:V for K,V in os.environ.items() if not K.upper().startswith("GIT_")}
	Env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1")
	Run = subprocess.run(["git","--no-replace-objects","-c","core.fsmonitor=false","-c","core.longpaths=true",*Args],
		cwd=Root,env=Env,capture_output=True,input=Input,timeout=30,**state.hidden_child_options())
	if(Run.returncode):
		raise ValueError("无法读取本地 Git 版本，请核对基线和检出深度: "+Run.stderr.decode("utf8","replace")[:160])
	return Run.stdout


def original(Root, Rev):
	"""Only the previous index is needed, not an old checkout or its proof tree."""
	Raw = git(Root,"ls-tree","-rz",Rev,"--",CLAIMS,notes.INDEX,modules.MARKER,modules.RESULTS)
	Tree = {}
	for Entry in filter(None,Raw.split(b"\0")):
		Meta,Name = Entry.split(b"\t",1)
		Tree[Name.decode()] = Meta.decode().split()
	Names = [K for K in (CLAIMS,notes.INDEX) if K in Tree]+modules.tracked(Tree)
	if(not Names):
		return {},{G:{} for G in modules.GROUPS}
	Blobs = read_blobs(Root,Tree,Names)
	Old = json.loads(Blobs.pop(CLAIMS),object_pairs_hook=modules.unique) if CLAIMS in Blobs else dict(schema="mathdesk/claims-v1",claims=[])
	Data = json.loads(Blobs.pop(notes.INDEX),object_pairs_hook=modules.unique) if notes.INDEX in Blobs else {G:{} for G in modules.GROUPS}
	modules.registry(Data,modules.unpack(Blobs))
	return {R["id"]:R for R in results.records(results.catalog(None,Old,Blobs))},Data


def read_blobs(Root, Tree, Names):
	"""Bounded batch of ordinary files from one immutable Git tree."""
	if(not Names):
		return {}
	if(any(Tree[N][0] not in ("100644","100755") for N in Names)):
		raise ValueError("基线索引不是普通文件")
	Objects = b"".join(Tree[K][2].encode()+b"\n" for K in Names)
	Meta = git(Root,"cat-file","--batch-check",Input=Objects).splitlines()
	if(sum(int(Line.split()[2]) for Line in Meta)>32_000_000):
		raise ValueError("基线索引过大，请分批检查")
	from io import BytesIO
	Stream = BytesIO(git(Root,"cat-file","--batch",Input=Objects))
	Blobs = {}
	for K in Names:
		Oid,Kind,Size = Stream.readline().decode().split()
		if(Kind!="blob" or Oid!=Tree[K][2]):
			raise ValueError("基线索引已变")
		Blobs[K] = Stream.read(int(Size))
		Stream.read(1)
	return Blobs


def location(Row):
	F = next((F for F in Row["files"] if F["role"]=="proof"),{})
	return F.get("path",""),F.get("locator","")


def document_links(Text, Name, Advice=None):
	"""Yield source line, original destination and project-relative file or reading key."""
	from posixpath import normpath, dirname, join
	from urllib.parse import unquote, urlsplit
	for I,Dest in manuscript_checks.destinations(Text,Advice):
		Anchor = notes.LINK.fullmatch("]("+Dest+")")
		if(Anchor):
			yield I,Dest,Anchor.groups()
			continue
		try:
			Url = urlsplit(Dest)
			if(not Url.path or Url.scheme or Url.netloc or Url.path.startswith("/")):
				continue
			Target = normpath(join(dirname(Name),unquote(Url.path)))
		except ValueError:
			Target = None
		yield I,Dest,Target


def local_links(Root, Names, Identifiers, Advice=None):
	for Name in sorted(Names):
		if(not Name.lower().endswith(manuscript_checks.MARKDOWN) or Name.startswith((".github/","research/work/"))):
			continue
		P = reading.local(Root,Name)
		if(not P.is_file()):
			continue
		if(P.stat().st_size>8_000_000):
			yield Name,"L1","文件超过 8 MB，无法核对引用"
			continue
		Warnings = []
		for I,Dest,Ref in document_links(P.read_text(encoding="utf-8-sig"),Name,Warnings):
			if(isinstance(Ref,tuple)):
				if(Ref[1] in Identifiers[Ref[0]]):
					continue
			elif(Ref is not None):
				try:
					if(Ref=="." or (Ref!=".." and not Ref.startswith("../") and reading.local(Root,Ref).exists())):
						continue
				except (ValueError,OSError):
					pass
			yield Name,"L"+str(I),Dest
		if(Advice is not None):
			Advice.extend((Name,N,Msg) for N,Msg in Warnings)


def claim_path(Root, Key):
	Legacy = state.read_optional(reading.local(Root,CLAIMS)) if Key=="Q1" else None
	return modules.claim_path(Key,modules.files(Root),Legacy)


def changed_paths(Root, Rev):
	Names = git(Root,"diff","--no-ext-diff","--no-textconv","--no-renames","--name-only","-z",Rev,"--")
	Paths = set(filter(None,Names.decode().split("\0")))
	Paths.update(delivery.git_paths(Root,"ls-files","--others","--exclude-standard","-z"))
	return Paths


def original_pages(Root, Names, Base, Tree=None):
	if(Tree is None):
		Tree = {}
		for Name in Names:
			reading.local(Root,Name)
		for Line in git(Root,"--literal-pathspecs","ls-tree","-z",Base,"--",*Names).split(b"\0"):
			if(Line):
				Meta,Name = Line.split(b"\t",1)
				Tree[Name.decode()] = Meta.decode().split()
	return read_blobs(Root,Tree,[N for N in Names if N in Tree])


def question_changes(Root, Rows, Old, Base, *, Paths=None, Tree=None, Keys=None):
	"""Also protect pre-0.9.14 routes when a PR edits just the question file."""
	Used = {}
	for K,R in Rows.items():
		if(Keys is not None and K not in Keys):
			continue
		for Target,Role in routes.page_references(R).items():
			Files = routes.question_files(Old.get(Target,{}))
			if(Files and (Paths is None or any(F["path"] in Paths for F in Files))):
				Used.setdefault(Target,[]).append((K,Role))
	if(not Used):
		return
	Names = sorted({F["path"] for K in Used for F in routes.question_files(Old[K])})
	Blobs = original_pages(Root,Names,Base,Tree)
	for Target,Users in Used.items():
		Files = [F for F in routes.question_files(Old[Target]) if F["path"] in Blobs]
		if(not Files):
			continue
		Original = dict(Old[Target],files=Files)
		Local = dict(Rows[Target],files=[F for F in routes.question_files(Rows[Target]) if F["path"] in Blobs])
		try:
			if(routes.page_version(Root,Original,Blobs=Blobs)==routes.page_version(Root,Local)):
				continue
		except (OSError,ValueError):
			pass
		for K,Role in Users:
			yield K,f"{K} · 路线{Role} {Target} 的题面原文与主线不同，请保留原件或另立修订版"


def check(Root, Base=None):
	"""A worktree check locally, or an exact simulated merge in CI."""
	Root = Root.resolve()
	with modules.snapshot():
		return inspect(Root,Base)


def inspect(Root, Base):
	Check = {K:dict(label=T,state="skip",issues=[]) for K,T in CHECKS.items()}
	Report = dict(ok=True,base=None,checks=Check,changes=[],review=[],checked=[],downstream=[])
	def passed(*Groups):
		for G in Groups:
			if(Check[G]["state"]=="skip"):
				Check[G]["state"] = "pass"
	def note(Group, Why, Row=None, Name="", Loc="", Warn=False):
		if(Row and not Name):
			Name,Loc = location(Row)
		if(not Warn or Check[Group]["state"]!="fail"):
			Check[Group]["state"] = "warn" if Warn else "fail"
		if(not Warn):
			Report["ok"] = False
		Problem = dict(reason=str(Why)[:500],path=Name,locator=Loc)
		if(Row):
			Problem.update(id=Row["id"],title=Row["title"])
		if(Problem not in Check[Group]["issues"]):
			Check[Group]["issues"].append(Problem)
	try:
		Old,Before,Paths = {},{G:{} for G in modules.GROUPS},set()
		if(Base):
			if(not (Root/".git").exists()):
				raise ValueError("请在项目的 Git 根目录核对版本")
			Rev = git(Root,"rev-parse","--verify","--end-of-options",Base+"^{commit}").decode().strip()
			Report["base"] = Rev
			Old,Before = original(Root,Rev)
			Paths = changed_paths(Root,Rev)
		if((Root/".git").exists()):
			Published = delivery.git_paths(Root,"ls-files","-z")
			if(not Base):
				Paths = Published.copy()
			if(Base):
				Published.intersection_update(Paths)
			passed("public")
			for N in sorted(Published):
				if(delivery.private_path(N) and reading.local(Root,N).exists()):
					note("public","只应保留在本地，不能作为公开交付",Name=N)
		Catalog = results.catalog(Root)
		try:
			Rows = {R["id"]:R for R in results.records(Catalog,lambda N:reading.local(Root,N))}
		except ValueError:
			for Group,Key,Reason in delta.broken_catalog(Old,Catalog):
				if(Group=="impact"):
					note(Group,Reason,Old[Key])
				else:
					note(Group,Reason,Name=claim_path(Root,Key),Loc="L1")
			raise
		Data = notes.load(Root)[1]
		Keys = reading.targets(Root)
		for Attr in ("main","frontier"):
			notes.ids(Data[Attr],Keys)
		Fresh = {G:{} for G in modules.GROUPS}
		for Group in modules.GROUPS:
			for K,Item in Data[Group].items():
				Changed = Item.get("path") in Paths or Item!=Before[Group].get(K)
				notes.validate(Root,Group,Item,Keys,CheckFiles=not Base or Changed)
				if(Base and Changed):
					Fresh[Group][K] = Item
		notes.require_shared(Root,Fresh)
		Sources = delta.source_changes(Before["sources"],Data["sources"],Paths)
		Lean = delta.lean_changes(Rows,Paths,Root=Root) if Base else set()
		Changes = delta.compare(Old,Rows,Paths,Sources,Lean=Lean)
		Report["changes"] = [C for C in Changes if C["changed"]]
		Report["review"] = [C["id"] for C in Report["changes"] if C["eligible"]]
		Report["downstream"] = [C["id"] for C in Report["changes"] if C["causes"]]
		Touched = {C["id"] for C in Report["changes"]}
		passed("files","links","impact")
		if(modules.enabled(Root)):
			for N in sorted(Paths):
				if(N.startswith(modules.RESULTS) and N.endswith("/proof.md") and N.count("/")==3 and reading.local(Root,N).exists()):
					K = N.split("/")[2]
					if(not any(F["path"]==N and F["role"]=="proof" for F in Rows.get(K,{}).get("files",[]))):
						note("files","独立证明没有登记到同目录的命题",Name=N)
		# Unregistered additions to a legacy seal must not inherit its status.
		for N in sorted(results.unlisted_targets(Rows.values(),Paths)):
			if(reading.local(Root,N).is_file()):
				note("files","目标清单未登记，请核对后绑定为核验材料或保留在本机",Name=N)
		Identifiers = dict(claim=Keys,ref=Data["sources"],topic=Data["topics"],sym=Data["symbols"])
		Advice = []
		for N,Loc,Link in local_links(Root,Paths,Identifiers,Advice):
			note("links","引用失效: "+Link,Name=N,Loc=Loc)
		for N,Line,Message in Advice:
			note("links",Message,Name=N,Loc="L"+str(Line),Warn=True)
		Misplaced = {}
		Required,Invalid = delta.submissions(Old,Rows,Paths,Snapshot=not Base,RelationIssues=Misplaced)
		for K,Reason in delta.history_issues(Old,Rows,Required,Paths):
			note("impact",Reason,Rows.get(K) or Old[K])
		if(Base):
			for K,Reason in question_changes(Root,Rows,Old,Rev,Paths=Paths):
				note("impact",Reason,Rows[K])
		for K,R in Rows.items():
			if(Issue:=routes.page_issue(Root,R,Rows)):
				note("links",Issue,R)
			if(R.get("route_issue")):
				note("links",R["route_issue"],R,Warn=bool(Base and K not in Touched and Old.get(K,{}).get("route_issue")==R["route_issue"]))
			if(K in Invalid):
				note("links","别名必须指向同一项原稿，不能改变陈述、前提或原件",R)
			Needs = results.evidence_needs(R)
			if(len(set(Needs))!=len(Needs) or set(Needs)-Rows.keys()):
				note("links","直接前提或分项前提重复、缺失: "+", ".join(Needs),R)
		from graphlib import TopologicalSorter, CycleError
		try:
			TopologicalSorter({K:results.evidence_needs(R) for K,R in Rows.items()}).prepare()
		except CycleError as Error:
			note("links","循环依赖: "+" → ".join(Error.args[1]),Rows[Error.args[1][0]])
		Focus = [K for K in Rows if K in Touched and Rows[K]["kind"] in evidence.DELIVERABLE and not Rows[K].get("aliasOf")]
		Compared = results.checked_rows(Root,Catalog,Focus) if Focus else []
		# A correction or counterexample can point at an ambiguous old row without citing it as proof.
		Needed = {N for R in Compared if R["id"] in Required for N in R["closure"]}
		Messages = set()
		for Row in Compared:
			for P in Row["check"].get("missingData",[]):
				Messages.add(verification_note.gap_message(Row["id"],P))
				note("links",P["reason"],Row,Name=P["path"],Loc="L"+str(P["line"]))
		for K in sorted(Misplaced.keys() | {R["id"] for R in Compared}):
			Issue = results.relation_issue(Rows[K])
			if(Issue):
				Messages.add(Issue)
				note("links",Issue,Rows[K],Name=claim_path(Root,K),Loc="L1",Warn=K not in Misplaced and K not in Needed)
		for R in Compared:
			K = R["id"]
			Report["checked"].append(K)
			if(R["kind"] not in evidence.DELIVERABLE):
				note("links","直接前提不是已交付的命题，待证条件应显式写入定理",R)
				continue
			if(K in Required):
				passed("review")
				if(R.get("formal") or any(F["role"]=="lean" for F in R["files"])):
					passed("lean")
			Name,Loc = location(R)
			if(K in Required and (not R["title"].strip() or not R["text"].strip() or not Name or not Loc.strip())):
				note("files","请给出题名、完整陈述和证明原件位置",R)
			for F in R["files"]:
				if(F["state"]!="same" and (K in Required or F["state"]!="unbound")):
					note("files","原件缺失、未绑定或版本不符",R,F["path"],F["locator"])
			Info = R["check"]
			for Issue in R["issues"]:
				if(Issue in Messages):
					continue
				note("impact" if K in Report["downstream"] else "links",Issue,R)
			for Issue in Info["appendix"]["missing"]:
				note("links",Issue,R)
			Reported = verification_note.recorded(R)
			if(K in Required and Reported):
				Report.setdefault("registrations",[]).append(dict(id=K,title=R["title"],**Info["verification"]))
			if(K in Required and not Reported and not R.get("formal")):
				if(not any(verification_note.identifies(F) for F in R["files"])):
					note("review","请登记核验说明：核验状态、范围和 Lean 编译情况。没有 Lean 可写无源码。",R)
				elif(not R.get("binding")):
					note("review","已有核验说明，请先绑定该版原件",R)
				elif(not R["issues"] and not Info["appendix"]["missing"] and Name and Loc.strip()):
					note("review","核验说明与当前版本不匹配，请检查原件和登记状态",R)
			if(R.get("formal") and not (K not in Required and Info["code"]=="partial") and
				(Info["code"] not in ("strict","external") or not R.get("binding"))):
				note("lean","所引用的原核验记录与本版不符："+Info["label"],R)
			if("route" in R and not Info.get("routeReviewed")):
				note("review","归约与本版目标、条件的对应关系尚未独审, 保留为拟议路线",R,Warn=True)
			if("challenges" in R and not Info.get("challengesReviewed")):
				note("review","反例与本版原陈述的对应关系尚未独审, 仅作线索",R,Warn=True)
			if(K in Required and Info["tier"]=="lean"):
				Receipt = next(F for F in R["files"] if F["role"]=="build" and F["path"].endswith("LEAN.json"))
				Reviewers = json.loads(reading.local(Root,Receipt["path"]).read_bytes())["reviewers"]
				Authors = {A.casefold().removeprefix("external:") for A in R.get("author_ids",[])}
				if(not Authors or any(not evidence.independent(R,A) or A.casefold().removeprefix("external:") in Authors for A in Reviewers)):
					note("review","缺少作者记录或审阅人与作者重合",R)
				if(len(Info["appendix"]["reports"])<2):
					note("review","旧版独立复核记录不完整",R)
			if(K in Old and K in Report["downstream"] and Info["code"] in ("strict","external")):
				note("impact","受本次变更影响，请核对新前提是否足够",R,Warn=True)
		for K in sorted(Touched & Rows.keys()):
			R = Rows[K]
			if(R["kind"]=="withdrawn"):
				note("impact","撤回范围与下游替换仍须审阅人确认",R,Warn=True)
		Items = reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")
		Reading = list(reading.affected(Items,Keys,Paths,Touched if Base else Keys))
		if(Base):
			for N in sorted(delivery.local_only(Root,Reading)):
				note("public","共享清单引用了本机材料，请改用本机关联："+N,Name=N)
		for N in Reading:
			try:
				reading.check_file(Root,N)
			except (OSError,ValueError) as Error:
				note("files",Error,Name=N)
		Watch = {"claim-"+K for K in Touched}
		for Group,Prefix in (("sources","ref-"),("topics","topic-"),("symbols","sym-")):
			for K in Data[Group].keys()|Before[Group].keys():
				Part = Data[Group].get(K,{})
				if(Part!=Before[Group].get(K) or Part.get("path") in Paths):
					Watch.add(Prefix+K)
		Impact = {}
		Book = notes.survey(Root,Data,notes.claims(Root),Impact=Impact)
		if(Book):
			for Part in Book["sections"]:
				Page,Inputs = Impact[Part["title"]]
				Direct = Page in Paths or (Page==notes.PAPER and notes.INDEX in Paths) or Page[:-3]+".sync.json" in Paths
				if(Base and not Direct and not Watch.intersection(Inputs)):
					continue
				passed("survey")
				for Issue in Part["issues"]:
					note("survey",Part["title"]+" · "+Issue,Name=Page,Loc=Part["title"])
		elif(notes.PAPER in Paths and not reading.local(Root,notes.PAPER).exists()):
			note("survey","综述正文已移除",Name=notes.PAPER)
	except ERRORS as Error:
		note("files","无法核对: "+str(Error))
	return Report


def summarize(Report, Repo, Rev):
	"""A small human-readable job summary, with links pinned to the assessed tree."""
	def clean(Value):
		import html
		return re.sub(r"([\\|\[\]()~*_\x60!#])",r"\\\1",html.escape(" ".join(str(Value).split()))).replace("@","＠")
	def target(Name, Locator):
		M = re.match(r"L([1-9]\d*)",Locator or "")
		return "https://github.com/"+Repo+"/blob/"+Rev+"/"+quote(Name,safe="/")+("#L"+M[1] if M else "")
	Labels = {"skip":"无对应改动","fail":"需修改","pass":"通过","warn":"需判断"}
	Lines = ["## 数学交付核对","", "检查随稿说明、文件与引用。核验状态由作者登记，按需另行复审。","",
		"| 检查 | 结果 |","| --- | --- |"]
	for C in Report["checks"].values():
		Lines.append("| "+C["label"]+" | "+Labels[C["state"]]+" |")
	for C in Report["checks"].values():
		for I in C["issues"][:20]:
			Where = clean(I.get("title") or I["path"])
			if(I["path"]):
				Where = "["+Where+"]("+target(I["path"],I["locator"])+")"
			Lines.append("\n- "+C["label"]+" · "+Where+" "+clean(I["locator"])+"："+clean(I["reason"]))
		if(len(C["issues"])>20):
			Lines.append("\n仅列出前 20 项，共 "+str(len(C["issues"]))+" 项。")
	if(Report.get("registrations")):
		Lines += ["","### 随稿核验说明","","| 命题 | 作者登记 | 核验范围 | Lean 编译 |","| --- | --- | --- | --- |"]
		for Item in Report["registrations"][:60]:
			Link = "["+clean(Item["title"][:160])+"]("+target(Item["path"],"")+")"
			Lines.append("| "+Link+" | "+clean(Item["status"][:160])+" | "+clean(Item["scope"][:160])+" | "+clean(Item["compilation"])+" |")
	if(Report["changes"]):
		Lines += ["","### 本次改动与需复看的下游",""]
		for I in Report["changes"][:60]:
			Title = clean(I["title"][:160])
			if(I["proof"] and not I["removed"]):
				Title = "["+Title+"]("+target(I["proof"]["path"],I["proof"]["locator"])+")"
			Lines.append("- "+Title+" · "+("、".join(I["tags"]) or "复看依赖")+
				(" · 受 "+clean("、".join(I["causes"][:10]))+" 影响" if I["causes"] else ""))
	return "\n".join(Lines)+"\n"


def action():
	Root = Path("candidate").resolve()
	Env = os.environ
	Base,Head,Merge = (Env[K] for K in ("PR_BASE","PR_HEAD","GITHUB_SHA"))
	Actual = [git(Root,"rev-parse","--verify",Name).decode().strip() for Name in ("HEAD^1","HEAD^2","HEAD")]
	if(Actual!=[Base,Head,Merge] or git(Root,"status","--porcelain","-z","--untracked-files=all")):
		raise SystemExit("Unexpected merge revision or checkout state")
	Report = check(Root,Base)
	with Path(Env["GITHUB_STEP_SUMMARY"]).open("a",encoding="utf8") as Output:
		Output.write(summarize(Report,Env["GITHUB_REPOSITORY"],Merge))
	print("Base",Base,"candidate",Head,"inspected",len(Report["checked"]),"claims")
	for C in Report["checks"].values():
		for P in C["issues"][:12]:
			def escape(S, Property=False):
				Value = str(S).replace("%","%25").replace("\n","%0A").replace("\r","%0D")
				return Value.replace(",","%2C").replace(":","%3A") if Property else Value
			M = re.match(r"L([1-9]\d*)",P["locator"])
			Level = "warning" if C["state"]=="warn" else "error"
			print("::"+Level+" file="+escape(P["path"],True)+",line="+(M[1] if M else "1")+"::"+escape(C["label"]+" · "+P["reason"]))
	return 0 if Report["ok"] else 1


if __name__=="__main__":
	sys.exit(action())
