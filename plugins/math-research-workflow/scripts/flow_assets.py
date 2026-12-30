"""On-demand projections. A family groups versions for reading, never for approval."""
from collections import defaultdict
from pathlib import Path
import json
import re

import agent_review as review
import project_modules as modules
import proof_delivery as delivery
import research_check as checks
import research_state as state
import result_record as results
import review_handoff
from reading_materials import local
from agent_review import ensure


def revision(Root, Name):
	if(not Name):
		return ""
	ensure((Root/".git").exists(), "请先在 Git 检出中选择基线")
	ensure(isinstance(Name,str) and len(Name)<=256 and not Name.startswith("-"),"无效的基线")
	return checks.git(Root,"rev-parse","--verify","--end-of-options",Name+"^{commit}").decode().strip()


def seal_file(Row):
	if(not Row.get("formal")):
		return None
	return next((F for F in Row["files"] if F["role"]=="build" and F["path"].endswith("/LEAN.json")),None)


def proof_key(Row):
	File = seal_file(Row)
	return File.get("sha256") if File else None


def parts(Row, Index):
	"""A thematic ‘part of the question’ edge is not a shared evidence packet."""
	Proof = proof_key(Row)
	return [L["id"] for L in Row.get("links",[]) if L["type"]=="part" and Proof
		and L["id"] in Index and proof_key(Index[L["id"]])==Proof]


def paper_axioms(Row):
	return sorted({A for Entry in Row["check"]["appendix"].get("coverage",[]) for A in Entry["external"]})


def version(Row):
	return Row.get("binding",{}).get("content")


def same_version(Row, Other):
	"""The frozen content has a separate binding for the actual direct premise versions."""
	return bool(Row and Other and version(Row) and Row["binding"]==Other.get("binding")
		and results.signature(Row)==results.signature(Other))


def sources_for(Row):
	"""Explicit provenance only. Follow the saved chain as data, never as file paths."""
	Key = Row["id"]
	Pin = Row.get("borrowed")
	Seen = {}
	while(Pin is not None):
		Repo = Pin["repository"]
		ensure(isinstance(Repo,str) and Repo and Repo not in Seen,"来源为空或循环："+Key)
		ensure(Pin["id"]==Key and Pin["version"]==version(Row)
			and Pin.get("parents",{})==Row["binding"]["parents"],"引入版本与原登记不匹配："+Key)
		Seen[Repo] = Pin
		Pin = Pin.get("upstream")
	return Seen


def workspace_holds(View, Cache):
	"""Check only explicit upstream pins against user-registered projects. No paths from a claim."""
	Pins = {K:sources_for(R) for K,R in View.raw.items() if R.get("borrowed")}
	Blocked = {}
	if(not Pins or not Cache or not (Cache/"workspace.json").is_file()):
		return Blocked
	from flow_materials import source_repo
	from flow_impact import compare_pins
	Registry = review.parse(review.read(Cache/"workspace.json"))
	Roots = {Path(P) for P in Registry["projects"]}
	if(View.root not in Roots):
		return Blocked
	Repositories = {Name for Chain in Pins.values() for Name in Chain}
	Matches = defaultdict(list)
	for Other in Roots-{View.root}:
		if(not Other.is_absolute() or not Other.is_dir()):
			continue
		Repo = source_repo(Other)
		if(not Repo and any(R.startswith("local:") for R in Repositories)):
			Repo = local_id(results.catalog(Other)["claims"])
		if(Repo not in Repositories):
			continue
		try:
			Peer = Library(Other,Cache=Cache,CheckPins=False)
			# Missing local pins are checked by reason(), not an upstream conflict.
			for I in compare_pins(View,Peer,Repo,CheckLocal=False):
				if(I["status"]=="hold"):
					Blocked[I["id"]] = "上游版本需复查："+(I["reason"] or "声明或原件已改变")
				elif(I["status"]=="current" and Repo.startswith("local:")):
					Matches[I["id"]].append(Repo)
		except (ValueError,KeyError,AttributeError,OSError,TypeError):
			Blocked.update({K:"无法核对来源项目的登记" for K,P in Pins.items() if Repo in P})
	View.local_sources = {K:Names for K,Names in Matches.items() if K not in Blocked}
	return Blocked


def local_id(Rows):
	Questions = [results.signature(R) for R in Rows if R["kind"]=="question"]
	return "local:"+state.digest(state.json_bytes(sorted(Questions))) if Questions else ""


