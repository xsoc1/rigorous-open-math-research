"""Plan reviewed survey edits by heading; apply only to a fresh checkout of the pinned base."""
from functools import cached_property
import re
from collections import defaultdict, deque

from agent_review import ensure
import project_modules as modules
import public_delivery as public
from reading_materials import local
import research_check as checks
import manuscript_checks
import research_notes as notes
from research_kernel import edges, normalized_links
import research_state as state


def select(View, Keys, *, Portable=False):
	if(not hasattr(View,"survey")):
		View.survey = Survey(View)
	return [] if Portable else View.survey.select(Keys)


GROUP = {"ref":"sources","sym":"symbols","topic":"topics"}


def appendix_plan(View, Keys, Survey, *, Portable=False):
	"""Resolve the same explicit citations and reviewed notation for a ZIP or a PR."""
	Selected = set(Keys)
	Book = View.survey.data
	Declared = View.survey.declared
	Known = View.survey.known
	Found = {}
	def mention(Kind, Key):
		Token = Kind+"-"+Key
		Group = GROUP[Kind]
		Item = Book[Group][Key]
		return Found.setdefault(Token,dict(key=Token,group=Group,id=Key,label=Item.get("name") or Item["title"],
			options=set(),near=set(),individual=set(),direct=set()))
	# A citation with named consumers needs no nearby paragraph to travel.
	for ID in Keys:
		for Kind,Key in Declared.get(ID,()):
			mention(Kind,Key)
		for Kind,Key in View.survey.direct(ID):
			if(Key not in Book[GROUP[Kind]]):
				ensure(not Portable,ID+" · 缺少阅读定义："+Kind+"-"+Key)
				continue
			mention(Kind,Key)["direct"].add(ID)
	if(Portable):
		Titles = [S["title"] for S in View.survey.sections if not S["issues"]]
	else:
		Titles = [S["title"] for S in Survey if S["action"] in ("add","edit","sync")]
	for Title in Titles:
		Body = View.survey.basis[Title][0]
		Prose = manuscript_checks.prose(Body)
		Marks = deque(sorted(notes.chapter_marks(Prose)))
		Used = {K for _,(T,K) in Marks if T=="claim"}
		if(Portable and not Used & Selected):
			continue
		Notation = manuscript_checks.prose(Body,KeepMath=True) if len(Used)>1 else Body
		Blocks = []
		for M in re.finditer(r"[^\n]+(?:\n(?![ \t]*\n)[^\n]+)*",Prose):
			Here = []
			while(Marks and Marks[0][0]<M.end()):
				Here.append(Marks.popleft()[1])
			Blocks.append((Notation[M.start():M.end()],Here))
		InSection = defaultdict(set)
		for _,Here in Blocks:
			Near = {K for T,K in Here if T=="claim"}
			for Kind,Key in Here:
				if(Kind=="claim"):
					continue
				Part = mention(Kind,Key)
				Part["options"].update(Used & Selected)
				Owners = InSection[Part["key"]]
				Owners.update(Near)
				if(Kind=="sym" and len(Used)>1):
					Name = Book["symbols"][Key]["name"]
					if(Name.startswith("$")):
						for Text,Refs in Blocks:
							if(Name in Text):
								Owners.update(K for T,K in Refs if T=="claim")
		for Token,Owners in InSection.items():
			Found[Token]["near"].update((Owners or Used) & Selected)
			if(len(Used)==1):
				Found[Token]["individual"].update(Used & Selected)
	Plan = []
	for Part in Found.values():
		Group,Key = Part["group"],Part["id"]
		Item = Book[Group][Key]
		Stated = set(Item.get("claims",[]))
		Existing = Known.get((Group,Key),set())
		Near,Options = Part.pop("near"),Part.pop("options")
		Individual = Part.pop("individual")
		Direct = Part.pop("direct")
		if(Direct):
			ensure(not Stated or Direct<=Stated,"请核对原稿直接引用的附录归属："+Part["key"])
			Options.update(Direct)
		if(Stated):
			Owners = Options = (Stated & Selected)-Existing
			Missing = Stated-Selected-View.before.keys()
			if(not Portable and Missing):
				Part["missing"] = sorted(Missing)
				Owners = set()
			elif(not Portable and not Owners and Key not in View.registry[Group] and not Existing & Selected):
				Part.update(sync=True,explicit=True,owners=[],options=[])
				Plan.append(Part)
				continue
		elif(Existing):
			# An existing owner is evidence, not a reason to assign the remaining siblings.
			Options -= Existing
			# A separate section devoted to a single claim still documents its use.
			Owners = (Individual|Direct)-Existing
			if(Options and Near-Existing and (Portable or Existing & Selected or Key in View.registry[Group]) and not (Direct-Existing)):
				Part.update(optional=True,known=sorted(Existing))
			elif(not Owners and not Portable and not Existing & Selected and Key not in View.registry[Group]):
				Part["missing"] = sorted(Existing)
		else:
			Owners = Near|Direct
			if(not Portable and not Owners and Key not in View.registry[Group]):
				Part.update(sync=True,explicit=True,owners=[],options=[])
				Plan.append(Part)
				continue
		if(Direct-Existing):
			Part["required"] = sorted(Direct-Existing)
		if(Group=="symbols" and len(Options)>1):
			Part["meaning"] = Item["meaning"]
		if(Owners or Part.get("missing") or Part.get("optional")):
			Part.update(owners=sorted(Owners),options=sorted(Options),explicit=bool(Stated))
			Plan.append(Part)
	return Plan


