"""One active check, resumable independent branches. Only an explicit run starts Lean."""
from collections import Counter
import json
from pathlib import Path
import re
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


def live_progress(Root, Current):
	"""Read bounded local counters only. Never follow an output path from project data."""
	Run = Current.get("run")
	if(Current.get("status")!="checking" or not isinstance(Run,str) or not re.fullmatch("[0-9a-f]{32}",Run)):
		return None
	try:
		Trace = local(Root,".research-state/verification/"+Run+".log")
		if(not Trace.is_file()):
			return None
		with Trace.open("rb") as Stream:
			Stream.seek(max(0,Trace.stat().st_size-2048))
			Lines = Stream.read(2048).split(b"\n")[:-1]
		for Line in reversed(Lines):
			Match = re.fullmatch(rb"lean-progress/v1 (sources|verify|recheck|evidence) (\d{1,8}) (\d{1,8})",Line.rstrip(b"\r"))
			if(Match and int(Match[2])<=int(Match[3])==Current.get("count")):
				return dict(phase=Match[1].decode(),done=int(Match[2]),total=int(Match[3]))
	except (OSError,ValueError):
		return None
	return None


def desk_now(Root, Rows, Focus, Checked, Steps):
	"""Check the whole registered chain; bound only the number of details shown."""
	import result_record
	if(Checked is None):
		Checked = result_record.checked_rows(Root,dict(schema="mathdesk/claims-v1",claims=Rows),Focus)
	Index = {R["id"]:R for R in Checked}
	Target = Index[Focus]
	Keys = list(dict.fromkeys([Focus,*Target["needs"],*Target["closure"]]))
	def failures(Row):
		Found = {F["path"]:dict(role=F["role"],state=F["state"],path=F["path"]) for F in Row["files"]
			if F["state"] not in ("same","unbound")}
		for P in Row["check"].get("localSources",{}).get("problems",[]):
			Found[P["path"]] = dict(role="lean",path=P["path"],state=P["state"])
		return list(Found.values())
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
		if(Sources:=Info.get("localSources")):
			Item["localSources"] = dict(total=Sources["total"],unavailable=len(Sources["problems"]))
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
	InChain = {R["id"] for R in Cone}
	Active = [I for I in Steps if I["id"] in InChain and I["state"] not in ("sealed","history")]
	Pending = next((I for I in Active if I["id"]==Focus and I["state"] in ("revise","supply")),None)
	Pending = Pending or next(iter(Active),None) or next((I for I in Steps if I["id"]==Focus),None)
	if(Pending and Pending["state"]!="sealed"):
		View.update(start=Pending["id"],state=Pending["state"],next=Pending["action"]+" · "+Pending["title"])
		for K in ("successor","migrations","packet"):
			if(K in Pending):
				View[K] = Pending[K]
		if(Pending.get("missing")):
			View["missing_targets"] = Pending["missing"][:8]
	return View


def busy(Data):
	Work = {Key:"paused" for Key in Data.get("suspended",{})}
	Current = Data.get("current")
	if(Current and Current.get("status") in ("checking","incomplete")):
		Work[Current["claim"]] = "checking" if Current["status"]=="checking" else "retry"
	return Work