class Library:
	"""Resolve through the installed reader once per explicit request, including old catalogues."""
	def __init__(self, Root, Base="", Cache=None, *, CheckPins=True):
		self.root = Root
		self.intake_pages = {}
		self.borrow_scope = {}
		self.base = revision(Root,Base)
		self.before,self.registry = checks.original(Root,self.base) if self.base else ({},{G:{} for G in modules.GROUPS})
		Data = results.catalog(Root)
		self.raw = {R["id"]:R for R in Data["claims"]}
		# The merged display omits module-owned citations and reading files. Export their actual owner.
		import flow_catalogue
		flow_catalogue.attach(Root,self.raw)
		self.modules,self.question = modules.unpack(modules.files(Root))
		self.raw.update(self.modules)
		self.rows = {R["id"]:R for R in results.checked_rows(Root,Data,"*")}
		Rows = list(self.rows.values())
		self.returns = review_handoff.returns(Root,Rows,Cache)
		self.review_store = review.store(Cache,Root) if Cache else None
		self.disputed = {L["id"] for R in Rows for L in R.get("links",[]) if L["type"]=="refutes"}
		self.children = review_handoff.successors(Rows)
		self.users = defaultdict(set)
		self.pieces = defaultdict(list)
		for R in Rows:
			for Key in results.evidence_needs(R):
				self.users[Key].add(R["id"])
			for Key in parts(R,self.rows):
				self.pieces[Key].append(R["id"])
		self.eligible = {K for K,R in self.rows.items() if R["kind"] in review.review_evidence.DELIVERABLE
			and not R.get("aliasOf") and delivery.sealed(R) and R["check"].get("piece")
			and K not in self.returns and K not in self.disputed}
		self.scope_checks = {}
		import research_routes
		self.route_changes = {K:Issue for K in self.rows.keys() & self.before.keys()
			if (Issue:=research_routes.difference(K,self.rows,self.before))}
		for Key,Row in self.rows.items():
			for Target,Role in research_routes.references(Row).items():
				if(any(F["state"]!="same" for F in self.rows[Target]["files"] if F["role"]=="proof")):
					self.route_changes[Key] = f"{Key} · 路线{Role} {Target} 的原稿已变化或未绑定，请核对所引版本"
					break
		# A declared result can travel. It is not an independent Lean receipt.
		self.reported = {K for K,R in self.rows.items() if R["kind"] in review.review_evidence.DELIVERABLE
			and not R.get("aliasOf") and delivery.recorded(R) and not R.get("formal")
			and K not in self.returns and K not in self.disputed}
		self.shareable = self.eligible | self.reported
		self.local_sources = {}
		self.holds = workspace_holds(self,Cache) if CheckPins else {}
		for Group in (self.eligible,self.reported,self.shareable):
			Group.difference_update(self.holds)
		self.replaced = review_handoff.replacements(Rows,self.shareable)
		self.modular = modules.enabled(Root)
		self.tree = {}
		if(self.base):
			for Entry in checks.git(Root,"ls-tree","-rz",self.base).split(b"\0"):
				if(Entry):
					Meta,Name = Entry.split(b"\t",1)
					self.tree[Name.decode()] = Meta.decode().split()
			self.route_changes.update(checks.question_changes(Root,self.rows,self.before,self.base,Tree=self.tree))

	def matches(self, Name, File):
		Mode,Kind,Oid = self.tree[Name]
		if(Mode not in ("100644","100755") or Kind!="blob" or not File.is_file()):
			return False
		return checks.git(self.root,"cat-file","blob",Oid)==review.read(File,8_000_000)

	def integrated(self, Key):
		return Key in self.before and all(K not in self.route_changes and same_version(self.rows[K],self.before.get(K)) for K in self.rows[Key]["closure"])

	def reason(self, Key, *, Inherited=False, RefreshRoute=False):
		R = self.rows.get(Key)
		if(not R):
			return "找不到登记："+Key
		if(Key in self.route_changes):
			return self.route_changes[Key]
		if(Key in self.holds):
			return self.holds[Key]
		if(R.get("route_issue") and not RefreshRoute):
			return R["route_issue"]
		if(Key in self.disputed):
			return "有反例，先核对适用范围"
		if(Key in self.children):
			return "已有更正，先对照新旧声明" if Key in self.replaced else "更正尚未确认或存在分歧"
		if(Key in self.returns):
			return "本版有退回意见"
		if(R["issues"]):
			return R["issues"][0]
		if(Key not in self.shareable):
			# Keep an unchanged, bound historical premise in place. It does not
			# become a transferable result or acquire a review grade.
			if(Inherited and not R.get("aliasOf") and R.get("binding")
				and R["kind"] in review.review_evidence.DELIVERABLE and not R["check"]["appendix"]["missing"]
				and R["check"]["code"] not in ("stale","withdrawn") and any(F["role"]=="proof" for F in R["files"])
				and all(F["state"]=="same" for F in R["files"])):
				return ""
			return "请核对命题、证明和核验说明的登记"
		if(Key in self.before and not self.integrated(Key)):
			return "主线已有不同版本，保留两份原件并另立编号"
		if(Key in self.reported):
			return ""
		if(Key not in self.scope_checks):
			from flow_impact import require_scope
			try:
				require_scope(self.root,[R])
				self.scope_checks[Key] = ""
			except (ValueError,OSError,KeyError,TypeError,AttributeError,StopIteration) as Error:
				self.scope_checks[Key] = str(Error) or "需核对整稿原件"
		return self.scope_checks[Key]

	def source_owner(self, Key):
		"""A read-only overlay may omit unrelated missing sources, never a proof premise."""
		Row = self.rows[Key]
		Status = Row["check"].get("localSources",{})
		if(not Status.get("missingOnly") or Key in self.returns or Key in self.holds
			or Key in self.children or Key in self.disputed or Row.get("aliasOf")
			or Row["binding"]["version"]!=2 or Row.get("gap")
			or (Key in self.before and not self.integrated(Key))):
			return False
		if(self.review_store):
			# A missing file prevents reassembling the ordinary return packet.
			# Neither the matching version nor an older unversioned hold can be cleared by that.
			Raw = state.read_optional(self.review_store/"returns.json")
			for Task in review.parse(Raw).values() if Raw else ():
				if(Key in Task["selected"] and Task.get("versions",{}).get(Key) in (None,version(Row))):
					return False
		Absent = {P["path"] for P in Status["problems"]}
		if(set(Row["check"]["appendix"]["missing"])!=Absent):
			return False
		from flow_impact import require_coverage
		delivery.require_lists(self.root,[Row])
		require_coverage(self.root,Row,Absent=Absent)
		return True

	def closure(self, Keys, WithParts=True, *, SourcesOnly=False, Publish=False):
		"""A real proof edge is never removed to get a smaller PR."""
		All,Pending = set(),list(Keys)
		while(Pending):
			Key = Pending.pop()
			if(Key in All):
				continue
			Why = self.reason(Key,Inherited=Publish and Key not in Keys and self.integrated(Key))
			ensure(not Why,Why if Why.startswith(Key+" · ") else Key+" · "+Why)
			All.add(Key)
			R = self.rows[Key]
			Pending.extend(results.evidence_needs(R))
			for Owner in parts(R,self.rows):
				if(SourcesOnly and Keys==[Key] and R["check"].get("localSources") and self.source_owner(Owner)):
					Pending.extend(results.evidence_needs(self.rows[Owner]))
				else:
					Pending.append(Owner)
			if(WithParts and Key in Keys):
				Pending.extend(k for k in self.pieces[Key] if k in self.eligible and k not in self.children)
		return sorted(All)

	def families(self):
		# Distinct forks and cycles remain visible; do not invent equivalences from titles.
		Families = defaultdict(list)
		for K in self.rows:
			Families[self.replaced.get(K,K)].append(K)
		return Families

	def assets(self, Query="", Key=None, Search=False):
		ensure(isinstance(Query,str) and len(Query)<=400,"检索词过长")
		Groups = self.families()
		Items = []
		if(Key):
			ensure(Key in self.rows,"未知命题")
		for K,Members in Groups.items():
			R = self.rows[K]
			if(R.get("aliasOf") or Key and Key not in Members):
				continue
			if(Query and not any(Query.casefold() in str(self.raw[Id]).casefold() for Id in Members)):
				continue
			Selected = self.rows[Key] if Key else R
			Code = Selected["check"]["code"]
			Problems = [dict(id=N,reason=self.reason(N)) for N in Selected["closure"] if self.reason(N)]
			Item = dict(id=Selected["id"],title=Selected["title"],kind=Selected["kind"],status=Code,
				family=K,versions=[dict(id=M,title=self.rows[M]["title"],version=version(self.rows[M]),
					changed=self.rows[M]["text"]!=R["text"] or self.rows[M].get("interface")!=R.get("interface"),
					status=self.rows[M]["check"]["code"]) for M in Members],
				parts=sorted(self.pieces[K]),parents=parts(Selected,self.rows),
				uses=sorted(C for C in self.users[Selected["id"]] if Selected["id"] in self.rows[C]["needs"]),
				pin=version(Selected),needs=Selected["needs"],blockers=Problems,
				mode="reading" if Problems else "reported" if self.reported.intersection(Selected["closure"]) else "conditional" if any(paper_axioms(self.rows[I]) for I in Selected["closure"]) else "verified")
			if(Selected["id"] in self.reported):
				Item["verification"] = Selected["check"]["verification"]
			if(Search):
				Item["search"] = " ".join(str(self.raw[M].get(F,"")) for M in Members
					for F in ("text","gap","purpose","next","proposed_route","route"))
			if(Key):
				Original = self.raw[Key]
				if(not Problems):
					# The detail view counts registered originals, not a guessed import closure.
					Files = [(N,F["path"]) for N in Selected["closure"] for F in self.rows[N]["files"]
						if F["role"]=="lean" and F["path"].endswith(".lean")]
					Item["sourceDetails"] = source_details(self.rows,[Key],Files)
					if(Key in self.reported and not Item["verification"]["sources"]):
						Item["premiseSources"] = len(Item["sourceDetails"])
				Item.update(text=Selected["text"],scope=Selected["check"].get("scope",""),
					assumptions=Selected.get("formal",{}).get("assumptions",{}),
					purpose=Original.get("purpose",""),borrowed=Original.get("borrowed"),
					history=Original.get("history_links",[]),
					proof=[dict(path=F["path"],locator=F["locator"]) for F in Selected["files"] if F["role"]=="proof"],
					downstream=descendants(self.users,Key),alternatives=self.children.get(Key,[]))
			Items.append(Item)
		return Items


