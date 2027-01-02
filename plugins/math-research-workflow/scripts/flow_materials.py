"""Select complete, independently checkable units. Never copy a research branch wholesale."""
from collections import defaultdict
from copy import deepcopy
from typing import NamedTuple
from pathlib import Path, PurePosixPath
import os
import re
import manuscript_checks
from urllib.parse import quote, urlsplit

import project_modules as modules
import flow_survey
import public_delivery as public
import research_check as checks
from research_kernel import HISTORY_LINKS, archived_link, edges
import research_notes as notes
import research_routes as routes
import research_state as state
import result_record as records
import agent_review as review
from agent_review import ensure
from reading_materials import local
from flow_assets import version, seal_file, source_details

MAX_FILE = 8_000_000
MAX_TOTAL = 64_000_000
MAX_FILES = 768
TYPES = {*manuscript_checks.MARKDOWN,".tex",".txt",".lean",".json",".tsv",".csv",".pdf",".png",".jpg",".jpeg",".bib"}
REPO = re.compile(r"[\w.-]+/[\w.-]+",re.ASCII)


def material_path(Name):
	"""One allow-list for collected files and received files, independent of host OS."""
	review.attachment(Name)
	Parts = PurePosixPath(Name)
	ensure(len(Name)<=520,"路径过长: "+Name)
	if(len(Parts.parts)==1):
		ensure(Parts.suffix.lower() in (*manuscript_checks.MARKDOWN,".lean",".tex") and not re.fullmatch(
			r"(?:readme(?:[_.-].*)?|research_map|reproduce|research_hints|security|license|changelog)\.md",Name,re.I),
			"请勿将项目入口作为交付原件: "+Name)
	ensure(not set(s.casefold() for s in Parts.parts).intersection({"state","node_modules","__pycache__","secrets","work","dist","target"}),
		"请将原件放在可分享的资料目录: "+Name)
	ensure(Parts.suffix.lower() in TYPES or Parts.name=="lean-toolchain","不能交付这种原件: "+Name)
	ensure(Parts.name.casefold() not in {"agents.md","agents.override.md","contributing.md","lakefile.lean","claim.json","modules.json","skill.md"}
		and Name.casefold() not in (public.PAGE,notes.PAPER),"资料路径与项目入口冲突: "+Name)
	return Name


def local_references(Text, Name):
	for _,Dest,Ref in checks.document_links(Text,Name):
		if(not isinstance(Ref,tuple)):
			ensure(Ref is not None,"本地引用格式无效："+Name)
			yield Dest,review.safe_name(Ref)


def lean_imports(Text):
	"""Conservative source inventory only. Actual uses come from checked proof terms."""
	Depth = 0
	for Line in Text.splitlines():
		Code = ""
		while(Line):
			if(Depth):
				Start,End = Line.find("/-"),Line.find("-/")
				if(Start<0 and End<0):
					break
				if(Start>=0 and (End<0 or Start<End)):
					Depth += 1
					Line = Line[Start+2:]
				else:
					Depth -= 1
					Line = Line[End+2:]
			else:
				Start,End = Line.find("/-"),Line.find("--")
				if(End>=0 and (Start<0 or End<Start)):
					Code += Line[:End]
					break
				if(Start<0):
					Code += Line
					break
				Code += Line[:Start]+" "
				Depth = 1
				Line = Line[Start+2:]
		Code = Code.strip()
		if(not Code or Code in ("module","prelude")):
			continue
		Match = re.fullmatch(r"(?:(?:public|meta|private)\s+)*import\s+(.+)",Code)
		if(not Match):
			ensure(not re.search(r"\bimport\b",Code),"无法确定 Lean 导入范围，请使用逐行 import")
			break
		for Name in Match[1].split():
			ensure(re.fullmatch(r"[\w.']+",Name) and all(Name.split(".")),"请核对模块名: "+Name)
			yield Name


def source_repo(Root):
	if(not (Root/".git").exists()):
		return ""
	try:
		Remote = checks.git(Root,"remote","get-url","origin").decode().strip()
	except (ValueError,FileNotFoundError):
		# A portable reader can inspect statements without Git installed.
		return ""
	Hit = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+)",Remote)
	return Hit[1].removesuffix(".git") if Hit else ""


def commit(Root):
	if((Root/".git").exists()):
		try:
			return checks.git(Root,"rev-parse","--verify","HEAD^{commit}").decode().strip()
		except ValueError:  # Newly initialized projects still support offline exchange.
			return ""
	return ""


def module_candidates(Root):
	"""No traversal of vendored caches. Only source paths visible to Git or the project."""
	if((Root/".git").exists()):
		Names = public.git_paths(Root,"ls-files","--cached","--others","--exclude-standard","-z","--","*.lean")
	else:
		Names = []
		for Folder,Dirs,Files in os.walk(Root):
			Dirs[:] = [s for s in Dirs if not s.startswith(".") and s not in ("target","node_modules","work","build","dist")
				and not (Path(Folder)/s).is_symlink()]
			Names.extend((Path(Folder)/s).relative_to(Root).as_posix() for s in Files if s.endswith(".lean"))
	Out = defaultdict(list)
	for Name in sorted(set(Names)):
		if(not public.private_path(Name) and not any(s.startswith(".") for s in Name.split("/")) and not Name.endswith("lakefile.lean")):
			Out[PurePosixPath(Name).name].append(Name)
	return Out


