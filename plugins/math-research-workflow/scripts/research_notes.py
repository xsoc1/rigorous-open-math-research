"""A reader's index, not a second proof ledger. No network, dispatch or implicit writes."""
from collections import defaultdict
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit

import public_delivery
import manuscript_checks
import project_modules as modules
import reading_materials as reading
from reading_materials import local, require_text
import research_state as state

INDEX = "state/research.json"
PAPER = "docs/living-survey.md"
ARCHIVE = ".research-state/surveys/"
SCHEMA = "mathdesk/research-v1"
LINK = re.compile(r"\]\(#(claim|ref|sym|topic)-([\w.-]{1,72})\)")
GROUPS = modules.GROUPS


def read(Root, Name):
	Path = local(Root,Name)
	if(Path.exists() and Path.stat().st_size>8_000_000):
		raise ValueError("oversized reader file: "+Name)
	return state.read_optional(Path)


def load(Root, Owned=None):
	Raw = read(Root,INDEX)
	Data = json.loads(Raw) if Raw is not None else dict(schema=SCHEMA,revision=0,main=[],frontier=[],topics={},sources={},symbols={})
	if(not isinstance(Data,dict) or Data.get("schema")!=SCHEMA or any(not isinstance(Data[K],dict) for K in GROUPS)):
		raise ValueError("invalid "+INDEX)
	Parts = modules.unpack(modules.files(Root))
	Owners = modules.registry(Data,Parts)
	if(Owned is not None):
		Owned.update(Owners)
	if(any(Owners.values())):
		Keys = reading.targets(Root)
		for Group,Names in Owners.items():
			for K in Names:
				validate(Root,Group,Data[Group][K],Keys,CheckFiles=False)
	for Field in ("main","frontier"):
		if(not isinstance(Data[Field],list) or not all(isinstance(K,str) for K in Data[Field])):
			raise ValueError("invalid "+Field)
	for Group in GROUPS:
		for Item in Data[Group].values():
			if(not isinstance(Item,dict) or not all(isinstance(V,str) if K not in ("claims","depends")
				else isinstance(V,list) and all(isinstance(C,str) for C in V) for K,V in Item.items())):
				raise ValueError("invalid "+Group)
	return Raw,Data


def claims(Root):
	return {C["id"]:C for C in reading.manifest_rows(Root,"state/claims.json",1_000_000,
		"mathdesk/claims-v1","claims") if not C.get("aliasOf") and C["kind"]!="handoff"}


def ids(Values, Keys):
	if(not isinstance(Values,list) or len(Values)!=len(set(Values)) or not set(Values)<=Keys):
		raise ValueError("use unique known claim IDs: "+str(Values)[:180])
	return Values


def validate(Root, Group, Item, Keys, CheckFiles=True):
	if(not isinstance(Item,dict)):
		raise ValueError("expected "+Group+" entry")
	Allowed = {"symbols":{"name","meaning"},"topics":{"title","claims","path","obstacle","revisit"},
		"sources":{"title","claims","path","status","impact","depends","locator","version","url","lead"}}
	if(Item.keys()-Allowed[Group] or not all(isinstance(V,str) for K,V in Item.items() if K not in ("claims","depends"))):
		raise ValueError("invalid fields in "+Group)
	if(Group=="symbols"):
		require_text(Item["name"],"notation",150)
		require_text(Item["meaning"],"meaning")
		return
	require_text(Item["title"],"title",500)
	if(not ids(Item["claims"],Keys)):
		raise ValueError("link to at least one question or result")
	if("path" in Item):
		if(Root is not None):
			local(Root,Item["path"])
		if(CheckFiles):
			reading.check_file(Root,Item["path"])
	if(Group=="topics"):
		if("path" not in Item):
			raise ValueError("supply the topic proof or obstruction note")
		if("revisit" in Item):
			require_text(Item["obstacle"],"obstacle")
			require_text(Item["revisit"],"revisit")
		elif("obstacle" in Item):
			raise ValueError("give the condition for revisiting this method")
		return
	if("url" in Item):
		Url = urlsplit(require_text(Item["url"],"url"))
		if(Url.scheme not in ("https","http") or not Url.hostname or Url.username or Url.password):
			raise ValueError("use an explicit public source URL")
	elif("path" not in Item):
		raise ValueError("give a source or local note")
	Status = Item["status"]
	if(Status not in ("lead","read","used","disputed","dismissed")):
		raise ValueError("unknown source status")
	require_text(Item["impact"],"mathematical use and limit")
	if(Status in ("read","used")):
		for Key in ("version","locator"):
			require_text(Item[Key],Key,500)
	ids(Item.get("depends",[]),set(Item["claims"]))
	if(Item.get("depends") and Status not in ("used","disputed")):
		raise ValueError("only a used or disputed source can have direct consumers")


