"""An author's statement of checks, separate from any independent review receipt."""
from pathlib import PurePosixPath
from contextlib import contextmanager
import re
import manuscript_checks

DELIVERABLE = {"lemma","result","counterexample","method"}
FILENAMES = ("verification.md","核验说明.md")
REQUIRED = {"核验状态":"status","核验范围":"scope","Lean 编译":"compile"}
FIELDS = {**REQUIRED,"Verification status":"status","Scope":"scope",
	"Lean build":"compile","Lean 编译情况":"compile","Lean编译":"compile"}
BUILDS = {
	"none":("无源码","无","无 lean 源码","未提供源码","不适用","no source","none"),
	"unbuilt":("未编译","未尝试","否","没有编译","not compiled","not run","no"),
	"compiled":("已编译","编译过","是","compiled","yes"),
	"passed":("编译通过","通过","已编译通过","passed"),
	"partial":("部分通过","部分编译","仅部分通过","partial"),
	"failed":("编译失败","失败","未通过","failed")
}


def identifies(File):
	"""Use the existing note role so older readers can still open the project."""
	return File.get("role")=="note" and File.get("locator") in ("核验说明","Verification note")


def originals(Files):
	"""The same selection is used to create and to read a natural-language review."""
	return [F for F in Files if F["role"] in ("proof","source") or identifies(F)]


def data_gaps(Row, Index, Read):
	"""Never infer a cited data file's identity from what happens to exist locally."""
	if(not any(identifies(F) for F in Row["files"])):
		return
	Bound = {F["path"] for F in Row["files"] if F.get("sha256")}
	Parents = None
	for F in Row["files"]:
		Name = F["path"]
		if(not (F["role"]=="proof" or identifies(F)) or not Name.lower().endswith(manuscript_checks.MARKDOWN)
			or F.get("state","same")!="same" or not F.get("sha256")):
			continue
		Body = Read(F)
		if(b"](" not in Body and b"]:" not in Body):
			continue
		import research_check
		Folder = PurePosixPath(Name).parent
		for Line,_,Target in research_check.document_links(Body.decode("utf-8-sig",errors="replace"),Name):
			if(not isinstance(Target,str) or Target in Bound):
				continue
			Path = PurePosixPath(Target)
			# Ordinary reading links are not evidence. The table suffix and the
			# article's data/verification directories have an explicit meaning.
			if(not (Path.suffix.lower() in (".tsv",".csv") or
				any(Path.is_relative_to(Folder/N) and Path!=Folder/N for N in ("verification","data")))):
				continue
			if(Parents is None):
				import result_record
				Parents,Seen,Queue = set(),set(),list(Row.get("needs",[]))
				while(Queue):
					K = Queue.pop()
					if(K in Seen or not (Parent:=Index.get(K)) or not Parent.get("binding")):
						continue
					Seen.add(K)
					Parents.update(A["path"] for A in Parent["files"] if A.get("sha256"))
					Queue.extend(result_record.evidence_needs(Parent))
			if(Target not in Parents):
				yield dict(path=Name,line=Line,target=Target,
					reason="未随附依据："+Target+"。请在随稿数据或对应原件中登记；本机同名文件不能代替。")


def gap_message(Key, Problem):
	return f'{Key} · {Problem["path"]} L{Problem["line"]} · {Problem["reason"]}'


def require_kind(Row, *, Historical=False, Previous=None):
	"""Check submission intent only at a write or delta boundary, never reclassify history."""
	Kind = Row.get("kind")
	if(Kind in DELIVERABLE or (Kind=="withdrawn" and (Previous or Historical))):
		return
	if(Historical and Kind in ("open","question","note")):
		return
	if(Row.get("formal") or any(F["role"]=="proof" or identifies(F) for F in Row["files"])):
		raise ValueError(f"{Row['id']} · kind={Kind!r}：带证明的成果请用 result、lemma、counterexample 或 method")


