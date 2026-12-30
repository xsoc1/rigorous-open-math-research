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
	if(not Owners):
		return
	Data = notes.load(Root)[1]
	Materials = {M["path"]:M for M in reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")}
	for R in Owners:
		Links = R.pop("reading_refs")
		ensure(Links.keys()<={*modules.GROUPS,"materials"},"原项目的阅读索引不完整")
		Groups = {G:{N:Data[G][N] for N in Links[G]} for G in modules.GROUPS if G in Links}
		if(Groups):
			R["research"] = Groups
		for Path in Links.get("materials",[]):
			M = Materials[Path]
			ensure(R["id"] in M["claims"],"阅读关联已变化："+Path)
			R.setdefault("materials",[]).append({K:V for K,V in M.items() if K!="claims"})


def include_supplements(Root, Records):
	"""A received appendix may live in the shared index without touching a signed claim."""
	Book = notes.load(Root)[1]
	Links = Book.get("supplements",{})
	Selected = Records.keys() & Links.keys()
	if(Selected):
		public_delivery.require_shared(Root,[notes.INDEX])
	for Key in Selected:
		Row = Records[Key]
		Link = Links[Key]
		ensure(Link["binding"]==Row["binding"],Key+" · 附录所指的原件或前提版本不同")
		for Group,Names in Link["refs"].items():
			ensure(Group in modules.GROUPS and isinstance(Names,list),"请核对附录索引："+Key)
			Entries = Row.setdefault("research",{}).setdefault(Group,{})
			for Name in Names:
				ensure(Name in Book[Group],Key+" · 附录缺少："+Name)
				Entries[Name] = deepcopy(Book[Group][Name])


def reconcile(Root, Records, New, Writes, Old, Modular, Scope, Known):
	"""Compare effective definitions. Sharing a key never grants permission to replace it."""
	Owned = {}
	Old[notes.INDEX],Book = notes.load(Root,Owned)
	Shared = False
	for Key,Row in Records.items():
		if("research" not in Row):
			continue
		# Each original may refer to the same key. Within a project it has only one definition.
		Incoming = {G:{} for G in modules.GROUPS}
		modules.registry(Incoming,({Key:Row},None))
		notes.require_shared(Root,Incoming)
		Local,Refs = {},{}
		for Group,Entries in Incoming.items():
			for Name,Item in Entries.items():
				if(Name in Book[Group]):
					ensure(Book[Group][Name]==Item,Key+" · "+Group+"."+Name+" 的定义或引用范围不同，请先核对同名条目")
					if((Modular and Key in New) or (Key not in New and Name not in Known[Key].get("research",{}).get(Group,{}))):
						Refs.setdefault(Group,[]).append(Name)
					continue
				ensure(set(Item.get("depends",[]))<=Scope,"新增依据涉及本批以外的命题，请单独核对："+Name)
				Book[Group][Name] = Item
				if(Modular and Key in New):
					Local.setdefault(Group,{})[Name] = Item
					Owned[Group].add(Name)
				else:
					Shared = True
					if(Key not in New):
						Refs.setdefault(Group,[]).append(Name)
		if(Modular and Key in New):
			New[Key] = dict(Row)
			if(Local):
				New[Key]["research"] = Local
			else:
				New[Key].pop("research")
		if(Refs):
			# A definition may already exist without a citation from this particular claim.
			Link = Book.setdefault("supplements",{}).setdefault(Key,dict(binding=Row["binding"],refs={}))
			ensure(Link["binding"]==Row["binding"],Key+" · 附录所指的原件或前提版本不同")
			for Group,Names in Refs.items():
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


def prepare(Root, New, Central, Writes, Old, *, Records=None, Modular=False, Scope=None, Known=None):
	"""Compute conflict-checked writes. The caller commits indices last under the claims lock."""
	Book = reconcile(Root,Records if Records is not None else New,New,Writes,Old,Modular,
		New.keys() if Scope is None else Scope,Known or {})
	Old[MATERIALS] = state.read_optional(local(Root,MATERIALS))
	Existing = reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")
	Merged = modules.materials([dict(M) for M in Existing],(New,None))
	if(Modular):
		return Book
	if(Merged!=Existing):
		Writes[MATERIALS] = state.json_bytes(reading.manifest(Merged))
		ensure(len(Writes[MATERIALS])<=8_000_000,"阅读索引过大："+MATERIALS)
	if(New):
		Central["claims"].extend(central_item(R) for R in New.values())
		Writes[CLAIMS] = state.json_bytes(Central)
		ensure(len(Writes[CLAIMS])<=1_000_000,"旧清单已达原有上限，须先分拆项目")
	return Book
