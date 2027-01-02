"""Compare mathematical statements and the actual dependency graph. Never infer implication."""
import re
from collections import defaultdict

import review_evidence
import verification_note
from research_kernel import RELATION_HINTS, evidence_needs, relation_issue, relation_sources, reduction_key, revision_targets, signature

QUANTIFIER = re.compile(r"\\(?:forall|exists|nexists)(?![a-zA-Z])!?|[∀∃∄]!?|对任意|对于任意|对每个|存在唯一|存在")
QUANTIFIERS = {r"\forall":"∀",r"\exists":"∃",r"\exists!":"∃!",r"\nexists":"∄",
	"对任意":"∀","对于任意":"∀","对每个":"∀","存在唯一":"∃!","存在":"∃"}


def interface(Row):
	"""Optional verbatim excerpts, not another version of the statement or a premise."""
	Value = Row["interface"]
	if(isinstance(Value,dict) and Value.keys()=={"inputs","output"} and isinstance(Value["inputs"],list)):
		Parts = [*Value["inputs"],Value["output"]]
		if(all(isinstance(S,str) and S.strip() and S in Row["text"] for S in Parts) and len(Parts)==len(set(Parts))):
			return Value
	raise ValueError(Row["id"]+" · 接口的 inputs 和 output 须逐字取自完整陈述，且不重复")


def quantifiers(Text):
	return [QUANTIFIERS.get(Q,Q) for Q in QUANTIFIER.findall(Text)]


def source_changes(Old, New, Paths):
	Changed = set()
	for K in Old.keys()|New.keys():
		A,B = Old.get(K,{}),New.get(K,{})
		if(A!=B or A.get("path") in Paths or B.get("path") in Paths):
			for S in (A,B):
				Changed.update(S.get("depends",[]))
	return Changed


def change_tags(A, B, Paths):
	if(not B):
		return ["移除"]
	if(not A):
		return ["新增"]
	Tags = []
	if(A["text"]!=B["text"]):
		Q,R = quantifiers(A["text"]),quantifiers(B["text"])
		if(Q!=R and sorted(Q)==sorted(R)):
			Tags.append("量词次序有变")
		elif(Q!=R):
			Tags.append("量词表述有变")
		Tags.append("陈述")
	for Field,Label in (("inputs","假设"),("output","结论")):
		if(A.get("interface",{}).get(Field)!=B.get("interface",{}).get(Field)):
			Tags.append(Label)
	for Field,Label in (("kind","类别"),("aliasOf","别名"),("gap","缺口"),("formal","形式化范围"),("author_ids","署名")):
		if(A.get(Field)!=B.get(Field)):
			Tags.append(Label)
	if(any(reduction_key(A.get(K))!=reduction_key(B.get(K)) for K in ("route","reduction"))):
		Tags.append("拆题与适用条件")
	if(A.get("contribution")!=B.get("contribution") or A.get("proposal",{}).get("uses")!=B.get("proposal",{}).get("uses")):
		Tags.append("路线采纳与署名")
	if(A.get("assembly")!=B.get("assembly")):
		Tags.append("组装目标")
	if(any(A.get(K)!=B.get(K) for K in RELATION_HINTS)):
		Tags.append("关系字段")
	if(A.get("challenges")!=B.get("challenges")):
		Tags.append("反例针对的陈述")
	if(set(A["needs"])!=set(B["needs"])):
		Tags.append("直接前提")
	if(A.get("paper_needs")!=B.get("paper_needs")):
		Tags.append("分项前提")
	def groups(Row):
		from verification_note import identifies
		return {("verification" if identifies(F) else F["role"],F["path"],F.get("locator",""),F.get("sha256","")) for F in Row["files"]}
	Left,Right = groups(A),groups(B)
	Roles = {R for R,Path,_,_ in Left|Right if Path in Paths}
	Roles.update(F[0] for F in Left^Right)
	for Group,Label in (({"proof"},"证明"),({"source","axioms"},"引用"),({"lean","build"},"Lean 依据"),
		({"verification"},"核验说明"),({"review","readback"},"独审记录"),({"data","note"},"原件")):
		if(Roles & Group):
			Tags.append(Label)
	if(not Tags and A.get("binding")!=B.get("binding")):
		Tags.append("版本依据")
	return Tags


def removals(Old, New):
	for Key,Row in Old.items():
		if(Key not in New and (Row["kind"] in review_evidence.DELIVERABLE or Row.get("binding"))):
			yield Key,"原命题被移除，请保留旧稿并登记修订或撤回"


