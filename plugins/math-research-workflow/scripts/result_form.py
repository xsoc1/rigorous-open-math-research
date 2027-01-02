"""An optional, editable Markdown input for the ordinary result registration."""
from copy import deepcopy
from pathlib import Path
import json
import re

import manuscript_checks
from research_kernel import LINKS, reduction_key
import project_modules as modules
import research_state as state
import verification_note as verification
from reading_materials import local, private_state, reader_file, reader_path


LINK_FIELDS = {K:LINKS[K][0] for K in ("refutes","corrects","related","source","generalizes","specializes")}


def form(Root, Row):
	"""The author, not a filename or a run cache, supplies the verification outcome."""
	Path = reader_path(Root,Row["files"][0]["path"])
	Title = ""
	if(Path.is_file()):
		with Path.open(encoding="utf-8-sig") as F:
			Line = F.readline(4096)
			if(Line.startswith("# ")):
				Title = Line[2:].strip()
	Goal = next((L["id"] for L in Row["links"] if L["type"]=="question"),"")
	Conditions = Row.get("route",{}).get("conditions",[])
	Parts = ["# "+Title,"成果编号："+Row["id"],"所属问题："+Goal,"待证条件："+"、".join(Conditions),"直接前提："+"、".join(Row["needs"])]
	for Kind,Label in LINK_FIELDS.items():
		Ids = [L["id"] for L in Row["links"] if L["type"]==Kind]
		if(Ids):
			Parts.append(Label+"："+"、".join(Ids))
	Folder = local(Root,Path.parent.relative_to(Root).as_posix()+"/verification")
	Sources = [P.relative_to(Root).as_posix() for P in sorted(Folder.glob("*.lean")) if P.is_file()]
	Parts.append("Lean 源码："+(Sources[0] if len(Sources)==1 else ""))
	Parts.append("随稿数据：")
	Existing = any((Path.parent/N).is_file() for N in verification.FILENAMES)
	if(not Existing):
		Parts.extend(["核验状态：","Lean 编译："+("" if Sources else "无源码")])
	Parts.append("\n@@陈述")
	if(Conditions):
		Parts.append("\n@@检验")
	if(not Existing):
		Parts.append("\n@@范围")
	if(modules.enabled(Root) and local(Root,"docs/living-survey.md").is_file()):
		Parts.append("\n@@综述")
	return "\n".join(Parts)+"\n"


def parse(Root, Key, Text):
	import result_record
	Header, *Fields = re.split(r"(?m)^@@([^\r\n]+)\r?$",Text)
	Lines = Header.strip().splitlines()
	if(not Lines or not Lines[0].startswith("# ")):
		raise ValueError("请用 # 题名 开始 Markdown 登记表，或提供一条 JSON 登记")
	Meta,Sections,Sources = {},{},[]
	for Line in Lines[1:]:
		if(not Line.strip()):
			continue
		Name,Separator,Value = re.sub(r"[:：]","：",Line,count=1).partition("：")
		Name,Value = Name.strip(),Value.strip()
		if(Name in ("Lean 源码","随稿数据") and Separator):
			if(Value):
				File,_,Place = Value.partition("|")
				Role = "lean" if Name=="Lean 源码" else "data"
				Sources.append(dict(role=Role,path=File.strip(),locator=Place.strip() or "L1"))
		elif(Name in ("成果编号","所属问题","待证条件","直接前提","核验状态","Lean 编译",*LINK_FIELDS.values()) and Name not in Meta and Separator):
			Meta[Name] = Value
		else:
			raise ValueError("未知或重复的登记栏："+Name)
	if(Meta.get("成果编号")!=Key):
		raise ValueError("登记表的成果编号应为 "+Key+"，请核对表格与证明目录")
	for Label,Body in zip(Fields[::2],Fields[1::2]):
		Label = Label.strip()
		if(Label not in ("陈述","检验","范围","依据","综述") or Label in Sections):
			raise ValueError("未知或重复的段落：@@"+Label)
		Sections[Label] = Body.strip()
	def keys(Name):
		return re.findall(r"[^,，、\s]+",Meta.get(Name,""))
	Row = result_record.template(Root,Key,Meta.get("所属问题") or None,keys("待证条件"),keys("直接前提"))
	Row.update(title=Lines[0][2:].strip(),text=Sections.get("陈述",""))
	for Kind,Label in LINK_FIELDS.items():
		Row["links"].extend(dict(type=Kind,id=Other) for Other in keys(Label))
	if(keys(LINK_FIELDS["refutes"])):
		if("route" in Row):
			raise ValueError("请把反例与待证的条件归约分开登记")
		Row["kind"] = "counterexample"
	Folder = Row["files"][0]["path"].removesuffix("proof.md")
	for F in Sources:
		if(F["role"]=="data" and F["path"].startswith("verification/")):
			F["path"] = Folder+F["path"]
	if(len({F["path"] for F in Sources})!=len(Sources)):
		raise ValueError("请勿重复登记同一份随稿数据或源码")
	Proof,Note = Row["files"]
	Row["files"] = [Proof]+[F for F in Sources if F["role"]=="lean"]
	if("route" in Row):
		Row["route"]["test"] = Sections.get("检验","")
	elif(Sections.get("检验")):
		raise ValueError("请填写待证条件，或移除 @@检验")
	if("范围" in Sections or "依据" in Sections or "核验状态" in Meta or "Lean 编译" in Meta):
		Row["files"].append(Note)
		Row["write_note"] = dict(status=Meta.get("核验状态",""),scope=Sections.get("范围",""),
			build=Meta.get("Lean 编译",""),details=Sections.get("依据",""))
	Row["files"].extend(F for F in Sources if F["role"]=="data")
	if(Sections.get("综述")):
		Row["survey_text"] = Sections["综述"]
	return Row


