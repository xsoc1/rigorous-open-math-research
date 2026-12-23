"""Read and write the established central ledgers, without enabling modules."""
import project_modules as modules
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


def prepare(Root, New, Central, Writes, Old):
	"""Compute conflict-checked writes. The caller commits indices last under the claims lock."""
	Raw,Book = notes.load(Root)
	Old[notes.INDEX] = Raw
	Old[MATERIALS] = state.read_optional(local(Root,MATERIALS))
	Existing = reading.manifest_rows(Root,MATERIALS,8_000_000,reading.SCHEMA,"items")
	# Merge identical reading links but never overwrite a source or symbol.
	Parts = (New,None)
	Merged = modules.materials([dict(M) for M in Existing],Parts)
	Owned = modules.registry(Book,Parts)
	if(any(Owned.values())):
		Book["revision"] += 1
		Writes[notes.INDEX] = state.json_bytes(Book)
	if(Merged!=Existing):
		Writes[MATERIALS] = state.json_bytes(reading.manifest(Merged))
	for Name in (MATERIALS,notes.INDEX):
		if(Name in Writes):
			ensure(len(Writes[Name])<=8_000_000,"阅读索引过大："+Name)
	if(New):
		Central["claims"].extend(central_item(R) for R in New.values())
		Writes[CLAIMS] = state.json_bytes(Central)
		ensure(len(Writes[CLAIMS])<=1_000_000,"旧清单已达原有上限，须先分拆项目")
	return Book