def downstream(Rows, Start, *, Evidence=False):
	from result_record import evidence_needs
	Reverse = defaultdict(list)
	for K,R in Rows.items():
		for Parent in (evidence_needs(R) if Evidence else R.get("needs",[])):
			Reverse[Parent].append(K)
	Found, Todo = set(Start), list(Start)
	while(Todo):
		for K in Reverse[Todo.pop()]:
			if(K not in Found):
				Todo.append(K)
				Found.add(K)
	return sorted(Found)


def outline(Root, Data, Rows):
	Blocked = {C for S in Data["sources"].values() if S["status"]=="disputed" for C in S.get("depends",[])}
	return dict(revision=Data["revision"],main=Data["main"],frontier=Data["frontier"],topics=Data["topics"],
		sources={K:V for K,V in Data["sources"].items() if V["status"]!="dismissed"},
		affected=downstream(Rows,Blocked),hasSurvey=local(Root,PAPER).is_file())


def chapter_blocks(Text):
	"""Keep untouched chapters byte-for-byte when preparing a contribution."""
	Lines, Parts, Fence = [], [], ""
	for Line in Text.splitlines(keepends=True):
		if(not Fence and Line.startswith("## ")):
			Parts.append(Lines)
			Lines = []
		if(Line.startswith(("~~~","```"))):
			if(not Fence or Fence==Line[:3]):
				Fence = "" if Fence else Line[:3]
		Lines.append(Line)
	Parts.append(Lines)
	if(not Parts[0] or not Parts[0][0].startswith("# ")):
		raise ValueError("start "+PAPER+" with # title")
	Chapters = {}
	for Lines in Parts:
		Title = require_text(Lines[0].lstrip("# ").strip(),"heading",300)
		if(Title in Chapters):
			raise ValueError("duplicate heading: "+Title)
		Chapters[Title] = "".join(Lines)
	return Chapters


def chapter_body(Block):
	return "\n".join(Block.splitlines()[1:]).strip()


def chapters(Text):
	return {K:chapter_body(Block) for K,Block in chapter_blocks(Text).items()}


def chapter_marks(Visible):
	for Dest,Positions in manuscript_checks.link_matches(Visible):
		if(Match:=LINK.fullmatch("]("+Dest[2].strip("<>")+")")):
			for Offset in Positions:
				yield Offset,Match.groups()


def chapter_links(Body):
	return (Edge for _,Edge in chapter_marks(manuscript_checks.prose(Body)))


def chapter_inputs(Body, Rows, Topics):
	"""Text, proof premises and topic members watched by this chapter."""
	Todo = list(chapter_links(Body))
	Seen = set()
	while(Todo):
		Kind,Key = Todo.pop()
		Name = Kind+"-"+Key
		if(Name in Seen):
			continue
		Seen.add(Name)
		yield Kind,Key
		if(Kind=="claim" and Key in Rows):
			Todo.extend(("claim",P) for P in Rows[Key].get("needs",[]))
		if(Kind=="topic" and Key in Topics):
			Todo.extend(("claim",P) for P in Topics[Key]["claims"])


def split_chapter(Source, Name):
	Text = Source.strip()
	Part = chapters("# _\n"+Text)
	if(not Text.startswith("## ") or len(Part)!=2):
		raise ValueError("one ## heading per file: "+Name)
	return list(Part.items())[1]