def literal_modules(Source):
	"""Read a single top-level tuple, not examples, comments, or computed paths."""
	import ast
	if(len(Source)>200_000):
		return set()
	try:
		Tree = ast.parse(Source.decode("utf-8-sig"))
	except (SyntaxError,ValueError,UnicodeError,RecursionError):
		return set()
	Bindings = [N for N in ast.walk(Tree) if isinstance(N,ast.Name) and N.id=="MODULES" and isinstance(N.ctx,ast.Store)]
	if(len(Bindings)!=1):
		return set()
	Known = set()
	for Node in Tree.body:
		if(not isinstance(Node,ast.Assign) or Node.targets!=Bindings or not isinstance(Node.value,ast.Tuple)):
			continue
		for Item in Node.value.elts:
			if(not isinstance(Item,ast.Constant) or not isinstance(Item.value,str)):
				return set()
			Part = re.fullmatch(r"([\w.-]+)(?:/([\w']+))?",Item.value)
			if(not Part or Part[1].startswith(".")):
				return set()
			Known.add(modules.RESULTS+Part[1]+"/verification/"+(Part[2] or Part[1])+".lean")
	return Known


def archived_modules(Root, Revision, Seal):
	"""Old reproduction lists use literal owner[/module] entries. Never execute project code."""
	Recipe = str(PurePosixPath(Seal).parent/"replay.py")
	if(not checks.git(Root,"ls-tree","-z",Revision,"--",":(literal)"+Recipe)):
		return set()
	return literal_modules(checks.git(Root,"cat-file","blob",Revision+":"+Recipe))


def relative_module(Name):
	return Name.replace(".","/")+".lean"


def same_draft(Source, Edition):
	"""When the exact draft is already in the paper, no private working ref is needed."""
	def anchors(R):
		return sorted((F.get("sha256",""),F.get("locator","")) for F in R["files"] if F["role"]=="proof")
	return (not Source.get("formal") and version(Source)==records.signature(Source)
		and all(Source.get(K)==Edition.get(K) for K in ("text","kind","needs","author_ids","interface"))
		and Source["binding"].get("parents")==Edition["binding"].get("parents")
		and anchors(Source)==anchors(Edition))


def history_form(Row, Index):
	"""Compare both carriers using the actual source version, never a guessed draft."""
	for L in Row.get("links",[]):
		if(L["type"]=="corrects" and (Source:=Index.get(L["id"])) and same_draft(Source,Row)):
			Archived = archived_link(Row,L,sameProof=True,version=version(Source))
			Projected = dict(Row,links=[E for E in Row["links"] if E!=L],
				history_links=[*Row.get("history_links",[]),Archived])
			routes.retain_links(Projected)
			return Projected
	return Row


def route_issues(View, Keys):
	Selected = set(Keys)
	for Key in Keys:
		if(View.rows[Key].get("route_issue")):
			yield Key,Key,View.rows[Key]["route_issue"]
		for Other,Role in routes.page_references(View.raw[Key]).items():
			if(Other in Selected):
				continue
			if(Role=="所属问题" and Other not in View.before):
				continue  # A purely historical link may be archived instead of retained.
			if(Other not in View.before):
				What = "请先将问题原文同步到主线，不要列作证明前提" if View.rows[Other]["kind"] in ("question","open") else "请先同步该条目或把它加入同批交付"
				yield Key,Other,f"{Key} · 主线缺少路线{Role} {Other}，{What}"
			elif(routes.endpoint_version(View.rows[Other],View.rows)!=routes.endpoint_version(View.before[Other],View.before)):
				yield Key,Other,f"{Key} · 路线{Role} {Other} 与主线版本不同，请先核对陈述和前提"


def check_refutations(View, Keys):
	"""A shared ID alone cannot establish which statement was refuted."""
	for Key in Keys:
		for Kind,Target in edges(View.rows[Key],"revision"):
			if(Kind=="refutes" and Target in View.before):
				Before,Local = View.before[Target],View.rows[Target]
				ensure(records.signature(Before)==records.signature(Local) and Before.get("binding")==Local.get("binding"),
					Key+" · 反例针对的陈述与主线版本不同，请先核对："+Target)