def compose(Root, Row, Fields):
	"""Validate the proposed note without writing it or replacing a manuscript."""
	from reading_materials import reader_path
	if(not isinstance(Fields,dict) or Fields.keys()-{"status","scope","build","details"} or
		not all(isinstance(Fields.get(K),str) and Fields[K].strip() and len(Fields[K].splitlines())==1 for K in ("status","scope","build"))
		or not isinstance(Fields.get("details",""),str)):
		raise ValueError("write_note 请逐项填写 status、scope、build；引文和编译环境另放 details")
	Build = Fields["build"].strip()
	Build = BUILDS[Build][0] if Build in BUILDS else Build
	if(Build not in [V[0] for V in BUILDS.values()]):
		raise ValueError("build 只选一个值："+", ".join(BUILDS))
	Body = ("核验状态："+Fields["status"].strip()+"\n\n核验范围："+Fields["scope"].strip()+
		"\n\nLean 编译："+Build+"\n\n"+Fields.get("details","").strip()).rstrip()+"\n"
	Raw = Body.encode("utf8")
	Files = Row["files"]
	Papers = [PurePosixPath(F["path"]) for F in Files if F["role"]=="proof"]
	if(len(Papers)!=1 or Papers[0].name!="proof.md" or not reader_path(Root,Papers[0].as_posix()).is_file()
		or Row["kind"] not in DELIVERABLE|{"theorem"} or len(Raw)>1_000_000):
		raise ValueError("请为一篇已保存的 proof.md 新建核验说明")
	Name = (Papers[0].parent/FILENAMES[0]).as_posix()
	Path = reader_path(Root,Name)
	if(any(reader_path(Root,(Papers[0].parent/N).as_posix()).exists() for N in FILENAMES)):
		raise ValueError("已有核验说明，请直接附上原文，不要重复新建："+Name)
	Notes = [F for F in Files if identifies(F)]
	if(not Notes):
		Files.append(dict(role="note",locator="核验说明",path=Name))
	elif(len(Notes)!=1 or Notes[0]["path"]!=Name):
		raise ValueError("请只在 proof.md 旁新建 verification.md")
	proof_locations(Row)
	read(Files,lambda F: Raw)
	return Path,Raw


@contextmanager
def author_note(Root, Row, Fields):
	if(Fields is None):
		yield
		return
	import research_state as state
	Path,Raw = compose(Root,Row,Fields)
	next(F for F in Row["files"] if identifies(F)).setdefault("sha256",state.digest(Raw))
	with state.registration([(Path,Raw,None)]):
		yield


def proof_locations(Row):
	Proofs = [(I,F) for I,F in enumerate(Row["files"]) if F["role"]=="proof"]
	if(len(Proofs)==1):
		File = Proofs[0][1]
		if(File["path"]=="research/results/"+Row["id"]+"/proof.md" and not File.get("locator","").strip()):
			File["locator"] = "L1"
	return Proofs


def prepare(Root, Row, Local, *, Discover=False):
	"""Resolve unambiguous defaults on the unpublished row before it is bound."""
	if("binding" in Row):
		raise ValueError("已有版本, 请追加新条目并用 corrects 指向原条目")
	if(Row.get("kind")=="theorem"):
		Row["kind"] = "result"
	attach(Root,Row,Local,Discover=Discover)
	require_kind(Row)
	if(Row.get("kind") not in DELIVERABLE):
		return
	Proofs = proof_locations(Row)
	if(any(identifies(F) for F in Row["files"])):
		if(not Proofs):
			raise ValueError(Row["id"]+" · files：有核验说明，请同时登记 proof 原件")
		for I,File in Proofs:
			if(not File.get("locator","").strip()):
				raise ValueError(f"{Row['id']} · files[{I}].locator：请注明 {File['path']} 的证明位置，如 L12 或 §2")
		def read_note(Note):
			Path = Local(Root,Note["path"])
			if(not Path.is_file() or not 0<Path.stat().st_size<=8_000_000):
				raise ValueError("请提供非空的核验说明："+Note["path"])
			return Path.read_bytes()
		read(Row["files"],read_note)


