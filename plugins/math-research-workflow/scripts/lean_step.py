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


def desk_now(Root, Rows, Focus, Checked=None):
	"""Check the whole registered chain; bound only the number of details shown."""
	import result_record
	if(Checked is None):
		Checked = result_record.checked_rows(Root,dict(schema="mathdesk/claims-v1",claims=Rows),Focus)
	Index = {R["id"]:R for R in Checked}
	Target = Index[Focus]
	Keys = list(dict.fromkeys([Focus,*Target["needs"],*Target["closure"]]))
	def failures(Row):
		return [dict(role=F["role"],state=F["state"],path=F["path"]) for F in Row["files"]
			if F["state"] not in ("same","unbound")]
	def blocked(Row):
		return (failures(Row) or Row.get("gap") or Row["check"].get("appendix",{}).get("missing")
			or Row["check"]["code"] not in ("strict","external") or Row["issues"])
	Cone = [Index[K] for K in Target["closure"] if K in Index]
	# Prefer an actual missing original over a derivative "stale" badge.
	Problem = next((R for R in Cone if failures(R)),None)
	if(not Problem):
		Problem = next((R for R in reversed(Cone) if blocked(R)),None)
	Counts = Counter("needs_check" if blocked(R) else R["check"]["code"] for R in Cone)
	View = dict(focus=Focus,source="已核对本项及全部登记前提；same/files 为与绑定版本一致的原件数/总数。",closure={},
		chain=dict(total=len(Cone),strict=Counts["strict"],external=Counts["external"],needs_check=Counts["needs_check"]))
	if(len(Keys)>9):
		View["omitted"] = len(Keys)-9
		Keys = Keys[:8]+[Problem["id"] if Problem and Problem["id"] not in Keys[:8] else Keys[8]]
	for K in Keys:
		if(K not in Index):
			View["closure"][K] = dict(code="missing")
			continue
		R = Index[K]
		Info = R["check"]
		Files = R["files"]
		Item = dict(code=Info["code"],parents=R["needs"][:8],same=sum(F["state"]=="same" for F in Files),files=len(Files))
		if(any(F["state"]=="unbound" for F in Files)):
			Item["unbound"] = sum(F["state"]=="unbound" for F in Files)
		if(len(R["needs"])>8):
			Item["more_parents"] = len(R["needs"])-8
		if(Info.get("assumptions")):
			Item["assumptions"] = [S[:160] for S in Info["assumptions"][:2]]
		if(Info.get("tier") and Info["tier"]!="lean"):
			Item["tier"] = Info["tier"]
		Problems = failures(R)
		if(Problems):
			Item["other"] = Problems[:3]
			if(len(Problems)>3):
				Item["more"] = len(Problems)-3
		if(R is Problem and not Problems):
			Why = Info.get("appendix",{}).get("missing") or R["issues"]
			if(Why):
				Item["issue"] = Why[0][:240]
		View["closure"][K] = Item
	if(Problem):
		View["inspect"] = Problem["id"]
		if(failures(Problem)):
			View["next"] = "先找回匹配的原件再核对；若是有意修订，另立版本复核。"
	if(Problem and "next" not in View):
		import proof_delivery
		# Some parts have no proof inputs of their own. Recover ownership, not another proof dependency.
		Links = {R["id"]:R.get("links",[]) for R in Rows}
		Scope = [dict(R,links=Links.get(R["id"],[])) for R in Cone]
		Work = proof_delivery.plan(Root,Scope,[R["id"] for R in Scope])
		Pending = next((I for I in Work["items"] if I["state"]!="sealed"),None)
		if(Pending):
			View["start"] = Pending["id"]
			View["next"] = Pending["action"]+" · "+Pending["title"]
			if(Pending.get("missing")):
				View["missing_targets"] = Pending["missing"][:8]
	return View


def pending_return(Root, Rows, Focus):
	"""An auxiliary check may be newer than the paper it was written to repair."""
	Folder = ".research-state/lean-return"
	Base = local(Root,Folder)
	if(not Base.is_dir()):
		return None
	Index = {R["id"]:R for R in Rows if not R.get("aliasOf")}
	Keys = [Focus] if Focus else [P.stem for P in Base.glob("*.json") if P.stem in Index]
	Files = []
	for Key in Keys:
		if(Key in Index):
			File = local(Root,Folder+"/"+Key+".json")
			try:
				Files.append((File.stat().st_mtime_ns,File))
			except FileNotFoundError:
				continue
	for _,File in sorted(Files,reverse=True):
		Raw = state.read_optional(File)
		if(not Raw):
			continue
		Last = json.loads(Raw)
		R = Index[File.stem]
		if(Last["note"] and Last["note"]["claim"]==R["id"] and Last["statement"]==R["text"] and Last["proofs"]==sorted(
			state.file_hash(local(Root,F["path"])) or "" for F in R["files"] if F["role"]=="proof")):
			return Last["note"]