class ReferenceIndex:
	"""One request-local index for the list, joint selection and actual branch preflight."""
	def __init__(self, View):
		self.view = View
		self.links = {}
		self.advice = {}
		self.matches = {}
		self.owners = defaultdict(set)
		for K,Row in View.raw.items():
			if(View.modular):
				self.owners[modules.RESULTS+K+"/claim.json"].add(K)
			for F in Row.get("files",[]):
				self.owners[F["path"]].add(K)

	def documents(self, Keys, Survey, Appendix, Advice):
		"""Only selected originals and chapter edits, not unrelated sections or local notes."""
		View = self.view
		Names,Pages,Definitions = set(),set(),set()
		Reading = set()
		Docs = []
		if(not hasattr(self,"book")):
			self.book = View.survey.data if hasattr(View.survey,"data") else notes.load(View.root)[1]
		for K in Keys:
			Row = View.raw[K]
			Names.update(F["path"] for F in Row.get("files",[]))
			Reading.update(F["path"] for F in Row.get("materials",[]))
			Reading.update(self.book.get("supplements",{}).get(K,{}).get("materials",[]))
			for Data in (Row.get("research",{}),self.book.get("supplements",{}).get(K,{}).get("refs",{})):
				Definitions.update((G,Key) for G,Items in Data.items() for Key in Items)
			if(View.modular):
				Pages.add(modules.RESULTS+K+"/claim.json")
		Definitions.update((A["group"],A["id"]) for A in Appendix)
		for Group,Key in Definitions:
			if(Path:=self.book[Group][Key].get("path")):
				Names.add(Path)
		Reading.difference_update(Names)
		for Name in sorted(Names|Reading):
			if(Name.lower().endswith(manuscript_checks.MARKDOWN)):
				if(Name not in self.links):
					Text = review.read(local(View.root,Name),MAX_FILE).decode("utf-8-sig")
					self.advice[Name] = []
					self.links[Name] = list(checks.document_links(Text,Name,self.advice[Name]))
				Advice.extend(dict(path=Name,line=N,reason=M) for N,M in self.advice[Name])
				Docs.append((Name,self.links[Name]))
		for Entry in Survey:
			if(Entry["action"] not in ("add","edit","sync")):
				continue
			Name,Title = Entry["path"],Entry["title"]
			Pages.add(Name)
			if(Name not in Names):
				Block = View.survey.version(Name,Title)
				if((Name,Title) not in self.links):
					Start = 0
					if(Name==notes.PAPER):
						for Header,Earlier in View.survey.sources[None][Name].items():
							if(Header==Title):
								break
							Start += Earlier.count("\n")
					# A chapter heading names the section, not a dependency of its body.
					Warnings = []
					self.links[Name,Title] = [(Start+I,D,T) for I,D,T in checks.document_links(Block,Name,Warnings)
						if not (I==1 and isinstance(T,tuple) and T[0]!="claim" and T[1] in View.registry[flow_survey.GROUP[T[0]]])]
					self.advice[Name,Title] = [(Start+I,T) for I,T in Warnings]
				Advice.extend(dict(path=Name,line=N,reason=M) for N,M in self.advice[Name,Title])
				Docs.append((Name,self.links[Name,Title]))
		return Docs,Names|Pages|Reading,Definitions,Reading

	def same_file(self, Name):
		if(Name not in self.matches):
			self.matches[Name] = self.view.matches(Name,local(self.view.root,Name))
		return self.matches[Name]

	def problem(self, Place, Choices):
		if(len(Choices)==1):
			Other = next(iter(Choices))
			if(self.view.raw.get(Other,{}).get("kind") in review.review_evidence.DELIVERABLE):
				return dict(Place,kind="joint",include=Other,reason="本批缺少引用的原件："+Place["target"])
		return dict(Place,kind="missing",reason="请先同步引用的条目或文件："+Place["target"])

	def issues(self, Keys, Survey, Appendix, Advice):
		View = self.view
		for Key,Other,Reason in route_issues(View,Keys):
			Issue = dict(kind="context",id=Key,target=Other,reason=Reason)
			if(Key!=Other and Other not in View.before and View.raw[Other]["kind"] in review.review_evidence.DELIVERABLE):
				Issue["include"] = Other
			yield Issue
		Docs,Available,Definitions,Reading = self.documents(Keys,Survey,Appendix,Advice)
		Edits = {S["path"] for S in Survey if S["action"]=="edit"}
		for Key in Keys:
			for Link in View.raw[Key].get("links",[]):
				Other = Link["id"]
				if(Other not in Keys and Link["type"] not in HISTORY_LINKS):
					if(Other not in View.before):
						yield self.problem(dict(id=Key,target=Other),{Other})
					elif(records.signature(View.rows[Other])!=records.signature(View.before[Other])):
						yield dict(id=Key,kind="sync",target=Other,reason="引用的主线条目版本不同："+Other)
		for A in Appendix:
			if(A.get("sync")):
				yield dict(kind="sync",target=A["key"],reason="这条附录属于主线上的其他稿件，请先同步定义："+A["key"])
			for ID in A.get("missing",[]):
				if(ID not in View.before):
					yield self.problem(dict(target=A["key"]+" → "+ID),{ID})
		for Group,Key in sorted(Definitions):
			Item = self.book[Group][Key]
			for ID in sorted(set(Item.get("claims",[]))-View.before.keys()-set(Keys)):
				yield self.problem(dict(target=Group+"."+Key+" → "+ID),{ID})
			for ID in (set(Item.get("claims",[])) & View.before.keys())-set(Keys):
				if(ID not in View.rows or records.signature(View.rows[ID])!=records.signature(View.before[ID])):
					yield dict(kind="sync",target=Group+"."+Key,reason="附录关联对象与主线陈述不同："+ID)
		for Name,Links in Docs:
			for I,Dest,Target in Links:
				Place = dict(path=Name,line=I,target=Dest)
				if(isinstance(Target,tuple)):
					Kind,Key = Target
					if(Kind=="claim"):
						if(Key in Keys):
							continue
						if(Key not in View.before):
							yield self.problem(Place,{Key})
							continue
						Same = Key in View.rows and routes.endpoint_version(View.rows[Key])==routes.endpoint_version(View.before[Key])
					else:
						Group = flow_survey.GROUP[Kind]
						if(Key not in View.registry[Group]):
							if((Group,Key) not in Definitions):
								yield self.problem(Place,set())
							continue
						Entry = View.registry[Group][Key]
						Same = self.book[Group].get(Key)==Entry
						if(Same and Entry.get("path")):
							Source = Entry["path"]
							Same = View.survey.reading_match(Source) if Source in View.tree else Source in Available
							Place["target"] = Dest+" → "+Source
					if(not Same):
						yield dict(Place,kind="sync",reason="引用的陈述或原件与主线版本不同："+Place["target"])
					continue
				ensure(Target is not None,"本地引用格式无效："+Name)
				Target = review.safe_name(Target)
				if(Target in Available and (Target not in View.tree or Target in Edits)):
					continue
				Place["target"] = Target
				if(Target in View.tree):
					if(not self.same_file(Target)):
						yield dict(Place,kind="sync",reason="基线引用的原件版本不同："+Target)
				elif(Name in Reading and not Target.endswith(".lean") and source_repo(View.root)):
					# Only standalone reading files may point to a prior committed copy.
					if(checks.git(View.root,"show","HEAD:"+Target)!=review.read(local(View.root,Target),MAX_FILE)):
						yield self.problem(Place,set())
				elif(not any(N.startswith(Target+"/") for N in View.tree)):
					yield self.problem(Place,self.owners.get(Target,set()))


def reference_issues(View, Keys, Survey, Appendix, Advice=None):
	if(not hasattr(View,"reference_index")):
		View.reference_index = ReferenceIndex(View)
	return list(View.reference_index.issues(Keys,Survey,Appendix,Advice if Advice is not None else []))