def claim_inputs(Inputs):
	return {N[6:] for N in Inputs if N.startswith("claim-")}


class Survey:
	def __init__(self, View):
		self.view = View
		self.sources = {None:{}}
		self.sections = []
		self.impact = {}
		self.basis = {}
		self.reading_matches = {}
		self.direct_links = {}
		self.module_definitions = {}
		self.data = notes.load(View.root,self.module_definitions)[1]
		self.known = defaultdict(set)
		for ID,Row in View.raw.items():
			for Data in (Row.get("research",{}),self.data.get("supplements",{}).get(ID,{}).get("refs",{})):
				for G,Items in Data.items():
					for K in Items:
						self.known[G,K].add(ID)
		self.declared = defaultdict(list)
		for Kind,Group in GROUP.items():
			for Key,Item in self.data[Group].items():
				for Owner in Item.get("claims",[]):
					self.declared[Owner].append((Kind,Key))
		if(not local(View.root,notes.PAPER).is_file()):
			return
		Book = notes.survey(View.root,self.data,notes.claims(View.root),Impact=self.impact,Blocks=self.sources[None],Basis=self.basis)
		if(not Book):
			return
		self.sections = Book["sections"]
		self.protected = {F["path"].casefold() for Rows in (View.before,View.rows)
			for Row in Rows.values() for F in Row["files"]}

	def direct(self, Key):
		"""A literal link in the submitted paper is stronger evidence than proximity."""
		for F in self.view.raw[Key].get("files",[]):
			Name = F["path"]
			if(not Name.endswith(".md") or F["role"] not in ("proof","note")):
				continue
			if(Name not in self.direct_links):
				Raw = notes.read(self.view.root,Name) or b""
				Links = notes.chapter_links(Raw.decode("utf-8-sig"))
				self.direct_links[Name] = [(Kind,K) for Kind,K in Links if Kind in GROUP]
			yield from self.direct_links[Name]

	@cached_property
	def ancestor(self):
		Bases = checks.git(self.view.root,"merge-base","--all",self.view.base,"HEAD").decode().splitlines()
		ensure(len(Bases)==1,"综述有多个共同基线，请先核对分支")
		return Bases[0]

	@cached_property
	def original_tree(self):
		if(self.ancestor==self.view.base):
			return self.view.tree
		Data = checks.git(self.view.root,"ls-tree","-rz",self.ancestor,"--",notes.PAPER,modules.SURVEY)
		Tree = {}
		for Entry in filter(None,Data.split(b"\0")):
			Meta,Name = Entry.split(b"\t",1)
			Tree[Name.decode()] = Meta.decode().split()
		return Tree

	def read(self, Rev, Tree, Pages):
		Known = self.sources.setdefault(Rev,{})
		Names = sorted((Pages & Tree.keys())-Known.keys())
		for Page,Raw in checks.read_blobs(self.view.root,Tree,Names).items():
			ensure(len(Raw)<=8_000_000,"综述过大："+Page)
			Text = Raw.decode("utf-8-sig")
			Known[Page] = notes.chapter_blocks(Text) if Page==notes.PAPER else Text

	def version(self, Page, Title, Rev=None):
		Body = self.sources[Rev].get(Page)
		return Body.get(Title) if isinstance(Body,dict) else Body

	@cached_property
	def upstream(self):
		"""Check pinned chapters absent from the author's impact map without checking out a branch."""
		import research_routes
		View = self.view
		if(notes.PAPER not in View.tree):
			return {}
		Pages = {notes.PAPER}
		if(modules.MARKER in View.tree):
			# The topic behind unchanged prose can gain a claim on the target branch.
			Pages.update(P for P in View.tree if modules.SECTION.fullmatch(P))
		self.read(View.base,View.tree,Pages)
		Corrections = {}
		for Key,Row in View.before.items():
			for Link in Row.get("links",[]):
				if(Link["type"] in ("corrects","refutes")):
					Corrections.setdefault(Link["id"],[]).append(Key)
		Watched = {}
		for Page in sorted(Pages):
			Main = self.sources[View.base][Page]
			Blocks = ([(T,notes.chapter_body(B)) for T,B in Main.items()] if Page==notes.PAPER
				else [notes.split_chapter(Main,Page)])
			for Title,Body in Blocks:
				Seen = {Kind+"-"+Key for Kind,Key in notes.chapter_inputs(Body,View.before,View.registry["topics"])}
				Watched[Page,Title] = claim_inputs(Seen) | research_routes.relation_keys(View.before,Seen,Corrections)
		return Watched

	def select(self, Keys):
		View = self.view
		Selected = set(Keys)
		Targets = {Target for K in Keys for _,Target in edges(View.rows[K],"revision")}
		Rows = []
		Ahead = set()
		if(Targets & View.before.keys()):
			Ahead = {Section for Section,Used in self.upstream.items() if Targets & Used}
		for Entry in self.sections:
			Title = Entry["title"]
			Page,Inputs = self.impact[Title]
			Used = claim_inputs(Inputs)
			Affected = bool(Targets & Used) or (Page,Title) in Ahead
			Ahead.discard((Page,Title))
			if(not Used & Selected and not Affected):
				continue
			Item = dict(title=Title,path=Page)
			Rows.append(Item)
			Missing = sorted(Used-View.before.keys()-Selected)
			if(Missing and Page not in View.tree):
				Item.update(action="deferred",missing=Missing)
				continue
			if(Missing):
				Item.update(action="review",missing=Missing,reason="本节还引用本批以外的新稿："+", ".join(Missing))
			elif(Entry["issues"]):
				Item.update(action="review",reason="；".join(Entry["issues"]))
		for Page,Title in sorted(Ahead):
			Rows.append(dict(path=Page,title=Title,action="review",upstream=True,
				reason="主线有受影响的章节，本地尚未包含。请先同步主线，再核对本节："+Page))
		Pending = [I for I in Rows if "action" not in I]
		if(Pending):
			Pages = {I["path"] for I in Pending}
			self.read(View.base,View.tree,Pages)
			self.read(self.ancestor,self.original_tree,Pages)
			Files = Pages | {self.sync_path(Page) for Page in Pages}
			Hidden = public.local_only(View.root,Files)
			for Item in Pending:
				self.compare(Item,Hidden)
		return Rows

	@staticmethod
	def sync_path(Page):
		return notes.INDEX if Page==notes.PAPER else Page[:-3]+".sync.json"

	def reading_match(self, Path):
		# Compare a reading definition's text across Git checkouts. Proof bindings
		# and the actual bytes seen by the survey are still checked separately.
		if(Path not in self.reading_matches):
			View = self.view
			File = local(View.root,Path)
			Matches = View.matches(Path,File)
			if(not Matches and File.is_file() and Path.lower().endswith((".md",".txt",".tex"))):
				Raw = checks.read_blobs(View.root,View.tree,[Path])[Path]
				Matches = Raw.replace(b"\r\n",b"\n")==notes.read(View.root,Path).replace(b"\r\n",b"\n")
			self.reading_matches[Path] = Matches
		return self.reading_matches[Path]

	def compare(self, Item, Hidden):
		Page,Title = Item["path"],Item["title"]
		Sync = self.sync_path(Page)
		if(Page in Hidden or Sync in Hidden):
			Item.update(action="conflict",reason="综述或同步记录仅在本机，请核对公开范围")
			return
		View = self.view
		for Key,Used in self.basis[Title][3].items():
			Kind,_,Name = Key.partition("-")
			Group = {"ref":"sources","sym":"symbols","topic":"topics"}.get(Kind)
			if(Group and Name in View.registry[Group] and Used["item"]!=View.registry[Group][Name]):
				Item.update(action="review",reason="主线同名依据不同，先同步并核对："+Name)
				return
			Path = Used["item"].get("path")
			if(Path and Path in View.tree and not self.reading_match(Path)):
				Item.update(action="review",reason="综述依据与主线版本不同："+Path)
				return
		Main = lines(self.version(Page,Title,View.base))
		Author = lines(self.version(Page,Title))
		if(Main==Author):
			Item["action"] = "sync"
		else:
			Old = lines(self.version(Page,Title,self.ancestor))
			if(Main!=Old):
				Item.update(action="conflict",reason="主线已改动同一节，请先合并这一节并重新同步")
			elif(Main is None and Page==notes.PAPER):
				Item.update(action="conflict",reason="请保留原小节标题，新增章节请放在 research/survey")
			else:
				Item["action"] = "add" if Main is None else "edit"
			if(Main is not None or Old is not None):
				Item["comparison"] = excerpts(Old,Main,Author)
		if(Sync.casefold() in self.protected or (Main!=Author and Page.casefold() in self.protected)):
			Item.update(action="conflict",reason="综述或同步记录已绑定为原件，请另立章节")

	def apply(self, Root, Plan):
		"""Merge just the approved sections. Do not copy the local research index."""
		Updates = {}
		for Item in Plan:
			Page,Title = Item["path"],Item["title"]
			if(Item["action"]!="edit"):
				continue
			if(Page not in Updates):
				Raw = notes.read(Root,Page)
				Body = notes.chapter_blocks(Raw.decode("utf-8-sig")) if Page==notes.PAPER else {}
				Updates[Page] = Raw,Body
			Raw,Body = Updates[Page]
			Previous = Body[Title] if Body else Raw.decode("utf-8-sig")
			ensure(lines(Previous)==lines(self.version(Page,Title,self.view.base)),"综述基线变化："+Title)
			New = lines(self.version(Page,Title))
			Eol = "\r\n" if b"\r\n" in Raw else "\n"
			if(Body and Title!=next(reversed(Body)) and not New.endswith("\n")):
				New += "\n"
			Body[Title] = New.replace("\n",Eol)
		for Page,(Raw,Body) in Updates.items():
			Text = "".join(Body.values())
			if(Page==notes.PAPER):
				ensure(notes.chapter_blocks(Text)==Body,"合并后的章节边界已变化，请核对标题与代码块")
			Codec = "utf-8-sig" if Raw.startswith(b"\xef\xbb\xbf") else "utf8"
			state.atomic_write(local(Root,Page),Text.encode(Codec),Raw)
		return list(Updates)

	def recorded_file(self, Key, Entry, Name, Stamp):
		"""A clone loses mtimes. Recover the original blob, not just a size match."""
		View = self.view
		if(Name not in View.tree or len(Stamp)!=2 or not str(Stamp[1]).isdigit()):
			return False
		Rev = checks.git(View.root,"log","-1","--no-ext-diff","--no-textconv","--format=%H",
			"-S"+str(Stamp[1]),View.base,"--",notes.INDEX).decode().strip()
		if(not Rev):
			return False
		Raw = checks.git(View.root,"--literal-pathspecs","ls-tree","-z",Rev,"--",Name,notes.INDEX)
		Tree = {}
		for Line in filter(None,Raw.split(b"\0")):
			Meta,Path = Line.split(b"\t",1)
			Tree[Path.decode()] = Meta.decode().split()
		if(Tree.get(Name)!=View.tree[Name] or notes.INDEX not in Tree):
			return False
		Index = modules.decode(checks.read_blobs(View.root,Tree,[notes.INDEX])[notes.INDEX])
		return Index.get("observed",{}).get(Key)==Entry

	def portable(self, Root, Data):
		"""Replace a non-portable timestamp only for the very same observation and file."""
		for Key,Entry in Data.get("observed",{}).items():
			if(Entry!=self.data.get("observed",{}).get(Key)):
				continue
			Files = (Entry.get("value") or {}).get("files",{})
			for Name,Stamp in Files.items():
				if(not isinstance(Stamp,list)):
					continue
				Source = local(self.view.root,Name)
				Target = local(Root,Name)
				if(not Source.is_file() or not Target.is_file()):
					continue
				Stat = Source.stat()
				if(not Stamp or Stat.st_size!=Stamp[0]):
					continue
				Observed = Stamp==[Stat.st_size,str(Stat.st_mtime_ns)]
				if(Observed or self.recorded_file(Key,self.data["observed"][Key],Name,Stamp)):
					Digest = state.file_hash(Source)
					if(Digest and Digest==state.file_hash(Target)):
						Files[Name] = Digest

	def check_inputs(self, Root, Titles, Candidate):
		for Title in Titles:
			Source = inputs(self.view.root,self.basis[Title])
			ensure(Title in Candidate and Source==inputs(Root,Candidate[Title]),"综述依据与作者核对的版本不同："+Title)