def broken_catalog(Old, Data):
	"""Preserve actionable diagnostics even if a dangling link prevents graph construction."""
	Items = {R["id"]:R for R in Data["claims"] if isinstance(R,dict) and isinstance(R.get("id"),str)}
	for Key,Reason in removals(Old,Items):
		yield "impact",Key,Reason
	for Key,Row in Items.items():
		if(any(Old.get(Key,{}).get(F)!=Row.get(F) for F in RELATION_HINTS) and (Issue:=relation_issue(Row))):
			yield "links",Key,Issue


def history_issues(Old, New, Required, Paths):
	"""The desk and the repository enforce the same append-only version history."""
	yield from removals(Old,New)
	for Key,Original in Old.items():
		Current = New.get(Key)
		if(not Current):
			continue
		Retired = Current["kind"]=="withdrawn"
		if(not Retired and Original.get("binding") and "route" in Original):
			import research_routes as routes
			if(routes.references(Original)!=routes.references(Current)):
				yield Key,"原路线所指的目标、条件或实例改变，请保留旧版并另立新条目"
			elif("route_context" not in Original):
				for Target,Role in routes.references(Original).items():
					if(routes.endpoint_version(Old[Target],Old)!=routes.endpoint_version(New[Target],New)):
						yield Key,f"原路线{Role} {Target} 的陈述或前提已变化，先保留旧版并另立新条目"
		if(not Retired and Original.get("binding")):
			Prior,Next = revision_targets(Original),revision_targets(Current)
			Roles = {Kind for Kind,_ in Prior}
			if(not Prior<=Next or any(Kind in Roles for Kind,_ in Next-Prior)):
				yield Key,"原反例或修订所指的条目改变，请保留旧版并另立新条目"
			for Kind,Target in Next-Prior:
				if(Kind+":"+Target not in Current.get("relation_versions",{})):
					yield Key,f"新增 {Kind}:{Target} 必须固定所指版本，请通过地图登记"
			if(any(Current.get("relation_versions",{}).get(K)!=V for K,V in Original.get("relation_versions",{}).items())):
				yield Key,"请保留所引陈述的版本，变更反例或修订对象时另立条目"
		if(not Retired and "route_context" in Original and Original["route_context"]!=Current.get("route_context")):
			yield Key,"请保留原路线所指版本，适用范围改变时请另立修订版"
		if(not Retired and "route_pages" in Original and (Original["route_pages"]!=Current.get("route_pages")
			or Original.get("route_local")!=Current.get("route_local"))):
			yield Key,"请保留路线所引的原题面，修订后另立条目"
		if(not Original.get("binding") and not Retired):
			continue
		Compare = dict(Current,kind=Original["kind"]) if Retired else Current
		if(Original.get("binding")!=Compare.get("binding") or signature(Original)!=signature(Compare)):
			yield Key,"撤回时请保留原陈述和原件" if Retired else "已绑定的命题被改写，请另立版本并指向旧稿"
		if(Retired and any(F["path"] in Paths for F in Original["files"])):
			yield Key,"撤回时须保留原件，以便追溯原版"
	for Key in sorted(Required):
		if(New[Key].get("formal") and New[Key].get("binding",{}).get("version")!=2):
			yield Key,"新稿不能继承旧格式的核验等级。请附作者核验说明，或提供本版声明与原件对应的记录"


def submissions(Old, New, Paths, *, Snapshot=False, RelationIssues=None):
	"""Only a new or edited result needs a registration. Impact does not resubmit old work."""
	Required,Invalid = set(),set()
	for Key,Row in New.items():
		if(not change_tags(Old.get(Key),Row,Paths)):
			continue
		if(Issue:=relation_issue(Row)):
			if(RelationIssues is None):
				raise ValueError(Issue)
			RelationIssues[Key] = Issue
			continue
		verification_note.require_kind(Row,Historical=Snapshot,Previous=Old.get(Key))
		Alias = Row.get("aliasOf")
		if(Alias):
			Original = New.get(Alias) if isinstance(Alias,str) else None
			if(not Original or Original.get("aliasOf") or any(Row.get(K)!=Original.get(K)
				for K in ("kind","text","needs","paper_needs","formal","gap","interface","route","challenges"))
				or Row["files"] and Row["files"]!=Original["files"]):
				Invalid.add(Key)
		elif(Row["kind"] in review_evidence.DELIVERABLE):
			Required.add(Key)
	return Required,Invalid