class Selection(NamedTuple):
	"""Decision shared by the list, single and joint handoffs and staging.

	File materialization and the isolated Git check are intentionally later.
	There is no submitted or trusted 'ready' field in a project.
	"""
	roots: list
	closure: list
	included: list
	inherited: list
	survey: list
	appendix: list
	issues: list
	advice: list
	blocker: str


def select(View, Keys, *, Publish, WithParts=True, SourcesOnly=False):
	ensure(Keys and all(K in View.rows for K in Keys),"请选择已登记的成果")
	Roots = list(dict.fromkeys(Keys))
	All = View.closure(Roots,WithParts,SourcesOnly=SourcesOnly,Publish=Publish)
	Inherited = [K for K in All if Publish and View.integrated(K)]
	Included = sorted(set(All)-set(Inherited))
	ensure(Included,"这些版本已在基线中")
	if(SourcesOnly):
		return Selection(Roots,All,Included,Inherited,[],[],[],[],"")
	if(Publish):
		check_refutations(View,Included)
	Survey = flow_survey.select(View,Included,Portable=not Publish)
	Appendix = flow_survey.appendix_plan(View,Included,Survey,Portable=not Publish)
	Advice = []
	Issues = reference_issues(View,Included,Survey,Appendix,Advice) if Publish else []
	return Selection(Roots,All,Included,Inherited,Survey,Appendix,Issues,Advice,flow_survey.blockers(Survey))


