"""Add explicit, non-evidentiary MathDesk reading links without walking the project."""
import json
import ntpath
from pathlib import Path, PureWindowsPath
import re
import stat

import research_state as state
import project_modules as modules

SCHEMA = "mathdesk/materials-v1"
PRIVATE = ".research-state/materials.json"
SHARED = "state/materials.json"
GROUPS = {"文献","工具卡","复核","计算","实验数据","笔记","手稿","历史与实验"}
SKIP = {"node_modules", "venv", "build", "target", "dist", "__pycache__", "_xsoc1_work"}
# The file catalogue describes research material, not the machine's evidence
# store. A report directory can contain papers as well as compiler receipts.
# Test expensive filename rules once on the final component, not once at
# every slash in long archive paths. Directory exclusions still apply in full.
MACHINE_PATH = re.compile(r"(?i)(?:^|/)(?:(?:lean|lean-proof|state/history|prompts?|subagents|agent-prompts?|\.codex)/|"
	r"research/artifacts/(?:.*/)?report\.md$)")
MACHINE_NAME = re.compile(r"(?i)(?:[^/]*\.(?:lean|olean|jsonl?|log|toml|lock|stdout|stderr|sha256|fls|fdb_latexmk|aux|xdv|toc|err|out)|"
	r"lean-toolchain|[^/]*(?:stdout|stderr|expected-type)\.txt|agents_session_log\.md|"
	r"(?:[^/]*[-_])?agents(?:_session_log|_history)?(?:[.][^/]*)?[.](?:md|txt|before|snapshot|bak|pre)|(?:frozen_)?task\.md|handoff\.md|(?:.*[-_])?agents|"
	r"[^/]*(?:\bprompt|[_-]prompt|[-_]packet|_instructions)[^/]*\.(?:md|txt|py))$")


def machine_file(Name):
	return MACHINE_NAME.match(Name.rpartition("/")[2]) or MACHINE_PATH.search(Name)


