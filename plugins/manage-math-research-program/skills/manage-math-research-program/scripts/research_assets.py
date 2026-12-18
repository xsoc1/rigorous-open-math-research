#!/usr/bin/env python3
"""Opt-in, versioned cross-project graph and evidence shelf. No implicit acceptance."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import research_catalog as catalog
import research_library as library
import research_corrections as corrections


KINDS = ("definition", "theorem", "method", "construction", "counterexample",
	"failure", "gap", "tool", "formalization", "literature")
RELATIONS = ("depends_on", "generalizes", "specializes", "equivalent_to",
	"transfers_to", "method_analogy", "obstructs", "fills_gap")
SCHEMA = "research-assets/v1"
TRUST = "READING_ONLY_CHECK_APPLICATION"
PROOF = ("proved/LEAN.json", "proved/material/Main.lean", "proved/material/brief.json")


def require(Test, Reason):
	if(not Test):
		raise ValueError(Reason)


def identity(Name, Tool):
	require(":" not in Name and Name and isinstance(Tool, str) and Tool, "use a stable namespace without ':'")
	return Name + ":" + Tool


def revision(Node):
	return identity(Node["project"], Node["tool_id"]) + "@" + Node["sha256"]


def node(Name, Row):
	return dict(project=Name, **{K: Row[K] for K in ("tool_id", "location", "sha256")})


def eligible(Row):
	return Row["pointer_state"] == "CURRENT" and Row["lifecycle"] != "archived" and Row["reuse_allowed"] is True


def inventory(File):
	"""Discovery metadata only. Even byte-identical cards retain distinct owners."""
	State = load(File)
	Rows, ByVersion, Missing = [], defaultdict(list), {}
	BySource = defaultdict(dict)
	for Alias, Root in catalog.projects(File).items():
		try:
			Index = library.read_json(library.inside(Root, catalog.INDEX))
			require(Index["pointer_schema"] == library.POINTER_SCHEMA, "refresh v2 index")
			Items = [Row for Row in Index["items"] if eligible(Row)]
			Counts = Counter(Row["tool_id"] for Row in Items + Index.get("blocked_items", []))
			for Row in Items:
				Item = node(Alias, Row)
				Id = revision(Item)
				Key = identity(Alias, Row["tool_id"])
				Pin = State["nodes"].get(Id)
				Kind = Pin["kind"] if Pin else Row.get("kind", "tool")
				Rows.append(dict(Item, key=Key, kind=Kind, title=Row["title"],
					ambiguous=Counts[Row["tool_id"]] != 1, pinned=bool(Pin)))
				ByVersion[Row["sha256"]].append(Key)
				# A single submission often proves multiple named facts. Surface
				# neighbours for manual inspection, never infer edges by filename.
				for Ref in Row.get("evidence") or []:
					if(isinstance(Ref, dict) and Ref.get("path") == PROOF[1] and Ref.get("sha256")):
						BySource[Ref["sha256"]][Id] = Ref.get("locator")
		except catalog.INVALID as Error:
			Missing[Alias] = str(Error)
	return dict(items=Rows, same_bytes=[Group for Group in ByVersion.values() if len(Group)>1],
		shared_lean_sources={Sha: Group for Sha, Group in BySource.items() if len(Group)>1},
		unavailable=Missing, trust="INDEX_HINTS_ONLY")


def graph_path(File):
	return File.with_name(File.name + ".assets") / "graph.json"


def marker(File):
	# The guard must survive loss of the entire graph/object directory.
	return File.with_name(File.name + ".assets-required")


def load(File):
	PathValue = graph_path(File)
	if(not PathValue.exists()):
		require(not marker(File).exists() and not (PathValue.parent / "initialized").exists(),
			"missing graph; restore the shared repository")
		return dict(schema=SCHEMA, nodes={}, edges=[], shelf={})
	Data = library.read_json(PathValue)
	require(Data["schema"] == SCHEMA and isinstance(Data["shelf"], dict), "invalid graph")
	for Id, Node in Data["nodes"].items():
		require(Id == revision(Node) and Node["kind"] in KINDS, "invalid asset revision")
	for Edge in Data["edges"]:
		require(Edge["kind"] in RELATIONS and Edge["source"] in Data["nodes"]
			and Edge["target"] in Data["nodes"] and Edge["basis"].strip(), "invalid relationship")
	return Data


def dependencies(State):
	Deps = defaultdict(list)
	for Edge in State["edges"]:
		if(Edge["kind"] == "depends_on"):
			Deps[Edge["source"]].append(Edge["target"])
	return Deps


def closure(Deps, Id):
	Seen, Stack = set(), [Id]
	while(Stack):
		Key = Stack.pop()
		if(Key not in Seen):
			Seen.add(Key)
			Stack.extend(Deps.get(Key, []))
	return Seen


def current(Root, Tool):
	Index = library.read_json(library.inside(Root, catalog.INDEX))
	require(Index["pointer_schema"] == library.POINTER_SCHEMA, "refresh v2 index")
	Items = [R for R in Index["items"] if R["tool_id"] == Tool and eligible(R)]
	require(len(Items) == 1, "missing, ambiguous, archived or blocked: " + Tool)
	return Items[0]


def live(Roots, Key):
	Alias, Tool = Key.split(":", 1)
	require(Alias in Roots, "unavailable project: " + Alias)
	Root = Roots[Alias]
	require(Root.is_dir(), "missing project: " + Alias)
	with corrections.read_batch(Root):
		Pointer = current(Root, Tool)
		Row = library.read_card(Root, Pointer["location"], _Locked=True)
		catalog.validate_lead(Root, Row, Pointer["location"], Tool, Pointer["sha256"], [])
		return Row


def check(Roots, State, Id, Known=None):
	"""Recheck the declared proof closure, never treating an analogy as a dependency."""
	Known = {} if Known is None else Known
	for Target in sorted(closure(dependencies(State), Id)):
		if(Target in Known):
			continue
		Node = State["nodes"][Target]
		Key = identity(Node["project"], Node["tool_id"])
		try:
			Row = live(Roots, Key)
			require(node(Node["project"], Row) == node(Node["project"], Node), "changed version/location")
		except catalog.INVALID as Error:
			raise ValueError(Key + ": " + str(Error)) from Error
		Known[Target] = Row
	return Known[Id]


def verify_hit(Roots, State, Alias, Lead, Known):
	Id = revision(node(Alias, Lead))
	if(Id in State["nodes"]):
		require(State["nodes"][Id]["location"] == Lead["location"], "refresh moved pointer")
		Known[Id] = Lead
		try:
			check(Roots, State, Id, Known)
		finally:
			Known.pop(Id, None)
		Lead.update(asset_revision=Id, asset_kind=State["nodes"][Id]["kind"])
		if(Id in State["shelf"]):
			Lead["shared"] = "proof_snapshot" if State["shelf"][Id]["proof"] else "reading_card"
	elif(any(Key.rsplit("@", 1)[0] == identity(Alias, Lead["tool_id"]) for Key in State["nodes"])):
		Lead["asset_state"] = "NEW_VERSION_NO_INHERITED_LINKS"


def select(Roots, State, Key):
	if(Key in State["nodes"]):
		return Key
	Alias, Tool = Key.split(":", 1)
	Id = revision(node(Alias, current(Roots[Alias], Tool)))
	require(Id in State["nodes"], "pin this exact version first: " + Key)
	return Id


def pin(Roots, State, Key, Kind):
	require(Kind in KINDS, "unknown asset kind")
	Row = live(Roots, Key)
	Node = dict(node(Key.split(":", 1)[0], Row), kind=Kind, title=Row["title"])
	Id = revision(Node)
	require(State["nodes"].setdefault(Id, Node) == Node, "conflict with pinned version")
	return dict(revision=Id, asset=Node, trust=TRUST)


def link(Roots, State, Source, Kind, Target, Basis):
	Id, Other = (select(Roots, State, K) for K in (Source, Target))
	require(Kind in RELATIONS and Basis.strip() and Id != Other, "need distinct endpoints and basis")
	if(Kind == "depends_on"):
		require(Id not in closure(dependencies(State), Other), "cyclic dependency")
	Known = {}
	for Key in (Id, Other):
		check(Roots, State, Key, Known)
	Edge = dict(source=Id, target=Other, kind=Kind, basis=Basis.strip(), trust="AUTHOR_ASSERTED")
	if(Edge not in State["edges"]):
		State["edges"].append(Edge)
	return Edge


def trace(Roots, State, Key):
	"""Include previous versions when a stable name has changed or disappeared."""
	Seeds = [Id for Id in State["nodes"] if Id == Key or Id.rsplit("@", 1)[0] == Key]
	require(Seeds, "no recorded asset: " + Key)
	Deps, Users = dependencies(State), defaultdict(list)
	for Consumer, Inputs in Deps.items():
		for Input in Inputs:
			Users[Input].append(Consumer)
	Affected = set().union(*(closure(Users, Id) for Id in Seeds))
	Needed = set().union(*(closure(Deps, Id) for Id in Seeds))
	Known, Blocked = {}, {}
	for Id in sorted(Affected | Needed):
		try:
			check(Roots, State, Id, Known)
		except catalog.INVALID as Error:
			Blocked[Id] = str(Error)
	return dict(revisions=Seeds, prerequisites=sorted(Needed.difference(Seeds)),
		consumers=sorted(Affected.difference(Seeds)), blocked=Blocked, trust=TRUST,
		links=[E for E in State["edges"] if E["source"] in Seeds or E["target"] in Seeds])


def proof_files(Root, Row):
	"""Accept bound self-contained lean-submission/v1 material, not a status string."""
	Refs, Data = {}, {}
	for PathValue in PROOF:
		Matches = [R for R in Row["evidence"] if R.get("path") == PathValue]
		require(len(Matches) == 1, "need a unique proof reference: " + PathValue)
		Ref = Refs[PathValue] = Matches[0]
		Raw = library.inside(Root, PathValue).read_bytes()
		require(library.digest(Raw) == Ref["sha256"], "changed evidence")
		Data[Path(PathValue).name] = Raw
	Cert, Brief = json.loads(Data["LEAN.json"]), json.loads(Data["brief.json"])
	Reviewers = Cert["reviewers"]
	require(isinstance(Reviewers, list) and len(Reviewers) == 2
		and all(isinstance(Id, str) and Id.strip() and Id == Id.strip() for Id in Reviewers)
		and Reviewers[0] != Reviewers[1], "need two distinct reviewer IDs")
	require(Cert["schema"] == "lean-submission/v1" and Cert["status"] == "LEAN_STRICT"
		and not Cert["citations"] and Cert["review"] != Cert["readback"], "need strict reviewed evidence")
	require(Cert["files"] == {Path(P).name: Refs[P]["sha256"] for P in PROOF[1:]}, "material mismatch")
	Fact = Refs[PROOF[2]]["locator"]
	Claim, = [F for F in Brief["facts"] if F["id"] == Fact]
	Record = Cert["roots"][Fact]
	Name = Record["declaration"]
	Decl, = [D for D in Cert["declarations"] if D["declaration"] == Name]
	require(Claim["kind"] == "proof" and Name == Refs[PROOF[0]]["locator"] == Refs[PROOF[1]]["locator"]
		and Record["file"] == "Main.lean" and Record["source_sha256"] == Cert["files"]["Main.lean"]
		and Record["exact_root_passed"] is True and Record["machine_verification_passed"] is True
		and not Record["external_axioms"] and set(Decl["axioms"]) <= {"propext", "Classical.choice", "Quot.sound"}
		and Decl["semantic_sha256"] == Record["semantic_sha256"]
		and Decl["environment_sha256"] == Record["environment_sha256"], "root mismatch")
	return Data, dict(fact=Fact, statement=Claim["statement"], declaration=Name,
		lean_version=Decl["lean_version"], expected_type=Record["expected_type"])


def blob(Folder, Version):
	require(re.fullmatch("[0-9a-f]{64}", Version), "invalid object id")
	return library.inside(Folder, "objects/" + Version)


def collect(Roots, Node, Row, Reading):
	Root = Roots[Node["project"]]
	Data, Proof = ({}, None) if Reading else proof_files(Root, Row)
	Data["card.md"] = library.inside(Root, Node["location"]).read_bytes()
	require(library.digest(Data["card.md"]) == Node["sha256"], "card changed")
	return Data, dict(asset=Node, proof=Proof, trust=TRUST,
		files={Name: library.digest(Raw) for Name, Raw in Data.items()})


def promote(Folder, Roots, State, Key, Consumer, Reason, Reading=False):
	Id, UsedBy = (select(Roots, State, K) for K in (Key, Consumer))
	Node = State["nodes"][Id]
	require(Reason.strip() and Node["project"] != State["nodes"][UsedBy]["project"], "explain cross-project reuse")
	Links = [E for E in State["edges"] if E["source"] == UsedBy and E["target"] == Id
		and (E["kind"] == "depends_on" or (Reading and E["kind"] == "method_analogy"))]
	require(Links, "record actual use in a different project first")
	Known = {}
	check(Roots, State, UsedBy, Known)
	Row = check(Roots, State, Id, Known)
	Data, Package = collect(Roots, Node, Row, Reading)
	Package.update(reason=Reason.strip(), uses=Links)
	Previous = State["shelf"].get(Id)
	require(not Previous or Previous == Package, "preserve previous promotion")
	for Name, Raw in Data.items():
		library.immutable_write(blob(Folder, Package["files"][Name]), Raw)
	State["shelf"][Id] = Package
	return Package


def extract(Folder, Roots, State, Id, Out, History=False):
	require(not Out.exists(), "output already exists")
	Package = State["shelf"][Id]
	Node = State["nodes"][Id]
	require(Package["asset"] == Node and Package["files"]["card.md"] == Node["sha256"], "wrong origin")
	Data = {}
	for Name, Version in Package["files"].items():
		require(Name in ("card.md", "Main.lean", "brief.json", "LEAN.json"), "invalid file name")
		Data[Name] = blob(Folder, Version).read_bytes()
		require(library.digest(Data[Name]) == Version, "corrupt object: " + Name)
	if(not History):
		Row = check(Roots, State, Id)
		if(Package["proof"] is not None):
			Files, Proof = proof_files(Roots[Node["project"]], Row)
			require(Files == {K: V for K, V in Data.items() if K != "card.md"}
				and Proof == Package["proof"], "changed proof")
	Status = "HISTORY_ONLY_RECHECK_INDEPENDENTLY" if History else TRUST
	return deliver(Out, Data, dict(Package, trust=Status))


def deliver(Out, Data, Package):
	Out.mkdir(parents=True)
	for Name, Raw in Data.items():
		library.immutable_write(Out / Name, Raw)
	library.immutable_write(Out / "origin.json", library.json_bytes(Package))
	return dict(revision=revision(Package["asset"]), output=str(Out), trust=Package["trust"])


def run(File, Args):
	File = File.resolve()
	Folder = graph_path(File).parent
	if(Args.command == "inventory"):
		return inventory(File)
	Roots = catalog.projects(File)
	if(Args.command in ("trace", "shelf", "extract", "borrow")):
		State = load(File)
		if(Args.command == "trace"):
			return trace(Roots, State, Args.key)
		if(Args.command == "shelf"):
			return dict(packages=State["shelf"], trust="HISTORICAL_LISTING_ONLY")
		Id = select(Roots, State, Args.key)
		if(Args.command == "borrow"):
			Row = check(Roots, State, Id)
			return deliver(Args.out, *collect(Roots, State["nodes"][Id], Row, Args.reading))
		return extract(Folder, Roots, State, Id, Args.out, Args.history)
	with library.writer_lock(Folder):
		PathValue = graph_path(File)
		Before = PathValue.read_bytes() if PathValue.exists() else None
		State = load(File)
		if(Args.command == "pin"):
			Result = pin(Roots, State, Args.key, Args.kind)
		elif(Args.command == "link"):
			Result = link(Roots, State, Args.key, Args.relation, Args.target, Args.basis)
		else:
			Result = promote(Folder, Roots, State, Args.key, Args.consumer, Args.reason, Args.reading)
		After = library.json_bytes(State)
		library.immutable_write(marker(File), SCHEMA.encode())
		if(After != Before):
			library.atomic_write(PathValue, After, Before)
		return Result


def main():
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--catalog", type=Path, required=True)
	Sub = Parser.add_subparsers(dest="command", required=True)
	Sub.add_parser("inventory")
	Sub.add_parser("shelf")
	Sub.add_parser("trace").add_argument("key")
	Pin = Sub.add_parser("pin")
	Pin.add_argument("key")
	Pin.add_argument("kind", choices=KINDS)
	Link = Sub.add_parser("link")
	Link.add_argument("key", help="consumer for depends_on")
	Link.add_argument("relation", choices=RELATIONS)
	Link.add_argument("target")
	Link.add_argument("--basis", required=True)
	Promote = Sub.add_parser("promote")
	Promote.add_argument("key")
	Promote.add_argument("--consumer", required=True)
	Promote.add_argument("--reason", required=True)
	Promote.add_argument("--reading", action="store_true", help="keep only the reading card, no proof")
	Borrow = Sub.add_parser("borrow", help="stage a current asset before recording reuse")
	Borrow.add_argument("key")
	Borrow.add_argument("--out", type=Path, required=True)
	Borrow.add_argument("--reading", action="store_true", help="only the reading card")
	Extract = Sub.add_parser("extract")
	Extract.add_argument("key")
	Extract.add_argument("--out", type=Path, required=True)
	Extract.add_argument("--history", action="store_true", help="historical output even when the origin is unavailable")
	Args = Parser.parse_args()
	try:
		Result = run(Args.catalog, Args)
	except catalog.INVALID as Error:
		Parser.error(str(Error))
	print(json.dumps(Result, ensure_ascii=False, indent=2))


if(__name__ == "__main__"):
	main()