def attach(Root, Row, Local, *, Discover=False):
	"""Normalize selections before binding. Only the CLI discovers an adjacent note."""
	if(Row.get("kind") not in DELIVERABLE or "binding" in Row):
		return
	Files = Row["files"]
	Proofs = [PurePosixPath(F["path"]) for F in Files if F["role"]=="proof"]
	Named = {P.parent/N for P in Proofs if P.name=="proof.md" for N in FILENAMES}
	for I,File in enumerate(Files):
		Path = PurePosixPath(File["path"])
		if(Path.name not in FILENAMES or identifies(File)):
			continue
		if(File["role"]=="note" and not File.get("locator")):
			File["locator"] = "核验说明"
		elif(Path in Named):
			if(File["role"]=="note" and File["locator"].strip().casefold() in ("全文","full text","whole file")):
				File["locator"] = "核验说明"
			else:
				raise ValueError(f'{Row["id"]} · files[{I}]：{Path} 请使用 note 角色和“核验说明”定位')
	if(not Discover or any(identifies(F) for F in Files)):
		return
	if(len(Proofs)!=1 or Proofs[0].name!="proof.md"):
		return
	Names = [(Proofs[0].parent/N).as_posix() for N in FILENAMES]
	Options = [N for N in Names if Local(Root,N).is_file()]
	if(Options):
		from public_delivery import local_only
		Options = sorted(set(Options)-local_only(Root,Options))
	if(len(Options)>1):
		raise ValueError("有两份核验说明，请明确选择其中一份")
	if(Options):
		Row["files"].append(dict(role="note",path=Options[0],locator="核验说明"))


def read(Files, Read):
	Notes = [F for F in Files if identifies(F)]
	if(not Notes):
		return None
	if(len(Notes)!=1 or not Notes[0]["path"].casefold().endswith(".md")):
		raise ValueError("请为本项指定一份 Markdown 核验说明")
	Note = Notes[0]
	Fields = {}
	Fence = ""
	for Line in Read(Note).decode("utf-8-sig").splitlines():
		Line = Line.strip()
		if(Line.startswith(("~~~","```"))):
			if(not Fence or Line.startswith(Fence)):
				Fence = "" if Fence else Line[:3]
			continue
		if(Fence):
			continue
		Parts = re.split(r"[:：]",re.sub(r"^[-*]\s+","",Line),maxsplit=1)
		if(len(Parts)!=2):
			continue
		Label,Value = Parts
		Field = FIELDS.get(Label.strip(" *"))
		if(not Field):
			continue
		if(Field in Fields):
			raise ValueError("核验说明重复登记："+Label)
		Value = Value.removeprefix("**").strip()
		if(Value.casefold() in ("","待填写","待补","…","...","todo","tbd","?")):
			raise ValueError("请填写核验说明："+Label)
		Fields[Field] = Value
	Missing = [K for K,V in REQUIRED.items() if V not in Fields]
	if(Missing):
		raise ValueError("核验说明缺少："+"、".join(Missing))
	Labels = [S.strip().rstrip(".!?！？").casefold() for S in re.split(r"[;,，；：:（）()。、/]",Fields["compile"])]
	Build = next((K for K,V in BUILDS.items() if Labels[0] in V),None)
	if(Build and any(K!=Build and any(S in V for S in Labels[1:]) for K,V in BUILDS.items())):
		raise ValueError("核验说明出现多个编译状态，请只写本版结果；过程和环境请另起一段。")
	if(not Build):
		raise ValueError("Lean 编译请写：无源码、未编译、已编译、编译通过、部分通过或编译失败。只选一项，环境与说明另起一段。")
	if(any(F["path"].casefold().endswith(".lean") and F["role"]!="lean" for F in Files)):
		raise ValueError("请把随附的 .lean 源文件登记为 lean 角色")
	Sources = [F for F in Files if F["role"]=="lean"]
	if(any(not F["path"].endswith(".lean") for F in Sources)):
		raise ValueError("Lean 只交 .lean 源码，编译产物留在本机")
	if(Sources and Build=="none"):
		raise ValueError("已附 Lean 源码，请写明是否编译")
	if(not Sources and Build not in ("none","unbuilt")):
		raise ValueError("登记了 Lean 编译结果，请在 files 中列出对应 .lean 源码")
	return dict(path=Note["path"],status=Fields["status"],scope=Fields["scope"],build=Build,
		compilation=BUILDS[Build][0],sources=len(Sources))


def recorded(Row):
	"""Ready to share as reported; never grants a kernel grade or signs a review."""
	Info = Row["check"]
	return bool(Info.get("verification") and not Row.get("formal") and Row.get("binding") and not Row["issues"]
		and Info.get("code") not in ("stale","withdrawn") and not Info["appendix"]["missing"]
		and Row["text"].strip() and Row["title"].strip()
		and any(F["role"]=="proof" and F["locator"].strip() for F in Row["files"])
		and all(F["state"]=="same" for F in Row["files"]))
