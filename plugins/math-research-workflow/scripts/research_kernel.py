"""Shared claim model. Read historical rows without rewriting their evidence.

The proof binding is a wire contract. Context is compared by typed edges, not
list positions. Files selected for a transfer are a third, separate identity.
This module also runs in the small, read-only GitHub checker.
"""
from typing import NamedTuple
import json
import re

import research_state as state


class Relation(NamedTuple):
	label: str
	reverse: str
	role: str
	historical: bool = False


RELATIONS = {
	"needs":Relation("直接前提","直接使用","proof"),
	"paper_needs":Relation("同稿前提","同稿使用","proof"),
	"goal":Relation("目标","方案","route"),
	"condition":Relation("条件","所需条件","route"),
	"example":Relation("实例","举例","route"),
	"question":Relation("所属问题","相关工作","question",True),
	"related":Relation("相关结果","相关结果","reading",True),
	"generalizes":Relation("推广自","推广到","reading",True),
	"specializes":Relation("特例所属","特例","reading",True),
	"corrects":Relation("修订","后续修订","revision",True),
	"refutes":Relation("反例针对","反例","revision"),
	"part":Relation("局部依据","用于其中一步","part"),
	"source":Relation("来源","引用此来源","reading")
}
LINKS = {K:(V.label,V.reverse) for K,V in RELATIONS.items() if V.role not in ("route","proof")}
HISTORY_LINKS = frozenset(K for K,V in RELATIONS.items() if V.historical)
DELIVERABLE = frozenset(("lemma","result","counterexample","method"))


def edges(Row, Role):
	"""Each kind has one storage location. Keep editorial edges out of proof closure."""
	if(Role=="proof"):
		for Field in ("needs","paper_needs"):
			for Key in Row.get(Field,()):
				yield Field,Key
	elif(Role=="route"):
		Rule = Row.get("route") or Row.get("proposed_route")
		if(Rule):
			yield "goal",Rule["goal"]
			for Key in Rule["conditions"]:
				yield "condition",Key
			if("example" in Rule):
				yield "example",Rule["example"]
	else:
		for Link in Row.get("links",()):
			Kind = Link["type"]
			if(RELATIONS[Kind].role==Role):
				yield Kind,Link["id"]


def evidence_needs(Row):
	return [Key for _,Key in edges(Row,"proof")]


def references(Row):
	return {Key:RELATIONS[Kind].label for Kind,Key in edges(Row,"route")}


def page_references(Row):
	"""The original route_pages wire format: retained questions and route endpoints."""
	return {**{Key:RELATIONS[Kind].label for Kind,Key in edges(Row,"question")},**references(Row)}


def context_edges(Row):
	for Role in ("question","route","revision"):
		yield from edges(Row,Role)


def context_targets(Row):
	"""Labels for display only. Identity is always (kind, id), even on shared targets."""
	Roles = {}
	for Kind,Key in context_edges(Row):
		Roles.setdefault(Key,set()).add(RELATIONS[Kind].label)
	return {K:" / ".join(sorted(Labels)) for K,Labels in Roles.items()}


def revision_targets(Row):
	return set(edges(Row,"revision"))


def reduction_key(Rule):
	if(not isinstance(Rule,dict) or not isinstance(Rule.get("conditions"),list)):
		return Rule
	return dict(Rule,conditions=sorted(Rule["conditions"],key=state.json_bytes))


def reviewed_scope(Kind, Original, Current):
	"""Compare the full statements, not just endpoint names. Never edit the review."""
	if(Kind=="reduction"):
		return reduction_key(Original)==reduction_key(Current)
	return Original==Current


def archived_link(Row, Link, **History):
	Item = dict(Link,**History)
	Name = Link["type"]+":"+Link["id"]
	if(Anchor:=Row.get("relation_versions",{}).get(Name)):
		Item["scope"] = Anchor
	return Item


def normalized_links(Links):
	"""Ordering is for display. Keep multiplicity and all attributes on each edge."""
	return sorted(Links,key=state.json_bytes)


def same_registration(A, B):
	return (same_version(A,B) and normalized_links(A.get("links",[]))==normalized_links(B.get("links",[]))
		and reduction_key(A.get("route"))==reduction_key(B.get("route"))
		and all(A.get(K)==B.get(K) for K in ("aliasOf","assembly")))


def check(Test):
	if(not Test):
		raise ValueError("证据与登记范围不符")