def source_paths(Rows, Keys):
	"""Prefer proof paths. A sibling premise or a paper owner is a distinct edge."""
	from collections import deque
	Queue = deque(Keys)
	Paths = {K:([K],"self") for K in Keys}
	Extra = deque()
	while Queue or Extra:
		if(not Queue):
			Key,Other,Role = Extra.popleft()
			if(Other in Rows and Other not in Paths):
				Paths[Other] = (Paths[Key][0]+[Other],Role)
				Queue.append(Other)
			continue
		Key = Queue.popleft()
		Row = Rows[Key]
		Chain,Level = Paths[Key]
		for Other in Row.get("needs",[]):
			if(Other in Rows and Other not in Paths):
				Role = Level if Level in ("paper","part") else "direct" if len(Chain)==1 else "indirect"
				Paths[Other] = (Chain+[Other],Role)
				Queue.append(Other)
		Extra.extend((Key,K,"paper") for K in Row.get("paper_needs",{}))
		Extra.extend((Key,K,"part") for K in parts(Row,Rows))
	return Paths


def source_details(Rows, Keys, Files):
	"""Explain the supplied inventory, without deciding which files may be exported."""
	Paths = source_paths(Rows,Keys)
	Out = []
	Seen = set()
	Order = ("self","direct","indirect","paper","part")
	# An imported module may be carried by a sibling with no path from the selected statement.
	Registered = [I for I in Files if I[0] in Paths]
	for Key,Name in sorted(Registered,key=lambda I:(Order.index(Paths[I[0]][1]),len(Paths[I[0]][0]),I[1],I[0])):
		if(Name in Seen):
			continue
		Seen.add(Name)
		Chain,Role = Paths[Key]
		Out.append(dict(file=Name,level=Role,chain=[dict(id=K,title=Rows[K].get("title") or K) for K in Chain]))
	return Out


