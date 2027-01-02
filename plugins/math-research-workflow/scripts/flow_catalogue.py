"""Read and write the established central ledgers, without enabling modules."""
from copy import deepcopy

import project_modules as modules
import public_delivery
import reading_materials as reading
import research_notes as notes
import research_state as state
from reading_materials import local
from agent_review import ensure

CLAIMS = "state/claims.json"
MATERIALS = "state/materials.json"


def central_item(Row):
	"""Keep only references to the centralized reading metadata on a legacy claim."""
	Item = dict(Row)
	Links = {G:list(Items) for G,Items in Item.pop("research",{}).items() if Items}
	Paths = [M["path"] for M in Item.pop("materials",[])]
	if(Paths):
		Links["materials"] = Paths
	if(Links):
		Item["reading_refs"] = Links
	return Item


def attach(Root, Rows):
	Owners = [R for R in Rows.values() if "reading_refs" in R]
	Ledgers = {}
	if(not Owners):
		return Ledgers
	Data = notes.load(Root)[1]
	Materials = {M["path"]:M for M in reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")}
	for R in Owners:
		Links = R.pop("reading_refs")
		Ledgers[R["id"]] = {MATERIALS if G=="materials" else notes.INDEX for G,Items in Links.items() if Items}
		ensure(Links.keys()<={*modules.GROUPS,"materials"},"原项目的阅读索引不完整")
		Groups = {G:{N:Data[G][N] for N in Links[G]} for G in modules.GROUPS if G in Links}
		if(Groups):
			R["research"] = Groups
		for Path in Links.get("materials",[]):
			M = Materials[Path]
			ensure(R["id"] in M["claims"],"阅读关联已变化："+Path)
			R.setdefault("materials",[]).append({K:V for K,V in M.items() if K!="claims"})
	return Ledgers


def include_supplements(Root, Records, Book=None):
	"""A received appendix may live in the shared index without touching a signed claim."""
	if(Book is None):
		Book = notes.load(Root)[1]
	Links = Book.get("supplements",{})
	Selected = Records.keys() & Links.keys()
	Materials = {}
	if(Selected):
		public_delivery.require_shared(Root,[notes.INDEX])
	if(any(Links[K].get("materials") for K in Selected)):
		public_delivery.require_shared(Root,[MATERIALS])
		Materials = {M["path"]:M for M in reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")}
	for Key in Selected:
		Row = Records[Key]
		Link = Links[Key]
		ensure(Link["binding"]==Row["binding"],Key+" · 附录所指的原件或前提版本不同")
		for Path in Link.get("materials",[]):
			ensure(Key in Materials.get(Path,{}).get("claims",[]),Key+" · 阅读材料的关联已改变："+Path)
			if(not any(M["path"]==Path for M in Row.get("materials",[]))):
				Row.setdefault("materials",[]).append({K:V for K,V in Materials[Path].items() if K!="claims"})
		for Group,Names in Link["refs"].items():
			ensure(Group in modules.GROUPS and isinstance(Names,list),"请核对附录索引："+Key)
			Entries = Row.setdefault("research",{}).setdefault(Group,{})
			for Name in Names:
				ensure(Name in Book[Group],Key+" · 附录缺少："+Name)
				Entries[Name] = deepcopy(Book[Group][Name])


class AppendixDifference(ValueError):
	def __init__(self, Owner, Group, Key, Current, Incoming):
		super().__init__(Owner+" · "+Group+"."+Key+" 的定义或引用范围不同，请先核对同名条目")
		Labels = dict(name="记号",meaning="含义",title="标题",claims="关联命题",depends="证明依赖",
			path="原件",url="来源",locator="原文位置",status="引用状态",version="版本",impact="用途",
			obstacle="障碍",revisit="重新研究的条件",lead="线索")
		def display(Value):
			return ("、".join(Value) if isinstance(Value,list) else Value) or "未列出"
		self.comparison = dict(owner=Owner,key=Key,changes=[
			dict(label=Label,current=display(Current.get(K)),incoming=display(Incoming.get(K)))
			for K,Label in Labels.items() if Current.get(K)!=Incoming.get(K)])


def reconcile(Root, Records, New, Writes, Old, Modular, Scope, Known, BorrowScope):
	"""Compare effective definitions. Sharing a key never grants permission to replace it."""
	Owned = {}
	Old[notes.INDEX],Book = notes.load(Root,Owned)
	Shared = False
	for Key,Row in Records.items():
		Add = set()
		if(Key not in New and Row.get("materials")):
			Current = {M["path"] for M in Known[Key].get("materials",[])}
			Add = {M["path"] for M in Row["materials"]}-Current
		if("research" not in Row and not Add):
			continue
		# Each original may refer to the same key. Within a project it has only one definition.
		Incoming = {G:{} for G in modules.GROUPS}
		modules.registry(Incoming,({Key:Row},None))
		notes.require_shared(Root,Incoming)
		Local,Refs = {},{}
		for Group,Entries in Incoming.items():
			for Name,Item in Entries.items():
				Peers = BorrowScope.get((Group,Name))
				if(Name in Book[Group]):
					Before = Book[Group][Name]
					if(Peers and Name not in Owned[Group] and set(Before.get("claims",[]))<=Peers and
						set(Before["claims"])<set(Item["claims"]) and dict(Before,claims=Item["claims"])==Item):
						Book[Group][Name] = Item
						Shared = True
					elif(Before!=Item):
						notes.validate(Root,Group,Item,Scope|Known.keys(),CheckFiles=False)
						raise AppendixDifference(Key,Group,Name,Before,Item)
					if((Modular and Key in New) or (Key not in New and Name not in Known[Key].get("research",{}).get(Group,{}))):
						Refs.setdefault(Group,[]).append(Name)
					continue
				ensure(set(Item.get("depends",[]))<=Scope,"新增依据涉及本批以外的命题，请单独核对："+Name)
				Book[Group][Name] = Item
				if(Modular and Key in New and Peers is None):
					Local.setdefault(Group,{})[Name] = Item
					Owned[Group].add(Name)
				else:
					Shared = True
					if(Key not in New or Modular):
						Refs.setdefault(Group,[]).append(Name)
		if(Modular and Key in New):
			New[Key] = dict(Row)
			if(Local):
				New[Key]["research"] = Local
			else:
				New[Key].pop("research")
		if(Refs or Add):
			# A definition may already exist without a citation from this particular claim.
			Link = Book.setdefault("supplements",{}).setdefault(Key,dict(binding=Row["binding"],refs={}))
			ensure(Link["binding"]==Row["binding"],Key+" · 附录所指的原件或前提版本不同")
			if(Add-set(Link.get("materials",[]))):
				Link["materials"] = sorted(Add | set(Link.get("materials",[])))
				Shared = True
			for Group,Names in Refs.items():
				for Name in Names:
					Token = Group+"."+Name
					if(Key not in New and (Group,Name) in BorrowScope):
						Origin = Row["borrowed"]
						Value = [Origin["repository"],Origin["reading"][Token]]
						if(Token not in Link.get("reading",{})):
							Link.setdefault("reading",{})[Token] = Value
							Shared = True
				OldNames = Link["refs"].get(Group,[])
				if(set(Names)-set(OldNames)):
					Link["refs"][Group] = sorted(set(OldNames) | set(Names))
					Shared = True
	if(Shared):
		public_delivery.require_shared(Root,[notes.INDEX])
		Book["revision"] += 1
		Writes[notes.INDEX] = notes.shared_index(Book,Owned)
		ensure(len(Writes[notes.INDEX])<=8_000_000,"阅读索引过大："+notes.INDEX)
	return Book


def prepare(Root, New, Central, Writes, Old, *, Records=None, Modular=False, Scope=None, Known=None, BorrowScope=None):
	"""Compute conflict-checked writes. The caller commits indices last under the claims lock."""
	Book = reconcile(Root,Records if Records is not None else New,New,Writes,Old,Modular,
		New.keys() if Scope is None else Scope,Known or {},BorrowScope or {})
	Old[MATERIALS] = state.read_optional(local(Root,MATERIALS))
	Existing = reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")
	Incoming = Records if Records is not None else New
	Merged = modules.materials([dict(M) for M in Existing],(Incoming,None))
	if(Modular):
		# New modules carry their own entries. Only additions to a previously
		# issued version need a row in the shared material index.
		Existing = modules.decode(Old[MATERIALS])["items"] if Old[MATERIALS] else []
		Extras = {K:R for K,R in Incoming.items() if K not in New and R.get("materials")}
		for K,R in list(Extras.items()):
			Paths = Book.get("supplements",{}).get(K,{}).get("materials",[])
			Extras[K] = dict(materials=[M for M in R["materials"] if M["path"] in Paths])
		Merged = modules.materials(Existing,(Extras,None))
	if(Merged!=Existing):
		public_delivery.require_shared(Root,[MATERIALS])
		Writes[MATERIALS] = state.json_bytes(reading.manifest(Merged))
		ensure(len(Writes[MATERIALS])<=8_000_000,"阅读索引过大："+MATERIALS)
	if(New and not Modular):
		Central["claims"].extend(central_item(R) for R in New.values())
		Writes[CLAIMS] = state.json_bytes(Central)
		ensure(len(Writes[CLAIMS])<=1_000_000,"旧清单已达原有上限，须先分拆项目")
	return Book
