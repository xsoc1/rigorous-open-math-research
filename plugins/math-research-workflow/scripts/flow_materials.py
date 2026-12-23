"""Select complete, independently checkable units. Never copy a research branch wholesale."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path, PurePosixPath
import os
import posixpath
import re
from urllib.parse import quote, unquote, urlsplit

import project_modules as modules
import public_delivery as public
import research_check as checks
import research_notes as notes
import research_state as state
import result_record as records
import agent_review as review
from agent_review import ensure
from reading_materials import local
from flow_assets import version, seal_file

MAX_FILE = 8_000_000
MAX_TOTAL = 64_000_000
MAX_FILES = 768
TYPES = {".md",".tex",".txt",".lean",".json",".tsv",".csv",".pdf",".png",".jpg",".jpeg",".bib"}
LINK = re.compile(r"\]\((?:<([^<>\n]+)>|([^()\s]+))\)")
REPO = re.compile(r"[\w.-]+/[\w.-]+",re.ASCII)


def material_path(Name):
	"""One allow-list for collected files and received files, independent of host OS."""
	review.attachment(Name)
	Parts = PurePosixPath(Name)
	ensure(len(Parts.parts)>1 and len(Name)<=520 and not public.private_path(Name),"本机材料不能交付: "+Name)
	ensure(not set(s.casefold() for s in Parts.parts).intersection({"state","node_modules","__pycache__","secrets","work","dist","target"}),
		"请将原件放在可分享的资料目录: "+Name)
	ensure(Parts.suffix.lower() in TYPES or Parts.name=="lean-toolchain","不能交付这种原件: "+Name)
	ensure(Parts.name.casefold() not in {"agents.md","agents.override.md","contributing.md","lakefile.lean","claim.json","modules.json","skill.md"}
		and Name.casefold() not in (public.PAGE,notes.PAPER),"资料路径与项目入口冲突: "+Name)
	return Name


def local_references(Text, Name):
	"""Match the reader's inline local links, without treating code blocks as links."""
	Fence = ""
	for Line in Text.splitlines():
		if(Line.startswith(("~~~","```"))):
			if(not Fence or Line.startswith(Fence)):
				Fence = "" if Fence else Line[:3]
			continue
		if(Fence):
			continue
		for Match in LINK.finditer(Line):
			Target = Match[1] or Match[2]
			Url = urlsplit(Target)
			if(not Url.scheme and not Url.netloc and Url.path and not Url.path.startswith("/")):
				File = posixpath.normpath(posixpath.join(posixpath.dirname(Name),unquote(Url.path)))
				yield Target,review.safe_name(File)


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