def descendants(Reverse, Key):
	Seen,Todo = set(),[Key]
	while(Todo):
		Id = Todo.pop()
		if(Id not in Seen):
			Seen.add(Id)
			Todo.extend(Reverse.get(Id,()))
	return sorted(Seen-{Key})


def inspect_calls(LibraryView, Raw, Expected=None):
	"""Walk proof terms to the first recorded external calls, not the transitive import list.
	Recommendations alone never set needs. link_premises independently verifies every selected use.
	"""
	Run = json.loads(Raw)
	Target = Run["target"]
	Goal = Target["declaration"]
	ensure(not Expected or Goal==Expected,"声明与所选目标不符")
	ensure(Run["root_closure"]["exact_root_passed"] is True,"只能从通过的精确目标提取调用")
	Bodies = {D["name"]:D["body_dependencies"] for D in Target["dependencies"]}
	ensure(Goal in Bodies,"缺少证明项依赖")
	Known = defaultdict(list)
	for K,R in LibraryView.rows.items():
		Spec = R.get("formal")
		if(Spec and Spec["declaration"]!=Goal and not R.get("aliasOf")):
			Known[Spec["declaration"]].append(K)
	# Expose an unlisted lemma only when a reviewed proof packet for this exact
	# source and independent proof locations already exists.
	from flow_impact import coverage
	Offers = defaultdict(list)
	Inputs = results.portable_inputs({K:V for K,V in Run["input_hashes"].items() if K.endswith(".lean")})
	for Key in sorted(LibraryView.eligible):
		Paper = LibraryView.rows[Key]
		if(parts(Paper,LibraryView.rows) or LibraryView.reason(Key) or not any(
			F["role"]=="lean" and F.get("sha256") in Inputs.values() for F in Paper["files"])):
			continue
		P = review.parse(review.read(local(LibraryView.root,seal_file(Paper)["path"])))
		for Item in coverage(LibraryView,Key)["offers"]:
			F = P["roots"][Item["root"]]
			if(F["declaration"]!=Goal and Inputs.get(results.source_name(F["file"]))==F["source_sha256"]):
				Offers[F["declaration"]].append(dict(owner=Key,root=Item["root"],declaration=F["declaration"]))
	Found = results.first_calls(Bodies,Goal,Known.keys()|Offers.keys())
	Recommendations = []
	for Name,Calls in sorted(Found.items()):
		Hits = Known[Name]
		Usable = []
		for K in Hits:
			Row = LibraryView.rows[K]
			if(any(LibraryView.reason(P) for P in Row["closure"])):
				continue
			File = seal_file(Row)
			Receipt = json.loads(local(LibraryView.root,File["path"]).read_bytes())
			Source = Receipt["roots"][Row["formal"]["root"]]
			if(Inputs.get(results.source_name(Source["file"]))==Source["source_sha256"]):
				Usable.append(K)
		Recommendations.append(dict(declaration=Name,fromDeclarations=sorted(Calls),candidates=sorted(Hits),
			id=Usable[0] if len(Usable)==1 else None))
	return dict(declaration=Goal,links=Recommendations,advisory=True,
		offers=[I for Name in sorted(Found) for I in Offers.get(Name,())])

