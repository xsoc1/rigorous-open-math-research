"""Resolve a selected draft's actual declared dependency closure, never sign off."""
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote
import zipfile
import uuid
import result_record as results
from result_record import ROLES, artifact, links, unit

import library
import public_delivery
import verification_note
import review_evidence as provenance
import math_harness as harness
import research_state
import project_modules as modules


def explicit(Root):
	Data = results.catalog(Root)
	return results.records(Data,lambda Name:library.checked(Root,Name))


def readable(Root, Cache, Warnings, Failure):
	"""Only the displayed claims are filtered. Valid source disputes still apply project-wide."""
	import research_routes
	Skipped = []
	Files = modules.files(Root,Skipped=Skipped)
	Ledgers = {modules.MARKER:Files[modules.MARKER]}
	Base = results.catalog(Root,Files={})
	Entries = [("state/claims.json",R) for R in Base["claims"]]
	_,Question = modules.unpack(Ledgers)
	if(Question and not any(isinstance(R,dict) and R.get("id")=="Q1" for _,R in Entries)):
		Entries.append((modules.MARKER,Question))
	for Name,Raw in Files.items():
		if(Name==modules.MARKER):
			continue
		try:
			Entries.append((Name,modules.entry(Name,Raw)))
			Ledgers[Name] = Raw
		except (ValueError,TypeError,RecursionError) as Error:
			Skipped.append(str(Error))
	Index,Names = {},{}
	from collections import Counter
	Counts = Counter(str(R.get("id","")).casefold() for _,R in Entries if isinstance(R,dict))
	def check(Name):
		return library.checked(Root,Name)
	for Name,Record in Entries:
		try:
			Row = results.parse_record(Record,check)
			Key = Row["id"]
			if(Counts[Key.casefold()]!=1):
				raise ValueError("编号冲突："+Key)
			Names[Key] = Name
			Index[Key] = Row
		except (OSError,ValueError,TypeError,KeyError,AttributeError) as Error:
			Skipped.append(Name+" · "+str(Error))
	# Cross-layout links must resolve too. A missing proof premise stays visible as
	# an issue and invalidates its consumers in resolve(), never as an approved edge.
	while True:
		Broken = []
		for Key,Row in Index.items():
			try:
				results.links(Row.get("links",[]),Index,Key)
				if("route" in Row):
					research_routes.bind([dict(Row)],Index)
			except (ValueError,TypeError,KeyError,AttributeError) as Error:
				Skipped.append(Names[Key]+" · "+str(Error))
				Broken.append(Key)
		if(not Broken):
			break
		for Key in Broken:
			del Index[Key]
	if(not Skipped):
		raise Failure
	Base["claims"] = [R for _,R in Entries if isinstance(R,dict) and isinstance(R.get("id"),str) and R["id"] in Index]
	Cache[Root] = Ledgers
	Warnings.append(f"有 {len(Skipped)} 条登记无法读取，其余内容仅供查阅。请先修正："+"；".join(Skipped[:3]))
	return results.records(Base,check)


