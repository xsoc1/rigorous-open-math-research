#!/usr/bin/env python3
"""Calculate AND/OR route readiness; only actual root evidence can close a goal."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from lean_runtime import sha256_file
from lean_evidence import recheck_manifest


def evaluate_routes(Graph, Root, RootManifest=None):
	if(not isinstance(Graph, dict) or not isinstance(Graph.get("nodes"), list)):
		raise ValueError("a route graph requires a nodes array")
	for Node in Graph["nodes"]:
		if(not isinstance(Node.get("id"), str) or not Node["id"] or not isinstance(Node.get("semantic_sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", Node["semantic_sha256"])):
			raise ValueError("each node needs an ID and a nonempty SHA-256 statement identity")
	Nodes = {Node["id"]: Node for Node in Graph["nodes"]}
	if(len(Nodes) != len(Graph["nodes"]) or Root not in Nodes):
		raise ValueError("unique node IDs and an existing root are required")
	Ready = set()
	Selected = {}
	Rejected = {}
	for Name, Node in Nodes.items():
		Evidence = Node.get("evidence")
		if(Evidence):
			try:
				FilePath = Path(Evidence["manifest"])
				Check = recheck_manifest(FilePath)
				Bound = sha256_file(FilePath) == Evidence["sha256"] and Check.get("semantic_sha256") == Node["semantic_sha256"]
				if(Bound and Check["exact_root_passed"] is True):
					Ready.add(Name)
					Selected[Name] = "checked_evidence"
				else:
					Rejected[Name] = "evidence does not close this statement version"
			except (OSError, ValueError, KeyError, TypeError):
				Rejected[Name] = "unavailable or invalid evidence"
	# Least fixed point: a cycle cannot create a proof; an alternative ready route can break it.
	Changed = True
	while(Changed):
		Changed = False
		for Name, Node in Nodes.items():
			if(Name in Ready):
				continue
			for Route in Node.get("routes", []):
				Dependencies = Route.get("dependencies", [])
				if(not isinstance(Dependencies, list) or not Dependencies or not Route.get("id") or Route.get("statement_sha256") != Node["semantic_sha256"]):
					continue
				if(all(Dependency in Ready for Dependency in Dependencies)):
					Ready.add(Name)
					Selected[Name] = Route["id"]
					Changed = True
					break
	Result = {"root": Root, "status": "ready_to_materialize" if Root in Ready else "open", "ready_nodes": sorted(Ready), "open_nodes": sorted(set(Nodes) - Ready), "selected_routes": Selected, "rejected_evidence": Rejected, "exact_root_passed": False, "scope": "route readiness; route records are not Lean proof terms"}
	if(RootManifest):
		Check = recheck_manifest(RootManifest)
		Closed = Check["exact_root_passed"] is True and Check.get("semantic_sha256") == Nodes[Root].get("semantic_sha256")
		Result.update(status="closed" if Closed else "root_check_incomplete", exact_root_passed=Closed, root_evidence_check=Check, scope="saved root evidence rechecked against current inputs; no new Lean replay")
	return Result


def compose(Spec):
	"""Render only closed applications and conjunctions. Never infer a type or certify a result."""
	Imports,Active = set(),set()
	Nodes = Spec["nodes"]
	if(not isinstance(Nodes,dict) or not 1<=len(Nodes)<=256):
		raise ValueError("expected a small closed proof plan")
	def name(Value):
		if(not isinstance(Value,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9']*(?:\.[A-Za-z_][A-Za-z_0-9']*)*",Value) or len(Value)>512):
			raise ValueError("use an ordinary qualified Lean name")
		return Value
	def statement(Type):
		if(not isinstance(Type,str) or not Type.strip() or len(Type)>32000 or
			re.search(r"--|/-|-/|:=|[;#\x00-\x08\x0b-\x1f\x7f\x60]|\b(by|sorry|admit|axiom|unsafe|theorem|def|where|macro|run_cmd|run_tac|syntax|elab|set_option|instance)\b",Type)):
			raise ValueError("use a fixed proposition without commands, tactics or placeholders")
		return " ".join(Line.strip() for Line in Type.splitlines())
	def pair(Values):
		if(len(Values)<2):
			raise ValueError("a conjunction needs at least two proofs")
		Tail = Values[-1]
		for V in reversed(Values[:-1]):
			Tail = "(And.intro "+V+" "+Tail+")"
		return Tail
	Remaining = 512
	def visit(Key):
		nonlocal Remaining
		Remaining -= 1
		if(Key in Active or Remaining<0 or len(Active)>=64):
			raise ValueError("circular or oversized assembly")
		Node = Nodes[Key]
		if("declaration" in Node):
			if(set(Node)!={"module","declaration"} or Node["declaration"]==Spec["declaration"]):
				raise ValueError("a goal cannot be its own premise")
			Imports.add(name(Node["module"]))
			return "(@"+name(Node["declaration"])+")"
		Active.add(Key)
		Children = Node["inputs"]
		if(not isinstance(Children,list) or not Children or len(set(Children))!=len(Children)):
			raise ValueError("supply distinct, nonempty inputs")
		Parts = [visit(K) for K in Children]
		if(Node["op"]=="and"):
			Term = pair(Parts)
		elif(Node["op"] in ("apply","packed")):
			if("declaration" not in Nodes[Node["rule"]]):
				raise ValueError("use a named conditional theorem")
			Rule = visit(Node["rule"])
			Term = Rule+" "+(pair(Parts) if Node["op"]=="packed" else " ".join(Parts))
		else:
			raise ValueError("unsupported proof step")
		Active.remove(Key)
		return "(show "+statement(Node["expected_type"])+" from "+Term+")" if Key!=Spec["goal"] else Term
	Root = Nodes[Spec["goal"]]
	Type = statement(Root["expected_type"])
	Term = visit(Spec["goal"])
	if(len(Type)+len(Term)>150000):
		raise ValueError("split the candidate into smaller theorems")
	Source = "".join("import "+Module+"\n" for Module in sorted(Imports))
	Source += "\ntheorem "+name(Spec["declaration"])+" :\n    "+Type+" :=\n  "+Term+"\n"
	return dict(status="candidate",exact_root_passed=False,source=Source)


def main():
	Parser = argparse.ArgumentParser(description=__doc__)
	Source = Parser.add_mutually_exclusive_group(required=True)
	Source.add_argument("--graph")
	Source.add_argument("--compose",action="store_true",help="read an explicit term plan from stdin, emit an unverified candidate")
	Parser.add_argument("--root")
	Parser.add_argument("--root-manifest")
	Arguments = Parser.parse_args()
	try:
		if(Arguments.compose):
			if(Arguments.root or Arguments.root_manifest):
				Parser.error("a candidate cannot include a checked root")
			Result = compose(json.load(sys.stdin))
		else:
			if(not Arguments.root):
				Parser.error("--graph requires --root")
			Result = evaluate_routes(json.loads(Path(Arguments.graph).read_text(encoding="utf-8")), Arguments.root, Arguments.root_manifest)
	except (OSError, ValueError, KeyError, TypeError, AttributeError) as Failure:
		print(json.dumps({"status": "invalid", "exact_root_passed": False, "reason": str(Failure)}))
		return 2
	print(json.dumps(Result, ensure_ascii=False, indent="\t"))
	return 0


if(__name__ == "__main__"):
	sys.exit(main())