class Collection:
	"""Closed selection of proof records plus the necessary, explicitly identified files."""
	def __init__(self, View, Keys, *, Publish=False, Repository="", WithParts=True):
		ensure(Keys and all(k in View.rows for k in Keys),"请选择已登记的成果")
		self.view = View
		self.root = View.root
		self.publish = Publish
		self.keys = list(dict.fromkeys(Keys))
		self.all = View.closure(self.keys,WithParts)
		import proof_delivery
		proof_delivery.require_lists(View.root,[View.rows[K] for K in self.all])
		self.inherited = [K for K in self.all if Publish and View.integrated(K)]
		self.inherited_files = {F["path"] for K in self.inherited for F in View.rows[K]["files"] if F["role"]=="lean"}
		self.selected = sorted(set(self.all)-set(self.inherited))
		ensure(self.selected,"这些版本已在基线中")
		self.records = {K:deepcopy(View.raw[K]) for K in self.selected}
		self.paths = {}
		self.reasons = defaultdict(set)
		self.chapters = {}
		self.hints = []
		self.imports = {}
		self.external = set()
		self.context = set()
		self.commit = commit(self.root)
		self.repository = Repository or source_repo(self.root)
		if(self.repository):
			ensure(REPO.fullmatch(self.repository) and not set(self.repository.split("/"))&{".",".."},"仓库应为 owner/name")
		self.collect()

	def add(self, Name, Role, Digest=None):
		material_path(Name)
		if(Name not in self.paths):
			ensure(len(self.paths)<MAX_FILES,"材料过多，请拆分成较小的批次")
			Raw = review.read(local(self.root,Name),MAX_FILE)
			ensure(len(Raw)+sum(map(len,self.paths.values()))<=MAX_TOTAL,"本批过大，请分篇交付")
			self.paths[Name] = Raw
		if(Digest):
			ensure(state.digest(self.paths[Name])==Digest,"原件已变化："+Name)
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
			if(Other not in self.records and Other not in self.view.before):
				self.context.add(Other)
				if(self.publish):
					ensure(Link["type"] in ("corrects","related","generalizes","specializes","question"),
						"不能省略所需的关系："+Key+" → "+Other)
					Source = self.view.raw[Other]
					if(Link["type"]=="corrects" and same_draft(Source,Record)
						and all(F["state"]=="same" for F in self.view.rows[Other]["files"])):
						Record.setdefault("history_links",[]).append(dict(Link,sameProof=True,version=version(Source)))
						self.hints.append(dict(type="same-proof",claim=Key,id=Other))
						continue
					Location = next((f["path"] for f in Source.get("files",[]) if f["role"]=="proof"),"")
					Url = self.pinned_link(Location)
					ensure(self.commit,"请先在研究分支保存所引版本："+Other)
					Anchor = dict(url=Url) if Url else dict(commit=self.commit,path=Location)
					Record.setdefault("history_links",[]).append(dict(Link,**Anchor,version=version(Source)))
					self.hints.append(dict(type="history",claim=Key,id=Other,**Anchor))
					continue
			Keep.append(Link)
		if("links" in Record):
			Record["links"] = Keep

	def originals(self):
		for K,R in self.records.items():
			self.reading_edges(K,R)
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

	def collect_imports(self):
		Queue = sorted(p for p in self.paths if p.endswith(".lean"))
		if(not Queue):
			return
		if(not hasattr(self.view,"lean_files")):
			self.view.lean_files = module_candidates(self.root)
		Seen = set()
		while(Queue):
			Pathname = Queue.pop()
			if(Pathname in Seen):
				continue
			Seen.add(Pathname)
			for Name in lean_imports(self.paths[Pathname].decode("utf-8-sig")):
				if(Name in self.imports):
					continue
				Suffix = relative_module(Name)
				Options = [p for p in self.view.lean_files[Suffix.rsplit("/",1)[-1]]
					if p==Suffix or p.endswith("/"+Suffix)]
				if(not Options):
					self.external.add(Name)
					continue
				# Prefer the actual upstream source over an identical build copy from a draft.
				Chosen = min(Options,key=lambda p:(p not in self.inherited_files,p not in self.paths,
					p not in self.view.tree,len(p),p))
				Data = review.read(local(self.root,Chosen),MAX_FILE)
				for Other in Options:
					ensure(Chosen==Other or review.read(local(self.root,Other),MAX_FILE)==Data,
						"同名模块存在不同源码，须核对实际导入："+Name+" · "+", ".join(Options))
				self.imports[Name] = Chosen
				self.add(Chosen,"import")
				Queue.append(Chosen)

	def references(self):
		for Name,Raw in list(self.paths.items()):
			if(not Name.endswith(".md")):
				continue
			for Dest,Pathname in local_references(Raw.decode("utf-8-sig"),Name):
				if(Pathname in self.paths or any(Pathname==modules.RESULTS+K+"/claim.json" for K in self.records)):
					continue
				if(self.publish and Pathname in self.view.tree):
					ensure(self.view.matches(Pathname,local(self.root,Pathname)),"基线引用的原件版本不同："+Pathname)
					continue
				if(Pathname.endswith(".lean") and local(self.root,Pathname).is_file()):
					self.add(Pathname,"import")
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

	def chapters_for_release(self):
		if(not self.view.modular or not modules.names(self.root,Survey=True)):
			return
		View = self.view
		if(not hasattr(View,"book")):
			View.data = notes.load(self.root)[1]
			View.impact = {}
			Book = notes.survey(self.root,View.data,notes.claims(self.root),Impact=View.impact)
			View.book = {s["title"]:s for s in Book["sections"]}
		Have = set(self.records)|View.before.keys()
		for Title,Section in View.book.items():
			Page,Inputs = View.impact[Title]
			if(not modules.SECTION.fullmatch(Page)):
				continue
			Raw = review.read(local(self.root,Page))
			Links = notes.LINK.findall(Raw.decode("utf-8-sig"))
			Used = {v for t,v in Links if t=="claim"}
			if(not Used.intersection(self.selected)):
				continue
			if(Used-Have):
				self.hints.append(dict(type="deferred",path=Page,missing=sorted(Used-Have)))
				continue
			ensure(not Section["issues"],"先核对受影响的综述："+Title+" · "+"；".join(Section["issues"]))
			for Kind,Key in Links:
				if(Kind=="claim"):
					continue
				Group = {"ref":"sources","topic":"topics","sym":"symbols"}[Kind]
				Entry = View.data[Group][Key]
				if(Key in View.registry[Group]):
					ensure(Entry==View.registry[Group][Key],"主线中的同名引用不同："+Key)
					continue
				if(any(Key in R.get("research",{}).get(Group,{}) for R in self.records.values())):
					continue
				# A citation may belong to a former draft. Move only reading metadata,
				# never manufacture a new proof citation for the successor.
				Item = deepcopy(Entry)
				ensure(not set(Item.get("depends",[]))-Have,"本节引用依赖未交付的声明："+Key)
				Owner = next(K for K in self.selected if K in Used)
				if("claims" in Item):
					Item["claims"] = [K for K in Item["claims"] if K in Have] or [Owner]
				self.records[Owner].setdefault("research",{}).setdefault(Group,{})[Key] = Item
				if(Item.get("path")):
					self.add(Item["path"],"reference")
				self.hints.append(dict(type="citation",id=Key,claim=Owner))
			self.chapters[Page] = Title
			self.add(Page,"chapter")

	def collect(self):
		self.originals()
		if(self.publish):
			self.chapters_for_release()
		self.collect_imports()
		self.references()
		self.collect_imports()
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
		return dict(claims=self.selected,required=self.inherited,chapters=self.chapters,
			paths=sorted(self.paths),imports=self.imports,external=sorted(self.external),changes=self.hints,
			total=sum(map(len,self.paths.values())))