def register(Root, Request):
	"""Add a draft declaration with version-bound materials. Never alter existing rows."""
	Target = library.checked(Root, "state/claims.json")
	Key = Request.get("id","").strip()
	Modular = Request.get("module") is True
	if(Modular and not Key):
		Owners = {M[1] for F in Request["files"] if F["role"]=="proof" and F["path"].endswith("/proof.md")
			and (M:=modules.CLAIM.fullmatch(F["path"].removesuffix("proof.md")+"claim.json"))}
		if(len(Owners)>1):
			raise ValueError("每项成果只登记一个目录中的主证明")
		Key = next(iter(Owners),"")
	Key = Key or "p-"+uuid.uuid4().hex[:12]
	if(not re.fullmatch(r"[\w.-]{1,72}", Key)):
		raise ValueError("编号只能包含字母、数字、汉字或 . - _")
	results.require_relations(dict(Request,id=Key))
	Row = dict(id=Key,title=harness.require_text(Request["title"],"标题",140),
		text=harness.require_text(Request["text"],"结论",12000),kind=Request["kind"],files=[])
	if(Row["kind"] not in ("question","lemma","result","counterexample","method","open")):
		raise ValueError("未知条目类型")
	if("interface" in Request):
		import claim_changes
		Row["interface"] = claim_changes.interface(dict(Row,interface=Request["interface"]))
	for Field in ("gap","next","purpose"):
		if(Request.get(Field)):
			Row[Field] = harness.require_text(Request[Field],Field,2000)
	with research_state.writer_lock(harness.local(Root,".research-state/claims.lock")):
		Exists = Target.is_file()
		if((str(Target.stat().st_mtime_ns) if Exists else "") != Request["base"]):
			raise ValueError("其他人已修改清单, 请先刷新并核对")
		Old = Target.read_bytes() if Exists else None
		Data = json.loads(Old) if Old else dict(schema="mathdesk/claims-v1",claims=[])
		Files = modules.files(Root)
		All = results.catalog(Root,Data,Files)
		Keys = {N["id"] for N in results.records(All)}
		modules.require_new_key(Root,Key,Keys,Files,Modular)
		if(Modular):
			Name = modules.RESULTS+Key+"/claim.json"
			if(not Files or not modules.CLAIM.fullmatch(Name)):
				raise ValueError("请核对项目布局和成果编号")
			Target = library.checked(Root,Name)
			if(Target.exists()):
				raise ValueError("编号已存在，请换用新编号")
			Old = None
		Problems = library.checked(Root,"problems/README.md")
		if(Problems.is_file() and any(N["id"]==Key for N in problem_table(Root))):
			raise ValueError("编号已存在, 请换用新编号")
		Needs = Request["needs"]
		if(not isinstance(Needs,list) or not set(Needs)<=Keys):
			raise ValueError("只能选择已登记的前提")
		Row["needs"] = Needs
		Row["links"] = links(Request.get("links",[]),Keys,Key)
		if(Request.get("conditions")):
			Goals = [L["id"] for L in Row["links"] if L["type"]=="question"]
			if(len(Goals)!=1 or Row["kind"] not in ("result","lemma","method")):
				raise ValueError("条件命题请选择一个所属问题")
			Row["route"] = results.template(Root,Key,Goals[0],Request["conditions"],Needs)["route"]
			Row["route"]["test"] = harness.require_text(Request.get("test",""),"下一步检验",1000)
		for Ref in Request["files"]:
			Name, Role = Ref["path"],Ref["role"]
			Item = library.checked(Root,Name)
			if(Item==Target):
				raise ValueError("不能将待写入的登记文件用作原件："+Name)
			if(Role not in ROLES or not Item.is_file() or not 0<Item.stat().st_size<=8_000_000):
				raise ValueError("请选择可读的非空原件")
			if(str(Item.stat().st_mtime_ns)!=Ref["stamp"]):
				raise ValueError("原件已经变化, 请重新核对: "+Name)
			Row["files"].append(dict(path=Name,role=Role,locator=str(Ref.get("locator","")),sha256=research_state.file_hash(Item)))
		if(not Row["files"]):
			raise ValueError("至少绑定一份原件")
		if(Request.get("draft") or Request.get("preview")):
			import result_form
			if(Request.get("write_note") is not None):
				Row["write_note"] = Request["write_note"]
			return result_form.checkpoint(Root,Row,Save=Request.get("draft") is True,Discover=False)
		with verification_note.author_note(Root,Row,Request.get("write_note")):
			verification_note.prepare(Root,Row,library.checked)
			Index = {R["id"]:R for R in All["claims"]}
			results.bind(Row,Index,Root)
			if(Row["kind"] in verification_note.DELIVERABLE):
				import result_form
				result_form.check_basis(Root,Row,Index,Request.get("basis"))
				if("route" in Row or Needs or any(verification_note.identifies(F) for F in Row["files"])):
					for Item in results.checked_rows(Root,dict(All,claims=[*All["claims"],Row]),Key):
						if(Problems:=Item["check"].get("missingData")):
							raise ValueError(verification_note.gap_message(Item["id"],Problems[0]))
						for F in Item["files"]:
							if(F["state"]!="same"):
								raise ValueError(Item["id"]+" · 请核对原件："+F["path"])
			Data["claims"].append(Row)
			Body = research_state.json_bytes(Row if Modular else Data)
			if(len(Body)>1_000_000):
				raise ValueError("清单已到大小上限")
			research_state.atomic_write(Target,Body,research_state.NEW_FILE if Old is None else Old)
	return Key