def detect(Root, Goal, Result, Directory):
	"""A local hint only for a newly checked main target with an existing catalogue."""
	if(not modules.enabled(Root) and not local(Root,"state/claims.json").is_file()):
		return None
	Target = next((T for T in Result["targets"] if T["id"]==Goal["claim"]),None)
	if(not Target):
		return None
	with modules.snapshot():
		Catalog = results.catalog(Root)
		Imported = set(Goal.get("isolated",{}).get("sources",{}).values())
		if(not any(R.get("formal") and any(F["role"]=="lean" and F.get("sha256") in Imported
			for F in R["files"]) for R in Catalog["claims"])):
			return None
		View = Library(Root,Cache=review.registered_workspace(Root))
		File = Path(Target["manifest"]).resolve(strict=True)
		ensure(File.is_relative_to(Directory) and File.name=="run-manifest.json","核验清单不在本次输出目录")
		Raw = review.read(File,256_000_000)
		ensure(state.digest(Raw)==Target["manifest_sha256"],"核验清单已变化")
		Trace = inspect_calls(View,Raw,Target["declaration"])
		Used = sorted({I["id"] for I in Trace["links"] if I["id"]})
		Unknown = [I["declaration"] for I in Trace["links"] if not I["id"]]
		Listed = set(View.raw.get(Goal["claim"],{}).get("needs",[]))
		if(Used or Unknown or Listed):
			return dict(advisory=True,detected=Used,unlisted=sorted(set(Used)-Listed),
				notObserved=sorted(Listed-set(Used)),unresolved=Unknown,offers=Trace["offers"])