def chapter(Root, Row, Text):
	"""Create one new, separately owned survey section; never edit another section."""
	import research_notes as notes
	if(not modules.enabled(Root) or not local(Root,notes.PAPER).is_file()):
		raise ValueError("本项目没有分节综述，请去掉 @@综述 并单独维护原综述")
	Name = modules.SURVEY+Row["id"]+".md"
	if(local(Root,Name).exists() or local(Root,Name[:-3]+".sync.json").exists()):
		raise ValueError("已有综述节，请另行核对："+Name)
	if(not isinstance(Text,str) or not Text.strip() or len(Row["title"].splitlines())!=1):
		raise ValueError("请填写一行题名和本节综述正文")
	Title = Row["title"]
	Ref = "](#claim-"+Row["id"]+")"
	Body = Text.strip()
	if(Ref not in manuscript_checks.prose(Body)):
		Body = "[原命题与证明"+Ref+"\n\n"+Body
	Page = "## "+Title+"\n\n"+Body+"\n"
	notes.split_chapter(Page,Name)
	return Name,Page.encode("utf-8")


def save_chapter(Root, Row, Text):
	import research_notes as notes
	Name,Raw = chapter(Root,Row,Text)
	Sync = Name[:-3]+".sync.json"
	with state.registration([(local(Root,Name),Raw,None)]), modules.snapshot():
		Writes = {}
		notes.survey(Root,notes.load(Root)[1],notes.claims(Root),[Row["title"]],Writes)
		if(set(Writes)!={Sync} or Writes[Sync][1] is not None):
			raise ValueError("无法单独同步综述节："+Name)
		state.atomic_write(local(Root,Sync),Writes[Sync][0],state.NEW_FILE)