def map_keys(Label, Rows):
	"""Resolve named nodes or compact lists such as R8–12,15 against the drawn graph."""
	Prefix = ""
	for Token in re.split(r"[、,，]\s*", Label):
		Span = re.fullmatch(r"([a-zA-Z]*)(\d{1,6})(?:[–-](\d{1,6}))?", Token)
		if(not Span):
			if(Token in Rows):
				yield Token
			continue
		Prefix = Span[1] or Prefix
		Start, End = int(Span[2]), int(Span[3] or Span[2])
		for Key in Rows:
			Number = Key[len(Prefix):]
			if(Key.startswith(Prefix) and re.fullmatch(r"\d{1,6}",Number) and Start<=int(Number)<=End):
				yield Key


def map_evidence(Root, Text, Rows):
	"""Show a map's own references and limitations, not a new proof declaration."""
	Header = False
	Link = re.compile(r"\[([^]]+)\]\(([^)]+)\)")
	for Line in Text.splitlines():
		if(not Line.startswith("|")):
			Header = False
			continue
		Cells = [C.strip() for C in re.split(r"(?<!\\)\|",Line.strip("|"))]
		if(Cells[0]=="节点"):
			Header = True
			continue
		if(not Header or len(Cells)!=3):
			continue
		Label, Evidence, Limit = Cells
		Groups = [(M[1],[M]) for M in Link.finditer(Label)]
		for Name, Links in Groups or [(Label,list(Link.finditer(Evidence)))]:
			Keys = list(map_keys(Name, Rows))
			if(not Keys):
				continue
			Refs = {}
			for Match in Links:
				Pathname = unquote(Match[2].split("#")[0])
				try:
					library.checked(Root, Pathname)
				except (OSError,ValueError):
					continue
				Role = "source" if Pathname.startswith("literature/") else "note"
				Refs[Pathname] = artifact(Pathname,Role,Locator="原图 · "+Match[1])
			Title = Link.sub(r"\1",Label)
			for Key in Keys:
				Row = Rows[Key]
				Row["origin"] = "research_map.md"
				Row["text"] = f"**{Title}** · {Evidence}\n\n**适用边界** · {Limit}"
				Row["files"] = [*Refs.values(),artifact("research_map.md")]


def from_map(Root, Files):
	if("research_map.md" not in Files):
		return []
	Text = library.read(Root, "research_map.md")
	Rows = {}
	# The initializer's simple Mermaid subset only. Dotted paths are proposals, not evidence.
	for Block in re.findall(r"```mermaid\s*\n(.*?)```", Text, re.S):
		for Key, Label in re.findall(r'([\w.-]+)\["([^"\n]+)"\]',Block):
			Rows[Key] = unit(Key, Label.removeprefix(Key+" · "), Kind="map",
				files=[artifact("research_map.md")])
		for Line in Block.splitlines():
			Plain = re.sub(r'\["[^"\n]+"\]',"",Line)
			Keys = [K.strip() for K in Plain.split("-->")]
			for Parent, Child in zip(Keys,Keys[1:]):
				if(Parent in Rows and Child in Rows and Parent not in Rows[Child]["needs"]):
					Rows[Child]["needs"].append(Parent)
		if(Rows):
			break
	if("Q1" in Rows):
		Section = re.search(r"(?m)^## Q1\s*\n([^\n]+)",Text)
		if(Section):
			Rows["Q1"].update(text=Section[1],kind="question")
	if("S1" in Rows and "literature/survey.md" in Files):
		Rows["S1"]["files"] = [artifact("literature/survey.md","source")]
	map_evidence(Root, Text, Rows)
	return list(Rows.values())[:100]


def problem_table(Root):
	"""Use only explicit links in a numbered problem table; don't infer proof dependencies."""
	Page = "problems/README.md"
	Rows = {}
	Header = False
	for LineNo, Line in enumerate(library.read(Root,Page).splitlines(),1):
		if(not Line.startswith("|")):
			Header = False
			continue
		Cells = [C.strip() for C in re.split(r"(?<!\\)\|", Line.strip("|"))]
		if(Cells[0].lower() in ("编号","id","problem id")):
			Header = True
			continue
		Key = Cells[0]
		if(not Header or len(Cells)<3 or not re.fullmatch(r"[\w][\w.-]{0,71}",Key) or Key in Rows):
			continue
		Links = list(re.finditer(r"\[([^]]+)\]\(([^)]+)\)",Line))
		Items = {}
		for Link in Links:
			Url = unquote(Link[2].split("#")[0])
			if(not Url or ":" in Url or "\\" in Url or Url.startswith("/")):
				continue
			Name = posixpath.normpath(posixpath.join("problems",Url))
			try:
				library.checked(Root, Name)
			except ValueError:
				continue
			Items[Name] = artifact(Name,"note",Locator=Link[1])
		Items[Page] = artifact(Page,Locator="L"+str(LineNo))
		Title = Links[0][1] if Links else Cells[1]
		Rows[Key] = unit(Key, Title, " | ".join(Cells[2:]), "map", origin=Page, files=list(Items.values()))
	return list(Rows.values())