def signature(Row):
	"""Content, proof anchors and precise formal scope; not titles or reading links."""
	Payload = {K:Row.get(K,"") for K in ("id","kind","text","gap","formal")}
	Payload["needs"] = Row.get("needs",[])
	if(isinstance(Row.get("binding"),dict) and Row["binding"].get("version")==2):
		Payload["binding_version"] = 2
	for Field in ("author_ids","interface","paper_needs"):
		if(Field in Row):
			Payload[Field] = Row[Field]
	Payload["files"] = [[F.get(K,"") for K in ("path","role","locator","sha256")] for F in Row.get("files",[])]
	return state.digest(json.dumps(Payload,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())


# Claim fields only: a handoff note can legitimately use a top-level refutes.
RELATION_HINTS = {
	"dependencies": 'dependencies → needs，直接前提写作 "needs": ["ID"]',
	"refutes": 'refutes → links，反例写作 "links": [{"type":"refutes","id":"ID"}]'
}


def relation_issue(Row):
	Hints = [Hint for Field,Hint in RELATION_HINTS.items() if Row.get(Field)]
	return Row["id"]+" · 请核对命题字段："+"；".join(Hints) if Hints else ""


def require_relations(Row):
	Issue = relation_issue(Row)
	if(Issue):
		raise ValueError(Issue)


def relation_sources(Index):
	"""Only proof edges propagate an unresolved declaration. Corrections may still point to it."""
	Bad = {K:K for K,R in Index.items() if relation_issue(R)}
	if(not Bad):
		return Bad
	Users = {}
	for K,Row in Index.items():
		for Parent in evidence_needs(Row):
			Users.setdefault(Parent,[]).append(K)
	Queue = sorted(Bad)
	for Key in Queue:
		for Child in Users.get(Key,[]):
			if(Child not in Bad):
				Bad[Child] = Bad[Key]
				Queue.append(Child)
	return Bad


def bind(Row, Index, Root=None):
	require_relations(Row)
	if("binding" in Row):
		raise ValueError("已有版本, 请追加新条目并用 corrects 指向原条目")
	if(not Row.get("text","").strip() or not Row.get("title","").strip()):
		raise ValueError("缺标题或陈述")
	if("interface" in Row):
		from claim_changes import interface
		interface(Row)
	Parents = Row.get("needs",[])
	All = evidence_needs(Row)
	if(len(All)!=len(set(All))):
		raise ValueError(Row["id"]+" · needs：请勿重复登记同一个前提")
	if(any(P not in Index or P==Row["id"] for P in Parents)):
		raise ValueError("无效的直接前提")
	Seen = set()
	Queue = evidence_needs(Row)
	while(Queue):
		P = Queue.pop()
		if(P in Seen):
			continue
		Node = Index.get(P,{})
		require_relations(Node)
		if(Node.get("kind") in ("question","open","withdrawn","note")):
			raise ValueError("待证问题或阅读材料不能作证明前提："+P)
		if(not Node.get("binding") or not Node.get("files") or any(not F.get("sha256") for F in Node["files"])):
			raise ValueError("先绑定证明前提的原件: "+P)
		Seen.add(P)
		Queue.extend(evidence_needs(Node))
	if(context_targets(Row)):
		import research_routes
		research_routes.freeze(Root,Row,Index,Register=True)
	Row["binding"] = dict(version=2,parents={P:signature(Index[P]) for P in Parents})
	Row["binding"]["content"] = signature(Row)


def drift(Row, Index):
	Seal = Row.get("binding")
	if(Seal is None):
		return bool(Row.get("formal"))
	Parents = Row.get("needs",[])
	if(any(K not in Index or signature(Index[K])!=Pinned for K,Pinned in Row.get("paper_needs",{}).items())):
		return True
	return not (isinstance(Seal,dict) and Seal.get("version") in (1,2) and Seal.get("content")==signature(Row)
		and Seal.get("parents")=={K:signature(Index[K]) for K in Parents if K in Index}
		and all(K in Index for K in Parents))


def version(Row):
	return Row.get("binding",{}).get("content")


def same_version(Row, Other):
	"""The frozen content has a separate binding for the actual direct premise versions."""
	return bool(Row and Other and version(Row) and Row["binding"]==Other.get("binding")
		and signature(Row)==signature(Other))


def endpoint_version(Row, Index=None):
	Content = signature(Row)
	if(Row.get("binding") and Row["binding"].get("content")!=Content):
		raise ValueError(Row["id"]+" · 路线条目的陈述与原绑定版本不同")
	Parents = Row.get("binding",{}).get("parents",{})
	if(Index is not None and (Row.get("needs") or Parents)):
		# A stated prerequisite is not necessarily a bound proof. Compare its
		# actual meaning too; a missing binding does not imply an empty list.
		if(any(K not in Index for K in Row.get("needs",[]))):
			raise ValueError(Row["id"]+" · 请先补齐路线条目所引的原件")
		Current = {K:signature(Index[K]) for K in Row.get("needs",[])}
		if(Row.get("binding") and Current!=Parents):
			raise ValueError(Row["id"]+" · 路线条目的直接前提已变化")
		Parents = Current
	return state.digest(state.json_bytes([Content,sorted(Parents.items())])) if Parents else Content


ROLES = {"proof":"证明", "source":"来源", "lean":"Lean 源码", "build":"编译回执",
	"review":"独立复核", "data":"实验", "note":"原文", "axioms":"外引说明", "readback":"类型盲读"}


def unit(Key, Title, Text="", Kind="note", **Extras):
	return dict(id=Key, title=Title, text=Text, kind=Kind, gap="", next="", needs=[], files=[]) | Extras


def artifact(Name, Role="note", State="unbound", Locator=""):
	return dict(path=Name, role=Role, state=State, locator=Locator)


def links(Refs, Keys, Key):
	if(not isinstance(Refs,list)):
		raise ValueError(Key+" · links 请使用列表")
	for I,Link in enumerate(Refs):
		Where = f"{Key} · links[{I}]"
		if(not isinstance(Link,dict)):
			raise ValueError(Where+" 请使用含 type 和 id 的对象")
		if(not isinstance(Link.get("type"),str) or Link["type"] not in LINKS):
			Hint = "，请将 rel 改为 type" if "rel" in Link else '，例如 {"type":"question","id":"Q1"}，可选 '+", ".join(LINKS)
			raise ValueError(Where+".type 缺失或无效"+Hint)
		if(not isinstance(Link.get("id"),str) or Link["id"] not in Keys or Link["id"]==Key):
			raise ValueError(Where+".id 请指向其他已登记条目")
	return Refs


def parse_record(Record, CheckPath=None):
	Key = Record["id"]
	if(not isinstance(Key,str) or not re.fullmatch(r"[\w.-]{1,72}", Key)):
		raise ValueError("清单有重复或非法编号: "+str(Key))
	Row = unit(Key, Record["title"])
	if(Record.get("purpose")):
		if(isinstance(Record["purpose"],str)):
			Row["purpose"] = Record["purpose"].strip()
	Row.update({K:Record[K] for K in ("text","gap","next","kind","needs") if K in Record})
	# Keep mistaken fields visible to delta checks, without inferring edges or changing signatures.
	Row.update({K:Record[K] for K in RELATION_HINTS if Record.get(K)})
	if(not all(isinstance(Row[K], str) for K in ("title","text","gap","next","kind"))
		or not isinstance(Row["needs"], list) or not all(isinstance(K, str) for K in Row["needs"])):
		raise ValueError("清单字段不正确: "+Key)
	for F in Record.get("files", []):
		Name = F["path"]
		Role = F["role"]
		Loc = F.get("locator","")
		if(Role not in ROLES or not isinstance(Loc,str)):
			raise ValueError("未知材料类型或位置: "+Key)
		if(CheckPath):
			CheckPath(Name)
		File = artifact(Name, Role, Locator=Loc)
		if("sha256" in F):
			state.require_hash(F["sha256"])
			File["sha256"] = F["sha256"]
		Row["files"].append(File)
	if("author_ids" in Record):
		check(isinstance(Record["author_ids"],list) and all(isinstance(V,str) and V.strip() for V in Record["author_ids"]))
	Row.update({K:Record[K] for K in ("formal","binding","links","aliasOf","author_ids") if K in Record})
	if("paper_needs" in Record):
		Extra = Record["paper_needs"]
		check(Row.get("formal") and isinstance(Extra,dict) and Extra and not set(Extra).intersection(Row["needs"]))
		for Digest in Extra.values():
			state.require_hash(Digest)
		Row["paper_needs"] = Extra
	if(Row["kind"]!="withdrawn" and ("route" in Record or "proposed_route" in Record)):
		# Older readers require route to belong to a theorem. A proposal stays an open note.
		Field = "proposed_route" if Row["kind"]=="open" else "route"
		if(Field not in Record or ("route" in Record and "proposed_route" in Record)):
			raise ValueError(Key+" · open 用 proposed_route, 条件命题用 route, 仅写一处")
		Row["route"] = Record[Field]
	if("route_context" in Record and Row["kind"]!="withdrawn"):
		if("route" not in Row or not isinstance(Record["route_context"],dict)):
			raise ValueError(Key+" · 路线引用与条件登记不完整")
		Row["route_context"] = Record["route_context"]
	if("route_pages" in Record and Row["kind"]!="withdrawn"):
		Pages = Record["route_pages"]
		if(not isinstance(Pages,dict) or not Pages or not Pages.keys()<=page_references(Row).keys()):
			raise ValueError(Key+" · 请核对路线题面所指的问题")
		for Digest in Pages.values():
			state.require_hash(Digest)
		Row["route_pages"] = Pages
	if("relation_versions" in Record and Row["kind"]!="withdrawn"):
		Pins = Record["relation_versions"]
		check(isinstance(Pins,dict) and Pins)
		for Anchor,Pin in Pins.items():
			check(isinstance(Pin,dict) and set(Pin) in ({"version"},{"version","page"}))
			for Value in Pin.values():
				state.require_hash(Value)
		Row["relation_versions"] = Pins
	if("route_local" in Record and Row["kind"]!="withdrawn"):
		check(Record["route_local"] is True and "route_pages" in Row)
		Row["route_local"] = True
	if("contribution" in Record and Row["kind"]!="withdrawn"):
		check(Row["kind"]=="open" and "proposed_route" in Record)
		Row["contribution"] = Record["contribution"]
	if("assembly" in Record and Row["kind"]!="withdrawn"):
		import proof_assembly
		Row["assembly"] = proof_assembly.contract(Record,Record["assembly"])
	if("interface" in Record):
		from claim_changes import interface
		Row["interface"] = interface(Record)
	return Row