def survey(Root, Data, Rows, Sync=None, Writes=None, Impact=None, Blocks=None, Basis=None):
	Raw = read(Root,PAPER)
	Names = modules.names(Root,Survey=True)
	if(not Raw):
		if(Sync or Names or Data.get("baseline")):
			raise ValueError("missing "+PAPER)
		return None
	Central = Raw.decode("utf-8-sig")
	Sections = chapters(Central)
	if(Blocks is not None):
		Blocks[PAPER] = chapter_blocks(Central)
	Split = {}
	for Name in Names:
		Source = read(Root,Name).decode("utf-8-sig")
		if(Blocks is not None):
			Blocks[Name] = Source
		Title,Body = split_chapter(Source,Name)
		if(Title in Sections or not Body):
			raise ValueError("duplicate or empty section: "+Title)
		Sections[Title] = Body
		Split[Title] = Name[:-3]+".sync.json"
	Base = Data.get("baseline",{})
	Pool = Data.get("observed",{})
	if(Sync is not None):
		Sync = list(Sections) if Sync=="*" else ids(Sync,set(Sections))
		if(not Sync):
			raise ValueError("choose sections for sync")
		if(set(Sync)-Split.keys()):
			Base = Data["baseline"] = {K:V for K,V in Base.items() if K in Sections and K not in Split}
			Data["observed"] = Pool
	Watch, Bad, Cited, Originals = {}, {}, {}, {}
	Corrections = defaultdict(list)
	for R in Rows.values():
		for L in R.get("links",[]):
			if(L["type"] in ("corrects","refutes")):
				Corrections[L["id"]].append(R["id"])
	Affected = set(outline(Root,Data,Rows)["affected"])

	def watch(Kind, Key):
		Name = Kind+"-"+Key
		if(Name in Watch):
			return
		Item = {"claim":Rows,"sym":Data["symbols"],"ref":Data["sources"],"topic":Data["topics"]}[Kind].get(Key)
		if(not Item and Name=="claim-Q1" and not Rows and "Q1" in reading.targets(Root)):
			Item = {"kind":"question","text":(read(Root,"state/overview.md") or b"").decode("utf-8-sig")}
		if(not Item):
			Bad[Name] = "缺少关联条目 "+Key
			return
		if(Kind=="ref"):
			Cited[Key] = Item
			if(Item["status"] not in ("read","used")):
				Bad[Name] = "来源尚未核对或有争议: "+Item["title"]
		if(Kind=="claim" and (Key in Affected or Item["kind"]=="withdrawn")):
			Bad[Name] = "暂停引用: "+Item["title"]
		Paths = [Item["path"]] if "path" in Item else []
		if(Kind=="claim"):
			Paths += [F["path"] for F in Item.get("files",[]) if F["role"] in ("proof","source","note")]
		Files = {}
		for Path in Paths:
			File = local(Root,Path)
			if(not File.is_file()):
				Bad[Name] = "原件缺失: "+Path
			else:
				Info = File.stat()
				# Portable integrity binding: a fresh checkout has different mtimes.
				# Keep old observations valid until the corresponding section is synced.
				Saved = (Pool.get(Name,{}).get("value") or {}).get("files",{}).get(Path)
				if(Title in Split or isinstance(Saved,str) or (Sync and (not Saved or Title in Sync))):
					if(Path not in Originals):
						Originals[Path] = state.file_hash(File)
					Files[Path] = Originals[Path]
				else:
					Files[Path] = [Info.st_size,str(Info.st_mtime_ns)]
		# Map inputs already watch the referenced statements. Exporting a legacy
		# route with its transport pins must not invalidate a reviewed chapter.
		if(Kind=="claim" and ("route_context" in Item or "route_pages" in Item)):
			Item = {K:V for K,V in Item.items() if K not in ("route_context","route_pages","route_local")}
		Watch[Name] = dict(item=Item,files=Files,corrections=Corrections[Key] if Kind=="claim" else [])

	Result = []
	for Title, Body in Sections.items():
		if(Title in Split and Title==next(iter(Split))):
			Watch.clear()  # Older central sections can still use legacy observations.
		Seen = set()
		for Kind,Key in chapter_inputs(Body,Rows,Data["topics"]):
			Seen.add(Kind+"-"+Key)
			watch(Kind,Key)
		# A widely used premise is stored once. Syncing one section must not
		# acknowledge the same changed premise in every other section.
		Inputs = {}
		for K in sorted(Seen):
			if(Title in Split):
				Inputs[K] = state.digest(state.json_bytes(Watch.get(K)))
				continue
			Previous = Pool.get(K,{})
			if(Previous.get("value")!=Watch.get(K)):
				Previous = dict(revision=Data["revision"]+1,value=Watch.get(K))
				if(Sync and Title in Sync):
					Pool[K] = Previous
			Inputs[K] = Previous.get("revision")
		Current = dict(text=Body,inputs=Inputs)
		if(not Result):
			Current["focus"] = [Data["main"],Data["frontier"]]
		Problems = [Bad[K] for K in sorted(Seen & Bad.keys())]
		Before = Base.get(Title,{})
		if(Title in Split):
			# Acknowledgement belongs to one chapter, including all transitive inputs.
			Old = read(Root,Split[Title])
			try:
				Before = json.loads(Old,object_pairs_hook=modules.unique) if Old is not None else {}
			except (ValueError,RecursionError):
				Before = None
			Current["text"] = state.digest(state.json_bytes([Title,Body]))
		if(not isinstance(Before,dict) or Before and not isinstance(Before.get("inputs"),dict)):
			Before = {}
			if(not Sync or Title not in Sync):
				Problems.append("本节同步记录不完整，请核对后重新同步："+Split.get(Title,INDEX))
		# Earlier surveys predate map tracking. Activate per chapter when actually read.
		Watched = set() if Impact is not None else None
		if(Basis is not None or Impact is not None or "map" in Before or (Sync and Title in Sync)):
			import research_routes
			Stamp = research_routes.relation_inputs(Rows,Seen,Corrections,Affected,Watched=Watched)
			if(Basis is not None):
				Basis[Title] = (Body,Current.get("focus"),Stamp,{K:Watch[K] for K in Seen if K in Watch})
			if(Stamp):
				Current["map"] = Stamp
			if("map" in Before and Stamp!=Before["map"] and not (Sync and Title in Sync)):
				Problems.append("路线的目标、条件、实例或反例有变化")
		if(Sync and Title in Sync):
			if(Problems):
				raise ValueError(Title+": "+Problems[0])
			if(Title not in Split):
				Base[Title] = Current
			elif(Writes is not None and Current!=Before):
				Writes[Split[Title]] = (state.json_bytes(Current),Old)
			Before = Current
		if(Before.get("text")!=Current["text"]):
			Problems.append("正文待核对")
		if(Before and Before.get("focus")!=Current.get("focus")):
			Problems.append("主要成果或前沿有变化")
		for K,Value in Current["inputs"].items():
			if(Before and K in Watch and Before["inputs"].get(K)!=Value):
				Item = Watch[K]["item"]
				Problems.append("依据有变化: "+str(Item.get("title") or Item.get("name") or K))
		if(Impact is not None):
			Page = Split[Title].removesuffix(".sync.json")+".md" if Title in Split else PAPER
			Impact[Title] = (Page,Seen | {"claim-"+K for K in Watched})
		Result.append(dict(title=Title,text=Body,issues=Problems,
			path=Split[Title].removesuffix(".sync.json")+".md" if Title in Split else PAPER))
	if(Sync and set(Sync)-Split.keys()):
		Used = {K for Section in Base.values() if isinstance(Section,dict)
			and isinstance(Section.get("inputs"),dict) for K in Section["inputs"]}
		for K in Pool.keys()-Used:
			del Pool[K]
	return dict(sections=Result,symbols=Data["symbols"],sources=Cited,
		updated=datetime.fromtimestamp(max(local(Root,N).stat().st_mtime for N in [PAPER,*Names]),timezone.utc).isoformat(),
		synced=Data.get("synced"),history=Data.get("history",[]))