def collect(Root, Files, Report, Warnings, Catalogue=False, Recovery=None):
	Rows = []
	Mode = "legacy"
	try:
		Declared = "state/claims.json" in Files
		if(Declared or modules.enabled(Root)):
			try:
				Rows = explicit(Root)
			except (ValueError,KeyError,AttributeError,TypeError,OSError) as Failure:
				if(Recovery is None or not modules.enabled(Root)):
					raise
				Rows = readable(Root,Recovery,Warnings,Failure)
			# The opening question is a row even before any results. A bare marker isn't.
			if(Rows or Declared):
				Mode = "claims"
		if(Mode=="legacy" and "problems/README.md" not in Files):
			Rows = from_map(Root, Files)
		if("problems/README.md" in Files):
			Known = {R["id"] for R in Rows}
			Rows.extend(R for R in problem_table(Root) if R["id"] not in Known)
	except (ValueError,KeyError,AttributeError,TypeError,OSError) as Error:
		Warnings.append("清单读取失败, 以下仅供导航: "+str(Error))
	if(not Rows):
		for Name, Key, Title in [("literature/survey.md","S1","文献调研"),("problems/README.md","Q1","问题与缺口"),
			("research_map.md","M1","研究地图"),("formal/README.md","L1","形式化说明"),("state/RESUME.md","R1","接续记录")]:
			if(Name in Files):
				Rows.append(unit(Key, Title, Kind="map", files=[artifact(Name)]))
	if(not Rows and "README.md" in Files):
		Rows.append(unit("Q1","项目首页",Kind="map",files=[artifact("README.md")]))
	for Entry in Report["entries"]:
		N = Entry["note"]
		Rows.append(unit("交接:"+N["id"], N["topic"], N["finding"], "handoff",
			gap=N.get("gap",""), next=N["next"], local_only=Entry.get("local_only",False),
			files=[artifact(P,"note",S) for P,S in Entry["files"].items()]))
	Lookup = {R["id"]:R for R in Rows}
	if(not Catalogue):
		results.resolve(Root,Rows,library.checked)
		Warnings.extend(R["route_issue"] for R in Rows if R.get("route_issue"))
	# Previous standalone formal entries remain on disk. Never hide a referenced prerequisite.
	Used = {K for R in Rows for K in R["needs"]+[L["id"] for L in R.get("links",[])]}
	Used.update(R["id"] for R in Rows if R.get("links"))
	return Mode, [R for R in Rows if R["id"] in Used or R.get("aliasOf") not in Lookup]


def reading_index(Rows):
	"""Keep the machine records, including version-bound selections, untouched."""
	Names = {}
	for Row in Rows:
		Key, Title = Row["id"], Row["title"].strip()
		Title = re.sub(r"^"+re.escape(Key)+r"(?:\s*[·:：—|]\s*|\s+-\s+)(?=\S)", "", Title)
		if(not Title or Title==Key):
			Line = Row["text"].strip().partition("\n")[0]
			Title = Line[:100]+"…" if len(Line)>100 else (Line or "未命名条目")
		Names[Key] = Title
	for Key, Title in list(Names.items()):
		Source, Separator, Rest = Title.partition(" 的")
		if(Separator and Source!=Key and Source in Names and re.fullmatch(r"[A-Z]+\d+",Source)):
			Names[Key] = "“"+Names[Source]+"”的"+Rest

	def describe(Issue):
		Key, Space, Reason = Issue.partition(" ")
		if(Space and Key in Names):
			return "《"+Names[Key]+"》"+Reason.removeprefix("· ")
		if(Issue.startswith("循环依赖: ")):
			Key = Issue.removeprefix("循环依赖: ")
			return "循环依赖: "+Names.get(Key,Key)
		return Issue
	return {R["id"]:dict(title=Names[R["id"]],alerts=[describe(S) for S in R["issues"]]) for R in Rows}