def inputs(Root, Basis):
	Body,Focus,Map,Seen = Basis
	Items = {}
	Index = None
	for Key,Item in Seen.items():
		Files = {N:state.file_hash(local(Root,N)) if isinstance(V,list) else V for N,V in Item["files"].items()}
		Value = Item["item"]
		if(Key.startswith("claim-")):
			if("reading_refs" in Value):
				Value = {K:V for K,V in Value.items() if K!="reading_refs"}
			if(any(L["type"]=="corrects" for L in Value.get("links",[]))):
				from flow_materials import history_form
				if(Index is None):
					Index = notes.claims(Root)
				Value = history_form(Value,Index)
		Items[Key] = dict(Item,item=Value,files=Files)
	return Body,Focus,Map,Items


def lines(Text):
	return Text.replace("\r\n","\n") if Text is not None else None


def excerpts(Old, Main, Author):
	"""Small, plain text comparison at the first differing line, not another document store."""
	Parts = [(Text or "").splitlines() for Text in (Old,Main,Author)]
	Index = 0
	for A,B,C in zip(*Parts):
		if(A!=B or B!=C):
			break
		Index += 1
	return {K:"\n".join(Lines[Index:Index+3])[:360] for K,Lines in zip(("ancestor","main","author"),Parts)}


def blockers(Plan):
	return "；".join(I["title"]+"："+I["reason"] for I in Plan if "reason" in I)