def inspect(Name, Raw):
	if(not Name.lower().endswith((*manuscript_checks.MARKDOWN,".tex",".lean",".txt"))):
		return []
	try:
		Body = Raw.decode("utf-16" if Raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
	except UnicodeDecodeError:
		return []  # A text-only advisory does not change the original's eligibility.
	Warnings = []
	if(Name.lower().endswith(manuscript_checks.MARKDOWN)):
		manuscript_checks.prose(Body,Warnings)
	Lines = Body.splitlines()
	for N,Line in enumerate(Lines,1):
		if(Line.endswith((" ","\t"))):
			Warnings.append((N,"行尾有空白，提交前核对换行或 TeX 控制空格"))
	return [dict(path=Name,line=N,reason=Why,excerpt="\n".join(Lines[N-1:N+1])[:150])
		for N,Why in sorted(Warnings)[:20]]


def draft_basis(Root, Row, Index, Survey=None):
	"""Reading scope is private. It is not a new version of any cited proof."""
	import research_routes as routes
	References = routes.context_targets(Row)
	for Key,Role in References.items():
		# A proved endpoint is still a condition, not an extra proof premise.
		if(Index[Key].get("binding")):
			for F in Index[Key].get("files",[]):
				if(F["role"] not in ("proof","data","source") or not F.get("sha256")):
					continue
				Item = local(Root,F["path"])
				if(not Item.is_file() or Item.stat().st_size>8_000_000 or state.file_hash(Item)!=F["sha256"]):
					raise ValueError(f'{Role} {Key} 的原件已变化，请核对：{F["path"]}')
	Pages = {Key.split(":",1)[1]:V["page"] for Key,V in Row.get("relation_versions",{}).items() if "page" in V}
	Pages.update(Row.get("route_pages",{}))
	Scopes = {K:dict(role=Role,version=routes.endpoint_version(Index[K],Index),page=Pages.get(K))
		for K,Role in References.items()}
	Parents = {K:routes.endpoint_version(Index[K],Index) for K in Row.get("needs",[])}
	Basis = dict(references=Scopes,parents=Parents,content=Row["binding"]["content"],
		files={F["path"]:F["sha256"] for F in Row["files"]})
	if("route" in Row):
		Basis["route"] = reduction_key(Row["route"])
	if("relation_versions" in Row):
		Basis["relations"] = Row["relation_versions"]
	if(Survey is not None):
		Basis["section"] = state.digest(state.json_bytes([Row["title"],Survey]))
	return Basis


def draft_dir(Key):
	return ".research-state/result-drafts/"+Key+"/"


def check_basis(Root, Row, Index, Expected, Source=None, Survey=None):
	"""An automatic preview must not supersede the author's saved checkpoint."""
	Actual = draft_basis(Root,Row,Index,Survey)
	Dir = Root/draft_dir(Row["id"])
	if(Expected is not None):
		compare_basis(Expected,Actual,Index)
	# Only selecting an actual saved revision opts out of comparison with the
	# latest checkpoint. Arbitrary JSON and stdin use the same guard as Markdown.
	if(Source and Source!="-" and Path(Source).resolve().is_relative_to(Root/".research-state/result-drafts")):
		if(Expected is None or Path(Source).resolve().parent!=Dir):
			raise ValueError("旧草稿没有保存题面版本，请核对原件后用 --draft 重新预检")
		return
	Current = local(Root,draft_dir(Row["id"])+"current")
	if(not Current.is_file()):
		return
	if(Current.stat().st_size>1_000_000):
		raise ValueError("本地草稿记录过大，请重新预检")
	compare_basis(json.loads(Current.read_bytes()),Actual,Index,Editing=Source is None)


def compare_basis(Expected, Actual, Index, *, Editing=False):
	if(Expected==Actual):
		return
	if(not isinstance(Expected,dict) or not all(isinstance(Expected.get(K),dict) for K in ("references","parents","files"))):
		raise ValueError("草稿版本信息不完整，请重新预检")
	for Group,Label in (("references","题面"),("parents","直接前提"),("files","原件")):
		Old,New = Expected[Group],Actual[Group]
		# Adding an attachment in the editor is deliberate; a silent change
		# to an already selected file still needs a fresh explicit checkpoint.
		Keys = Old.keys() & New.keys() if Editing and Group=="files" else Old.keys() | New.keys()
		for Key in sorted(Keys):
			if(Old.get(Key)==New.get(Key)):
				continue
			Role = New.get(Key,{}).get("role","") if Group=="references" else ""
			Source = ""
			if(Role):
				import research_routes as routes
				Pages = routes.question_files(Index[Key])
				if(Pages):
					Source = " · "+Pages[0]["path"]
			raise ValueError(f"预检后{Label}已变化：{Role} {Key}{Source}。请对照原文，重新预检后再登记")
	if(Expected.get("relations")!=Actual.get("relations")):
		Old,New = Expected.get("relations",{}),Actual.get("relations",{})
		Key = next(K for K in sorted(Old.keys()|New.keys()) if Old.get(K)!=New.get(K))
		raise ValueError(f"预检所指的版本或关系不同：{Key}，请核对原文后重新预检")
	if(Expected.get("route")!=Actual.get("route")):
		raise ValueError("目标、条件、实例或检验问题与预检版本不同，请重新预检")
	if(Expected.get("section")!=Actual.get("section")):
		raise ValueError("随稿综述与预检版本不同，请核对正文并重新预检")
	if(not Editing and Expected.get("content")!=Actual["content"]):
		raise ValueError("登记内容与预检不同，请指定对应草稿文件或用 --draft 重新预检")


def checkpoint(Root, Record, *, Save=True, Discover=True):
	"""Snapshot only the author's selected files, before registration or sharing."""
	import result_record as results
	Row = deepcopy(Record)
	Row.pop("draft_basis",None)
	if(Row.get("kind")=="theorem"):
		Row["kind"] = "result"
	Key = Row["id"]
	if("binding" in Row or not modules.CLAIM.fullmatch(modules.RESULTS+Key+"/claim.json")):
		raise ValueError("请用新编号保存未登记的稿件")
	Index = {R["id"]:R for R in results.catalog(Root)["claims"]}
	modules.require_new_key(Root,Key,Index,modules.files(Root),modules.enabled(Root))
	results.links(Row.get("links",[]),Index,Key)
	results.parse_record(Row)
	for F in Row["files"]:
		if(not F["path"].endswith(".lean") and not reader_file(F["path"])):
			raise ValueError("原件不能是指令或机器记录："+F["path"])
	Body,Advice = {},[]
	if("write_note" in Row):
		Path,Raw = verification.compose(Root,Row,Row["write_note"])
		Body[Path.relative_to(Root).as_posix()] = Raw
	else:
		verification.prepare(Root,Row,reader_path,Discover=Discover)
	if("survey_text" in Row):
		Name,Raw = chapter(Root,Row,Row["survey_text"])
		Body[Name] = Raw
	for F in Row["files"]:
		Name = F["path"]
		Item = reader_path(Root,Name)
		if(Name not in Body):
			if(not Item.is_file() or not 0<Item.stat().st_size<=8_000_000):
				raise ValueError("请核对非空原件："+Name)
			Body[Name] = Item.read_bytes()
		if(sum(map(len,Body.values()))>32_000_000):
			raise ValueError("单篇原件超过 32 MB，请分开保存")
		Digest = state.digest(Body[Name])
		if(F.setdefault("sha256",Digest)!=Digest):
			raise ValueError("原件已改变，请从当前版本重新预检："+Name)
		Advice.extend(inspect(Name,Body[Name]))
	for Name,Text in (("陈述",Row["text"]),("检验",Row.get("route",{}).get("test","")),("综述",Row.get("survey_text",""))):
		Advice.extend(inspect(Name+".md",Text.encode("utf8")))
	Index[Key] = Row
	Test = deepcopy(Row)
	results.bind(Test,Index,Root)
	results.records(dict(schema="mathdesk/claims-v1",claims=[*Index.values()]))
	Advice.extend(verification.data_gaps(Row,Index,lambda F:Body[F["path"]]))
	Row["draft_basis"] = draft_basis(Root,Test,Index,Row.get("survey_text"))
	Preview = dict(id=Key,files=list(Body),advice=Advice,basis=Row["draft_basis"])
	if(not Save):
		return Preview
	# Reuse unchanged material across revisions. The private draft is never a claim.
	Raw = state.json_bytes(Row)
	Dir = draft_dir(Key)
	Path = Dir+state.digest(Raw)+".json"
	Contents = {Dir+"files/"+F["sha256"]:Body[F["path"]] for F in Row["files"]}
	Contents[Path] = Raw
	private_state(Root,Path)
	if((Root/".git").exists()):
		import public_delivery
		Names = {*Contents,Dir+"current"}
		if(Names-public_delivery.ignored(Root,Names)):
			raise ValueError("草稿原件可能被 Git 跟踪，请先排除 .research-state/")
	Writes = []
	for Name,Data in Contents.items():
		Target = local(Root,Name)
		if(Target.exists()):
			if(Target.read_bytes()!=Data):
				raise ValueError("本地草稿副本已变化："+Name)
		else:
			Writes.append((Target,Data,None))
	# Keep the original form / stdin path safe too; old revision files are immutable.
	Current = local(Root,Dir+"current")
	Scope = state.json_bytes(Row["draft_basis"])
	Old = state.read_optional(Current)
	if(Scope!=Old):
		Writes.append((Current,Scope,Old))
	with state.registration(Writes):
		pass
	return dict(Preview,draft=Path)