def summary(Root, Data=None, Rows=None, Book=None, *, Focus=None):
	if(Data is None):
		Data = load(Root)[1]
	Rows = claims(Root) if Rows is None else Rows
	View = outline(Root,Data,Rows)
	if(Book is None):
		Book = survey(Root,Data,Rows)
	Result = dict(revision=View["revision"],main=View["main"][:5],frontier=View["frontier"][:5],
		gaps=[(Rows[K].get("gap") or Rows[K].get("text") or "")[:320] for K in View["frontier"][:3] if K in Rows],
		affected=View["affected"],topics=list(View["topics"])[:4],
		leads=[K for K,V in View["sources"].items() if V["status"]=="lead"][:4],
		survey=PAPER if Book else None,revisit=[S["title"] for S in Book["sections"] if S["issues"]] if Book else [])
	if(any(R.get("assembly") for R in Rows.values())):
		import proof_assembly
		Goals = proof_assembly.affected_targets(Rows,Focus) if Focus else [
			K for K,R in Rows.items() if "assembly" in R and R["kind"]!="withdrawn"]
		if(Goals):
			Goals.sort(key=lambda K:(K!=Focus,Rows[K]["assembly"]["result"] in Rows))
			Result["assemblies"] = proof_assembly.hints(Root,Rows,Keys=Goals[:3])
			Result["other_assemblies"] = max(0,len(Goals)-3)
	Unlinked = [K for K,R in Rows.items() if R["kind"]=="counterexample" and
		not any(L["type"]=="refutes" for L in R.get("links",[]))]
	if(Unlinked):
		# An unlinked example has no goal to filter by. Keep it visible on resume.
		Result["unlinked_counterexamples"] = ([Focus] if Focus in Unlinked else Unlinked[:3])
		if(len(Unlinked)>len(Result["unlinked_counterexamples"])):
			Result["other_unlinked_counterexamples"] = len(Unlinked)-len(Result["unlinked_counterexamples"])
	if(any("proposed_route" in R or "route" in R for R in Rows.values()) or (Focus and any(R["kind"]=="counterexample" for R in Rows.values()))):
		import research_routes, result_record
		Routes = research_routes.brief(Root,result_record.catalog(Root),Focus,View["affected"],View["frontier"])
		if(Routes):
			Result["routes"] = Routes
	return Result