def lean_inputs(Index, *, Root=None, Load=None):
	"""Reverse the immutable source manifests once per paper, never scan Lean trees."""
	from reading_materials import local
	from result_record import source_locations
	import json
	import research_state as state
	Groups = defaultdict(dict)
	for K,R in Index.items():
		if(R.get("formal")):
			for F in R["files"]:
				if(F["role"]=="build" and F["path"].endswith("LEAN.json") and F.get("sha256")):
					Groups[F["path"]][K] = F["sha256"]
	Inputs,Pending,Sheets = {},{},{}
	def project(Name, Raw):
		Digest = state.digest(Raw)
		Keys = Groups[Name]
		if(any(Value!=Digest for Value in Keys.values())):
			return False
		try:
			Sheets[Name] = json.loads(Raw)
		except (ValueError,KeyError,TypeError,AttributeError):
			Inputs.update(dict.fromkeys(Keys))
		return True
	for Name,Keys in Groups.items():
		if(Root is not None):
			# A local copy can save a transfer only if its bytes match the
			# seal named by the commit. Approval still reads the commit itself.
			File = local(Root,Name)
			if(File.is_file() and File.stat().st_size<=8_000_000 and project(Name,File.read_bytes())):
				continue
		Pending[Name] = Keys
	Bodies = Load(sorted(Pending)) if Load and Pending else {}
	for Name,Keys in Pending.items():
		if(Name not in Bodies or not Bodies[Name] or not project(Name,Bodies[Name])):
			Inputs.update(dict.fromkeys(Keys))
	for Name,Packet in Sheets.items():
		if(not isinstance(Packet,dict) or Packet.get("review_index")!=3):
			continue
		for Key in Groups[Name]:
			try:
				Inputs[Key] = {N:D for _,N,D in source_locations(Index[Key],Packet,Index,Sheet=lambda F:Sheets[F["path"]])}
			except (ValueError,KeyError,TypeError,AttributeError):
				Inputs[Key] = None
	return Inputs


def lean_changes(Index, Paths, Load=None, *, Root=None):
	Changed = {N for N in Paths if N.endswith(".lean")}
	if(not Changed):
		return set()
	Inputs = lean_inputs(Index,Root=Root,Load=Load)
	return {K for K,Names in Inputs.items() if Names is None or Changed.intersection(Names)}


def compare(Old, New, Paths=(), Sources=(), *, Lean=()):
	"""Preserve withdrawn and removed endpoints. Traverse both sides of a changed edge."""
	Parents = defaultdict(set)
	Direct,Notices,Changed = {},defaultdict(set),set(Sources)
	Paths = set(Paths)
	for Index in (Old,New):
		for K,R in Index.items():
			for Parent in evidence_needs(R):
				Parents[Parent].add(K)
	for K in Old.keys()|New.keys():
		A,B = Old.get(K),New.get(K)
		Tags = change_tags(A,B,Paths)
		if(K in Lean and "Lean 依据" not in Tags):
			Tags.append("Lean 依据")
		if(K in Changed and "引用" not in Tags):
			Tags.append("引用")
		for _,Prior in revision_targets(A or {})^revision_targets(B or {}):
			Notices[Prior].add(K)
			if("修订关系" not in Tags):
				Tags.append("修订关系")
		if(Tags):
			Direct[K] = Tags
	Causes,Consumers = defaultdict(set),{}
	for K in Direct.keys()|Notices.keys():
		Seen = {K}
		Todo = [K]
		while(Todo):
			for Child in Parents[Todo.pop()]-Seen:
				Causes[Child].add(K)
				Seen.add(Child)
				Todo.append(Child)
		Consumers[K] = sorted(Seen-{K})
	Origins = relation_sources(New)
	Out = []
	for K in sorted(Old.keys()|New.keys()):
		A,B = Old.get(K),New.get(K)
		R = B or A
		Tags = Direct.get(K,[])
		if(K in Notices):
			Tags = [*Tags,"涉及修订或反例"]
		Affected = bool(Tags or Causes[K])
		Proof = next((F for F in R["files"] if F["role"]=="proof"),None)
		Problem = relation_issue(New[Origins[K]]) if K in Origins else ""
		Reviewable = bool(not Problem and B and R["kind"] in review_evidence.DELIVERABLE and Proof and R["text"].strip())
		if(not Reviewable and not Affected):
			continue
		def summary(Row):
			Item = dict(text=Row["text"],needs=Row["needs"],interface=Row.get("interface"),formal=Row.get("formal"))
			if("challenges" in Row):
				Item["challenges"] = Row["challenges"]
			if("route" in Row):
				Item.update(reduction=Row["reduction"],test=Row["route"].get("test"))
			return Item
		Item = dict(id=K,title=R["title"],**summary(R),changed=Affected,added=not A,removed=not B,eligible=Reviewable,
			tags=Tags,causes=sorted(Causes[K]|Notices[K]),downstream=Consumers.get(K,[]),
			before=A["text"] if A and A["text"]!=R["text"] else "",proof=Proof)
		if(Problem):
			Item["relationIssue"] = Problem
		if(A and Affected):
			Item["previous"] = summary(A)
		Out.append(Item)
	return sorted(Out,key=lambda C:(not C["changed"],not C["tags"],C["id"]))