def sources(View, Keys, Output=None):
	"""Build a fresh source overlay. Never copy compiled modules or execute checkout files."""
	import tempfile
	Group = Collection(View,Keys,WithParts=False)
	Files,Inputs,Tools = {},[],set()
	def add(Name, Original):
		material_path("modules/"+Name)
		ensure(Name.endswith(".lean") and Original in Group.paths,"找不到已核对的源码："+Name)
		Data = Group.paths[Original]
		ensure(Files.setdefault(Name,Data)==Data,"同一模块有不同源码："+Name)
	for Key in Group.all:
		R = View.rows[Key]
		Seal = seal_file(R)
		P = review.parse(Group.paths[Seal["path"]])
		F = P["roots"][R["formal"]["root"]]
		Source = next(E["path"] for E in R["files"] if E["role"]=="lean" and E["sha256"]==F["source_sha256"]
			and PurePosixPath(E["path"]).name==PurePosixPath(F["file"]).name)
		add(F["file"],Source)
		if(Key in Keys):
			Inputs.append(dict(id=Key,title=R["title"],version=version(R),file=F["file"],declaration=F["declaration"],
				axioms=F["external_axioms"],statement=R["text"],type=F["expected_type"]))
		Tool = str(PurePosixPath(Seal["path"]).parent/"lean-toolchain")
		if(Tool in Group.paths):
			Tools.add(Group.paths[Tool].decode().strip())
	for Name,Pathname in Group.imports.items():
		add(relative_module(Name),Pathname)
	ensure(len(Files)==len({N.casefold() for N in Files}),"导入路径的大小写有冲突")
	ensure(len(Tools)<=1,"上游工具链不一致，请按目标版本重新核对源码")
	Result = dict(inputs=Inputs,paths=sorted(Files),toolchain=next(iter(Tools),None),external=sorted(Group.external),
		imports=sorted({"import "+I["file"][:-5].replace("/",".") for I in Inputs}),advisory=True)
	if(Output):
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