def brief(Root, Entries=(), *, Claim=None, Main=(), Checked=None, Rows=None):
	"""Triage only; never execute a command or infer a verdict from project data."""
	_, _, Data = progress(Root)
	Report = {}
	Paused = Data.get("suspended",{})
	if(Paused):
		Report["suspended"] = [dict(claim=K,**V["pause"]) for K,V in Paused.items()]
	if(Data.get("current")):
		Current = Data["current"]
		Report["current"] = {K:Current[K] for K in ("claim","targets","proof","lean_project","count","run","status") if K in Current}
		if(Current.get("attention") and Current.get("proof") and
			state.file_hash(local(Root,Current["proof"]))==Current.get("proof_sha256")):
			from manuscript_checks import CHECKS
			Questions = {Q for _,Q in CHECKS}
			Report["current"]["attention"] = [N for N in Current["attention"] if isinstance(N,dict)
				and type(N.get("line")) is int and N["line"]>0 and N.get("question") in Questions][:8]
	if(Rows is None):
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
		Waiting = [R["id"] for R in Rows if not R.get("formal") and not R.get("aliasOf")
				and Data["checked"].get(R["id"],{}).get("status")=="checked_targets"]
		if(Waiting):
			Report["delivery"] = dict(pending=len(Waiting),claims=Waiting[:3],next="delivery --claim：核对本版清单，另行安排盲读和整篇比对。")
	Ids = [R["id"] for R in Rows if R["kind"] in ("lemma","result","counterexample","method") and not R.get("aliasOf")]
	Current = (Data.get("current") or {}).get("claim")
	Focus = Claim or (Current if Current in Ids else None)
	Note = pending_return(Root,Rows,Focus)
	if(Note):
		Report["review_return"] = Note
		Focus = Note["claim"]
	Focus = Focus or next((K for K in (*Main,Data.get("last")) if K in Ids),None)
	if(not Focus):
		Focus = next((R["id"] for R in Rows if R.get("formal") and R["id"] in Ids),None)
	if(Focus):
		Row = next((R for R in Rows if R["id"]==Focus),None)
		if(not Row):
			raise ValueError("unknown claim: "+Focus)
		Proofs = {F["path"] for F in Row.get("files",[]) if F["role"]=="proof"}
		Batches = [dict(claim=K,count=G["count"],batch=G["batch"]) for K,G in Data["checked"].items()
			if G.get("batch") and (G.get("proof") in Proofs or assembly_copy(Root,Row,G))]
		if(Batches and Checked is None):
			Report["check_inputs"] = Batches
		Report["desk_now"] = desk_now(Root,Rows,Focus,Checked)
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


def assembly_copy(Root, Row, Run):
	"""Locate an author batch after staging, never transplant a grade between paths."""
	if(not isinstance(Run,dict) or not str(Run.get("proof")).startswith(".research-state/assembly/")
		or Run.get("claim")!=Row["id"] or not Row.get("binding") or Row.get("formal")):
		return False
	try:
		Original = Run["proof"].removesuffix("proof.md")
		Target = "research/results/"+Row["id"]+"/"
		Source = "verification/Join"+Row["id"]+".lean"
		Expected = {"proof.md":Run["proof_sha256"],"verification/targets.json":Run["target_list_sha256"]}
		if(Run["targets"]!=Original+"verification/targets.json" or not fresh(Root,Run)):
			return False
		Expected[Source] = state.file_hash(local(Root,Original+Source))
		if(state.file_hash(local(Root,Run["lean_project"]+"/"+Path(Source).name))!=Expected[Source]):
			return False
		return ({F["path"]:F.get("sha256") for F in Row["files"]}=={Target+N:H for N,H in Expected.items()}
			and all(state.file_hash(local(Root,Target+N))==H for N,H in Expected.items())
			and all(state.file_hash(local(Root,Original+N))==Expected[N] for N in ("proof.md","verification/targets.json")))
	except (OSError,ValueError,KeyError,TypeError):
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
	Package = Path(__file__).resolve().parents[1]
	Plugins = Package.parent
	if(Plugins.name=="math-research-workflow"):
		# Both compatibility adapters use the same release directory. Never pick latest.
		return Plugins.parent / "lean-verify" / Package.name / "scripts/lean_develop.py"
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
		if(Proof.suffix.lower() in (".md",".tex",".txt")):
			import manuscript_checks
			Locators = [T["locator"] for T in Items if isinstance(T.get("locator"),str)]
			Notes = list(manuscript_checks.attention(Proof.read_text(encoding="utf-8-sig",errors="replace"),Locators))
			if(Notes):
				Goal["attention"] = Notes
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
			if(not Args.output and fresh(Root,Current) and all(Current.get(K)==Goal.get(K) for K in (*Goal,"proof") if K!="attention")):
				return Current
		if(Current and any(Current.get(K)!=Goal.get(K) for K in (*Goal,"proof") if K!="attention")):
			Reason = require_text(Args.revise,"--revise: explain the corrected target or proof",600)
			Data.setdefault("revisions",[]).append(dict(previous=Current,reason=Reason))
		elif(Current and not Args.output and Current["status"]!="checked_targets"):
			return Current
		elif(Current and Current.get("status")=="checking"):
			Reason = require_text(Args.revise,"--revise: reconcile the previous run before retrying",600)
			Data.setdefault("revisions",[]).append(dict(previous=Current,reason=Reason))
		if(Args.output):
			if(not verifier().is_file()):
				raise ValueError("use MathDesk or install the matching lean-verify adapter; no compiler started")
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
			Goal["batch"] = str(Directory / "development-result.json")
			Data["checked"][Claim] = Data.pop("current")
			Data["last"] = Claim
		state.atomic_write(Pathname,state.json_bytes(Data),Started)
		Answer = dict(Goal,log=str(Log))
		if(Passed):
			Answer["next"] = "仅核验本批声明。登记后用 delivery --claim 准备整篇独审；暂不交付可继续研究。"
		return Answer
