#!/usr/bin/env python3
"""Seal a complete mathematical submission. No upload, canonical write or proof-policy override."""

import argparse
from graphlib import TopologicalSorter
from html import escape
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from lean_evidence import check_run_index, current_module_resolution, recheck_manifest, require
from lean_runtime import hash_bytes, workflow_scripts
from verify_lean_project import ALLOWED_AXIOMS


def checked_target(PathName, IsCitation, Trace=None, Scopes=None):
	"""The strict verifier leaves external axioms open even after a submission passes."""
	Run = {}
	Check = recheck_manifest(PathName, Capture=Run)
	require(Run and Check.get("manifest_sha256"), f"invalid run {PathName}: {Check.get('reasons')}")
	Target = Run["target"]
	Name = Target["declaration"]
	Extra = set(Target["unexpected_axioms"])
	require(Target["kind"] == ("axiom" if IsCitation else "theorem"), f"{Name}: wrong declaration kind")
	require(Target["comparison"]["status"] == "matched" and not Target["identity_mismatches"],
		f"{Name}: intended type, binders or identity mismatch")
	require(not Target["unsafe_dependencies"] and not Target["unknown_dependencies"], f"{Name}: unsafe or unknown dependency")
	require(set(Target["expected_statement"]["axioms"]) <= ALLOWED_AXIOMS, f"{Name}: extra axiom in expected type")
	require(not (Extra & {"sorryAx", "Lean.ofReduceBool", "Lean.ofReduceNat", "Lean.trustCompiler"})
		and not any(A.startswith("LeanVerifyV2.") for A in Extra),
		f"{Name}: proof hole or compiler trust")
	if(IsCitation):
		require(Extra == {Name}, f"{Name}: not a single external axiom")
	if(Extra):
		# A strict open result normally stops before live module resolution.
		require(Check["reasons"] == ["root_not_closed"] and Run["root_closure"]["status"] == "open"
			and set(Run["root_closure"]["unproved_or_untrusted_leaves"]) == Extra,
			f"{Name}: not open solely on the listed axioms: {Check['reasons']}")
		Changes = current_module_resolution(Path(Run["project_root"]), Path(Run["evidence"]["run_directory"]),
			Run["environment"], Target["imported_modules"])
		require(not Changes, f"{Name}: current imports do not resolve to the checked modules")
	else:
		require(Check["exact_root_passed"] is True, f"{Name}: strict verification failed: {Check['reasons']}")
	Formal = {K: Target[K] for K in ("declaration", "kind", "actual_type", "universes", "axioms",
		"semantic_sha256", "environment_sha256", "type_sha256")}
	Formal["lean_version"] = Run["environment"]["lean_version"]
	if(Scopes is not None):
		from lean_scope import logical_view
		View = logical_view(Target["type_expression"],Scopes["describe"])
		if(View):
			Scopes["views"][Name] = View
	Root = Path(Run["project_root"]).resolve()
	Scope = (Root, Run["evidence"]["input_sha256"], Target["module"], Target["environment_sha256"])
	Receipt = dict(declaration=Name, manifest_sha256=Check["manifest_sha256"],
		contract=Run["evidence"].get("contract"),
		run_id=Run["run_id"], machine_verification_passed=Run["machine_verification_passed"],
		input_snapshot_sha256=Run["evidence"]["snapshot_sha256"], file=Path(Target["file"]).as_posix(),
		source_sha256=Run["input_hashes"][Target["file"]], environment_sha256=Target["environment_sha256"],
		expected_type=Target["expected_type"], exact_root_passed=Check["exact_root_passed"],
		external_axioms=sorted(Extra), semantic_sha256=Target["semantic_sha256"])
	if(Trace is not None):
		# Derive these links from the exact bytes checked above, not a user-supplied import list.
		Trace[Name] = dict(bodies={D["name"]:D["body_dependencies"] for D in Target["dependencies"]},
			modules={M["module"]:M["olean"] for M in Target["imported_modules"]},
			artifacts=Target["import_artifacts"],compiled=Run["evidence"]["compiled_artifacts"],inputs=Run["input_hashes"])
	return Formal, Scope, Receipt, Root / Target["file"], Run["input_hashes"], Path(Run["evidence"]["run_directory"])