def export(Root, Data, Key, Output):
	Target = Path(Output)
	if(Target.suffix.lower() != ".zip" or Target.resolve().is_relative_to(Root) or Target.exists()):
		raise ValueError("请选择项目外尚不存在的 ZIP 文件")
	Selected = next((R for R in Data["claims"] if R["id"]==Key), None)
	if(not Selected):
		raise ValueError("所选条目已经变化")
	Nodes = [dict(R) for R in Data["claims"] if R["id"] in Selected["closure"]]
	for R in Nodes:
		results.require_relations(R)
		if(R.get("local_only")):
			raise ValueError("本机交接仅供本地阅读，请另行整理可共享的研究稿")
		if(R["kind"]=="handoff" and R["id"].startswith("交接:")):
			# Historical tickets can also contain ignored paths whose files disappeared.
			Item = harness.ledger(Root)[R["id"].removeprefix("交接:")]
			Ticket = harness.load_entry(Item)
			public_delivery.require_shared(Root,[Item.relative_to(Root).as_posix(),*Ticket["inputs"],
				*(M["path"] for M in Ticket.get("materials",[]))])
	# A reverse reading link must not export a private neighbour's title or ID.
	Linked = {L["id"] for R in Nodes for L in R["context"]}
	Hidden = public_delivery.local_only(Root,public_delivery.records_for(Root,Linked)) if Linked else set()
	if(Hidden):
		Private = {M[1] for Name in Hidden if (M:=modules.CLAIM.fullmatch(Name))}
		for R in Nodes:
			R["context"] = [L for L in R["context"] if L["id"] not in Private]
			if("links" in R):
				R["links"] = [L for L in R["links"] if L["id"] not in Private]
	Index = Data["reading"]
	Report = ["# " + Index[Key]["title"], "研究稿, 未经正式验收. 只收录所选命题及其登记依赖.",
		*Index[Key]["alerts"]]
	Files = {}
	for Node in sorted(Nodes,key=lambda R:R["id"]!=Key):
		Relation = "原图上游: " if Data["mode"]=="legacy" else "直接前提: "
		Report.append("## "+("所选命题" if Node["id"]==Key else Index[Node["id"]]["title"]))
		if(Node.get("purpose")):
			Report.append("用途: "+Node["purpose"])
		if(Node["text"]):
			Report.append(Node["text"])
		Info = Node["check"]
		Report.append("解析: "+Info["analysis"]+" · Lean: "+Info["label"]+" "+Info.get("scope",""))
		Report.extend(provenance.appendix(Info))
		Report.extend(L["label"]+": "+Index[L["id"]]["title"] for L in Node["context"])
		if(Node["needs"]):
			Report.append(Relation+"、".join(Index[P]["title"] if P in Index else "未登记: "+P for P in Node["needs"]))
		for F in Node["files"]:
			Name = F["path"]
			if(F["role"] not in results.TECHNICAL and not library.technical(Name)):
				Report.append(f"{ROLES[F['role']]} · {Name} · {F['locator']} · {F['state']}")
			if(F["state"] in ("unbound","same")):
				if(public_delivery.private_path(Name)):
					raise ValueError("此材料仅保留在本机："+Name)
				Body = Files[Name] if Name in Files else library.checked(Root, Name).read_bytes()
				if("sha256" in F and research_state.digest(Body)!=F["sha256"]):
					raise ValueError("原件在导出期间已变化, 请刷新")
				if(Name in Files):
					continue
				if(sum(map(len,Files.values()))+len(Body)>50_000_000):
					raise ValueError("研究稿超过 50 MB, 请缩小选取范围")
				Files[Name] = Body
	if(not Files):
		raise ValueError("无可导出的原件, 请先补齐或重新交接")
	# Never reuse a prior 'same' verdict if the bound evidence changed during export.
	for Entry in Data["entries"]:
		if("交接:"+Entry["note"]["id"] not in Selected["closure"]):
			continue
		for Name in Entry["files"]:
			if(Name in Files):
				if(research_state.digest(Files[Name]) != Entry["bindings"][Name]):
					raise ValueError("交接原件已变动, 请刷新")
	public_delivery.require_shared(Root,[*Files,*public_delivery.records_for(Root,Selected["closure"])])
	with zipfile.ZipFile(Target, "x", compression=zipfile.ZIP_DEFLATED) as Zip:
		Zip.writestr("README.md", "\n\n".join(Report))
		Zip.writestr("claims.json",json.dumps(Nodes,ensure_ascii=False,indent=2))
		for Name, Body in Files.items():
			Zip.writestr("materials/"+Name, Body)
	return str(Target)
