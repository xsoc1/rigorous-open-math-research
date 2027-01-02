#!/usr/bin/env python3
"""Project-first mathematics harness. JSON CLI; optional project-bound MCP."""
from __future__ import annotations

import argparse
import heapq
import json
import os
from pathlib import Path
import re
import subprocess
import sqlite3
import sys

import issue_assignments
import lean_step
import project_modules as modules
import public_delivery
import reading_materials
from reading_materials import local, require_text
import research_state as state
import start_project

API = "math-harness/v1"
KINDS = ("survey", "lemma", "reduction", "counterexample", "obstruction", "computation", "lean", "handoff")
PAGES = ("README.md", "state/RESUME.md", "RESUME.md", "whiteboard.md", "research_map.md", "literature/survey.md")
TEXT = {".md", ".tex", ".lean", ".txt", ".csv", ".tsv"}
ID = r"[a-z0-9][a-z0-9_-]{0,63}"
TICKET = re.compile(r"([0-9]{8})-(" + ID + r")\.json")
MAX_BYTES = 2_000_000
HERE = Path(__file__).resolve().parent


def result(**Values):
	return {"schema": API, **Values}


def project(Directory):
	Root = Path(Directory).expanduser().resolve(strict=True)
	if(not Root.is_dir()):
		raise ValueError("expected a project directory")
	return Root


def material(Root, Name):
	Item = local(Root, Name)
	if(Item.suffix.lower() not in TEXT or any(P.startswith(".") for P in Name.split("/"))):
		raise ValueError("expected a non-hidden research document")
	if(not Item.is_file() or Item.stat().st_size > MAX_BYTES):
		raise ValueError("missing or oversized research document: " + Name)
	return Item


def read_page(Root, Name, Offset=0, Limit=4000, Captured=None):
	if(type(Offset) is not int or Offset < 0):
		raise ValueError("offset must be a nonnegative character index")
	Bytes = Captured if Captured is not None else material(Root, Name).read_bytes()
	Body = Bytes.decode("utf-8-sig")
	return result(path=Name, text=Body[Offset:Offset + Limit],
		next_offset=Offset + Limit if len(Body) > Offset + Limit else None)


def recent_materials(Root):
	"""Discover named drafts in legacy projects, never a recursive repository scan."""
	for Folder in ("notes", "proofs", "lean"):
		try:
			Parent = local(Root, Folder)
			if(not Parent.is_dir()):
				continue
			for Child in Parent.iterdir():
				if(Child.suffix.lower() not in TEXT or Child.name.startswith(".")):
					continue
				Name = Folder + "/" + Child.name
				try:
					yield material(Root, Name).stat().st_mtime_ns, Name
				except (ValueError, OSError):
					continue
		except (ValueError, OSError):
			continue


def job_ids(Root):
	Folder = local(Root, ".research-state/jobs")
	return heapq.nsmallest(20, (P.stem for P in Folder.glob("*.json"))) if Folder.is_dir() else []


