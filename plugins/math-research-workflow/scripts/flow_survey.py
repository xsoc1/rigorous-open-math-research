"""Plan reviewed survey edits by heading; apply only to a fresh checkout of the pinned base."""
from functools import cached_property
import re
from collections import defaultdict

from agent_review import ensure
import project_modules as modules
import public_delivery as public
from reading_materials import local
import research_check as checks
import research_notes as notes
import research_state as state


def select(View, Keys):
	if(not View.base):
		return []
	if(not hasattr(View,"survey")):
		View.survey = Survey(View)
	return View.survey.select(Keys)


GROUP = {"ref":"sources","sym":"symbols","topic":"topics"}


def appendix_plan(View, Keys, Survey):
	"""Preserve explicit ownership. Only a reviewed body, never a heading, implies a citation."""
	Selected = set(Keys)
	Known = defaultdict(set)
	Found = {}
	if(not Survey):
		return []
	for ID in Keys:
		for Data in (View.raw[ID].get("research",{}),View.survey.data.get("supplements",{}).get(ID,{}).get("refs",{})):
			for G,Items in Data.items():
				for K in Items:
					Known[G,K].add(ID)
	for Section in Survey:
		if(Section["action"] not in ("add","edit","sync")):
			continue
		Body = View.survey.basis[Section["title"]][0]
		Links = notes.LINK.findall(Body)
		Used = {K for T,K in Links if T=="claim" and K in Selected}
		Blocks = [(P,notes.LINK.findall(P)) for P in re.split(r"\n\s*\n",Body)]
		InSection = defaultdict(set)
		for _,Here in Blocks:
			Near = {K for T,K in Here if T=="claim" and K in Selected}
			for Kind,Key in Here:
				if(Kind=="claim"):
					continue
				Group = GROUP[Kind]
				Token = Kind+"-"+Key
				Item = View.survey.data[Group][Key]
				Part = Found.setdefault(Token,dict(key=Token,group=Group,id=Key,label=Item.get("name") or Item["title"],
					options=set(),near=set()))
				Part["options"].update(Used)
				InSection[Token].update(Near)
				if(Kind=="sym" and len(Used)>1 and Item["name"].startswith("$")):
					# The same notation may also be used literally beside another claim.
					for Text,Refs in Blocks:
						if(Item["name"] in Text):
							InSection[Token].update(K for T,K in Refs if T=="claim" and K in Selected)
		# A close match in one section must not erase another section's use.
		for Token,Owners in InSection.items():
			Found[Token]["near"].update(Owners or Used)
	Plan = []
	for Part in Found.values():
		Item = View.survey.data[Part["group"]][Part["id"]]
		Declared = set(Item.get("claims",[]))
		Stated = Declared & Selected
		Missing = Declared - Selected - View.before.keys()
		Existing = Known[Part["group"],Part["id"]]
		Near,Options = Part.pop("near"),Part.pop("options")
		if(Declared and not Stated and not Missing):
			if(Part["id"] not in View.registry[Part["group"]] and not Existing):
				Part.update(sync=True,explicit=True,owners=[],options=[])
				Plan.append(Part)
			continue
		Owners = (Stated or Near or Options or Selected)-Existing
		Options = (Stated or Options or Selected)-Existing
		if(Part["group"]=="symbols" and len(Options)>1):
			Part["meaning"] = Item["meaning"]
		if(Missing):
			Part["missing"] = sorted(Missing)
			Owners = set()
		if(Owners or Missing):
			Part.update(owners=sorted(Owners),options=sorted(Options),explicit=bool(Declared))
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
		if(not local(View.root,notes.PAPER).is_file()):
			return
		self.data = notes.load(View.root)[1]
		Book = notes.survey(View.root,self.data,notes.claims(View.root),Impact=self.impact,Blocks=self.sources[None],Basis=self.basis)
		if(not Book):
			return
		self.sections = Book["sections"]
		self.protected = {F["path"].casefold() for Rows in (View.before,View.rows)
			for Row in Rows.values() for F in Row["files"]}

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
		Targets = {L["id"] for K in Keys for L in View.rows[K].get("links",[]) if L["type"] in ("corrects","refutes")}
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
	for Key,Item in Seen.items():
		Files = {N:state.file_hash(local(Root,N)) if isinstance(V,list) else V for N,V in Item["files"].items()}
		Value = Item["item"]
		if(Key.startswith("claim-") and "reading_refs" in Value):
			# Carriage metadata can move to a shared ledger. Definitions are compared separately.
			Value = {K:V for K,V in Value.items() if K!="reading_refs"}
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