def archive(Root, Key):
	if(not re.fullmatch(r"[0-9a-f]{32}",Key)):
		raise ValueError("invalid survey revision")
	return json.loads(read(Root,ARCHIVE+Key+".json"))


def require_shared(Root, Groups):
	Names = {I["path"] for G in GROUPS for I in Groups.get(G,{}).values() if I and "path" in I}
	Hidden = public_delivery.local_only(Root,Names)
	if(Hidden):
		raise ValueError("共享引文或专题不能引用本机材料："+min(Hidden)+"。用 link 关联本机文件，或引用可共享的原文。")


def shared_index(Data, Owned):
	"""Module-owned definitions must not be written into the central index."""
	return state.json_bytes(dict(Data,**{G:{K:V for K,V in Data[G].items() if K not in Owned[G]} for G in GROUPS}))


def apply(Root, Request):
	import uuid
	if(not isinstance(Request,dict) or not Request or Request.keys()-{"base","main","frontier","sync",*GROUPS}):
		raise ValueError("expected main, frontier, topics, sources, symbols or sync")
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		Owned,Writes = {},{}
		Old,Data = load(Root,Owned)

		def shared():
			return shared_index(Data,Owned)

		Original = shared()
		if(Request.get("base",Data["revision"])!=Data["revision"]):
			raise ValueError("research index changed, read brief first")
		Rows = claims(Root)
		Keys = reading.targets(Root)
		for Key in ("main","frontier"):
			if(Key in Request):
				Data[Key] = ids(Request[Key],Keys)
		Links = []
		Reading = None
		for Group in GROUPS:
			Patch = Request.get(Group,{})
			if(not isinstance(Patch,dict)):
				raise ValueError("supply keyed "+Group)
			for Key,Item in Patch.items():
				if(Key in Owned[Group]):
					raise ValueError("edit the owning result module: "+Key)
				if(not re.fullmatch(r"[\w.-]{1,72}",Key)):
					raise ValueError("use stable short keys")
				if(Item is None):
					if(Group=="sources" and Data[Group][Key].get("depends")):
						raise ValueError("retain cited versions for downstream review")
					del Data[Group][Key]
					continue
				if(Group=="sources" and isinstance(Item,dict)):
					if(Item.get("path") and not {"title","impact","claims"}<=Item.keys()):
						if(Reading is None):
							Reading = {M["path"]:M for M in reading.manifest_rows(Root,"state/materials.json",8_000_000,reading.SCHEMA,"items")}
						Existing = Reading.get(Item["path"])
						if(Existing):
							Item = dict({"title":Existing["title"],"claims":Existing["claims"],"impact":Existing["usage"]},**Item)
					Prior = Data[Group].get(Key,{})
					if(Prior.get("depends") and not set(Prior["depends"])<=set(Item.get("depends",[]))):
						raise ValueError("preserve earlier dependency links")
				validate(Root,Group,Item,Keys)
				Data[Group][Key] = Item
			# The first sync also covers a hand-authored index, not only CLI additions.
			Pending = Data[Group] if "sync" in Request and not Data.get("baseline") else Patch
			for Key,Item in Pending.items():
				if(Key not in Owned[Group] and Item and "path" in Item and Group!="symbols"):
					Item = Data[Group][Key]
					Links.append(dict(path=Item["path"],claims=Item["claims"],title=Item["title"][:180],
						group="文献" if Group=="sources" else "手稿",usage=(Item.get("impact") or Item.get("obstacle") or Item["title"])[:500]))
		require_shared(Root,Request)
		Book,SnapshotKey = None,None
		if("sync" in Request):
			if(Request["sync"] is None):
				raise ValueError("supply section headings")
			Book = survey(Root,Data,Rows,Request["sync"],Writes)
			if(not Book or not Request["sync"]):
				raise ValueError("supply a survey and headings")
			if(shared()!=Original):
				SnapshotKey = uuid.uuid4().hex
				Date = Data["synced"] = state.utc_now()
				Book.update(synced=Date,history=[])
				Data.setdefault("history",[]).append(dict(key=SnapshotKey,date=Date))
		Changed = shared()!=Original
		if(Changed):
			Data["revision"] += 1
		Payload = shared()
		if(len(Payload)>8_000_000):
			raise ValueError("research index exceeds 8 MB")
		Book = Book or survey(Root,Data,Rows)
		Report = summary(Root,Data,Rows,Book)
		for Name,(Body,Prior) in Writes.items():
			state.atomic_write(local(Root,Name),Body,Prior)
		if(Writes):
			Report["sections"] = list(Writes)
		if(Links and (Changed or Request.keys() & set(GROUPS))):
			reading.merge(Root,Links,KeepMetadata=True)
		if(Changed):
			if(SnapshotKey):
				state.atomic_write(local(Root,ARCHIVE+SnapshotKey+".json"),state.json_bytes(Book),None)
			state.atomic_write(local(Root,INDEX),Payload,Old)
		if((Root/".git").exists() and (Changed or not modules.names(Root,Survey=True))):
			Report["github"] = public_delivery.refresh(Root,Book,Rows,Data["topics"],LINK)
		return Report


def publication(Root, Extra=None):
	"""Repair a projection without changing research revisions or review status."""
	if(not (Root/".git").exists()):
		raise ValueError("use a Git project root")
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		Data = load(Root)[1]
		Rows = claims(Root)
		if(Extra):
			Bound = {F["path"].casefold() for R in Rows.values() for F in R.get("files",[])}
			Bound.update(I["path"].casefold() for I in reading.manifest_rows(Root,"state/materials.json",
				8_000_000,reading.SCHEMA,"items"))
			for Group in ("sources","topics"):
				Bound.update(I["path"].casefold() for I in Data[Group].values() if "path" in I)
			if(any(P.casefold() in Bound for P in Extra)):
				raise ValueError("registered material; review its public replacement first")
		Book = survey(Root,Data,Rows)
		Report = dict(added=public_delivery.protect(Root,Extra)) if Extra else {}
		Report["github"] = public_delivery.refresh(Root,Book,Rows,Data["topics"],LINK)
		return Report