def reconcile(Root, JobId):
	"""Project only the workflow's status facts, never commands, request keys or logs."""
	if(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", JobId)):
		raise ValueError("invalid job id")
	local(Root, ".research-state/jobs/" + JobId + ".json")
	Job = state.job_status(Root, JobId)
	Keys = ("job_id", "kind", "state", "observed_state", "inputs_match", "result_evidence_matches",
		"mathematical_verdict", "recorded_inputs_match_current", "updated_at")
	return result(job={K: Job[K] for K in Keys if K in Job}, dispatched=False)


def validate(Note):
	if(not isinstance(Note, dict)):
		raise ValueError("expected a handoff object")
	Required = {"base", "id", "topic", "kind", "finding", "next"}
	if(not Required <= Note.keys() or Note.keys() - Required - {"gap", "evidence", "actor", "usage"}):
		raise ValueError("fields: base, id, topic, kind, finding, next; optional gap, evidence, actor, usage")
	if(type(Note["base"]) is not int or not 0 <= Note["base"] < 99999999):
		raise ValueError("base must be the revision returned by brief")
	if(not re.fullmatch(ID, require_text(Note["id"], "id", 64)) or Note["kind"] not in KINDS):
		raise ValueError("use a lowercase slug id and one of: " + ", ".join(KINDS))
	for Key in ("topic", "finding", "next", "gap", "actor"):
		if(Key in Note):
			require_text(Note[Key], Key, 160 if Key in ("topic", "actor") else 2000)
	Paths = Note.get("evidence", [])
	if(not isinstance(Paths, list) or len(Paths) > 12 or not all(isinstance(P, str) for P in Paths) or len(set(Paths)) != len(Paths)):
		raise ValueError("use up to 12 distinct evidence paths")
	Usage = Note.get("usage", {})
	if(not isinstance(Usage, dict) or Usage.keys() - {"input_tokens", "output_tokens", "tool_calls"}
			or any(type(N) is not int or N < 0 for N in Usage.values())):
		raise ValueError("usage accepts nonnegative input_tokens, output_tokens and tool_calls only")


PRIVATE_LOG = ".research-state/handoffs"


def ledger(Root):
	# Keep the shared prefix contiguous. A private continuation can survive a fast-forward
	# of that prefix: its stored base describes the checkout at the time of writing.
	Entries = {}
	for Folder in ("state/handoffs",PRIVATE_LOG):
		Pathname = local(Root,Folder)
		if(not Pathname.exists()):
			continue
		Previous = 0
		for Item in sorted(Pathname.iterdir()):
			if(Item.name.startswith(".")):
				continue
			Match = TICKET.fullmatch(Item.name)
			Number = int(Match[1]) if Match else 0
			if(not Previous<Number<=len(Entries)+1 or (Folder!=PRIVATE_LOG and Number!=len(Entries)+1)
				or Match[2] in Entries):
				raise ValueError("ambiguous handoff history: " + Item.name)
			Previous = Number
			Entries[Match[2]] = Item
	return Entries


def load_entry(Item):
	local(Item.parent, Item.name)
	if(not Item.is_file() or Item.stat().st_size > 100_000):
		raise ValueError("invalid handoff file")
	Row = json.loads(Item.read_text(encoding="utf-8"))
	if(not isinstance(Row, dict) or Row.get("schema") != API):
		raise ValueError("unknown handoff format")
	Note = Row["note"]
	validate(Note)
	require_text(Row["at"], "at", 80)
	if(Item.name != filename(Note) or not isinstance(Row.get("inputs"), dict)
			or set(Row["inputs"]) != set(Note.get("evidence", []))):
		raise ValueError("handoff identity or evidence mismatch")
	for Name, Binding in Row["inputs"].items():
		if(not isinstance(Binding, dict) or Binding.get("resolved_path") != Name):
			raise ValueError("invalid evidence binding")
		state.require_hash(Binding.get("sha256"))
	return Row


def filename(Note):
	return f"{Note['base'] + 1:08d}-{Note['id']}.json"


def link(Root, Materials):
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		return reading_materials.merge(Root,Materials)


def record(Root, Note):
	# Keep the v1 note readable by existing clients. Only explicit CLI requests
	# carry supplemental links; the immutable ticket retains the replay input.
	if(not isinstance(Note,dict)):
		raise ValueError("expected a handoff object")
	Note = Note.copy()
	Focus = Note.pop("focus",None)
	Materials = Note.pop("materials",[])
	if(not isinstance(Materials,list)):
		raise ValueError("expected a materials array")
	Map = None
	if("map" in Note):
		Map = Note.pop("map")
		Field = {"reduction":"route","counterexample":"refutes"}.get(Note.get("kind"))
		if(not isinstance(Map,dict) or not Field or Field not in Map):
			raise ValueError("attach a route to a reduction or refutes to a counterexample")
	validate(Note)
	with state.writer_lock(local(Root, ".research-state/harness.lock")):
		Entries = ledger(Root)
		Key = Note["id"]
		if(Key in Entries):
			Ticket = load_entry(Entries[Key])
			if(Ticket["note"] != Note or Ticket.get("materials",[])!=Materials or Ticket.get("map")!=Map or Ticket.get("focus")!=Focus):
				raise ValueError("id already belongs to a different handoff")
			return result(status="replayed", id=Key, revision=list(Entries).index(Key)+1, head=len(Entries))
		if(Note["base"] != len(Entries)):
			raise ValueError("stale base; read brief and reconcile before recording")
		Paths = Note.get("evidence", [])
		for Name in Paths:
			material(Root, Name)
		Row = result(note=Note, at=state.utc_now(), inputs=state.input_snapshot(Root, Paths))
		if(Focus is not None):
			issue_assignments.check_focus(Root,Focus)
			Row["focus"] = Focus
		if(Materials):
			Row["materials"] = Materials
		if(Map):
			Row["map"] = Map
		# The ticket itself contains the original paths and working notes. Never
		# leave those in an untracked-but-publishable state/handoffs file.
		Names = [*Paths,*(I["path"] for I in Materials)]
		Private = Focus is not None or bool(public_delivery.local_only(Root,Names)) or any(P.parent==Root/PRIVATE_LOG for P in Entries.values())
		Location = (PRIVATE_LOG if Private else "state/handoffs")+"/"+filename(Note)
		Target = local(Root,Location)
		if(Private):
			reading_materials.private_state(Root,Location)
		Data = state.json_bytes(Row)
		if(len(Data) > 100_000):
			raise ValueError("shorten the handoff to 100 KB; cite longer documents as evidence")
		# Commit the idempotent links first: interruption cannot acknowledge
		# a handoff with missing references. Retry the same request.
		if(Map):
			import research_routes
			Added = research_routes.connect(Root,Map,Materials)
		else:
			Added = dict(links_added=link(Root,Materials)) if Materials else {}
		if("revision" in Added):
			# Handoff revisions are integers; the proposal has its own optimistic edit token.
			Added["map_revision"] = Added.pop("revision")
		if(Private):
			Added["local_only"] = True
		Response = result(status="recorded",id=Key,revision=len(Entries)+1,head=len(Entries)+1,**Added)
		state.atomic_write(Target, Data, None)
		return Response


def prior_imports(Root, Tickets, Documents, Inputs):
	"""One hop into the recent handoff ledger. This is not a proof dependency."""
	from flow_materials import lean_imports, relative_module
	Wanted = {}
	for Name,Body in Documents.items():
		if(Name.endswith(".lean")):
			for Module in lean_imports(Body.decode("utf-8-sig")):
				Pathname = relative_module(Module)
				Wanted.setdefault(Pathname.rpartition("/")[2],set()).add(Pathname)
	if(not Wanted):
		return [],False
	Matches = {}
	# Same-name drafts in different directories do not establish a version.
	for Revision,Item in enumerate(reversed(Tickets[-50:])):
		Old = load_entry(Item)
		for Name,Binding in Old["inputs"].items():
			if(Name in Inputs or not Name.endswith(".lean")):
				continue
			for Module in Wanted.get(Name.rpartition("/")[2],()):
				if(("/"+Name).endswith("/"+Module)):
					Matches.setdefault(Module,{}).setdefault(Name,(len(Tickets)-Revision,Binding["sha256"]))
	Related = []
	for Module,Choices in sorted(Matches.items()):
		if(len(Choices)!=1):
			Related.append(dict(module=Module,state="ambiguous"))
			continue
		Name,(Revision,Digest) = next(iter(Choices.items()))
		try:
			State = "same" if state.file_hash(material(Root,Name))==Digest else "changed"
		except (OSError,ValueError):
			State = "unavailable"
		Related.append(dict(module=Module,path=Name,revision=Revision,state=State))
	return Related,len(Tickets)>50


def history(Root, Limit=10, Before=None, Capture=None):
	if(type(Limit) is not int or not 1 <= Limit <= 50 or
			(Before is not None and (type(Before) is not int or Before < 1))):
		raise ValueError("limit must be 1..50; before must be a positive revision")
	Files = list(ledger(Root).values())
	End = min(len(Files), Before - 1) if Before else len(Files)
	Start = max(0, End - Limit)
	Rows, Current = [], {}
	for Item in reversed(Files[Start:End]):
		Data = load_entry(Item)
		Note = Data["note"]
		Checks = {}
		Recent = {}
		for Name, Original in Data["inputs"].items():
			try:
				if(Name not in Current):
					Body = material(Root, Name).read_bytes()
					Current[Name] = state.digest(Body)
					if(not Rows and End==len(Files) and Name.endswith(".lean") and Current[Name]==Original["sha256"]):
						Recent[Name] = Body
					if(Capture is not None and len(Capture) < 24):
						Capture[Name] = Body
				Checks[Name] = "same" if Current[Name] == Original["sha256"] else "changed"
			except (OSError, ValueError):
				Checks[Name] = "unavailable"
		Entry = dict(revision=End-len(Rows), at=Data["at"], note=Note, files=Checks, verdict="draft")
		if(Item.parent==Root/PRIVATE_LOG or any(public_delivery.private_path(N) for N in Checks)
			or any(public_delivery.private_path(I["path"]) for I in Data.get("materials",[]))):
			Entry["local_only"] = True
		if(Recent and End>1):
			try:
				Related,Limited = prior_imports(Root,Files[:-1],Recent,Data["inputs"])
				if(Related):
					Entry["imports"] = Related
				if(Limited):
					Entry["import_window"] = 50
			except (OSError,ValueError,KeyError,TypeError) as Error:
				Entry["import_issue"] = str(Error)[:160]
		if(isinstance(Data.get("focus"),str)):
			Entry["focus"] = Data["focus"]
		# Keep only the cursor. Conditions, refutations and grades come from the live catalogue.
		if(isinstance(Data.get("map"),dict) and isinstance(Data["map"].get("claim"),str)):
			Entry["map_claim"] = Data["map"]["claim"]
		Rows.append(Entry)
	return result(revision=len(Files), entries=Rows, before=Start + 1 if Start else None)


def import_warnings(Entry):
	if(Entry.get("import_issue")):
		yield "暂时无法核对交接引用: "+Entry["import_issue"]
	for I in Entry.get("imports",[]):
		if(I["state"]=="ambiguous"):
			yield "多份交接含同名源码，请选择原件: "+I["module"]
		elif(I["state"]!="same"):
			Why = "版本已变" if I["state"]=="changed" else "缺失或不可读"
			yield f'本次交接引用 {I["path"]}，第 {I["revision"]} 次交接的原件{Why}'


def question_work(Root, Rows, Focus):
	"""Two reading pointers, not more proof dependencies or inferred grades."""
	import verification_note
	Index = {R["id"]:R for R in Rows}
	if(Index.get(Focus,{}).get("kind") not in ("question","open")):
		return
	Items = {}
	for R in Rows:
		if(R["kind"] not in verification_note.DELIVERABLE or R.get("aliasOf") or not R.get("binding")):
			continue
		if(not any(L["type"]=="question" and L["id"]==Focus for L in R.get("links",[]))):
			continue
		Proof = next((F["path"] for F in R.get("files",[]) if F["role"]=="proof"),None)
		if(Proof):
			Items[R["id"]] = dict(id=R["id"],title=R["title"][:100],proof=Proof)
	if(not Items):
		return
	# Use the existing ledger order without Git. A bounded local history also
	# works in fresh checkouts, where all modification times are the same.
	Order = {}
	if(len(Items)>2 and (Root/".git").exists() and modules.enabled(Root)):
		import research_check
		try:
			Recent = research_check.git(Root,"log","-n","16","--format=","--no-merges","--no-renames",
				"--no-ext-diff","--no-textconv","--name-only","-z","--",modules.RESULTS+"*/claim.json")
		except (OSError,ValueError,subprocess.TimeoutExpired):
			Recent = b""
		for Pathname in Recent.split(b"\0"):
			M = modules.CLAIM.fullmatch(Pathname.decode("utf8","replace"))
			if(M and M[1] in Items):
				Order.setdefault(M[1],Items[M[1]])
	Order.update(reversed(list(Items.items())))
	import research_routes
	Pages = research_routes.question_files(Index[Focus])
	Work = dict(question=Focus,count=len(Items),results=list(Order.values())[:2],
		query=["flow","assets","--project",".","--query",Focus])
	if(Pages):
		Work["original"] = Pages[0]["path"]
	return Work


def brief(Root, Count=1, Capture=None, *, Claim=None, Cache=None):
	Report = history(Root, Count, Capture=Capture)
	Pages, Warnings = {}, []
	Focus = Claim
	if(Report["entries"]):
		Warnings.extend(import_warnings(Report["entries"][0]))
	try:
		Tasks = issue_assignments.brief(Root)
		if(Tasks):
			Report["assignments"] = Tasks
	except (OSError,ValueError,TypeError,AttributeError,KeyError) as Error:
		Warnings.append("Could not read the local assignment: "+str(Error))
	Rows = None
	try:
		Rows = reading_materials.manifest_rows(Root,"state/claims.json",1_000_000,"mathdesk/claims-v1","claims")
		Current = (Report.get("assignments") or {}).get("current") or {}
		Link = Current.get("focus")
		if(not Current and Report["entries"]):
			Link = Report["entries"][0].get("focus")
		if(not Focus and not Link and (K:=Current.get("suggested"))):
			Path = "research/results/"+K+"/question.md"
			if(any(R["id"]==K and R.get("kind") in ("question","open") and
				any(F["path"]==Path for F in R.get("files",[])) for R in Rows)):
				Focus = K
		if(not Focus and Link):
			if(any(R["id"]==Link and R["kind"] in ("question","open") for R in Rows)):
				Focus = Link
			else:
				Warnings.append("交接关联的问题已变化，请重新选择")
		if(any("assembly" in R or "proposed_route" in R or "route" in R or R.get("kind")=="counterexample" for R in Rows) or any(local(Root,K).is_file()
			for K in ("state/research.json","docs/living-survey.md",".research-state/intake.json","research/modules.json"))):
			import research_notes, intake
			Data = research_notes.load(Root)[1]
			if(not Focus and Report["entries"]):
				Key = Report["entries"][0].get("map_claim")
				if(Key and any(R["id"]==Key and R.get("kind")!="withdrawn" for R in Rows)):
					Focus = Key
			Report["research"] = research_notes.summary(Root,Data,Focus=Focus)
			Report["research"]["inbox"] = intake.inbox(Root,Data)[:3]
			if((Root/".git").exists() and Report["research"]["survey"] and not Report["research"]["revisit"]
				and not local(Root,public_delivery.PAGE).is_file()):
				Warnings.append("GitHub survey missing; rebuild locally with research --github.")
		if(Focus and (Work:=question_work(Root,Rows,Focus))):
			Report["question_work"] = Work
	except (OSError,ValueError,TypeError,AttributeError,KeyError) as Error:
		Warnings.append("Could not inspect research index: "+str(Error))
	try:
		if(local(Root,"state/review-batch.json").is_file()):
			import batch_review
			Report["review"] = batch_review.summary(batch_review.load(Root)[2])
	except (OSError,ValueError,TypeError,AttributeError,KeyError) as Error:
		Warnings.append("Could not inspect review batch: "+str(Error))
	try:
		Lean = lean_step.brief(Root,Report["entries"],Claim=Claim,Suggested=Focus,Rows=Rows,Main=Report.get("research",{}).get("main",[]),Cache=Cache)
		if(Lean):
			Report["lean"] = Lean
	except (OSError,ValueError,TypeError,AttributeError,KeyError) as Error:
		if(Claim):
			raise ValueError("Cannot check "+Claim+": "+str(Error)) from Error
		Warnings.append("Could not inspect Lean progress: "+str(Error))
	for Name in PAGES:
		try:
			if(local(Root, Name).is_file()):
				Pages[Name] = read_page(Root, Name, Limit=800, Captured=Capture.get(Name) if Capture else None)
		except (ValueError, OSError) as Error:
			Warnings.append(str(Error))
	Title = Pages.get("README.md", {}).get("text", "").strip().split("\n")[0].lstrip("# ")[:120]
	Drafts = [Name for _, Name in heapq.nlargest(8, recent_materials(Root))]
	Names = Drafts + [N for E in Report["entries"] for N,S in E["files"].items() if S!="unavailable"]
	if(Names):
		try:
			Pending = reading_materials.unlinked(Root,Names)
			if(Pending):
				Report["unlinked_materials"] = Pending
		except (ValueError,OSError,TypeError,AttributeError,KeyError) as Error:
			Warnings.append("Could not check reading links: "+str(Error))
	return dict(Report, project=Root.name, title=Title or Root.name, pages=Pages, warnings=Warnings,
		drafts=Drafts, job_ids=job_ids(Root),
		policy="Check original scope and current pages. Handoffs are drafts. Reconcile unknown jobs by ID; never redispatch on a missing reply.")


def find(Catalog, Query, Limit=3, Manage=None, Root=None):
	Maximum = 3 if Root else 10
	if(type(Limit) is not int or not 1 <= Limit <= Maximum):
		raise ValueError(f"limit must be 1..{Maximum}")
	require_text(Query, "query", 500)
	Name = "manage-math-research-program"
	Scripts = Path(Manage).resolve() if Manage else HERE.parents[1] / Name / "skills" / Name / "scripts"
	if(not (Scripts / "research_catalog.py").is_file()):
		raise ValueError("provide the trusted manage skill scripts directory with --manage-scripts")
	sys.path.insert(0, str(Scripts))
	try:
		if(Root):
			import research_library
			Data = research_library.reuse_tools(Root, Query, limit=Limit)
		else:
			import research_catalog
			Data = research_catalog.catalog(Path(Catalog).resolve(strict=True), Query, Limit)
	finally:
		sys.path.pop(0)
	return result(discovery=Data, verdict="leads_only")


def parser(Program=None):
	Parser = argparse.ArgumentParser(prog=Program,description=__doc__)
	Sub = Parser.add_subparsers(dest="action", required=True)
	import desk_storage, lean_profiles
	desk_storage.arguments(Sub)
	lean_profiles.arguments(Sub)
	Flow = Sub.add_parser("flow",help="preview a delivery, verify a return or reuse a pinned result (flow capabilities)")
	Flow.add_argument("operation",nargs="?",help="plan, coverage, assets, impact, trace, sources, pack, receive, register, part, borrow, pins, stage, publish or share")
	Flow.add_argument("--project",type=Path)
	Flow.add_argument("--workspace",type=Path,help="trusted local workspace for registration and reusable delivery previews")
	Flow.add_argument("--input",type=Path,help="mathdesk/flow-v1 JSON request, or - for stdin; use instead of operation flags")
	Flow.add_argument("--from",dest="source",type=Path,help="selected file or source project")
	Flow.add_argument("--output",type=Path,help="new local ZIP or staging directory outside the project")
	Flow.add_argument("--confirm",help="apply only the exact preview with this token")
	Flow.add_argument("--claim",dest="claims",action="append")
	Flow.add_argument("--with-survey",dest="withSurvey",action="store_true",help="pack, share or accept selected standalone survey chapters for a joint manuscript")
	Flow.add_argument("--need",dest="needs",action="append")
	for Name in ("query","link","base","branch","repository","title","root","declaration","as","fields"):
		Flow.add_argument("--"+Name)
	Hint = Sub.add_parser("hint", help="read one optional research hint, without a project")
	Hint.add_argument("topic", choices=start_project.TOPICS)
	Hint.add_argument("--lang", choices=("zh", "en"), default="zh")
	PR = Sub.add_parser("pr", help="show contribution templates or preview a topic branch offline; never push")
	PR.add_argument("--lang",choices=("zh","en"),default="zh")
	PR.add_argument("--project",type=Path)
	PR.add_argument("--remote",help="local name of target remote, not necessarily the push remote")
	PR.add_argument("--base",help="confirmed GitHub default branch, e.g. trunk")
	for Action in ("init", "brief", "record", "link", "history", "read", "job", "reuse", "find", "board", "mcp", "lean", "review","research","intake","modules","ci","delivery","assemble"):
		P = Sub.add_parser(Action,description="Start a manuscript batch with items, or update the current id with audit, paper, registered, decision and report. Resume with brief." if Action=="review" else None)
		if(Action in ("brief","delivery","lean","assemble")):
			P.add_argument("--host-tools",help="visible delegation and completion tool names, comma-separated; a routing hint only")
		if(Action != "find"):
			P.add_argument("--project", type=Path, required=True, action="append" if Action in ("board","intake") else "store")
		if(Action in ("mcp", "find")):
			P.add_argument("--catalog", type=Path, required=Action == "find")
		if(Action in ("mcp", "find", "reuse")):
			P.add_argument("--manage-scripts", type=Path)
		if(Action in ("history", "find", "reuse")):
			P.add_argument("--limit", type=int, default=10 if Action == "history" else 3)
		if(Action == "init"):
			P.add_argument("--title", type=start_project.one_line, required=True)
			P.add_argument("--workspace",action="store_true",help="also queue this new project for the local MathDesk project list")
			P.add_argument("--question", type=start_project.one_line, required=True)
			P.add_argument("--lang", choices=("en", "zh"), default="zh")
			P.add_argument("--background", type=start_project.one_line)
		elif(Action=="delivery"):
			Select = P.add_mutually_exclusive_group()
			Select.add_argument("--claim", help="one registered result")
			Select.add_argument("--base", help="affected claims since this Git revision")
			P.add_argument("--prepare",type=Path,help="new private directory beside the project for an unapproved submission")
			P.add_argument("--input",type=Path,help="trusted coordinator sheet: missing facts and batch paths")
		elif(Action=="ci"):
			Choice = P.add_mutually_exclusive_group()
			Choice.add_argument("--base",help="compare this local Git revision with the current project")
			Choice.add_argument("--install",choices=("reader","workflow"),help="explicit two-step GitHub CI setup; no push")
		elif(Action=="modules"):
			P.add_argument("--show",action="store_true",help="include the transient reader indexes; never write them back")
		elif(Action=="brief"):
			P.add_argument("--claim",help="inspect this result and its proof dependencies against current originals")
			P.add_argument("--compact",action="store_true",help="short resumption; omit page bodies and long lists, not evidence checks")
		elif(Action=="intake"):
			P.add_argument("--feed",type=Path,help="local stories.js, digest.sqlite3 or JSON list; MathDesk defaults to its offline public archive")
			P.add_argument("--refresh",action="store_true",help="update the bundled public archive if due; never send queries or override a local feed")
			P.add_argument("--since",default="0001-01-01")
			P.add_argument("--query",default="")
			P.add_argument("--limit",type=int,default=5)
			P.add_argument("--save",action="store_true",help="queue local leads, not citations")
		elif(Action in ("record","link","review","research")):
			Choice = P.add_mutually_exclusive_group() if Action=="research" else P
			Choice.add_argument("--input", type=Path, help="UTF-8 JSON file; otherwise read stdin")
			if(Action=="research"):
				Choice.add_argument("--show",action="store_true",help="read the editable metadata without snapshots")
				Choice.add_argument("--github",action="store_true",help="rebuild the local GitHub edition without acknowledging sections")
				Choice.add_argument("--local-only",nargs="+",metavar="FILE",help="ignore exact untracked private files")
		elif(Action == "history"):
			P.add_argument("--before", type=int)
		elif(Action == "read"):
			P.add_argument("--path", required=True)
			P.add_argument("--offset", type=int, default=0)
		elif(Action == "job"):
			P.add_argument("--id", required=True)
		elif(Action=="assemble"):
			P.add_argument("--claim",required=True,help="problem with a fixed assembly target")
			P.add_argument("--prepare",action="store_true",help="write an immutable local candidate only")
			P.add_argument("--ticket",help="version returned when preparing this candidate")
			P.add_argument("--stage",metavar="AUTHOR",help="after a successful root check, register an unreviewed draft")
			P.add_argument("--lean-project",help="trusted project-relative isolated Lean source directory")
			P.add_argument("--output",type=Path,help="explicitly run Lean, saving evidence outside this research project")
			P.add_argument("--revise")
			P.add_argument("--lean",default="lean")
			P.add_argument("--lake",default="lake")
			P.add_argument("--direct",action="store_true")
			P.add_argument("--timeout",type=float,default=60)
		elif(Action == "lean"):
			P.add_argument("--claim", required=True)
			P.add_argument("--targets", help="project-relative lean-verify target list")
			Switch = P.add_mutually_exclusive_group()
			Switch.add_argument("--suspend",choices=("math","tool"),help="save this branch without treating it as proved")
			Switch.add_argument("--resume",action="store_true",help="restore without executing")
			P.add_argument("--reason")
			P.add_argument("--until",help="condition for revisiting the blocker")
			P.add_argument("--proof", help="project-relative original statement and proof")
			P.add_argument("--lean-project", help="project-relative Lean root, if nested")
			P.add_argument("--revise", help="why the original inputs needed correction")
			P.add_argument("--output", type=Path, help="external evidence directory; omit to plan without execution")
			P.add_argument("--lean", default="lean")
			P.add_argument("--lake", default="lake")
			P.add_argument("--direct", action="store_true")
			P.add_argument("--timeout", type=float, default=60)
		elif(Action in ("find", "reuse")):
			P.add_argument("--query", required=True)
		elif(Action == "board"):
			P.add_argument("--out", required=True, type=Path)
		elif(Action == "mcp"):
			P.add_argument("--allow-record", action="store_true")
	for Name in ("lean","assemble"):
		Target = Sub.choices[Name]
		Target.add_argument("--managed-output",action="store_true",help="verify in the private workspace; never combine with --output")
		Target.add_argument("--environment",help="registered prebuilt Lean environment")
		Target.add_argument("--workspace",type=Path,help="trusted local workspace for this batch")
	return Parser,Sub


def run():
	Parser,_ = parser()
	return execute_scoped(Parser.parse_args())


def execute_scoped(Args):
	if(Args.action in ("brief","modules","delivery")):
		import project_modules
		with project_modules.snapshot():
			return execute(Args)
	return execute(Args)


def execute(Args):
	if(Args.action=="storage"):
		import desk_storage
		return desk_storage.cli(Args)
	if(Args.action=="environment"):
		import lean_profiles
		return lean_profiles.cli(Args)
	if(Args.action=="flow"):
		import delivery_flow
		return delivery_flow.cli(Args)
	if(Args.action == "hint"):
		return result(topic=Args.topic, lang=Args.lang, **start_project.hints(Args.lang)[Args.topic])
	if(Args.action=="pr"):
		Files = start_project.collaboration_files(Args.lang)
		if(not any((Args.project,Args.remote,Args.base))):
			return result(templates=Files,proposal=start_project.proposal(Args.lang))
		if(not (Args.project and Args.remote and Args.base)):
			raise ValueError("for a local preview specify --project, --remote and --base together")
		Check = public_delivery.pr_preview(project(Args.project),Args.remote,Args.base)
		return result(local_only=True,pr=Check,template=Files[start_project.PR_TEMPLATE],
			scope="仅预检分支和公开范围。用 delivery --base 对照待审清单，用 ci --base 核对正式交付。")
	if(Args.action == "init"):
		Root = start_project.initialize(Args.project,Args.title,Args.question,Args.lang,Args.background)
		Created = result(project=str(Root), survey_status="NOT_STARTED", revision=0)
		if(Args.workspace):
			import uuid
			try:
				Home = Path.home()/".mathdesk"
				Request = state.inside(Home,"project-inbox/"+uuid.uuid4().hex+".json")
				state.atomic_write(Request,state.json_bytes(str(Root)),None)
				Created["workspace"] = "queued"
			except (OSError,ValueError) as Error:
				Created.update(workspace="not_queued",warning="Project created; use Open Folder. "+str(Error))
		return Created
	if(Args.action == "find"):
		return find(Args.catalog, Args.query, Args.limit, Args.manage_scripts)
	if(Args.action == "board"):
		from math_board import export
		return export([project(P) for P in Args.project], Args.out)
	if(Args.action=="intake"):
		import intake, public_digest
		Roots = [project(P) for P in Args.project]
		Status = {}
		if(Args.refresh and not Args.feed and not os.getenv("MATH_RESEARCH_FEED")):
			Info = public_digest.archive(Update=True)
			Args.feed = Info["rows"]
			Status = dict(latest=Info["rows"][0][0],warning=Info["warning"])
		Args.feed = Args.feed or public_digest.default_feed(Parsed=True)
		if(not Args.feed):
			raise ValueError("Supply --feed or use the MathDesk public archive")
		return result(discovery=intake.discover(Roots,Args.feed,
			Args.since,Args.query,Args.limit,Args.save),verdict="leads_only",**Status)
	Root = project(Args.project)
	if(Args.action in ("lean","assemble")):
		import lean_profiles
		lean_profiles.configure(Root,Args)
	if(Args.action=="assemble"):
		import proof_assembly
		return result(assembly=proof_assembly.run(Root,Args))
	if(Args.action=="delivery"):
		import proof_delivery
		return result(delivery=proof_delivery.run(Root,Args))
	if(Args.action=="ci"):
		if(Args.install):
			return result(**start_project.install_ci(Root,Args.install))
		import research_check
		return result(ci=research_check.check(Root,Args.base))
	if(Args.action=="modules"):
		import project_modules as modules, research_notes as notes, result_record as results, reading_materials as reading
		Claims = results.catalog(Root)
		Rows = results.records(Claims,lambda N:local(Root,N))
		Keys = reading.targets(Root)
		Items = reading.reader_rows(Root)
		for Item in Items:
			reading.fields(Item,Keys)
			reading.check_file(Root,Item["path"])
		from graphlib import TopologicalSorter
		Graph = {R["id"]:R["needs"] for R in Rows}
		for K,Parents in Graph.items():
			if(len(set(Parents))!=len(Parents) or set(Parents)-Graph.keys()):
				raise ValueError("duplicate or unknown prerequisite: "+K)
		TopologicalSorter(Graph).prepare()
		Owned = {}
		Data = notes.load(Root,Owned)[1]
		for Group,Names in Owned.items():
			for K in Names:
				notes.validate(Root,Group,Data[Group][K],Keys)
		Report = dict(enabled=modules.enabled(Root),results=[N for N in modules.files(Root) if N!=modules.MARKER],
			sections=modules.names(Root,Survey=True),claims=len(Rows),materials=len(Items),
			needs={R["id"]:R["needs"] for R in Rows if R["needs"]},revisit=notes.summary(Root,Data)["revisit"])
		if(Args.show):
			Report.update(catalog=Claims,reading=reading.manifest(Items),research={K:Data[K] for K in notes.GROUPS})
		return result(modules=Report)
	if(Args.action == "mcp"):
		from math_mcp import serve
		return serve(Root, Args)
	if(Args.action == "job"):
		return reconcile(Root, Args.id)
	if(Args.action == "lean"):
		return result(lean=lean_step.run(Root,Args))
	if(Args.action == "reuse"):
		return find(None, Args.query, Args.limit, Args.manage_scripts, Root)
	if(Args.action in ("record","link","review","research")):
		if(Args.action=="research" and (Args.github or Args.local_only)):
			import research_notes
			return result(research=research_notes.publication(Root,Args.local_only))
		if(Args.action=="research" and Args.show):
			import research_notes
			Data = research_notes.load(Root)[1]
			return result(research={K:Data[K] for K in ("revision","main","frontier",*research_notes.GROUPS)})
		Data = Args.input.read_bytes() if Args.input else sys.stdin.buffer.read()
		Request = json.loads(Data.decode("utf-8-sig"))
		if(Args.action=="research"):
			import research_notes
			return result(research=research_notes.apply(Root,Request))
		if(Args.action=="review"):
			import batch_review
			try:
				return result(review=batch_review.apply(Root,Request))
			except AttributeError as Error:
				raise ValueError("invalid review or binding: "+str(Error)) from Error
		if(Args.action=="link"):
			if(isinstance(Request,dict) and set(Request)=={"map"}):
				import research_routes
				return result(**research_routes.connect(Root,Request["map"]))
			if(not isinstance(Request,dict) or set(Request)!={"materials"}):
				raise ValueError("expected materials or a single map link")
			return result(links_added=link(Root,Request["materials"]))
		return record(Root,Request)
	if(Args.action == "read"):
		return read_page(Root, Args.path, Args.offset)
	if(Args.action == "history"):
		return history(Root, Args.limit, Args.before)
	import agent_review, review_handoff
	try:
		Cache = agent_review.registered_workspace(Root)
		Problem = None
	except (OSError,ValueError,KeyError,TypeError,AttributeError) as Error:
		Cache,Problem = None,str(Error)
	Report = dict(brief(Root,Claim=Args.claim,Cache=Cache),hint_topics=start_project.TOPICS)
	if(Problem):
		Report["warnings"].append("Could not read local workspace context: "+Problem)
	if(getattr(Args,"host_tools",None) or Report.get("lean",{}).get("delivery") or os.environ.get("MATHDESK_HOST_TOOLS")):
		Report["review_host"] = review_handoff.capability(getattr(Args,"host_tools",None))
	Focus = Report.get("lean",{}).get("desk_now",{}).get("focus")
	# Desktop preferences are private to the local CLI and registered projects.
	try:
		if(Cache is not None):
			if(Focus):
				Note = agent_review.current_return(Root,Focus,Cache)
				if(Note):
					Report["review_return"] = Note
			import proof_delivery
			Requests = proof_delivery.requests(Root,Cache)
			if(Requests):
				Report["prepare_reviews"] = Requests
			import writing_standard
			Report["writing_standard"] = writing_standard.active(Cache)
	except (ValueError,OSError,KeyError,TypeError,AttributeError) as Error:
		Report["warnings"].append("Could not read local workspace context: "+str(Error))
	# Only the CLI host can opt into recent local leads. Never follow a project-supplied feed.
	import public_digest
	Feed = public_digest.default_feed(Parsed=True)
	if(Feed):
		from datetime import date,timedelta
		import intake
		try:
			Since = (date.today()-timedelta(days=2)).isoformat()
			New = intake.discover([Root],Feed,Since,"",3,False)[0]["leads"]
			if(New):
				Report["new_leads"] = New
		except (ValueError,OSError,KeyError,TypeError,AttributeError,sqlite3.Error) as Error:
			Report["warnings"].append("Could not read the local digest: "+str(Error))
	return compact(Report) if Args.compact else Report


def compact(Report):
	"""Shorten navigation only, after running the same checks as the full brief."""
	Report["compact"] = True
	Report["entry_points"] = list(Report.pop("pages"))
	Report.pop("hint_topics",None)
	for Entry in Report["entries"]:
		if("imports" in Entry):
			Entry["imports"] = [I for I in Entry["imports"] if I["state"]!="same"]
			if(not Entry["imports"]):
				del Entry["imports"]
		Entry["note"] = {K:V for K,V in Entry["note"].items() if K in ("id","topic","kind","actor","finding","gap","next")}
	if(Feedback:=Report.get("lean",{}).get("review_return")):
		Feedback.pop("findings",None)
		Feedback.pop("reasons",None)
		Feedback.pop("limitations",None)
	for Field in ("job_ids","drafts"):
		if(len(Report[Field])>3):
			Report["other_"+Field] = len(Report[Field])-3
			Report[Field] = Report[Field][:3]
	Book = Report.get("research",{})
	for Route in Book.get("routes",{}).get("alternatives",[]):
		for Key in ("statement","gaps","test"):
			Route.pop(Key,None)
	if(Report.get("new_leads")):
		Report["new_leads"] = [{K:I[K] for K in ("title","url","date","claim")} for I in Report["new_leads"]]
	return Report


def main(Command=run):
	try:
		Data = Command()
		if(Data is not None):
			if(Data.get("compact")):
				print(json.dumps(Data,ensure_ascii=False,separators=(",",":")))
			else:
				print(json.dumps(Data,ensure_ascii=True))
			if(Data.get("schema") in ("mathdesk/flow-v1","mathdesk/storage-v1")):
				if(Data["status"] in ("blocked","partial")):
					sys.exit(1)
			elif(Data.get("lean",{}).get("status")=="incomplete" or Data.get("pr",{}).get("hold")
				or Data.get("assembly",{}).get("state")=="incomplete" or not Data.get("ci",{}).get("ok",True)):
				sys.exit(1)
	except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RuntimeError, sqlite3.Error) as Error:
		print(json.dumps(result(error=str(Error)), ensure_ascii=True))
		sys.exit(1)


if(__name__ == "__main__"):
	main()
