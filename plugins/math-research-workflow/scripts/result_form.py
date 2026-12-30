"""An optional, editable Markdown input for the ordinary result registration."""
from copy import deepcopy
import re

import manuscript_checks
import project_modules as modules
import research_state as state
import verification_note as verification
from reading_materials import local, private_state, reader_file, reader_path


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
	Folder = local(Root,Path.parent.relative_to(Root).as_posix()+"/verification")
	Sources = [P.relative_to(Root).as_posix() for P in sorted(Folder.glob("*.lean")) if P.is_file()]
	Parts.append("Lean 源码："+(Sources[0] if len(Sources)==1 else ""))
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
		if(Name=="Lean 源码"):
			if(Value):
				Path,_,Place = Value.partition("|")
				Sources.append(dict(role="lean",path=Path.strip(),locator=Place.strip() or "L1"))
		elif(Name in ("成果编号","所属问题","待证条件","直接前提","核验状态","Lean 编译") and Name not in Meta and Separator):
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
	Row["files"] = Row["files"][:1]+Sources
	if("route" in Row):
		Row["route"]["test"] = Sections.get("检验","")
	elif(Sections.get("检验")):
		raise ValueError("请填写待证条件，或移除 @@检验")
	if("范围" in Sections or "依据" in Sections or "核验状态" in Meta or "Lean 编译" in Meta):
		Row["write_note"] = dict(status=Meta.get("核验状态",""),scope=Sections.get("范围",""),
			build=Meta.get("Lean 编译",""),details=Sections.get("依据",""))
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
	if(not Name.lower().endswith((".md",".tex",".lean",".txt"))):
		return []
	try:
		Body = Raw.decode("utf-16" if Raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
	except UnicodeDecodeError:
		return []  # A text-only advisory does not change the original's eligibility.
	Warnings = []
	if(Name.lower().endswith(".md")):
		manuscript_checks.prose(Body,Warnings)
	for N,Line in enumerate(Body.splitlines(),1):
		if(Line.endswith((" ","\t"))):
			Warnings.append((N,"行尾有空白，提交前核对换行或 TeX 控制空格"))
	return [dict(path=Name,line=N,reason=Why) for N,Why in sorted(Warnings)[:20]]


def checkpoint(Root, Record, *, Save=True, Discover=True):
	"""Snapshot only the author's selected files, before registration or sharing."""
	import result_record as results
	Row = deepcopy(Record)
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
	Preview = dict(id=Key,files=list(Body),advice=Advice)
	if(not Save):
		return Preview
	# Reuse unchanged material across revisions. The private draft is never a claim.
	Raw = state.json_bytes(Row)
	Dir = ".research-state/result-drafts/"+Key+"/"
	Path = Dir+state.digest(Raw)+".json"
	Contents = {Dir+"files/"+F["sha256"]:Body[F["path"]] for F in Row["files"]}
	Contents[Path] = Raw
	private_state(Root,Path)
	if((Root/".git").exists()):
		import public_delivery
		if(set(Contents)-public_delivery.ignored(Root,Contents)):
			raise ValueError("草稿原件可能被 Git 跟踪，请先排除 .research-state/")
	Writes = []
	for Name,Data in Contents.items():
		Target = local(Root,Name)
		if(Target.exists()):
			if(Target.read_bytes()!=Data):
				raise ValueError("本地草稿副本已变化："+Name)
		else:
			Writes.append((Target,Data,None))
	with state.registration(Writes):
		pass
	return dict(Preview,draft=Path)