class Collection:
	"""Materialize exactly one decision, with closed and explicitly authorized files."""
	def __init__(self, View, Keys, *, Publish=False, Repository="", WithParts=True, SourcesOnly=False, Owners=None, Plan=None):
		self.view = View
		self.root = View.root
		self.publish = Publish
		self.owners = Owners or {}
		self.plan = Plan or select(View,Keys,Publish=Publish,WithParts=WithParts,SourcesOnly=SourcesOnly)
		self.keys = self.plan.roots
		self.all = self.plan.closure
		self.inherited = self.plan.inherited
		self.selected = self.plan.included
		import proof_delivery
		proof_delivery.require_lists(View.root,[View.rows[K] for K in self.all if View.rows[K].get("formal")])
		self.inherited_files = {F["path"] for K in self.inherited for F in View.rows[K]["files"] if F["role"]=="lean"}
		self.records = {K:deepcopy(View.raw[K]) for K in self.selected}
		self.paths = {}
		self.reasons = defaultdict(set)
		self.verified = {}
		self.chapters = {}
		self.survey = self.plan.survey
		self.hints = []
		self.imports = {}
		self.external = set()
		self.context = set()
		self.commit = commit(self.root)
		self.repository = Repository or source_repo(self.root)
		if(self.repository):
			ensure(REPO.fullmatch(self.repository) and not set(self.repository.split("/"))&{".",".."},"仓库应为 owner/name")
		self.index_sources(SourcesOnly)
		if(not SourcesOnly):
			self.collect()

	def add(self, Name, Role, Digest=None):
		material_path(Name)
		if(Name not in self.paths):
			ensure(len(self.paths)<MAX_FILES,"材料过多，请拆分成较小的批次")
			Raw = review.read(local(self.root,Name),MAX_FILE)
			ensure(len(Raw)+sum(map(len,self.paths.values()))<=MAX_TOTAL,"本批过大，请分篇交付")
			self.paths[Name] = Raw
		if(Digest):
			if(Name not in self.verified):
				self.verified[Name] = state.digest(self.paths[Name])
			ensure(self.verified[Name]==Digest,"原件已变化："+Name)
		self.reasons[Name].add(Role)

	def pinned_link(self, Name):
		if(not self.commit):
			return None
		if(Name):
			review.attachment(Name)
			ensure(not public.private_path(Name),"引用指向本机资料: "+Name)
			Raw = checks.git(self.root,"show",self.commit+":"+Name)
			ensure(Raw==review.read(local(self.root,Name),MAX_FILE),"只有已提交的同版资料可改成历史链接: "+Name)
		if(not self.repository):
			return None
		return "https://github.com/"+self.repository+("/blob/" if Name else "/tree/")+self.commit+("/"+quote(Name) if Name else "")

	def reading_edges(self, Key, Record):
		Keep = []
		for Link in Record.get("links",[]):
			Other = Link["id"]
			if(Other not in self.records and (not self.publish or Other not in self.view.before)):
				self.context.add(Other)
				if(self.publish):
					ensure(Link["type"] in HISTORY_LINKS,
						"不能省略所需的关系："+Key+" → "+Other)
					Source = self.view.raw[Other]
					if(Link["type"]=="corrects" and same_draft(Source,Record)
						and all(F["state"]=="same" for F in self.view.rows[Other]["files"])):
						Record.setdefault("history_links",[]).append(archived_link(Record,Link,sameProof=True,version=version(Source)))
						self.hints.append(dict(type="same-proof",claim=Key,id=Other))
						continue
					Location = next((f["path"] for f in Source.get("files",[]) if f["role"]=="proof"),"")
					Url = self.pinned_link(Location)
					ensure(self.commit,"请先在研究分支保存所引版本："+Other)
					Anchor = dict(url=Url) if Url else dict(commit=self.commit,path=Location)
					Record.setdefault("history_links",[]).append(archived_link(Record,Link,**Anchor,version=version(Source)))
					self.hints.append(dict(type="history",claim=Key,id=Other,**Anchor))
					continue
			Keep.append(Link)
		if("links" in Record):
			Record["links"] = Keep
			routes.retain_links(Record)
		if("route_pages" in Record):
			Record["route_pages"] = {K:V for K,V in Record["route_pages"].items() if K in routes.page_references(Record)}
			if(not Record["route_pages"]):
				Record.pop("route_pages")
				Record.pop("route_local",None)
		if(routes.page_references(Record)):
			routes.freeze(self.root,Record,self.view.rows)
			self.context.update(K for K in Record.get("route_context",{}) if K not in self.records)

	def check_legacy_pages(self):
		"""A bare pack or borrow has no PR base. Do not repin a changed working copy."""
		Legacy = {K:R for K,R in self.records.items() if "route_pages" not in R and routes.page_references(R)}
		if(not Legacy or self.publish):
			return set()
		Old = checks.original(self.root,self.commit)[0] if self.commit else {}
		for _,Reason in checks.question_changes(self.root,self.view.rows,Old,self.commit,Keys=Legacy):
			raise ValueError(Reason)
		Local = set()
		for K,R in Legacy.items():
			for Q,Role in routes.page_references(R).items():
				if(Q not in Old):
					Local.add(K)
				elif(routes.endpoint_version(Old[Q],Old)!=routes.endpoint_version(self.view.rows[Q],self.view.rows)):
					raise ValueError(f"{K} · {Role} {Q} 与提交的陈述或前提不同，请核对题面")
		return Local

	def originals(self):
		Local = self.check_legacy_pages()
		for K,R in self.records.items():
			self.reading_edges(K,R)
			if(not self.publish and R.get("materials")):
				# A reading association does not opt either party into merging a chapter.
				Reading = [F for F in R["materials"] if not modules.SECTION.fullmatch(F["path"])]
				if(Reading):
					R["materials"] = Reading
				else:
					R.pop("materials")
			if(K in Local and R.get("route_pages")):
				R["route_local"] = True
			for F in R.get("files",[]):
				ensure(F.get("sha256"),K+" 的原件未绑定："+F["path"])
				self.add(F["path"],F["role"],F["sha256"])
			for F in R.get("materials",[]):
				self.add(F["path"],"reading")
			for Kind,Group in R.get("research",{}).items():
				for Name,Meta in Group.items():
					if(Meta.get("path")):
						self.add(Meta["path"],"reference")
			Build = seal_file(R)
			if(Build):
				Folder = PurePosixPath(Build["path"]).parent
				for Extra in ("README.md","lean-toolchain","material/review/sources.json"):
					Pathname = str(Folder/Extra)
					if(local(self.root,Pathname).is_file()):
						self.add(Pathname,"reading" if Extra=="README.md" else "environment")

	def index_sources(self, SourcesOnly):
		"""Reading a whole paper does not mean importing all of its Lean entry points."""
		self.bound = defaultdict(dict)
		self.pins = {}
		self.source_paths = {}
		self.exact_overlay = SourcesOnly
		self.legacy_imports = []
		self.targets = {}
		self.declared = set()
		self.entries = set(self.keys)
		for Key in self.all:
			if(Key in self.view.reported):
				self.entries.update(self.view.rows[Key]["needs"])
		for Key in self.all:
			Row = self.view.rows[Key]
			for File in Row["files"]:
				if(File["role"] in ("lean","source") and File["path"].endswith(".lean")):
					Name = File["path"]
					self.bound[PurePosixPath(Name).name][Name] = File["sha256"]
			if(Key in self.view.reported):
				self.declared.update(F["path"] for F in Row["files"] if F["path"].endswith(".lean"))
				continue
			if(Key not in (self.entries if SourcesOnly else self.records)):
				continue
			Seal = seal_file(Row)
			self.add(Seal["path"],"build",Seal["sha256"])
			Packet = review.parse(self.paths[Seal["path"]])
			Fact = Packet["roots"][Row["formal"]["root"]]
			self.targets[Key] = dict(Fact,file=records.source_name(Fact["file"]))
			# Keep the actual reviewed paths, not just a matching filename or digest.
			if(Packet.get("review_index")==3):
				def sheet(F):
					return records.load_source_sheet(F,lambda N:review.read(local(self.root,N),MAX_FILE))
				for Name,Pathname,Digest in records.source_locations(Row,Packet,self.view.rows,
					Selected=SourcesOnly,Sheet=sheet,Legacy=self.prebuilt_imports if SourcesOnly else None):
					self.source_paths.setdefault(Name,Pathname)
					ensure(self.pins.setdefault(Name,Digest)==Digest,"已核验的导入版本冲突："+Name)
			else:
				self.exact_overlay = False
				for F in ([Fact] if SourcesOnly else Packet["roots"].values()):
					for Name,Digest in F.get("source_inputs",{}).items():
						ensure(self.pins.setdefault(Name,Digest)==Digest,"已核验的导入版本冲突："+Name)

	def check_overlay(self, Files, Origins):
		"""Check each actual consumer, including imports reached through a sealed premise."""
		Entries = []
		if(len(self.all)==1):
			return Entries
		Names = {N.casefold():N for N in Files}
		Imports = {}
		# Match by the verified entry, not which copy happened to supply equal bytes.
		Digests = {self.verified[P] for P in Origins.values()}
		def sheet(F):
			return records.load_source_sheet(F,lambda N:self.paths[N] if N in self.paths else review.read(local(self.root,N),MAX_FILE))
		for Key in self.all:
			Row = self.view.rows[Key]
			if(Key in self.view.reported or not any(F["role"]=="lean" and F["sha256"] in Digests for F in Row["files"])):
				continue
			Seal = seal_file(Row)
			Packet = review.parse(self.paths[Seal["path"]]) if Seal["path"] in self.paths else sheet(Seal)
			Fact = Packet["roots"][Row["formal"]["root"]]
			Entry = records.source_name(Fact["file"])
			if(Entry not in Files):
				continue
			# Prebuilt parents can name their entry only in source_inputs or the file table.
			Recorded = records.portable_inputs({N:D for N,D in Packet.get("files",{}).items() if N.endswith(".lean")})
			Declared = records.portable_inputs(Fact.get("source_inputs",{}))
			Digest = Fact.get("source_sha256") or Declared.get(Entry) or Recorded.get(Entry)
			if(Digest and self.verified[Origins[Entry]]!=Digest):
				ensure(not any(F.get("sha256")==Digest for F in Row["files"] if F["role"]=="lean"),
					Key+" · 入口源码版本冲突："+Entry)
				continue
			if(Digest and any(F["role"]=="lean" and F.get("sha256")==Digest for F in Row["files"])):
				Entries.append((Key,Entry))
			Exact = Packet.get("review_index")==3
			if(Exact):
				Expected = {N:D for N,_,D in records.source_locations(Row,Packet,self.view.rows,
					Selected=True,Sheet=sheet,Legacy=self.prebuilt_imports)}
			else:
				# A historical receipt may list an imported helper without an individual claim.
				Expected = set(Recorded.items()) | set(Declared.items())
				Expected.update((F["path"],F["sha256"]) for F in Row["files"] if F["role"]=="lean")
			Pending,Seen = [Entry],set()
			while(Pending):
				Parent = Pending.pop()
				if(Parent in Seen):
					continue
				Seen.add(Parent)
				if(Parent not in Imports):
					Imports[Parent] = [relative_module(N) for N in lean_imports(Files[Parent].decode("utf-8-sig"))]
				for Name in Imports[Parent]:
					if(Name.casefold() not in Names):
						continue
					ensure(Names[Name.casefold()]==Name,Key+" · 导入模块大小写冲突："+Name)
					Digest = self.verified[Origins[Name]]
					if(Exact):
						ensure(Name in Expected,Key+" · 同名本地源码会遮蔽原外部模块："+Name)
						ensure(Expected[Name]==Digest,Key+" · 已核验的导入版本冲突："+Name)
					else:
						Matches = {D for N,D in Expected if ("/"+N).endswith("/"+Name)}
						ensure(not Matches or Matches=={Digest},Key+" · 同名模块版本不一致："+Name)
					Pending.append(Name)
		return Entries

	def prebuilt_imports(self, Row, Packet, Link):
		"""Old prebuilt proof: only walk imports of this exact, registered entry."""
		Entry = records.source_name(Link["source"])
		Bound = {F["path"]:F["sha256"] for F in Row["files"] if F["role"]=="lean"}
		[Root] = {N[:-len(Entry)] for N,D in Bound.items()
			if D==Link["source_sha256"] and ("/"+N).endswith("/"+Entry)}
		Recorded = records.source_files(Packet)
		Pending,Seen = [Entry],set()
		while(Pending):
			Name = Pending.pop()
			Pathname = Root+Name
			if(Name in Seen or Pathname not in Bound):
				continue
			Seen.add(Name)
			Digest = Bound[Pathname]
			ensure(Digest and Recorded.get(Name,Digest)==Digest,"旧前提与登记版本不同："+Name)
			self.add(Pathname,"import",Digest)
			yield Name,Pathname,Digest
			Pending.extend(relative_module(N) for N in lean_imports(self.paths[Pathname].decode("utf-8-sig")))

	def legacy_source(self, Options, Name):
		"""A loose working file is not provenance. Pin old helpers to the paper's Git edition."""
		Message = "未找到与旧稿同版的导入原件，请提供核验源码："+Name
		ensure(self.commit and not self.pins,Message)
		if(not hasattr(self,"editions")):
			self.editions = set()
			self.archives = set()
			self.historical = set()
			for Key in self.keys:
				Seal = seal_file(self.view.rows[Key])
				if(not Seal):
					continue
				# A reproduction list may have been published after the original receipt.
				Recipe = str(PurePosixPath(Seal["path"]).parent/"replay.py")
				Rev = checks.git(self.root,"log","-1","--no-ext-diff","--no-textconv","--format=%H",self.commit,
					"--",":(literal)"+Seal["path"],":(literal)"+Recipe).decode().strip()
				if(Rev and state.digest(checks.git(self.root,"cat-file","blob",Rev+":"+Seal["path"]))==Seal["sha256"]):
					self.editions.add(Rev)
					Folder = PurePosixPath(Seal["path"]).parent
					self.archives.add(Folder)
					Listed = archived_modules(self.root,Rev,Seal["path"])
					if(str(Folder/self.targets[Key]["file"]) in Listed):
						self.historical.update(Listed)
		Archive = [P for P in Options if PurePosixPath(P).parent in self.archives or P in self.historical]
		ensure(len(Archive)==1 and len(self.editions)==1,Message)
		[Pathname],[Revision] = Archive,self.editions
		Original = checks.git(self.root,"cat-file","blob",Revision+":"+Pathname)
		ensure(Original and len(Original)<=MAX_FILE,Message)
		self.legacy_imports.append(Name)
		return Pathname,state.digest(Original)

	def resolve_import(self, Name):
		Suffix = relative_module(Name)
		File = PurePosixPath(Suffix).name
		Pin = self.pins.get(Suffix)
		if(Suffix in self.source_paths):
			Pathname = self.source_paths[Suffix]
			self.add(Pathname,"import",Pin)
			return Pathname
		if(self.exact_overlay):
			return None  # External in this verification; a namesake must not shadow it.
		Bound = {N:D for N,D in self.bound[File].items() if ("/"+N).endswith("/"+Suffix)}
		if(Bound):
			# A conflicting draft outside the verified selection cannot shadow a bound original.
			ensure(len(set(Bound.values()))==1 and (not Pin or Pin in Bound.values()),
				"核验材料中的同名模块版本不一致："+Name)
			Pathname = min(Bound,key=lambda p:(p not in self.inherited_files,p not in self.paths,len(p),p))
			self.add(Pathname,"import",Bound[Pathname])
			return Pathname
		if(not hasattr(self.view,"lean_files")):
			self.view.lean_files = module_candidates(self.root)
		Options = [p for p in self.view.lean_files[File] if ("/"+p).endswith("/"+Suffix)]
		if(not Options):
			ensure(not Pin,"缺少本次核验实际加载的源码："+Name)
			return None
		# An older paper may import a common definition outside its own proof records.
		# Without an exact consumer pin do not guess between disagreeing copies.
		if(Pin):
			Options = [p for p in Options if state.digest(review.read(local(self.root,p),MAX_FILE))==Pin]
			ensure(Options,"找不到与核验版本一致的源码："+Name)
		else:
			Registered = {F["path"]:F["sha256"] for K in self.view.eligible for F in self.view.rows[K]["files"]
				if F["path"] in Options and F["role"] in ("lean","source") and not self.view.reason(K)}
			if(Registered):
				Pin = next(iter(Registered.values()))
			else:
				Pathname,Pin = self.legacy_source(Options,Name)
				Registered[Pathname] = Pin
			ensure(all(state.digest(review.read(local(self.root,P),MAX_FILE))==Pin for P in Options),
				"同名模块存在不同源码，须核对实际导入："+Name+" · "+", ".join(Options))
			Options = list(Registered)
		Chosen = min(Options,key=lambda p:(p not in self.paths,p not in self.view.tree,len(p),p))
		self.add(Chosen,"import",Pin)
		return Chosen

	def collect_imports(self):
		Queue = sorted(p for p in self.paths if p.endswith(".lean") and p not in self.declared)
		Seen = set()
		while(Queue):
			Pathname = Queue.pop()
			if(Pathname in Seen):
				continue
			Seen.add(Pathname)
			for Name in lean_imports(self.paths[Pathname].decode("utf-8-sig")):
				if(Name in self.imports or Name in self.external):
					continue
				Chosen = self.resolve_import(Name)
				if(Chosen):
					self.imports[Name] = Chosen
					Queue.append(Chosen)
				else:
					self.external.add(Name)

	def references(self):
		Included = {S["path"] for S in self.survey if S["action"]!="deferred"}
		for Name,Raw in list(self.paths.items()):
			if(not Name.lower().endswith(manuscript_checks.MARKDOWN)):
				continue
			for Dest,Pathname in local_references(Raw.decode("utf-8-sig"),Name):
				if(Pathname in self.paths or Pathname in Included or any(Pathname==modules.RESULTS+K+"/claim.json" for K in self.records)):
					continue
				if(self.publish and Pathname in self.view.tree):
					if(Pathname not in self.view.reference_index.matches):
						ensure(self.view.matches(Pathname,local(self.root,Pathname)),"基线引用的原件版本不同："+Pathname)
					continue
				# A prose link is not permission to collect a local source file.
				if(Pathname.endswith(".lean")):
					self.hints.append(dict(type="reference",path=Name,target=Pathname))
					continue
				if(self.publish and self.reasons[Name]=={"reading"}):
					Url = self.pinned_link(Pathname)
					if(Url):
						Location = Url+("#"+urlsplit(Dest).fragment if urlsplit(Dest).fragment else "")
						self.paths[Name] = self.paths[Name].replace(("]("+Dest+")").encode(),("]("+Location+")").encode())
						self.hints.append(dict(type="link",path=Name,target=Pathname,url=Location))
						continue
				# An evidence-bound document cannot be rewritten to fix a link.
				self.hints.append(dict(type="reference",path=Name,target=Pathname))

	def attach_appendix(self):
		View = self.view
		Have = set(self.records)|View.before.keys()
		Choices = self.owners.copy()
		Appendix = self.plan.appendix
		if(self.plan.issues):
			Issue = self.plan.issues[0]
			Loc = f" ({Issue['path']}:{Issue['line']})" if "path" in Issue else ""
			raise ValueError(Issue["reason"]+Loc)
		for Part in Appendix:
			Token,Group,Key = Part["key"],Part["group"],Part["id"]
			Owners = sorted(Choices.pop(Token,Part["owners"]))
			ensure((Owners or Part.get("optional")) and set(Part.get("required",[]))<=set(Owners)<=set(Part["options"])
				and (not Part["explicit"] or Owners==Part["owners"]),
				"附录关联与所选稿件或作者登记不符："+Token)
			if(not Owners):
				continue
			Item = deepcopy(View.survey.data[Group][Key])
			if(self.publish):
				ensure(not set(Item.get("depends",[]))-Have,"本节引用依赖未交付的声明："+Key)
			if(Key not in View.survey.module_definitions[Group]):
				public.require_shared(self.root,[notes.INDEX])
			for Owner in Owners:
				self.records[Owner].setdefault("research",{}).setdefault(Group,{})[Key] = deepcopy(Item)
			self.hints.append(dict(type="citation",id=Key,claim=Owners[0],group=Group,label=Part["label"],owners=Owners))
		ensure(not Choices,"请重新核对附录关联："+", ".join(Choices))

	def chapters_for_release(self):
		View = self.view
		for Section in self.survey:
			Page,Title = Section["path"],Section["title"]
			if(Section["action"]=="deferred"):
				self.hints.append(dict(type="deferred",path=Page,missing=Section["missing"]))
				continue
			if(Page!=notes.PAPER):
				self.chapters[Page] = Title
			if(Section["action"]=="add"):
				self.add(Page,"chapter")
				ensure(self.paths[Page].decode("utf-8-sig")==View.survey.version(Page,Title),"综述已变化："+Title)
			else:
				if(Section["action"]=="edit" and self.reasons[Page]=={"reading"}):
					# Reading links do not freeze chapters. The selected text is applied
					# separately, never passed to the immutable originals writer.
					ensure(self.paths.pop(Page).decode("utf-8-sig")==View.survey.version(Page,Title),"综述已变化："+Title)
				self.reasons[Page].add("chapter")

	def collect(self):
		import flow_catalogue
		Problems = self.plan.blocker
		ensure(not Problems,"请先处理综述："+Problems)
		flow_catalogue.include_supplements(self.root,self.records,self.view.survey.data)
		self.attach_appendix()
		for Key,Row in self.records.items():
			for Items in Row.get("research",{}).values():
				for Id,Item in Items.items():
					if("claims" in Item):
						ensure(Key in Item["claims"],Key+" · 引用范围已改变，请核对附录："+Id)
						self.context.update(set(Item["claims"])-self.records.keys())
		self.originals()
		if(self.publish):
			self.chapters_for_release()
		self.collect_imports()
		self.references()
		self.collect_imports()
		Entries = {(Group,Id) for R in self.records.values() for Group,Items in R.get("research",{}).items() for Id in Items}
		Owners = public.records_for(self.root,self.records.keys()|self.context,Entries)
		Ledgers = {N for K in self.records for N in self.view.ledgers.get(K,())}
		public.require_shared(self.root,[*self.paths,*Owners,*Ledgers])
		ensure(len(self.paths)==len({p.casefold() for p in self.paths}),"文件名大小写冲突")
		if(self.publish):
			for Name in list(self.paths):
				if(Name not in self.view.tree):
					continue
				if(self.view.matches(Name,local(self.root,Name))):
					del self.paths[Name]
				else:
					raise ValueError("主线已有不同原件，不能覆盖："+Name)

	def describe(self):
		return dict(claims=self.selected,required=self.inherited,chapters=self.chapters,survey=self.survey,legacyImports=sorted(self.legacy_imports),
			paths=sorted(self.paths),imports=self.imports,external=sorted(self.external),changes=self.hints,
			total=sum(map(len,self.paths.values())))