def reserved(Name):
	Path = Name.casefold()
	return modules.SECTION.fullmatch(Path) or (Path.startswith(modules.SURVEY) and Path.endswith(".sync.json"))


def belongs(Page, Roots, Known):
	Owner = Page.removeprefix(modules.SURVEY).removesuffix(".md")
	return Owner in Roots or not any(Owner.casefold()==K.casefold() for K in Known)


def chapter_owner(Name, Text, Roots, Records):
	"""A transferable section must name the selected work, not simply mention its subject."""
	ensure(modules.SECTION.fullmatch(Name),"随稿综述须使用独立章节："+Name)
	Title,Body = notes.split_chapter(Text,Name)
	Links = list(notes.chapter_links(Body))
	Used = {K for T,K in Links if T=="claim"}
	ensure(Body and Used & set(Roots) and Used<=Records.keys(),"综述未独立关联所选稿件："+Name)
	Definitions = {(G,K) for R in Records.values() for G,Items in R.get("research",{}).items() for K in Items}
	for T,K in Links:
		if(T in GROUP):
			ensure((GROUP[T],K) in Definitions,"请先将综述附录随稿登记："+K)
	return Title


def offer(Group):
	"""Export only current, standalone author sections on an explicit co-writing request."""
	Book = Group.view.survey
	Offered = {}
	for Item in Book.sections:
		Page,Title = Item["path"],Item["title"]
		if(Page==notes.PAPER):
			continue
		Names = {K for T,K in notes.chapter_links(Item["text"]) if T=="claim"}
		if(not Names.intersection(Group.keys) or not Names<=Group.records.keys()):
			continue  # A cross-paper overview is not an independently transferable section.
		if(not belongs(Page,Group.keys,Group.view.raw)):
			continue
		if(Page in Group.paths or Page.casefold() in Book.protected):
			raise ValueError("综述已作为原件登记，请先核对："+Page)
		ensure(not Item["issues"],"请先核对并同步综述："+Title)
		public.require_shared(Group.root,[Page,Book.sync_path(Page)])
		Group.add(Page,"chapter")
		Text = Group.paths[Page].decode("utf-8-sig")
		ensure(Text==Book.version(Page,Title),"综述已变化："+Title)
		ensure(Title==chapter_owner(Page,Text,Group.keys,Group.records),"章节标题不一致："+Page)
		Offered[Page] = dict(title=Title,basis=state.digest(state.json_bytes(inputs(Group.root,Book.basis[Title]))))
	ensure(Offered,"没有可随稿发送的独立综述节；可取消合稿选项，仅发送成果")
	Group.hints = [H for H in Group.hints if H.get("target") not in Offered]
	return Offered