def local(Root, Name):
	"""Only ordinary project paths, including when a component is still missing."""
	if(not isinstance(Name, str) or not Name or "\\" in Name or ":" in Name or "\0" in Name):
		raise ValueError("use project-relative paths with /")
	Item = Root
	for Part in Name.split("/"):
		Reserved = ntpath.isreserved(Part) if hasattr(ntpath, "isreserved") else PureWindowsPath(Part).is_reserved()
		if(Part in ("", ".", "..") or Part.endswith((" ", ".")) or Reserved):
			raise ValueError("invalid project path")
		Item = Item / Part
		try:
			Info = Item.lstat()
		except FileNotFoundError:
			continue
		if(stat.S_ISLNK(Info.st_mode) or getattr(Info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
			raise ValueError("linked paths are not supported: " + Name)
	return Item


READER_TEXT = {".md",".tex",".lean",".txt",".csv",".tsv",".json",".bib",".mmd",".m",".py",
	".markdown",".jl",".r",".texpart",".xml",".rst",".typ",".toml",".yaml",".yml"}


def readable(Name):
	Suffix = Path(Name).suffix.lower()
	return Suffix in READER_TEXT or bool(re.fullmatch(r"\.md [a-z0-9_-]{1,32}",Suffix))


def reader_path(Root, Name):
	Item = local(Root,Name)
	if(any(Part.startswith(".") for Part in Name.split("/")) or not readable(Name)):
		raise ValueError("只读取项目内的非隐藏文本材料："+Name)
	return Item


def require_text(Value, Key, Size=2000):
	if(not isinstance(Value, str) or not Value.strip() or len(Value) > Size or "\0" in Value):
		raise ValueError(f"expected nonempty {Key}, up to {Size} characters")
	return Value


def instruction_file(Name):
	return re.fullmatch(r"(?:agents(?:\.override)?|claude|gemini|skill|contributing|research[-_]standards|research[-_]hints(?:\.[\w-]+)?)\.md",
		Name.replace("\\","/").rpartition("/")[2], re.I) is not None


def reader_file(Name):
	if(Name.lower().endswith((".tex",".texpart",".bib",".typ",".pdf"))):
		return True
	return not machine_file(Name) and not instruction_file(Name)


def manifest(Items):
	return dict(schema=SCHEMA, items=Items)


def fields(Item, Keys):
	Name, Ids = Item["path"], Item["claims"]
	if(not isinstance(Name,str) or not Name or not isinstance(Ids,list) or not Ids
			or not all(isinstance(K,str) for K in Ids) or len(set(Ids))!=len(Ids)
			or Item["group"] not in GROUPS):
		raise ValueError(f"invalid path, claims or reading group: {Name}")
	if(Keys is not None and not set(Ids)<=Keys):
		raise ValueError("unknown reading target: "+", ".join(sorted(set(Ids)-Keys)))
	require_text(Item["title"],"title",180)
	require_text(Item["usage"],"usage",500)
	return Name


def manifest_rows(Root, Name, Limit, Schema, Field):
	File = local(Root,Name)
	if(not File.is_file()):
		return modules.extend(Root,Name,[])
	if(File.stat().st_size>Limit):
		raise ValueError("manifest too large: "+Name)
	Data = json.loads(File.read_bytes())
	if(not isinstance(Data,dict) or Data.get("schema")!=Schema or not isinstance(Data.get(Field),list)):
		raise ValueError("invalid "+Name)
	return modules.extend(Root,Name,Data[Field])


def targets(Root, Linked=None):
	"""Use the same declared identifiers as the reader, including pre-claim maps."""
	Keys = set()
	Claims = local(Root,"state/claims.json")
	Table = local(Root,"problems/README.md")
	Rows = manifest_rows(Root,"state/claims.json",1_000_000,"mathdesk/claims-v1","claims")
	if(Claims.is_file() or Rows):
		for Row in Rows:
			if(Row.get("kind")!="handoff" and not Row.get("aliasOf")):
				Key = Row["id"]
				if(not re.fullmatch(r"[\w.-]{1,72}",Key) or Key in Keys):
					raise ValueError("ambiguous claim: "+str(Key))
				Keys.add(Key)
				if(Linked is not None):
					Linked.update(F["path"] for F in Row.get("files",[]))
	elif(not Table.is_file()):
		Map = local(Root,"research_map.md")
		if(Map.is_file()):
			Keys.update(map_keys(Map.read_text(encoding="utf-8-sig")))
	if(Table.is_file()):
		Keys.update(table_keys(Table.read_text(encoding="utf-8-sig")))
	return Keys


def map_keys(Text):
	Keys = set()
	for Block in re.findall(r"```mermaid\s*\n(.*?)```",Text,re.S):
		Keys.update(list(dict.fromkeys(re.findall(r'([\w.-]+)\["[^"\n]+"\]',Block)))[:100])
		if(Keys):
			break
	return Keys


def table_keys(Text):
	Keys = set()
	Header = False
	for Line in Text.splitlines():
		if(not Line.startswith("|")):
			Header = False
			continue
		Cells = [C.strip() for C in re.split(r"(?<!\\)\|",Line.strip("|"))]
		if(Cells[0].lower() in ("编号","id","problem id")):
			Header = True
		elif(Header and len(Cells)>=3 and re.fullmatch(r"[\w][\w.-]{0,71}",Cells[0])):
			Keys.add(Cells[0])
	return Keys


def affected(Items, Keys, Paths, Touched=()):
	"""Reading links belong to their manifest, not to a mathematical signature."""
	Owners = set(Touched)
	Owners.update(M[1] for N in Paths if (M:=modules.CLAIM.fullmatch(N)))
	for Item in Items:
		Name = fields(Item,Keys)
		if(Name in Paths or SHARED in Paths or Owners.intersection(Item["claims"])):
			yield Name


def reader_rows(Root):
	"""Only the local reader sees this overlay. Export and proof resolution use the shared list."""
	Shared = manifest_rows(Root,SHARED,8_000_000,SCHEMA,"items")
	Private = manifest_rows(Root,PRIVATE,8_000_000,SCHEMA,"items")
	if(not Private):
		return Shared
	Index = {I["path"]:I for I in Shared}
	for Item in Private:
		Name = fields(Item,None)
		Other = Index.get(Name)
		if(Other):
			Item = dict(Other,claims=list(dict.fromkeys(Other["claims"]+Item["claims"])))
		Index[Name] = Item
	return list(Index.values())


def private_state(Root, Name):
	"""Do not write a local reading list or ticket into a trackable path in old Git projects."""
	import public_delivery as public
	if(not (Root/".git").exists() or Name in public.ignored(Root,[Name])):
		return
	File = local(Root,".research-state/.gitignore")
	if(not File.exists()):
		state.atomic_write(File,b"*\n",None)
	if(Name not in public.ignored(Root,[Name])):
		raise ValueError("请先把 .research-state/ 排除在 Git 跟踪范围外："+Name)


def unlinked(Root, Names):
	"""Only recent handoff documents and drafts, not an inventory or a value judgment."""
	Candidates = {N for N in Names if reader_file(N) and N not in ("README.md","research_map.md","state/RESUME.md")}
	if(not Candidates):
		return []
	Linked = set()
	Keys = targets(Root,Linked)
	if(not Keys):
		return []
	for Item in reader_rows(Root):
		if(Item["path"] in Candidates):
			Linked.add(fields(Item,Keys))
	return sorted(Candidates-Linked)[:8]


def check_file(Root, Name):
	Pathname = local(Root,Name)
	if(machine_file(Name) or instruction_file(Name) or any(P.startswith(".") for P in Name.split("/"))
		or any(P.name.casefold() in SKIP or (Root/P/".git").exists()
			for P in Path(Name).parents if P.parts)
		or not Pathname.is_file() or not Pathname.stat().st_size
		or str(Pathname.resolve(strict=True))!=str(Pathname)):
		raise ValueError("expected a nonempty project reading file: "+Name)


def merge(Root, Items, Claim=None, *, KeepMetadata=False):
	"""The caller holds claims.lock. Validate both lists first; retries add no duplicates."""
	Added,Writes = prepare_merge(Root,Items,Claim,KeepMetadata)
	with state.registration(Writes):
		return Added


def prepare_merge(Root, Items, Claim, KeepMetadata=False):
	import public_delivery as public
	if(not isinstance(Items,list) or not Items or not all(isinstance(I,dict) and isinstance(I.get("path"),str) for I in Items)):
		raise ValueError("expected a nonempty materials array with paths")
	Keys = targets(Root)
	for I in Items:
		check_file(Root,I["path"])
	Hidden = public.local_only(Root,[I["path"] for I in Items])
	Writes = []
	Added = 0
	for Name in (PRIVATE,SHARED):
		Part = [I for I in Items if (I["path"] in Hidden)==(Name==PRIVATE)]
		if(Part):
			Added += prepare(Root,Part,Claim,KeepMetadata,Keys,Name,Writes)
	if(any(Target==Root/PRIVATE for Target,_,_ in Writes)):
		private_state(Root,PRIVATE)
	return Added,Writes


def prepare(Root, Items, Claim, KeepMetadata, Keys, Ledger, Writes):
	# Appending a reading link to one independently owned result keeps it sharded.
	Files = modules.files(Root) if Ledger==SHARED else {}
	if(Files and Claim is None and not KeepMetadata and all(isinstance(I,dict) and I.get("claims")==Items[0].get("claims") for I in Items)):
		Owners = Items[0].get("claims")
		if(isinstance(Owners,list) and len(Owners)==1 and Owners[0] in modules.unpack(Files)[0]):
			Name = modules.RESULTS+Owners[0]+"/claim.json"
			Draft = json.loads(Files[Name])
			Current = {M["path"]:M for M in manifest_rows(Root,"state/materials.json",8_000_000,SCHEMA,"items")}
			Added = 0
			for Item in Items:
				Pathname = Item["path"]
				Old = Current.get(Pathname,{})
				Row = {**Old,**Item}
				if(Row.keys()-{"claims","path","group","title","usage"} or any(Old.get(K,Row[K])!=Row[K] for K in ("title","group","usage"))):
					raise ValueError("conflicting reading metadata: "+Pathname)
				fields(Row,Keys)
				if(Owners[0] not in Old.get("claims",[])):
					Draft.setdefault("materials",[]).append({K:V for K,V in Row.items() if K!="claims"})
					Current[Pathname] = Row
					Added += 1
			if(Added):
				Body = state.json_bytes(Draft)
				if(len(Body)>1_000_000):
					raise ValueError("oversized module: "+Name)
				Writes.append((local(Root,Name),Body,Files[Name]))
			return Added
	Target = local(Root,Ledger)
	if(Target.exists() and Target.stat().st_size>8_000_000):
		raise ValueError("manifest too large: "+Ledger)
	Old = state.read_optional(Target)
	Data = manifest([]) if Old is None else json.loads(Old)
	if(not isinstance(Data,dict) or Data.get("schema")!=SCHEMA or not isinstance(Data.get("items"),list)):
		raise ValueError("invalid "+Ledger)
	Index = {}
	for Item in Data["items"]:
		Name = fields(Item,None)
		if(Name in Index):
			raise ValueError("duplicate reading path: "+Name)
		Index[Name] = Item
	Added = 0
	for Raw in Items:
		if(not isinstance(Raw,dict) or Raw.keys()-{"claims","path","group","title","usage"}):
			raise ValueError("use path, claims, group, title and usage")
		Item = Raw.copy()
		if(Claim is not None):
			if("claims" in Item):
				raise ValueError("the bound claim is implicit")
			Item["claims"] = [Claim]
		Name = Item["path"]
		Current = Index.get(Name)
		if(Current is not None):
			fields(Current,Keys)
			for Key in ("group","title","usage"):
				if(KeepMetadata):
					Item[Key] = Current[Key]
				if(Item.setdefault(Key,Current[Key])!=Current[Key]):
					raise ValueError("reading metadata conflict; reconcile "+Ledger+": "+Name)
		fields(Item,Keys)
		if(Current is None):
			Current = dict(Item,claims=[])
			Data["items"].append(Current)
			Index[Name] = Current
		for Key in Item["claims"]:
			if(Key not in Current["claims"]):
				Current["claims"].append(Key)
				Added += 1
	if(Added):
		Body = state.json_bytes(Data)
		if(len(Body)>8_000_000):
			raise ValueError(Ledger+" exceeds MathDesk's 8 MB limit")
		modules.materials(Data["items"],modules.unpack(Files))
		Writes.append((Target,Body,Old))
	return Added