def brief(Root, Entries=(), *, Claim=None, Suggested=None, Main=(), Checked=None, Rows=None, Cache=None):
	"""Triage only; never execute a command or infer a verdict from project data."""
	ForReader = Checked is not None
	_, _, Data = progress(Root)
	Report = {}
	Paused = Data.get("suspended",{})
	if(Paused):
		Report["suspended"] = [dict(claim=K,**V["pause"]) for K,V in Paused.items()]
	if(Data.get("current")):
		Current = Data["current"]
		Report["current"] = {K:Current[K] for K in ("claim","targets","proof","lean_project","count","run","status") if K in Current}
		if(Live:=live_progress(Root,Current)):
			Report["current"]["progress"] = Live
		if(Current.get("attention") and Current.get("proof") and
			state.file_hash(local(Root,Current["proof"]))==Current.get("proof_sha256")):
			from manuscript_checks import CHECKS
			Questions = {Q for _,Q in CHECKS}
			Report["current"]["attention"] = [N for N in Current["attention"] if isinstance(N,dict)
				and type(N.get("line")) is int and N["line"]>0 and N.get("question") in Questions][:8]
	if(Rows is None):
		Rows = manifest_rows(Root,"state/claims.json",1_000_000,"mathdesk/claims-v1","claims")
	if(Data.get("last")):
		Report["last_checked_targets"] = Data["last"]
	Index = {R["id"]:R for R in Rows if R["kind"] in ("lemma","result","counterexample","method") and not R.get("aliasOf")}
	Notes,Tips = {},{}
	if(Rows):
		import review_handoff
		Notes = review_handoff.returns(Root,Rows,Cache)
		Tips = review_handoff.hints(Root,Rows)
	Current = (Data.get("current") or {}).get("claim")
	Busy = busy(Data)
	Uses = Counter(P for Row in Rows for P in Row.get("needs",[]))
	# A proof can have several locally checked lists. Count the manuscript once.
	Checks = Data["checked"]
	Proofs = {G["proof"] for G in Checks.values() if G.get("proof")}
	Watch = [K for K,R in Index.items() if K in Notes or K in Tips or (not R.get("formal") and
		(K in Checks or any(F["role"]=="proof" and F["path"] in Proofs for F in R.get("files",[]))))]
	Focus = Claim or Suggested or next((K for K in Notes if K in Index),None)
	Focus = Focus or (Current if Current in Index else None) or next((K for K in Tips if K in Index),None)
	Focus = Focus or next((K for K in (*Main,Data.get("last")) if K in Index),None)
	if(not Focus):
		Focus = next((K for K,R in Index.items() if R.get("formal")),None)
	if(Claim and not any(R["id"]==Claim for R in Rows)):
		raise ValueError("unknown claim: "+Claim)
	Requested = [Claim] if Claim else [*Watch,*(K for K in (Focus,) if K)]
	Candidates = [R for K,R in Index.items() if K not in Busy and not fresh(Root,Checks.get(K))
		and (R.get("formal") or {}).get("coverage")!="full"]
	Candidates.sort(key=lambda R:-Uses[R["id"]])
	# Include only proposed corrections related to this focus and the queue.
	if(not Claim and Candidates):
		Corrected = review_handoff.successors(Rows)
		Requested += [R["id"] for R in Candidates if R["id"] in Corrected]
	Steps = []
	if(Requested):
		import proof_delivery
		Chosen = proof_delivery.related(Rows,Requested)
		if(Checked is None):
			Checked = proof_delivery.focused(Root,dict(schema="mathdesk/claims-v1",claims=Rows),Requested)
		Steps = proof_delivery.plan(Root,Checked,Chosen,Checks,Catalog=Rows,Notes=Notes,Tips=Tips,Busy=Busy)["items"]
	ByKey = {I["id"]:I for I in Steps}
	if(ForReader):
		Report["corrections"] = {K:I["successor"] for K,I in ByKey.items() if "successor" in I}
	Sidelined = {K for K,I in ByKey.items() if I.get("successor") or I["state"] in ("sealed","reuse","blind_sent","paper_sent")}
	if(Candidates):
		Inspect = [R for R in Candidates if R["id"] not in Sidelined]
		Inspect.sort(key=lambda R:0 if R["id"] in Notes else 1)
		if(Inspect):
			Report["inspect_first"] = [dict(id=R["id"],title=R["title"][:140],used_by=Uses[R["id"]]) for R in Inspect[:3]]
	elif(not Rows):
		for Entry in Entries:
			Note = Entry["note"]
			if(Note["kind"] in ("lemma","reduction","counterexample") and Note["id"] not in Busy and not fresh(Root,Checks.get(Note["id"]))):
				Report["inspect_first"] = [dict(id=Note["id"],title=Note["topic"])]
				break
	Waiting = [I for I in Steps if I["id"] in Watch and I["state"] not in ("sealed","history")
		and (I["id"] in Notes or I["id"] in Tips or I["state"]=="retry" or I.get("local"))]
	if(Waiting and not Claim and not Suggested and not Current):
		Focus = Waiting[0]["id"]
	# Authors often run the check before the article is registered.
	if(not Claim):
		Bound = {F["path"] for R in Rows for F in R.get("files",[]) if F["role"]=="proof"}
		Waiting += [dict(id=K,state="register",action="先登记本批证明、目标和直接前提")
			for K,G in Checks.items() if K not in Index and G.get("request") and G.get("proof") not in Bound and fresh(Root,G)]
	if(Waiting):
		Report["delivery"] = dict(pending=len(Waiting),claims=[I["id"] for I in Waiting[:3]],
			next=Waiting[0]["action"],state=Waiting[0]["state"])
		if(ForReader):
			Report["delivery"]["items"] = [{K:I[K] for K in ("id","state","action")} for I in Waiting]
	if(Focus):
		Row = next(R for R in Rows if R["id"]==Focus)
		Proofs = {F["path"] for F in Row.get("files",[]) if F["role"]=="proof"}
		Batches = [dict(claim=K,count=G["count"],batch=G["batch"],**({"request":G["request"]} if G.get("request") else {})) for K,G in Checks.items()
			if G.get("batch") and (G.get("proof") in Proofs and fresh(Root,G) or assembly_copy(Root,Row,G))]
		if(Batches and not ForReader):
			Report["check_inputs"] = Batches
		View = Report["desk_now"] = desk_now(Root,Rows,Focus,Checked,Steps)
		Returned = next((K for K in (Focus,View.get("start")) if K in Notes and not ByKey.get(K,{}).get("successor")),None)
		if(Returned):
			Report["review_return"] = Notes[Returned]
	return Report