def check_chapters(Manifest, Blobs, Other):
	Chapters = Manifest.get("chapters",{})
	ensure(isinstance(Chapters,dict) and not Other.intersection(Chapters),"随稿综述与原件冲突")
	Titles = set()
	for Page,Entry in Chapters.items():
		ensure(Page in Blobs and isinstance(Entry,dict) and set(Entry)=={"title","basis"},"综述清单不完整")
		Text = Blobs[Page].decode("utf-8-sig")
		Title = chapter_owner(Page,Text,Manifest["roots"],Manifest["records"])
		ensure(Title==Entry["title"] and Title not in Titles,"综述标题不符或重复："+Title)
		Titles.add(Title)
		state.require_hash(Entry["basis"])
		for _,_,Path in checks.document_links(Text,Page):
			if(not isinstance(Path,tuple)):
				ensure(Path in Other and Path in Blobs,"综述引用了未随稿交付的文件："+Page)
	return Chapters


def check_destination(View, Manifest, Blobs):
	Chapters = Manifest.get("chapters",{})
	ensure(Chapters,"作者未附综述小节，可取消合稿选项，仅接收成果")
	ensure(View.modular and local(View.root,notes.PAPER).is_file(),"本项目尚未启用分节综述，可仅接收成果")
	Book = Survey(View)
	Existing = {S["title"]:S for S in Book.sections}
	Known = View.raw.keys() | Manifest["records"].keys()
	for Page,Meta in Chapters.items():
		ensure(belongs(Page,Manifest["roots"],Known),"章节路径属于其他命题，不能接入："+Page)
		Sync = Book.sync_path(Page)
		public.require_shared(View.root,[Page,Sync])
		Title = Meta["title"]
		ensure(not {Page.casefold(),Sync.casefold()} & Book.protected,"已有绑定原件，不能接入同名综述："+Page)
		if(Title in Existing):
			Section = Existing[Title]
			ensure(Section["path"]==Page and not Section["issues"] and notes.read(View.root,Page)==Blobs[Page],
				"本机已有同名或待核对的综述，保留原文："+Title)
			ensure(state.digest(state.json_bytes(inputs(View.root,Book.basis[Title])))==Meta["basis"],
				"两端综述依据不同："+Title)
		else:
			ensure(not local(View.root,Page).exists() and not local(View.root,Sync).exists(),
				"本机已有同名章节或同步记录，保留原件："+Page)


def accept_chapters(Root, Chapters):
	"""Generate acknowledgements against the actual receiving tree, inside the intake rollback."""
	Updates,Basis = {},{}
	Titles = [I["title"] for I in Chapters.values()]
	Book = notes.survey(Root,notes.load(Root)[1],notes.claims(Root),Titles,Updates,Basis=Basis)
	Pages = {S["title"]:S["path"] for S in Book["sections"]}
	for Page,Entry in Chapters.items():
		Title = Entry["title"]
		ensure(Pages.get(Title)==Page and state.digest(state.json_bytes(inputs(Root,Basis[Title])))==Entry["basis"],
			"综述所依赖的原件或关联已变化，请核对："+Title)
	ensure(all(Old is None and Name.removesuffix(".sync.json")+".md" in Chapters
		for Name,(_,Old) in Updates.items()),"不能覆盖已有的综述同步记录")
	with state.registration((local(Root,N),Raw,None) for N,(Raw,_) in Updates.items()):
		pass
