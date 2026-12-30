"""Assemble independent contributions without writing a shared catalogue."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import json
import re

MARKER = "research/modules.json"
SCHEMA = "mathdesk/modules-v1"
RESULTS = "research/results/"
SURVEY = "research/survey/"
CLAIM = re.compile(r"research/results/([\w][\w.-]{0,71})/claim\.json")
SECTION = re.compile(r"research/survey/[\w][\w.-]{0,119}\.md")
GROUPS = ("topics","sources","symbols")


_VIEW = ContextVar("module_view",default=None)


@contextmanager
def snapshot():
	"""One read-only request, one scan per project. Never cache evidence grades."""
	Cache = {}
	Token = _VIEW.set(Cache)
	try:
		yield Cache
	finally:
		_VIEW.reset(Token)


def enabled(Root):
	from reading_materials import local
	return (Root/MARKER).exists() and local(Root,MARKER).is_file()


def unique(Pairs):
	Out = {}
	for K,V in Pairs:
		if(K in Out):
			raise ValueError("duplicate JSON key: "+K)
		Out[K] = V
	return Out


@lru_cache(maxsize=128)
def decode(Raw):
	# Cache syntax by actual bytes, never by a timestamp or a verdict.
	return json.loads(Raw,object_pairs_hook=unique)


def names(Root, Survey=False, *, Skipped=None):
	from reading_materials import local
	if(not enabled(Root)):
		return []
	Base = SURVEY if Survey else RESULTS
	Folder = local(Root,Base[:-1])
	if(not Folder.is_dir()):
		return []
	Out = []
	for Item in sorted(Folder.iterdir()):
		if(Item.name.startswith(".") or (Survey and Item.suffix!=".md")):
			continue
		Name = Base+Item.name
		Path = local(Root,Name)
		if(not Survey):
			if(not Path.is_dir()):
				continue
			Name += "/claim.json"
			Path = local(Root,Name)
		if(Path.is_file()):
			if(not (SECTION if Survey else CLAIM).fullmatch(Name)):
				if(Skipped is None):
					raise ValueError("invalid module name: "+Name)
				Skipped.append(Name+" · 目录名不是有效编号")
				continue
			Out.append(Name)
	return Out


def tracked(Tree):
	if(MARKER not in Tree):
		return []
	Names = [MARKER]
	for Name in Tree:
		if(Name.startswith(RESULTS) and Name.endswith("/claim.json") and Name.count("/")==3):
			if(not CLAIM.fullmatch(Name)):
				raise ValueError("invalid module path: "+Name)
			Names.append(Name)
	if(any(Tree[N][0] not in ("100644","100755") for N in Names)):
		raise ValueError("use plain files for research entries")
	return sorted(Names)


def files(Root, *, Skipped=None):
	from reading_materials import local
	View = _VIEW.get()
	if(View is not None and Root in View):
		return View[Root]
	if(not enabled(Root)):
		return {}
	Out = {}
	for Name in [MARKER,*names(Root,Skipped=Skipped)]:
		try:
			P = local(Root,Name)
			if(P.stat().st_size>1_000_000):
				raise ValueError("oversized module: "+Name)
			Out[Name] = P.read_bytes()
		except (OSError,ValueError) as Error:
			if(Skipped is None or Name==MARKER):
				raise
			Skipped.append(Name+" · "+str(Error))
	if(View is not None and Skipped is None):
		View[Root] = Out
	return Out


def entry(Name, Raw):
	Match = CLAIM.fullmatch(Name)
	try:
		Row = decode(Raw)
	except ValueError as Error:
		raise ValueError(Name+" · JSON: "+str(Error)) from Error
	if(isinstance(Row,dict) and "claims" in Row and ("id" not in Row or Row.get("schema")=="mathdesk/claims-v1")):
		raise ValueError(Name+" · 这里仅放一条命题对象，去掉总清单的 schema 和 claims 外层")
	if(not Match or not isinstance(Row,dict) or Row.get("id")!=Match[1]):
		raise ValueError(Name+" · id 必须与目录名完全一致")
	return Row


def unpack(Files):
	"""Local and pinned GitHub trees use exactly the same parser."""
	if(MARKER not in Files):
		return {},None
	Marker = decode(Files[MARKER])
	if(not isinstance(Marker,dict) or Marker.get("schema")!=SCHEMA):
		raise ValueError("unsupported "+MARKER)
	Question = Marker.get("question")
	if(Question is not None and (not isinstance(Question,dict) or Question.get("id")!="Q1" or Question.get("kind")!="question")):
		raise ValueError("invalid initial question")
	Rows,Seen = {},set()
	for Name in sorted(Files):
		if(Name==MARKER):
			continue
		Row = entry(Name,Files[Name])
		Key = Row["id"]
		if(Key.casefold() in Seen):
			raise ValueError("编号大小写冲突："+Name)
		Seen.add(Key.casefold())
		Rows[Key] = Row
	return Rows,Question


def claim_path(Key, Files, Legacy):
	Name = RESULTS+Key+"/claim.json"
	if(Name in Files):
		return Name
	if(Key=="Q1" and MARKER in Files and (not Legacy or not any(R["id"]==Key for R in decode(Legacy)["claims"]))):
		return MARKER
	return "state/claims.json"


def require_new_key(Root, Key, Existing, Files, Modular):
	"""The marker can be hidden by a legacy list until its first module is created."""
	from reading_materials import local
	Initial = decode(Files[MARKER]).get("question") if MARKER in Files else None
	if(any(K.casefold()==Key.casefold() for K in Existing) or Initial and Key.casefold()==Initial["id"].casefold()):
		raise ValueError(Key+" · 编号已存在，请换用新编号")
	Folder = local(Root,RESULTS+Key) if Modular else None
	if(Folder and Folder.is_dir() and Folder.resolve(strict=True).name!=Key):
		raise ValueError(Key+" · 请按已有目录的拼写登记："+Folder.resolve(strict=True).name)


def claims(Base, Parts):
	Rows,Q = Parts
	# Keep a new project's opening question stable before and after its first PR.
	# Legacy callers that explicitly created their own list still own that list.
	if(not Rows and (Base or not Q)):
		return Base
	Out = list(Base)
	Keys = {R["id"] for R in Out}
	if(Q and "Q1" not in Keys):
		Out.append(Q)
		Keys.add("Q1")
	for Key,Row in Rows.items():
		if(Key in Keys):
			raise ValueError("duplicate claim; add a new revision: "+Key)
		Out.append({K:V for K,V in Row.items() if K not in ("materials","research")})
	return Out


def registry(Data, Parts):
	"""Use exclusive keys for independently authored entries, not last-writer-wins."""
	Owned = {G:set() for G in GROUPS}
	for Row in Parts[0].values():
		Research = Row.get("research",{})
		if(not isinstance(Research,dict) or Research.keys()-set(GROUPS)):
			raise ValueError("invalid module research: "+Row["id"])
		for Group,Items in Research.items():
			if(not isinstance(Items,dict)):
				raise ValueError(Row["id"]+" · research."+Group+" 需要以编号为键的对象，收到 "+type(Items).__name__)
			for K,V in Items.items():
				if(not re.fullmatch(r"[\w.-]{1,72}",K) or not isinstance(V,dict) or K in Data[Group]):
					raise ValueError("ambiguous "+Group+": "+K)
				Data[Group][K] = V
				Owned[Group].add(K)
	return Owned


def materials(Base, Parts):
	import reading_materials as reading
	if(not Parts[0]):
		return Base
	Index = {}
	def include(Item,Shared):
		Path = reading.fields(Item,None)
		Old = Index.get(Path)
		if(Old is None):
			Index[Path] = dict(Item)
		elif(not Shared or any(Old[K]!=Item[K] for K in ("group","title","usage"))):
			raise ValueError("conflicting reading metadata: "+Path)
		else:
			Old["claims"] = list(dict.fromkeys(Old["claims"]+Item["claims"]))
	for Item in Base:
		include(Item,False)
	for Key,Row in Parts[0].items():
		for Item in Row.get("materials",[]):
			if(not isinstance(Item,dict) or Item.get("claims",[Key])!=[Key]):
				raise ValueError("module reading link must belong to "+Key)
			include(dict(Item,claims=[Key]),True)
	return list(Index.values())


def extend(Root, Name, Base):
	if(Name not in ("state/claims.json","state/materials.json") or not enabled(Root)):
		return Base
	Parts = unpack(files(Root))
	return (claims if Name=="state/claims.json" else materials)(Base,Parts)