def sources(View, Keys, Output=None):
	"""Build a fresh source overlay. Never copy compiled modules or execute checkout files."""
	import tempfile
	Group = Collection(View,Keys,WithParts=False,SourcesOnly=True)
	Files,Inputs,Tools,Origins = {},[],defaultdict(list),{}
	def add(Name, Original):
		material_path("modules/"+Name)
		ensure(Name.endswith(".lean") and Original in Group.paths,"找不到已核对的源码："+Name)
		Data = Group.paths[Original]
		ensure(Files.setdefault(Name,Data)==Data,"同一模块有不同源码："+Name)
		Origins.setdefault(Name,Original)
	for Key in Group.all:
		Row = View.rows[Key]
		if(Key in View.reported):
			for F in Row["files"]:
				if(F["role"]!="lean"):
					continue
				Original = F["path"]
				Name = Original.removeprefix(modules.RESULTS+Key+"/").removeprefix("verification/").removeprefix("lean/")
				Group.add(Original,"lean",F["sha256"])
				add(Name,Original)
				Inputs.append(dict(id=Key,title=Row["title"],version=version(Row),file=Name,
					verification=Row["check"]["verification"],statement=Row["text"],declaration="",type="",axioms=[]))
			continue
		Tool = str(PurePosixPath(seal_file(Row)["path"]).parent/"lean-toolchain")
		if(local(View.root,Tool).is_file()):
			Group.add(Tool,"environment")
			Tools[Group.paths[Tool].decode().strip()].append(Key)
		if(Key not in Group.entries):
			continue
		F = Group.targets[Key]
		Source = next(E["path"] for E in Row["files"] if E["role"]=="lean" and E["sha256"]==F["source_sha256"]
			and PurePosixPath(E["path"]).name==PurePosixPath(F["file"]).name)
		Group.add(Source,"lean",F["source_sha256"])
		add(F["file"],Source)
		Inputs.append(dict(id=Key,title=Row["title"],version=version(Row),file=F["file"],declaration=F["declaration"],
			axioms=F["external_axioms"],statement=Row["text"],type=F["expected_type"]))
	Group.collect_imports()
	public.require_shared(View.root,Group.paths)
	for Name,Pathname in Group.imports.items():
		add(relative_module(Name),Pathname)
	ensure(Group.pins.keys()<=Files.keys(),"导入清单缺少已核验模块："+", ".join(sorted(Group.pins.keys()-Files.keys())))
	Declared = {I["file"] for I in Inputs if "verification" in I}
	ensure(not Group.exact_overlay or Group.pins.keys()|Declared==Files.keys(),"导出了此声明核验范围之外的模块")
	ensure(len(Files)==len({N.casefold() for N in Files}),"导入路径的大小写有冲突")
	Entries = Group.check_overlay(Files,Origins)
	# A source-only overlay has no executable or reusable build state.
	Result = dict(inputs=Inputs,paths=sorted(Files),toolchain=next(iter(Tools)) if len(Tools)==1 else None,external=sorted(Group.external),
		imports=sorted({"import "+I["file"][:-5].replace("/",".") for I in Inputs}),advisory=True)
	Entries.extend((I["id"],I["file"]) for I in Inputs)
	Result["sourceDetails"] = source_details(View.rows,Keys,Entries)
	Result["supportFiles"] = sorted(Files.keys()-{D["file"] for D in Result["sourceDetails"]})
	if(Tools):
		Result["toolchains"] = [dict(version=T,claims=sorted(Keys)) for T,Keys in sorted(Tools.items())]
	if(len(Tools)>1):
		Result["notice"] = "来源使用多个 Lean 版本。只导出源码，请在目标工程重新编译。"
	if(Group.legacy_imports):
		Result["legacyImports"] = sorted(Group.legacy_imports)
	if(Declared):
		Result["reported"] = sorted(Declared)
	if(Output):
		ensure(Files,"所选结果未附 Lean 源码")
		Out = Output.resolve()
		ensure(not Out.exists() and Out.parent.is_dir() and not Out.is_relative_to(View.root),"请在项目外选择新目录")
		with tempfile.TemporaryDirectory(dir=Out.parent) as Name:
			Tmp = Path(Name)/"sources"
			for Pathname,Data in Files.items():
				P = local(Tmp,Pathname)
				P.parent.mkdir(parents=True,exist_ok=True)
				review.fresh_file(P,Data)
			ensure(not Out.exists(),"目标已存在")
			Tmp.rename(Out)
		Result.update(directory=str(Out),status="saved")
	return Result
