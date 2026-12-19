"""One active check, resumable independent branches. Only an explicit run starts Lean."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import uuid

from reading_materials import local, manifest_rows, require_text
import research_state as state


def progress(Root):
	Pathname = local(Root, "state/lean-progress.json")
	Raw = state.read_optional(Pathname)
	Data = json.loads(Raw) if Raw is not None else {"schema":"lean-progress/v1", "checked":{}}
	if(not isinstance(Data,dict) or Data.get("schema")!="lean-progress/v1" or not isinstance(Data.get("checked"),dict)):
		raise ValueError("invalid state/lean-progress.json")
	return Pathname, Raw, Data


def brief(Root, Entries=()):
	"""Triage only; never execute a command or infer a verdict from project data."""
	_, _, Data = progress(Root)
	Report = {}
	Paused = Data.get("suspended",{})
	if(Paused):
		Report["suspended"] = [dict(claim=K,**V["pause"]) for K,V in Paused.items()]
	if(Data.get("current")):
		Current = Data["current"]
		Report["current"] = {K:Current[K] for K in ("claim","targets","proof","lean_project","count","run","status") if K in Current}
	Rows = manifest_rows(Root,"state/claims.json",1_000_000,"mathdesk/claims-v1","claims")
	Uses = Counter(P for Row in Rows for P in Row.get("needs",[]))
	Busy = {*Paused,(Data.get("current") or {}).get("claim")}
	Candidates = [Row for Row in Rows if Row["kind"] in ("lemma","result","counterexample","method")
		and not Row.get("aliasOf") and Row["id"] not in Busy and not fresh(Root,Data["checked"].get(Row["id"]))
		and (Row.get("formal") or {}).get("coverage")!="full"]
	if(Candidates):
		Report["inspect_first"] = [dict(id=R["id"],title=R["title"][:140],used_by=Uses[R["id"]])
			for R in sorted(Candidates,key=lambda R:-Uses[R["id"]])[:3]]
	elif(not Rows):
		# Hosts without a claim catalogue already supplied recent handoffs.
		for Entry in Entries:
			Note = Entry["note"]
			if(Note["kind"] in ("lemma","reduction","counterexample") and Note["id"] not in Busy and not fresh(Root,Data["checked"].get(Note["id"]))):
				Report["inspect_first"] = [dict(id=Note["id"],title=Note["topic"])]
				break
	if(Data.get("last")):
		Report["last_checked_targets"] = Data["last"]
	return Report


def stamps(Root, Goal):
	Project = local(Root,Goal["lean_project"]) if Goal.get("lean_project") else Root
	Targets = local(Root,Goal["targets"])
	Paths = [Targets]+[local(Project,T["file"]) for T in json.loads(Targets.read_bytes())["targets"]]
	if(Goal.get("proof")):
		Paths.append(local(Root,Goal["proof"]))
	return {P.relative_to(Root).as_posix():P.stat().st_mtime_ns for P in Paths}


def fresh(Root, Goal):
	"""Fast negative filter for author checks, never evidence of a seal."""
	try:
		return bool(Goal and Goal.get("status")=="checked_targets" and Goal.get("inputs")
			and all(local(Root,K).stat().st_mtime_ns==V or
				(K==Goal.get("proof") and state.file_hash(local(Root,K))==Goal["proof_sha256"])
				for K,V in Goal["inputs"].items()))
	except (OSError,ValueError):
		return False


def switch(Root, Args, Claim):
	if(Args.output or Args.targets or Args.proof or Args.lean_project or Args.revise):
		raise ValueError("switch only restores saved inputs; run lean separately")
	with state.writer_lock(local(Root,".research-state/lean-step.lock")):
		Pathname, Old, Data = progress(Root)
		Current = Data.get("current")
		Paused = Data.setdefault("suspended",{})
		if(Args.suspend):
			if(not Current or Current["claim"]!=Claim or Claim in Paused):
				raise ValueError("select the current result to suspend")
			if(Current["status"]=="checking"):
				raise ValueError("reconcile the interrupted run by ID before changing branches")
			Current["pause"] = dict(kind=Args.suspend,reason=require_text(Args.reason,"--reason",600),
				until=require_text(Args.until,"--until",600))
			Paused[Claim] = Data.pop("current")
			Result = dict(Current,status="suspended")
		else:
			if(Current or Claim not in Paused):
				raise ValueError("finish or suspend the active result, then resume a saved claim")
			Result = Data["current"] = Paused.pop(Claim)
			Result.pop("pause")
		state.atomic_write(Pathname,state.json_bytes(Data),Old)
		return Result


def verifier():
	Plugins = Path(__file__).resolve().parents[2]
	if(Plugins.name=="math-research-workflow"):
		return Plugins.parent / "lean-verify/2.5.6/scripts/lean_develop.py"
	return Plugins / "lean-verify/scripts/lean_develop.py"


def run(Root, Args):
	Claim = require_text(Args.claim,"claim",72)
	if(Args.suspend or Args.resume):
		return switch(Root,Args,Claim)
	if(not Args.targets or Args.reason or Args.until):
		raise ValueError("supply --targets for a check; --reason and --until accompany --suspend")
	Project = local(Root,Args.lean_project) if Args.lean_project else Root
	Targets = local(Root,Args.targets)
	if(not Project.is_dir() or not Targets.is_file() or Targets.stat().st_size>1_000_000):
		raise ValueError("use a local Lean project and a project-relative targets JSON")
	RawTargets = Targets.read_bytes()
	Document = json.loads(RawTargets)
	Items = Document.get("targets") if isinstance(Document,dict) else None
	if(not isinstance(Items,list) or not Items):
		raise ValueError("list all exact targets for this result")
	Ids = []
	for Item in Items:
		for Field in ("id","file","declaration","expected_type"):
			require_text(Item[Field],Field,1_000_000)
		local(Project,Item["file"])
		Ids.append(Item["id"])
	if(len(set(Ids))!=len(Ids)):
		raise ValueError("duplicate target id")
	Goal = dict(claim=Claim,targets=Args.targets,lean_project=Args.lean_project,
		target_list_sha256=state.digest(RawTargets),count=len(Ids))
	if(Args.proof):
		Proof = local(Root,Args.proof)
		if(not Proof.is_file()):
			raise ValueError("missing proof text")
		Goal.update(proof=Args.proof,proof_sha256=state.file_hash(Proof))
	with state.writer_lock(local(Root,".research-state/lean-step.lock")):
		Pathname, Old, Data = progress(Root)
		if(Claim in Data.get("suspended",{})):
			raise ValueError("use --resume before revising or checking this suspended result")
		Current = Data.get("current")
		if(Current and Current["claim"]!=Claim):
			raise ValueError("finish or suspend the pending result: "+Current["claim"])
		if(not Current and Claim in Data["checked"]):
			Current = Data["checked"].pop(Claim)
			if(Data.get("last")==Claim):
				del Data["last"]
			if(not Args.output and fresh(Root,Current) and all(Current.get(K)==Goal.get(K) for K in (*Goal,"proof"))):
				return Current
		if(Current and any(Current.get(K)!=Goal.get(K) for K in (*Goal,"proof"))):
			Reason = require_text(Args.revise,"--revise: explain the corrected target or proof",600)
			Data.setdefault("revisions",[]).append(dict(previous=Current,reason=Reason))
		elif(Current and not Args.output and Current["status"]!="checked_targets"):
			return Current
		elif(Current and Current.get("status")=="checking"):
			Reason = require_text(Args.revise,"--revise: reconcile the previous run before retrying",600)
			Data.setdefault("revisions",[]).append(dict(previous=Current,reason=Reason))
		if(Args.output):
			if(not verifier().is_file()):
				raise ValueError("run from math-research-workflow with its paired lean-verify 2.5.6; no compiler started")
			Output = Args.output.resolve()
			if(Output.is_relative_to(Root) or Root.is_relative_to(Output)):
				raise ValueError("use a separate evidence directory outside the research project")
			Run = uuid.uuid4().hex
			Goal.update(run=Run,status="checking",inputs=stamps(Root,Goal))
		else:
			Goal["status"] = "planned"
		Data["current"] = Goal
		Started = state.json_bytes(Data)
		state.atomic_write(Pathname,Started,Old)
		if(not Args.output):
			return Goal
		Directory = Output / Run
		Directory.mkdir(parents=True)
		Command = [sys.executable,"-B","-X","utf8",str(verifier()),"--project",str(Project),
			"--output",str(Directory),"--lean",Args.lean,"--lake",Args.lake,"--timeout",str(Args.timeout)]
		if(Args.direct):
			Command.append("--direct")
		Command += ["verify","--targets",str(Targets)]
		Log = Directory / "verify.log"
		with Log.open("wb") as Stream:
			Process = subprocess.run(Command,stdout=Stream,stderr=subprocess.STDOUT,**state.hidden_child_options())
		Passed = False
		if(Process.returncode==0):
			Result = json.loads(Log.read_bytes())
			Passed = (Result.get("exact_root_passed") is True and Result["batch"]["current"] is True
				and Result["target_list_sha256"]==Goal["target_list_sha256"] and Targets.read_bytes()==RawTargets
				and Goal["inputs"]==stamps(Root,Goal)
				and [R["id"] for R in Result["targets"] if R["exact_root_passed"] is True]==Ids
				and (not Args.proof or state.file_hash(Proof)==Goal["proof_sha256"]))
		Goal.update(status="checked_targets" if Passed else "incomplete",at=state.utc_now())
		if(Passed):
			# A pointer back to verify.log's checked declarations, never a submission.
			if(all(isinstance(T.get("axioms"),list) for T in Result["targets"])):
				Goal["declarations"] = [{K:T[K] for K in ("id","declaration","axioms","manifest_sha256")} for T in Result["targets"]]
			Data["checked"][Claim] = Data.pop("current")
			Data["last"] = Claim
		state.atomic_write(Pathname,state.json_bytes(Data),Started)
		return dict(Goal,log=str(Log))