def inventory(Brief, Roots):
	Facts = Brief["facts"]
	require(isinstance(Facts, list) and Facts and isinstance(Roots, dict), "nonempty facts and root mapping required")
	Ids = set()
	for Fact in Facts:
		Key = Fact["id"]
		require(isinstance(Key, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", Key)
			and Key not in Ids, "invalid or duplicate fact ID")
		require(Fact["kind"] in ("proof", "disproof", "conditional", "observation"), f"{Key}: open material is draft only")
		require(isinstance(Fact["statement"], str) and Fact["statement"].strip(), f"{Key}: missing statement")
		Ids.add(Key)
	require(Brief["goal"] in Ids and Ids == set(Roots), "roots must cover every submitted fact exactly")
	for Fact in Facts:
		for Field in ("needs", "related"):
			Links = Fact.get(Field, [])
			require(isinstance(Links, list) and set(Links) <= Ids, f"{Fact['id']}: missing {Field} entry")
	tuple(TopologicalSorter({F["id"]: F.get("needs", []) for F in Facts}).static_order())
	return Facts


def check_material(Brief, Stage, Base):
	"""Resolve the deliver.py project-relative fragments in its offline evidence copy."""
	References = []
	for Node in [Brief, *Brief["facts"]]:
		for Key in ("title", "result", "idea", "routes", "decision", "notation", "references", "statement", "body"):
			Value = Node.get(Key, "").strip()
			if(Value.startswith("@")):
				References.append(Value[1:])
		Evidence = Node.get("evidence", [])
		require(isinstance(Evidence, list), "expected a list of evidence files")
		References.extend(Evidence)
	for Name in References:
		require(isinstance(Name, str) and Name and not Path(Name).anchor and ".." not in Path(Name).parts
			and (Base / Name).as_posix() in Stage, f"not in staged evidence: {Name}")


def workflow():
	Pathname = workflow_scripts(Path(__file__).resolve().parent).resolve()
	require((Pathname/"agent_review.py").is_file(),"catalog requires the matching research workflow")
	sys.path.insert(0,str(Pathname))
	import agent_review
	require(Path(agent_review.__file__).resolve().parent==Pathname,"workflow origin mismatch")
	return agent_review


def catalogue(Project, Plan, Wire):
	Name = Plan["catalog"]
	Root = Project if Name=="." else Wire.local(Project,Name)
	return Root,Wire.claims(Root)


def import_link(Project, Target, Trace, Root, Evidence=None, Stops=()):
	"""Prove proof-term use AND identify the compiled module, even for a prior LEAN_PATH build."""
	Name = Root["declaration"]
	Source = str(Path(Root["file"].replace("\\","/")))
	Here = Trace[Target]
	Parents,Queue = {Target:None},[Target]
	for N in Queue:
		if(N==Name):
			break
		if(N in Stops):
			continue
		for Child in Here["bodies"].get(N,[]):
			if(Child not in Parents):
				Parents[Child] = N
				Queue.append(Child)
	require(Name!=Target and Name in Parents,f"{Target}: no proof-term use of {Name}; check needs. "
		"If another conclusion uses this premise, register the actual consumer or prove the complete joint statement. "
		"Do not drop a needed premise or add an unused call.")
	Module = ".".join(Path(Source).with_suffix("").parts)
	Artifact = Here["artifacts"].get(Module)
	require(Artifact and Here["modules"].get(Module)==Artifact["path"],f"{Name}: missing verified module {Module}")
	Pathname = Path(Artifact["path"])
	Digest = Artifact["sha256"]
	How = "same-build"
	if(Here["compiled"].get(str(Pathname))==Digest):
		require(Here["inputs"].get(Source)==Root["source_sha256"],f"{Name}: compiled source differs from the reviewed source")
	else:
		# A prebuilt module is reusable only with its already sealed build receipt. Never search the machine.
		Message = f"{Name}: no matching prior build; compile its registered source in the consuming project"
		require(Pathname.is_absolute() and Pathname.resolve().is_relative_to(Project),Message)
		Lib = Pathname.parents[len(Path(Source).parts)-1]
		require(Lib.name=="lib" and Lib.parent.name==Root["run_id"] and Lib.parent.parent.name=="lean-verification-runs",Message)
		Manifest = Lib.parents[2]/"run-manifest.json"
		if(Manifest.is_file()):
			require(Manifest.resolve().is_relative_to(Project),Message)
			Raw = Manifest.read_bytes()
			Indexed = hash_bytes(Raw)!=Root["manifest_sha256"]
		else:
			Indexed = True
		if(Indexed):
			Manifest = Lib.parent/"run-manifest.json"
			require(Manifest.resolve().is_relative_to(Project) and Manifest.is_file(),Message)
			check_run_index(Lib.parent,Root["manifest_sha256"])
			Raw = Manifest.read_bytes()
			require(hash_bytes(Raw)==Root["manifest_sha256"],Message)
		Run = json.loads(Raw)
		require(Indexed==(Run["evidence"].get("isolated_run") is True),Message)
		require(Run["run_id"]==Root["run_id"] and Run["target"]["module"]==Module and
			Run["target"]["declaration"]==Name and Run["target"]["file"]==Source and
			Run["input_hashes"].get(Source)==Root["source_sha256"] and
			Run["evidence"]["compiled_artifacts"].get(str(Pathname))==Digest,Message)
		How = "sealed-build"
	Outputs = Here["compiled"] if How=="same-build" else Run["evidence"]["compiled_artifacts"]
	require(Artifact.get("ir",[None,None])==[Outputs.get(str(Pathname.with_suffix(S))) for S in (".ir",".ir.sig")],
		f"{Name}: IR artifacts do not match the recorded build")
	if(Evidence is not None):
		# Expose only the verified slice, never the machine's library paths or full dependency graph.
		Chain = [Name]
		while(Parents[Chain[-1]] is not None):
			Chain.append(Parents[Chain[-1]])
		Inputs = Here["inputs"] if How=="same-build" else Run["input_hashes"]
		Evidence.update(module=Module,origin=How,proof_use=list(reversed(Chain)),
			source=Path(Source).as_posix(),source_sha256=Inputs[Source],compiled_olean_sha256=Outputs[str(Pathname)],
			loaded_olean_sha256=Digest,prior_run_id=Root["run_id"],prior_manifest_sha256=Root["manifest_sha256"])
	return dict(module=Module,olean_sha256=Digest,origin=How,
		use="direct" if Name in Here["bodies"][Target] else "via-proof")


def source_index(Wire, Root, Rows, Row, Evidence, Include, Staged):
	"""Index the consuming build and only its bound project sources. No filesystem search."""
	ByHash = {}
	for Name,Digest in Staged.items():
		ByHash.setdefault(Digest,[]).append(Name)
	Files,Modules = [],{}
	for F in Row["files"]:
		if(F["role"] not in ("lean","source","proof")):
			continue
		Digest = F.get("sha256")
		if(Digest in ByHash):
			Files.append(dict(catalog=F["path"],stage=ByHash[Digest],
				role=F["role"],locator=F["locator"],sha256=Digest))

	Inputs = Evidence["inputs"]
	for Name,Digest in Inputs.items():
		if(not Name.endswith(".lean")):
			continue
		Module = ".".join(Path(Name).with_suffix("").parts)
		Info = dict(source_sha256=Digest,stage=ByHash.get(Digest,[]))
		Artifact = Evidence["artifacts"].get(Module)
		if(Artifact and Evidence["modules"].get(Module)==Artifact["path"]):
			Info["loaded_olean_sha256"] = Artifact["sha256"]
			Compiled = Evidence["compiled"].get(str(Path(Artifact["path"])))
			if(Compiled):
				Info["compiled_olean_sha256"] = Compiled
		Modules[Path(Name).as_posix()] = Info

	# An indirect import is an input to this compilation, not another submitted
	# assertion. Attach only already registered, reviewed sources of the same version.
	for Key in Row["closure"]:
		Parent = Rows.get(Key)
		if(not Parent or Parent.get("issues") or Parent["check"]["tier"]!="lean"):
			continue
		for F in Parent["files"]:
			if(F["role"]!="lean" or F.get("state")!="same"):
				continue
			Name = F["path"].split("/verification/",1)[-1]
			Info = Modules.get(Name)
			if(not Info or Info.get("catalog") or Info["source_sha256"]!=F["sha256"]):
				continue
			Source = Wire.local(Root,Wire.attachment(F["path"]))
			require(Source.stat().st_size<=8_000_000,"supporting source too large: "+F["path"])
			Include(Source,"prerequisite lean",F["sha256"])
			Info.update(catalog=F["path"],locator=F["locator"])
	return dict(material=Files,modules=Modules)


def part_inputs(Wire, Data, Goal, Roots, Trace):
	"""Use the same proof frontier as flow trace, not the main theorem's import list."""
	Catalog = {R["id"]:R for R in Data["claims"]}
	Listed = Catalog[Goal].get("needs",[])
	Own = {R["declaration"] for R in Roots.values()}
	Known = {}
	for Key,Row in Catalog.items():
		Name = (Row.get("formal") or {}).get("declaration")
		if(Name and Name not in Own and not Row.get("aliasOf")):
			Known.setdefault(Name,[]).append(Key)
	Parts = {}
	for Key,Fact in Roots.items():
		Name = Fact["declaration"]
		Run = Trace[Name]
		require(Name in Run["bodies"],Key+": missing proof-term dependencies")
		Calls = Wire.results.first_calls(Run["bodies"],Name,Known)
		Parents = []
		for Dep in sorted(Calls):
			Hits = [K for K in Known[Dep] if K in Listed] or Known[Dep]
			require(len(Hits)==1,Key+": ambiguous registered premise "+Dep+": "+", ".join(Hits))
			Parent = Hits[0]
			require(Parent not in Roots,Key+": premise name collides with a submitted fact: "+Parent)
			Parents.append(Parent)
		if(Key==Goal):
			Missing,Extra = set(Parents)-set(Listed),set(Listed)-set(Parents)
			require(not Missing,Goal+": add direct proof dependencies to needs: "+", ".join(sorted(Missing)))
			require(not Extra,Goal+": not a direct proof dependency: "+", ".join(sorted(Extra)))
		else:
			Parts[Key] = Parents
	return Parts


def module_inputs(Fact, Run):
	"""Freeze only project modules actually built and loaded for this declaration."""
	Files = {Fact["file"].replace("\\","/"):Fact["source_sha256"]}
	for Pathname,Digest in Run["inputs"].items():
		if(not Pathname.endswith(".lean")):
			continue
		Module = ".".join(Path(Pathname).with_suffix("").parts)
		Artifact = Run["artifacts"].get(Module)
		if(Artifact and str(Path(Artifact["path"])) in Run["compiled"]):
			require(Run["modules"].get(Module)==Artifact["path"] and
				Run["compiled"][str(Path(Artifact["path"]))]==Artifact["sha256"],
				Fact["declaration"]+": unresolved compiled module "+Module)
			Key = Pathname.replace("\\","/")
			require(Files.setdefault(Key,Digest)==Digest,"conflicting source versions: "+Key)
	return Files


def link_premises(Project, Plan, Goal, Roots, Trace, Include, Staged):
	Wire = workflow()
	Root,Data = catalogue(Project,Plan,Wire)
	PerRoot = Plan.get("review_index")==3
	Parts = part_inputs(Wire,Data,Goal,Roots,Trace) if PerRoot else {}
	Keys = [Goal,*(K for Parents in Parts.values() for K in Parents)]
	Index = {R["id"]:R for R in Wire.results.checked_rows(Root,Data,Keys)}
	Row,Target = Index[Goal],Roots[Goal]
	for Key in ("reduction","challenges"):
		if(Key in Row):
			Target[Key] = Row[Key]
	Proofs = [(Wire.state.file_hash(Wire.local(Root,F["path"])),F["locator"]) for F in Row["files"] if F["role"]=="proof"]
	require(Target["statement"]==Row["text"] and Proofs and sorted(Proofs)==sorted(
		(D,Target["proof_locators"][N]) for N,D in Target["proof_files"].items()),Goal+": catalogue statement or proof differs")
	Authors = list(Plan["author_ids"])
	require(set(Row.get("author_ids",[]))<=set(Authors),Goal+": missing author identity")
	Direct = set(Trace[Target["declaration"]]["bodies"][Target["declaration"]])
	Known = {(R.get("formal") or {}).get("declaration") for R in Data["claims"] if R.get("formal")}
	Missing = (Known & Direct) - {R["declaration"] for R in Roots.values()} - {
		(Index.get(K,{}).get("formal") or {}).get("declaration") for K in Row["needs"]}
	require(not Missing,Goal+": add direct proof dependencies to needs: "+", ".join(sorted(Missing)))
	Attachments = {}
	def premise(K):
		if(K in Attachments):
			return Attachments[K]
		require(K in Index,K+": missing registered premise")
		Parent = Index[K]
		Info = Parent["check"]
		Problems = Parent["issues"]+Info.get("appendix",{}).get("missing",[])
		require(Info.get("tier")=="lean" and Info["code"] in ("strict","external") and not Problems,
			f"{K}: need current full Lean evidence; "+("; ".join(Problems) or Info["code"]))
		Spec = Parent["formal"]
		[Build] = [F for F in Parent["files"] if F["role"]=="build" and F["path"].endswith("LEAN.json")]
		def attach(File):
			Item = Wire.local(Root,Wire.attachment(File["path"]))
			require(Item.stat().st_size<=8_000_000,"premise original too large: "+File["path"])
			return Include(Item,"prerequisite "+File["role"],File["sha256"])
		Packet = Wire.parse(attach(Build))
		Fact = Packet["roots"][Spec["root"]]
		Anchors = []
		for F in Parent["files"]:
			if(F["role"] in ("proof","axioms","source") or
				(F["role"]=="lean" and F["sha256"]==Fact["source_sha256"])):
				attach(F)
				Anchors.append({N:F[N] for N in ("path","role","locator","sha256")})
		require(any(A["role"]=="lean" for A in Anchors),K+": no exact Lean source")
		Reference = dict(version=Wire.results.signature(Parent),declaration=Fact["declaration"],
			source=Fact["file"],source_sha256=Fact["source_sha256"],anchors=Anchors,root=Spec["root"],
			receipt=Build["path"],receipt_sha256=Build["sha256"],run_id=Fact["run_id"])
		Authors.extend(A for A in Parent.get("author_ids",[]) if A not in Authors)
		Attachments[K] = (Fact,Reference)
		return Fact,Reference
	def links(Key, Keys):
		Consumer = Roots[Key]
		Used,Builds = {},{}
		Stops = {Index[K]["formal"]["declaration"] for K in Keys} if PerRoot else set()
		if(PerRoot):
			Consumer["source_inputs"] = module_inputs(Consumer,Trace[Consumer["declaration"]])
		for K in Keys:
			if(K in Roots):
				continue
			Fact,Reference = premise(K)
			Link = import_link(Project,Consumer["declaration"],Trace,Fact,
				Builds.setdefault(K,{}) if Plan.get("review_index") in (1,2,3) else None,Stops)
			if(PerRoot):
				Link["proof_use"] = Builds[K]["proof_use"]
				Inputs = Consumer["source_inputs"]
				require(Inputs.setdefault(Fact["file"].replace("\\","/"),Fact["source_sha256"])==Fact["source_sha256"],
					K+": conflicting versions of one imported module")
			Used[K] = dict(Reference,**Link)
		return Used,Builds
	Premises,Builds = links(Goal,Row["needs"])
	Submissions = {}
	for Key,Parents in Parts.items():
		Roots[Key]["premises"],Imports = links(Key,Parents)
		Submissions[Key] = dict(declaration=Roots[Key]["declaration"],imports=Imports)
	Map = None
	if(Builds or Plan.get("review_index") in (2,3)):
		# A single frozen proof may be named relative to two roots. Resolve by digest AND locator.
		Aliases = []
		for File in Row["files"]:
			if(File["role"]=="proof"):
				Name = Wire.attachment(File["path"])
				Digest = Wire.state.file_hash(Wire.local(Root,Name))
				Matches = sorted(N for N,D in Target["proof_files"].items()
					if D==Digest and Target["proof_locators"][N]==File["locator"])
				require(Matches,Goal+": registered proof changed during indexing")
				Aliases.append(dict(catalog=Name,stage=Matches,locator=File["locator"],sha256=Digest))
		Consumer = {K:Target[K] for K in ("declaration","run_id","manifest_sha256",
			"input_snapshot_sha256","environment_sha256","file","source_sha256")}
		Map = dict(consumer=Consumer,imports=Builds,proofs=Aliases,stage=Plan["stage"],catalog=Plan["catalog"])
		if(Submissions):
			Map["parts"] = Submissions
		if(Plan.get("review_index") in (2,3)):
			SourceRow = Row
			if(PerRoot and Index.keys()-set(Row["closure"])):
				SourceRow = dict(Row,closure=Row["closure"]+sorted(Index.keys()-set(Row["closure"])))
			Map.update(source_index(Wire,Root,Index,SourceRow,Trace[Target["declaration"]],Include,Staged))
	return Premises,Authors,Map


def batch_roots(Project, Plan, Review):
	"""Resolve complete, disjoint batches. A summary is only a path index."""
	Explicit = Plan.get("roots", {})
	Batches = Plan.get("batches", [])
	require(isinstance(Explicit, dict) and isinstance(Batches, list), "expected a roots object and/or batches array")
	Roots, Pins = Explicit.copy(), {}
	for Name in Batches:
		Summary = Review.read_json(Review.bound_path(Project, Name))
		require(Summary["batch"]["current"] is True and Summary["exact_root_passed"] is True
			and Summary["targets"], "incomplete or stale batch: " + Name)
		ListPath = Review.bound_path(Project, Summary["target_list"])
		Raw = ListPath.read_bytes()
		require(hash_bytes(Raw)==Summary["target_list_sha256"],
			"restore the original list and put supplemental targets in their own file: " + Name)
		Original = json.loads(Raw,object_pairs_hook=Review.unique_object)["targets"]
		require([(T["id"],T["declaration"]) for T in Original] == [(T["id"],T["declaration"]) for T in Summary["targets"]],
			"batch must include every original target with its original identity: " + Name)
		for Item in Summary["targets"]:
			Key = Item["id"]
			require(Item["exact_root_passed"] is True and Key not in Roots, "unchecked or duplicate batch target: " + Key)
			Roots[Key] = Review.library.relative(Project, Review.bound_path(Project, Item["manifest"]))
			Pins[Key] = (ListPath, Summary["target_list_sha256"], Item["manifest_sha256"])
	return Roots, Pins


def check_batch_contract(Root, Pin, Key, Contract, Receipt):
	from lean_develop import bind_sources, load_targets, source_bindings
	PathName, Digest, ManifestDigest = Pin
	[(_, Expected, _)], Current = load_targets(Root, PathName, Key)
	if("isolation" in Contract):
		from lean_runtime import source_snapshot
		_, Bindings = source_bindings(Contract["isolation"],Root,source_snapshot(Root))
		bind_sources(Expected,Contract["isolation"],Bindings)
	require(Expected.setdefault("input_file_hashes",{}).setdefault(str(PathName),Digest)==Digest,
		"conflicting binding for the original target list")
	require(Digest==Current and Receipt["manifest_sha256"]==ManifestDigest and Receipt["exact_root_passed"]
		and Contract==Expected, "batch target does not match its original contract: "+Key)


def prepare_inputs(Project, PlanFile, Review, Preview=False):
	Lib = Review.library
	Files = {}
	def include(Name, Role, Expected=None):
		Source = Review.bound_path(Project, str(Name))
		PathName = Lib.relative(Project, Source)
		Raw = Source.read_bytes()
		Digest = hash_bytes(Raw)
		require(Expected is None or Digest == Expected, "input changed: " + PathName)
		if(PathName in Files):
			require(Files[PathName]["sha256"] == Digest, "input changed: " + PathName)
		else:
			Files[PathName] = dict(path=PathName, role=Role, sha256=Digest)
		return Raw

	Plan = json.loads(include(PlanFile, "coverage plan"), object_pairs_hook=Review.unique_object)
	Folder = Lib.inside(Project, Plan["stage"])
	require(Folder.is_dir(), "missing staged submission")
	BriefPath = Lib.inside(Folder, Plan["brief"])
	Stage = {}
	for Item in sorted(Folder.rglob("*")):
		require(not Item.is_symlink() and Item.resolve().is_relative_to(Folder), "no links outside the staged file set")
		if(Item.is_file()):
			include(Item, "submitted material")
			Stage[Item.relative_to(Folder).as_posix()] = Lib.relative(Project, Item)
	require(Lib.relative(Project, BriefPath) in Stage.values(), "brief must be a staged file")
	Brief = json.loads(include(BriefPath, "submitted material"), object_pairs_hook=Review.unique_object)
	Facts = Brief["facts"]
	Mapping, Pins = batch_roots(Project, Plan, Review)
	Proposed = {F["id"]:None for F in Facts}
	inventory(Brief, Proposed if Preview else Mapping)
	Relative = BriefPath.relative_to(Folder)
	Base = Path("evidence") if Relative.parts[0] == "evidence" else Path(".")
	check_material(Brief, Stage, Base)
	# Only material explicitly placed in the shareable stage can travel to a PR.
	Terms = (Base / "review/definitions.txt").as_posix()
	Refs = (Base / "review/references.md").as_posix()
	Shared = [N for N in (Terms, Refs) if N in Stage]
	def fragment(Value):
		return (Base / Value.strip()[1:]).as_posix()
	Definitions = list(dict.fromkeys(Lib.relative(Project,Review.bound_path(Project,N))
		for N in Plan.get("definitions",[])))
	if(Terms in Stage):
		require(Relative.as_posix()!=Terms and
			all(Terms not in Locations for Locations in Plan.get("proofs",{}).values()) and
			all(not Value.startswith("@") or fragment(Value)!=Terms for Node in [Brief,*Facts]
				for Key in ("body","statement","references","result","idea","routes","decision")
				if (Value:=Node.get(Key,"").strip())), "blind definitions cannot contain the paper")
		Origin = Stage[Terms]
		if(Plan.get("review_index") in (2,3) and "definition_origin" in Plan):
			Origin = Plan["definition_origin"]
			require(isinstance(Origin,str) and Origin.endswith("/draft/review/definitions.txt"),
				"expected an earlier staged definition")
			include(Origin,"definitions",Files[Stage[Terms]]["sha256"])
		if(Origin not in Definitions):
			Definitions.append(Origin)
	for Name in Shared:
		Raw = include(Stage[Name], "submitted material")
		require(0 < len(Raw) <= 8_000_000 and Raw.decode("utf-8-sig").strip() and b"\0" not in Raw,
			"expected a nonempty UTF-8 review excerpt: "+Name)
	if(Refs in Stage):
		require(Stage[Refs] not in Definitions,"review/references.md is for comparison, not blind reading")
	def reviewed_text(Value):
		if(not Value.strip().startswith("@")):
			return Value
		return include(Stage[fragment(Value)], "submitted material").decode("utf-8-sig").strip()
	LineCounts = {}
	def proof_anchors(Fact):
		Body = Fact.get("body","").strip()
		Locations = dict(Plan.get("proofs",{}).get(Fact["id"],{}))
		if(Body.startswith("@")):
			Locations.setdefault(fragment(Body),"L1")
		elif(Body):
			Locations[Relative.as_posix()] = "fact:"+Fact["id"]+".body"
		for Name, Loc in Locations.items():
			require(Name in Stage and isinstance(Loc,str) and Loc.strip(), "invalid proof anchor: "+Name)
			if(M:=re.fullmatch(r"L(\d+)(?:[-–]L?(\d+))?", Loc.strip())):
				if(Name not in LineCounts):
					LineCounts[Name] = len(include(Stage[Name],"submitted material").splitlines())
				require(1<=int(M[1])<=int(M[2] or M[1])<=LineCounts[Name], "proof line outside staged text: "+Name+" "+Loc)
		return dict(proof_files={N:Files[Stage[N]]["sha256"] for N in Locations},proof_locators=Locations)
	if(Preview):
		Sheet, Attention, Lines = [], [], {}
		for Fact in Facts:
			Key = Fact["id"]
			Anchors = proof_anchors(Fact)["proof_locators"]
			Sheet.append(dict(id=Key,statement=reviewed_text(Fact["statement"]),proofs=Anchors,listed=Key in Mapping))
			for Name, Loc in Anchors.items():
				Lines.setdefault(Name,[]).append(Loc)
		for Key, Item in Plan.get("citations",{}).items():
			for Role in ("confirmation","search"):
				require(include(Item[Role], Role).strip(), Key + ": empty " + Role)
		Sources = {Name:include(Name,"definitions").decode("utf-8-sig") for Name in Definitions}
		SharedText = include(Stage[Terms],"definitions").decode("utf-8-sig") if Terms in Stage else None
		if(any(Text!=SharedText for Text in Sources.values())):
			Attention.append(dict(path=Plan["stage"],question=
				"有盲读定义未随稿交付. 允许转交的定义请放到稿件的 review/definitions.txt, 对照原文放到 review/references.md."))
		if("catalog" in Plan):
			Checks = workflow().manuscript_checks
			for Name, Locs in Lines.items():
				Text = include(Stage[Name],"submitted material").decode("utf-8-sig")
				Attention.extend(dict(path=Name,**Cue) for Cue in Checks.attention(Text, Locs))
			for Name in Stage:
				if(Name not in Lines and Name.lower().endswith((".md",".txt"))):
					Sources[Name] = include(Stage[Name],"submitted material").decode("utf-8-sig")
			Attention.extend(Checks.context_notes(Sources))
		return dict(status="DRAFT",statements=Sheet,unlisted=sorted(Proposed.keys()-Mapping.keys()),
			extra=sorted(Mapping.keys()-Proposed.keys()),attention=Attention)
	Citations = Plan.get("citations", {})
	require(isinstance(Citations, dict), "citations must map exact axiom names to records")
	Formal, Roots, External, Claims = [], {}, {}, []
	Used = {}
	Names = set()
	LeanFiles = set()
	Trace = {}
	if(Pins):
		from lean_develop import batch_evidence_snapshot
		from lean_runtime import source_snapshot
		RunPaths = [*Mapping.values(), *(C["manifest"] for C in Citations.values())]
		Runs = [dict(manifest=str(Review.bound_path(Project, Name))) for Name in RunPaths]
		Before = batch_evidence_snapshot(Runs)
		Snapshots = {}
	Scopes = dict(describe=Review.describe_scope,views={}) if Plan.get("review_index") in (2,3) else None
	def inspect(Manifest, IsCitation, Goal=False):
		PathName = Review.bound_path(Project, Manifest)
		Collect = Trace if "catalog" in Plan and (Goal or not IsCitation and Plan.get("review_index")==3) else None
		View, Scope, Record, Source, Inputs, RunDir = checked_target(PathName, IsCitation, Collect, Scopes)
		Isolation = (Record.get("contract") or {}).get("isolation")
		if(Isolation):
			from lean_develop import check_absent
			check_absent(Isolation)
			if(Pins):
				for Absent in Isolation["absent"]:
					Before[str(Path(Isolation["root"])/Absent)] = None
		if(Pins):
			require(Before.get(str(PathName))==Record["manifest_sha256"] and Snapshots.setdefault(Scope[0],Inputs)==Inputs,
				"inconsistent source or manifest while combining batches")
			for Name, Digest in Record["contract"].get("input_file_hashes",{}).items():
				require(Before.setdefault(str(Scope[0]/Name),Digest)==Digest, "inconsistent bound input: "+Name)
		require(View["declaration"] not in Names, "each submitted item needs its own declaration")
		Names.add(View["declaration"])
		Formal.append(View)
		include(Source, "Lean source", Record["source_sha256"])
		if(Scopes and Goal and "lean-toolchain" in Inputs):
			Tool = Scope[0]/"lean-toolchain"
			if(re.fullmatch(rb"leanprover/lean4:v[0-9]+\.[0-9]+\.[0-9]+(?:-rc[0-9]+)?",Tool.read_bytes().strip())):
				include(Tool, "verified toolchain", Inputs["lean-toolchain"])
		include(RunDir / "input-snapshot.json", "verified inputs and expected statement", Record["input_snapshot_sha256"])
		LeanFiles.update(Digest for PathName, Digest in Inputs.items() if PathName.endswith(".lean"))
		return Scope, Record

	for Fact in Facts:
		Key = Fact["id"]
		Scope, Row = inspect(Mapping[Key], False, Key==Brief["goal"])
		Contract = Row.pop("contract",None)
		if(Key in Pins):
			check_batch_contract(Scope[0], Pins[Key], Key, Contract, Row)
		Listed = Fact.get("external_axioms", [])
		require(isinstance(Listed, list) and sorted(Listed) == Row["external_axioms"],
			f"{Key}: brief must show actual external axioms: {Row['external_axioms']}")
		# Freeze the reader-facing statement and proof selection before comparison.
		Row.update(statement=reviewed_text(Fact["statement"]), **proof_anchors(Fact))
		Roots[Key] = Row
		for Name in Row["external_axioms"]:
			Used.setdefault(Name, set()).add(Scope)
		Claims.append(dict(id="fact:" + Key, verification="formal", statement=
			f"Compare submitted fact {Key} ({Fact['kind']}) and the blind readback of {Row['declaration']}. "
			"Check the exact statement, proof files and locators in the coverage sheet against the staged originals. "
			"Check all definitions, quantifiers, scope, dependencies, and the exact conclusion including polarity. "
			"Reject weakened targets, hidden premises and observations presented as general proofs."))
	require(set(Citations) == set(Used), "missing or unused external citation; required: " + str(sorted(Used)))
	for Name, Item in Citations.items():
		require(Item["library_result"] == "no_callable_match", f"{Name}: use an available library result")
		for Key in ("citation", "locator"):
			Review.required_text(Item[Key], Key)
		Confirmation = include(Item["confirmation"], "independent published confirmation")
		Search = include(Item["search"], "library lookup evidence")
		require(Confirmation.strip() and Search.strip() and Confirmation != Search, "separate confirmation and lookup evidence required")
		Scope, Row = inspect(Item["manifest"], True)
		Row.pop("contract",None)
		require(Row["declaration"] == Name and Used[Name] == {Scope}, f"{Name}: citation must be checked in the consuming module and environment")
		External[Name] = dict(Row, citation=Item["citation"], locator=Item["locator"],
			confirmation_sha256=Files[Lib.relative(Project,Review.bound_path(Project,Item["confirmation"]))]["sha256"])
		Claims.append(dict(id="citation:" + Name, verification="formal", statement=
			f"Audit external axiom {Name}. Check independent confirmation at the exact cited locator, "
			"the formal reading against the source including assumptions, and actual search for callable equivalents "
			"in the pinned libraries and relevant external libraries. Reject missing evidence, available results, "
			"artificially narrowed searches, conjectures, local gaps, "
			"circularity, or any strengthened or disguised target."))
	for Name, Source in Stage.items():
		if(Name.endswith(".lean")):
			require(Files[Source]["sha256"] in LeanFiles, f"Lean source outside verified snapshots: {Name}")
	Claims.append(dict(id="coverage", verification="formal", statement=
		"Check the entire submitted material against the inventory. Every mathematical assertion, including "
		"lemmas, counterexamples and finite results, must have Lean coverage. Flag omissions, unsupported prose "
		"or misleading claims of unconditional closure. Check how all cited axioms are used. "
		"Check that supplied Lean sources are the actual verified versions, not unrelated snapshot files."))
	BlindInputs = []
	for Name in Definitions:
		require(not include(Name, "definitions").rstrip().endswith(b":="), "definition ends at :=; include its body: " + Name)
		BlindInputs.append(dict(Files[Lib.relative(Project, Lib.inside(Project, Name))], role="definitions"))
	def sheet(Data, Role):
		Raw = Lib.json_bytes(Data)
		PathName = ".lean-verify/checks/" + hash_bytes(Raw)[:24] + ".json"
		Lib.immutable_write(Lib.inside(Project, PathName), Raw)
		include(PathName, Role, hash_bytes(Raw))
		return Files[PathName]
	BlindClaims,Readings = [],[]
	for I,F in enumerate(Formal,1):
		Name = F["declaration"]
		Check = dict(id=str(I),declaration=Name)
		if(Scopes and Name in Scopes["views"]):
			Check["scope"],Outline = Scopes["views"][Name]
			F = dict(F,scope_outline=Outline)
			Claims.append(dict(id="scope:"+Name,verification="formal",statement=
				"Compare the blind reading with each marked quantifier in the full kernel type. "
				"Check quantified antecedents, separate conclusions and the actual objects compared "
				"in each arm, including any changes of set or predicate. Correct scope_roles do not "
				"certify the prose. Reject a mistranslation even if the submitted proof is correct."))
		BlindClaims.append(Check)
		Readings.append(F)
	BlindInputs.append(sheet(Readings,"formal-statement"))
	Authors = Plan["author_ids"]
	if("catalog" in Plan):
		Goal = Brief["goal"]
		Staged = {N:Files[P]["sha256"] for N,P in Stage.items()}
		Links,Authors,ReviewIndex = link_premises(Project,Plan,Goal,Roots,Trace,include,Staged)
		if(ReviewIndex):
			sheet(ReviewIndex,"verified consumer build and proof locations")
		Roots[Goal]["premises"] = Links
		if("challenges" in Roots[Goal]):
			Claims.append(dict(id="challenges:"+Goal,verification="formal",statement=
				"Check that this counterexample negates each exact statement in challenges, "
				"including its domain and quantifiers. Failure of a strategy alone is not a refutation."))
		if("reduction" in Roots[Goal]):
			Claims.append(dict(id="reduction:"+Goal,verification="formal",statement=
				"Compare the pinned goal and every condition in the reduction sheet to the actual theorem. "
				"Does it imply the goal from exactly these assumptions with the right quantifier order? "
				"Do not assume the conditions have proofs. If an example is named, check its stated relevance, "
				"not universal applicability. Reject a missing bridge or stronger hidden assumption."))
		for Key,Fact in Roots.items():
			if(Fact.get("premises")):
				Claims.append(dict(id="premises:"+Key,verification="formal",statement=
					"Check the direct premises against the attached proof locations, declaration and sealed build, "
					"and the module and proof dependencies of this run. Reject a changed source or scope. "
					"Premises are existing results, not additional claims of this submission."))
	Blind = dict(kind="formal-readback", author_ids=Authors, inputs=BlindInputs,
		claims=BlindClaims)
	Summary = dict(roots=Roots, citations=External, status="LEAN_WITH_EXTERNAL_AXIOMS" if External else "LEAN_STRICT")
	if(Shared):
		Summary["review_sources"] = Shared
	if("catalog" in Plan):
		Summary["catalog_goal"] = Brief["goal"]
		if(Plan.get("review_index")==3):
			Summary["review_index"] = 3
	if(Pins):
		require(Before==batch_evidence_snapshot([], Paths={Path(P) for P in Before}) and
			all(source_snapshot(Root)==Inputs for Root,Inputs in Snapshots.items()),"batch inputs changed during submission")
	sheet(Summary, "machine coverage and external premises")
	return Blind, Claims, Files, Stage, Summary, Formal, Folder, Brief.get("lang", "zh")


def approved(Project, Review, Spec, Bundle):
	Receipt = Review.verify_review_bundle(Project, Bundle)
	Folder, _, Packet, _ = Review.load_dispatch(Project, Bundle)
	require(Receipt["verdict"] == "APPROVED" and Receipt["kind"] == Spec["kind"], "review incomplete or rejected")
	require(Packet["author_ids"] == sorted(Spec["author_ids"]) and Packet["claims"] == Spec["claims"],
		"review has different authors or obligations")
	Bindings = {Item["path"]: (Item["role"], Item["sha256"]) for Item in Spec["inputs"]}
	require(Bindings == {K: (V["role"], V["sha256"]) for K, V in Packet["inputs"].items()},
		"review does not cover these exact inputs")
	return Receipt, Folder / "report.json"


def existing_readbacks(Project, Review, Spec, Hash):
	"""Offer only previously witnessed approvals of this same blind input; never a paper verdict."""
	Out = []
	for Folder in sorted((Review.review_root(Project)/"runs").glob(Hash+"-*")):
		if(Folder.is_symlink() or not (Folder/"receipt.json").is_file()):
			continue
		try:
			Binding = Review.library.relative(Project,Folder)
			Receipt, _ = approved(Project,Review,Spec,Binding)
		except (ValueError,OSError,TypeError,AttributeError,KeyError):
			# A missing or stale receipt cannot be offered. The explicit check still reports its error.
			continue
		if(Receipt["packet_sha256"]==Hash):
			Out.append(Binding)
	return Out


def coverage_page(Summary, Lang):
	def tr(Zh, En):
		return En if Lang == "en" else Zh
	def code(Name):
		return "<code>" + escape(Name).replace("|", "&#124;") + "</code>"
	Lines = ["# " + tr("Lean 提交核验", "Lean submission"), "",
		tr("[交付材料]", "[Material]") + "(material/" + ("README.md" if "README.md" in Summary["files"] else "") + ") · "
		+ tr("[声明、出处与核验记录]", "[Declarations, citations and checks]") + "(LEAN.json)", "",
		tr("事实 | Lean 定理 | 额外引用公理", "Fact | Lean theorem | External axioms"), "---|---|---"]
	for Key, Row in Summary["roots"].items():
		Names = ", ".join(map(code, Row["external_axioms"])) or tr("无", "None")
		Lines.append(f"{Key} | {code(Row['declaration'])} | {Names}")
	if(Summary.get("review_sources")):
		Lines.extend(["",tr("随同 LEAN.json 交付: ","Keep with LEAN.json: ")+", ".join(
			"["+N+"](material/"+N+")" for N in Summary["review_sources"])])
	Declarations = {D["declaration"]:D for D in Summary["declarations"]}
	Lines.extend(["",tr("## 复核附录 · 传递公理闭包","## Review appendix · transitive axiom closure"),""])
	for Key, Root in Summary["roots"].items():
		Names = Declarations[Root["declaration"]]["axioms"]
		Foundations = [N for N in Names if N not in Root["external_axioms"]]
		Lines.append("- "+Key+" · "+tr("基础公理: ","Foundations: ")+(", ".join(map(code,Foundations)) or tr("无","None")))
	if(Summary["citations"]):
		Lines.extend(["",tr("### 外部数学前提与原文","### External premises and originals"),"",
			tr("引用本身未由 Lean 证明. 上表标明每项结论使用的前提.",
				"Lean did not prove the citations. The table maps each result to its premises."),""])
		for Name, Ref in Summary["citations"].items():
			Lines.append("- "+code(Name)+" · "+escape(Ref["citation"])+" · "+escape(Ref["locator"]))
	Lines.extend(["",tr("核查依据见 [LEAN.json](LEAN.json) 的 declarations、citations、readback 和 review.",
		"See declarations, citations, readback and review in [LEAN.json](LEAN.json).")])
	return ("\n".join(Lines) + "\n").encode("utf-8")


def handoff(Project, Plan, Summary, Packet, Phase, Result):
	"""Only the current, explicitly prepared catalog item gets a local next step."""
	if("catalog_goal" not in Summary):
		return Result
	try:
		workflow()
		import review_handoff
		Tip = review_handoff.remember(Project,Plan,Summary["catalog_goal"],Packet,Phase)
		if(Tip and Phase in ("blind","paper")):
			Result["handoff"] = dict(phase=Tip["phase"],**review_handoff.capability())
	except (OSError,ValueError,TypeError,AttributeError,KeyError) as Error:
		Result["handoff_warning"] = str(Error)
	return Result


def receive_comparison(Args, Review):
	"""Capture an actual reviewer completion; the note has no role in sealing."""
	Project = Args.project.resolve()
	Folder,_,Packet,_ = Review.load_dispatch(Project,Args.bundle)
	require(Packet["kind"]!="formal-readback",
		"blind readback: use reviewer receive with the same bundle and untouched completion, then submission review")
	Name = Review.library.relative(Project,Review.bound_path(Project,Args.plan))
	require(Packet["kind"]=="mathematics" and Packet["inputs"].get(Name,{}).get("role")=="coverage plan",
		"need the comparison bundle for this plan")
	Plan = Review.read_json(Project/Name)
	[PathName] = [K for K,F in Packet["inputs"].items() if F["role"]=="machine coverage and external premises"]
	Summary = Review.read_json(Review.bound_path(Project,PathName))
	try:
		Receipt = Review.receive_review(Project,Args.bundle,Review.read_json(Args.completion_transcript))
	except ValueError as Error:
		if("catalog" in Plan and hasattr(Error,"notice")):
			workflow()
			import review_handoff
			review_handoff.notify(Project,"invalid",Error.notice)
		raise
	if("catalog" in Plan):
		Wire = workflow()
		Root,Data = catalogue(Project,Plan,Wire)
		Key = Summary["catalog_goal"]
		Row = next((R for R in Wire.results.records(Data) if R["id"]==Key),None)
		require(Row,"unknown catalogue goal")
		Target = Summary["roots"][Key]
		Note = Wire.return_note(Review.read_json(Folder/"report.json"),Key,
			Files=Row["files"],Inputs=Packet["inputs"],Stage=Plan["stage"])
		import review_handoff
		if(Note):
			Receipt["review_return"] = Note
		if(review_handoff.feedback(Root,Row,Target,Receipt,Note)):
			review_handoff.notify(Project,"receive",Receipt)
		else:
			Receipt["historical"] = True
	return Receipt


def desk_attachments(Packet, Summary, Plan, Reports, Review):
	"""Collect only the two accepted reports, never coordinator transcripts or a new verdict."""
	Goal = Summary.get("catalog_goal")
	require(Goal, "--desk needs a catalog submission")
	Root = Summary["roots"][Goal]
	Brief = Plan["brief"]
	require(Brief in Summary["files"], "missing reviewed facts")
	Rows = [dict(role="build",path="LEAN.json",locator="roots."+Goal),
		dict(role="build",path="material/"+Brief,locator="facts")]
	for Role,File in Reports.items():
		Raw = File.read_bytes()
		Receipt = Review.read_json(File.parent/"receipt.json")
		require(hash_bytes(Raw)==Receipt["report_sha256"] and
			json.loads(Raw,object_pairs_hook=Review.unique_object)["packet_sha256"]==Summary[Role], "changed independent report")
		Name = File.parent.name+"/report.json"
		Review.library.immutable_write(Packet/Name,Raw)
		Rows.append(dict(role=Role,path=Name,locator="readback" if Role=="readback" else "claim_results"))
	Spec = dict(root=Goal,declaration=Root["declaration"],coverage="full",scope=Root["statement"],
		assumptions={N:Summary["citations"][N]["citation"] for N in Root["external_axioms"]})
	Review.library.immutable_write(Packet/"registration.json",Review.library.json_bytes(
		dict(id=Goal,files=Rows,formal=Spec,sources=Summary.get("review_sources",[]))))


def run_gate(Args, Review):
	if(Args.action=="receive"):
		return receive_comparison(Args,Review)
	Project = Args.project.resolve()
	Lib = Review.library
	if(Args.action=="prepare"):
		return prepare_inputs(Project, Args.plan, Review, Preview=True)
	Blind, Claims, Files, Stage, Summary, Formal, StageDir, Lang = prepare_inputs(Project, Args.plan, Review)
	def packet(Spec, Phase):
		Result = Review.create_packet(Project,Spec)
		if("catalog_goal" in Summary):
			Plan = Review.read_json(Review.bound_path(Project,Args.plan))
			handoff(Project,Plan,Summary,Result["packet_sha256"],Phase,Result)
		return Result
	if(Args.action == "readback"):
		Result = packet(Blind,"blind")
		Reusable = existing_readbacks(Project,Review,Blind,Result["packet_sha256"])
		if(Reusable):
			Result["matching_readbacks"] = Reusable
		return Result
	Reader, Report = approved(Project, Review, Blind, Args.readback)
	# Keep the comparison packet shallow even on platforms with limited path lengths.
	Raw = Report.read_bytes()
	Short = ".lean-verify/checks/" + hash_bytes(Raw)[:24] + ".json"
	Lib.immutable_write(Lib.inside(Project, Short), Raw)
	Inputs = [*Files.values(), dict(path=Short, role="blind readback", sha256=hash_bytes(Raw))]
	Comparison = dict(kind="mathematics", author_ids=Blind["author_ids"] + [Reader["reviewer_id"]],
		claims=Claims, inputs=Inputs)
	if(Args.action == "review"):
		return packet(Comparison,"paper")
	Audit, ComparisonReport = approved(Project, Review, Comparison, Args.review)
	def session(Receipt):
		return Receipt["reviewer_id"].casefold().removeprefix("external:")
	require(session(Audit)!=session(Reader), "separate reviewers required")
	if(any(R["reviewer_id"].startswith("external:") for R in (Reader,Audit))):
		Summary["review_trust"] = dict(readback=Reader["trust"],review=Audit["trust"])
	# Carry the checked positions to receiving projects; the human reading and
	# the independent comparison remain separate, indispensable records.
	Decisions = {C["id"]:C for C in Reader["claims"]}
	for Check,Decl in zip(Blind["claims"],Formal):
		if("scope" in Check):
			_,Marks = Review.describe_scope(Check["scope"])
			Decl["quantifiers"] = dict(total=len(Marks),**Decisions[Check["id"]]["scope_roles"])
	Summary.update(schema="lean-submission/v1", declarations=Formal,
		readback=Reader["packet_sha256"], review=Audit["packet_sha256"],
		reviewers=[Reader["reviewer_id"], Audit["reviewer_id"]], trust=Audit["trust"],
		limitations={"readback": Reader["limitations"], "review": Audit["limitations"]},
		files={Name: Files[Source]["sha256"] for Name, Source in Stage.items()})
	if(Args.action == "seal"):
		Out = Args.out.resolve()
		require(not os.path.lexists(Args.out), "new output directory required")
		require(not Out.is_relative_to(StageDir), "output must be outside the staged material")
		Out.parent.mkdir(parents=True,exist_ok=True)
		with tempfile.TemporaryDirectory(dir=Out.parent) as Tmp:
			Packet = Path(Tmp) / "submission"
			for Name, Source in Stage.items():
				Raw = Lib.inside(Project, Source).read_bytes()
				require(hash_bytes(Raw) == Summary["files"][Name], "staged input changed: " + Name)
				Lib.immutable_write(Packet / "material" / Name, Raw)
			Lib.immutable_write(Packet / "LEAN.json", Lib.json_bytes(Summary))
			Lib.immutable_write(Packet / "README.md", coverage_page(Summary, Lang))
			if(getattr(Args,"desk",False)):
				Source = Review.bound_path(Project,Args.plan)
				Raw = Source.read_bytes()
				require(hash_bytes(Raw)==Files[Lib.relative(Project,Source)]["sha256"],"plan changed during seal")
				Plan = json.loads(Raw, object_pairs_hook=Review.unique_object)
				desk_attachments(Packet, Summary, Plan, dict(readback=Report,review=ComparisonReport), Review)
			Packet.rename(Out)
	Result = dict(status=Summary["status"], claims=len(Summary["roots"]),
		external_axioms=sorted(Summary["citations"]), review=Summary["review"],
		output=str(Out) if Args.action == "seal" else None)
	if(Args.action=="seal" and getattr(Args,"desk",False)):
		handoff(Project,Plan,Summary,Summary["review"],"bind",Result)
	return Result


def main(ReviewTools=None):
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--project", type=Path, required=True)
	Parser.add_argument("--plan", required=True, help="project-relative coverage plan")
	if(ReviewTools is None):
		Parser.add_argument("--review-tools", type=Path, required=True, help="trusted manage skill scripts directory")
	else:
		Parser.set_defaults(review_tools=ReviewTools)
	Commands = Parser.add_subparsers(dest="action", required=True)
	Commands.add_parser("prepare", help="preview statements and proof locations without compiling or authorizing review")
	Commands.add_parser("readback")
	Receive = Commands.add_parser("receive",help="retain a comparison and hand its feedback back to the catalog")
	Receive.add_argument("--bundle",required=True)
	Receive.add_argument("--completion-transcript",type=Path,required=True)
	for Action in ("review", "check", "seal"):
		Command = Commands.add_parser(Action)
		Command.add_argument("--readback", required=True, help="accepted formal-readback bundle")
		if(Action != "review"):
			Command.add_argument("--review", required=True, help="accepted comparison and citation bundle")
		if(Action == "seal"):
			Command.add_argument("--out", type=Path, required=True)
			Command.add_argument("--desk",action="store_true",help="include accepted reports and a local registration sheet (catalog only)")
	Args = Parser.parse_args()
	try:
		require((Args.review_tools / "research_review.py").is_file(), "trusted review tools missing")
		sys.path.insert(0, str(Args.review_tools.resolve()))
		import research_review
		Result = run_gate(Args, research_review)
		print(json.dumps(Result, ensure_ascii=False))
		return 0 if Result.get("verdict","APPROVED")=="APPROVED" else 1
	except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as Error:
		print(json.dumps(dict(status="BLOCKED", reason=str(Error)), ensure_ascii=False))
		return 1


if(__name__ == "__main__"):
	sys.exit(main())