def stamps(Root, Goal):
	Project = local(Root,Goal["lean_project"]) if Goal.get("lean_project") else Root
	Targets = local(Root,Goal["targets"])
	Paths = [Targets]+[local(Project,T["file"]) for T in json.loads(Targets.read_bytes())["targets"]]
	if(Goal.get("proof")):
		Paths.append(local(Root,Goal["proof"]))
	return {P.relative_to(Root).as_posix():P.stat().st_mtime_ns for P in Paths}


def source_matches(Root, Goal):
	Snapshot = Goal.get("isolated")
	if(not Snapshot):
		return True  # A pre-isolation record still uses its original stamps.
	Project = local(Root,Goal["lean_project"]) if Goal.get("lean_project") else Root
	return (state.file_hash(local(Root,Goal["targets"]))==Goal["target_list_sha256"]
		and (not Goal.get("proof") or state.file_hash(local(Root,Goal["proof"]))==Goal["proof_sha256"])
		and all(state.file_hash(local(Project,Path(K).as_posix()))==V for K,V in Snapshot["sources"].items())
		and not any(local(Project,Path(K).as_posix()).is_file() for K in Snapshot["absent"]))


def fresh(Root, Goal):
	"""Fast negative filter for author checks, never evidence of a seal."""
	try:
		return bool(Goal and Goal.get("status")=="checked_targets" and Goal.get("inputs")
			and source_matches(Root,Goal)
			and all(local(Root,K).stat().st_mtime_ns==V or
				(K==Goal.get("proof") and state.file_hash(local(Root,K))==Goal["proof_sha256"])
				for K,V in Goal["inputs"].items()))
	except (OSError,ValueError,KeyError,TypeError):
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


def summary(Goal):
	"""Do not send the private dependency inventory back into every author turn."""
	Answer = dict(Goal)
	Scope = Answer.pop("isolated",None)
	if(Scope):
		Answer["isolated_sources"] = sum(K.endswith(".lean") for K in Scope["sources"])
	return Answer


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
	Profile = None
	if(Args.output and (getattr(Args,"environment",None) or getattr(Args,"managed_output",False))):
		import lean_profiles
		Profile = lean_profiles.resolve(Args.workspace/"storage",Project,Args)
		if(Profile):
			Goal["environment"] = Profile["name"]
	from contextlib import nullcontext
	import storage_access
	Guard = storage_access.lease(getattr(Args,"workspace",None)) if Args.output else nullcontext()
	with Guard, state.writer_lock(local(Root,".research-state/lean-step.lock")):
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
				return summary(Current)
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
		import lean_profiles
		Note = lean_profiles.note_run(Root,Directory,Goal,Args)
		Command = [sys.executable,"-B","-X","utf8",str(verifier()),"--project",str(Project),
			"--output",str(Directory),"--lean",Args.lean,"--lake",Args.lake,"--timeout",str(Args.timeout)]
		if(Args.direct):
			Command.append("--direct")
		Command += ["verify","--targets",str(Targets),"--isolate"]
		Log = Directory / "verify.log"
		Trace = local(Root,".research-state/verification/"+Run+".log")
		Trace.parent.mkdir(parents=True,exist_ok=True)
		with Log.open("wb") as Stream, Trace.open("xb") as Progress:
			Process = subprocess.run(Command,stdout=Stream,stderr=Progress,
				env=lean_profiles.environment(Profile) if Profile else None,**state.hidden_child_options())
		# Keep stdout a machine-readable JSON document even for an incomplete check.
		Passed = False
		if(Process.returncode==0):
			Result = json.loads(Log.read_bytes())
			if("isolated" in Result):
				Goal["isolated"] = Result["isolated"]
			try:
				Passed = (Result.get("exact_root_passed") is True and Result["batch"]["current"] is True
					and Result["target_list_sha256"]==Goal["target_list_sha256"] and Targets.read_bytes()==RawTargets
					and Goal["inputs"]==stamps(Root,Goal) and source_matches(Root,Goal)
					and [R["id"] for R in Result["targets"] if R["exact_root_passed"] is True]==Ids
					and (not Args.proof or state.file_hash(Proof)==Goal["proof_sha256"]))
			except (OSError,ValueError) as Error:
				Goal["input_error"] = str(Error)
		Goal.update(status="checked_targets" if Passed else "incomplete",at=state.utc_now())
		if(Passed):
			# A pointer back to verify.log's checked declarations, never a submission.
			if(all(isinstance(T.get("axioms"),list) for T in Result["targets"])):
				Goal["declarations"] = [{K:T[K] for K in ("id","declaration","axioms","manifest_sha256")} for T in Result["targets"]]
			Goal["batch"] = str(Directory / "development-result.json")
			try:
				import flow_assets
				Usage = flow_assets.detect(Root,Goal,Result,Directory)
				if(Usage):
					Goal["premise_hint"] = Usage
			except (KeyError,ValueError,OSError,TypeError,IndexError,AttributeError,RecursionError) as Error:
				Goal["premise_hint"] = dict(advisory=True,error=str(Error)[:240])
			import review_handoff
			try:
				Handoff = review_handoff.enqueue(Directory,Goal,getattr(Args,"host_tools",None))
				Goal["request"] = Handoff["request"]
			except (OSError,ValueError) as Error:
				Handoff = dict(error=str(Error))
			Data["checked"][Claim] = Data.pop("current")
			Data["last"] = Claim
		state.atomic_write(Pathname,state.json_bytes(Data),Started)
		Answer = dict(summary(Goal),log=str(Log))
		Notice = lean_profiles.note_run(Root,Directory,Goal,Args)
		if(Notice or Note):
			Answer["storage_warning"] = Notice or Note
		if(Process.returncode and Trace.stat().st_size):
			Answer["diagnostics"] = str(Trace)
		if(Passed):
			Answer["handoff"] = Handoff
			Answer["next"] = ("已加入本机独审交接。" if "request" in Handoff else "交接文件未写入，请核对核验目录。")+"登记后用 delivery --claim 核对原件与前提；可并行研究。"
		return Answer
