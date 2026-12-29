"""Host-free entry points, optional SDK session, and handoff failure cases."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
CLI = REPO / "plugins/math-research-workflow/scripts/math_harness.py"
MANAGE = REPO / "plugins/manage-math-research-program/skills/manage-math-research-program/scripts"
PYTHON = [sys.executable, "-B", "-X", "utf8"]


def command(*Args, Data=None, Failure=False):
	Run = subprocess.run([*PYTHON, str(CLI), *map(str, Args)], capture_output=True,
		input=json.dumps(Data).encode() if Data is not None else None,
		timeout=240 if Args[0]=="lean" and "--output" in Args else 30)
	if(bool(Run.returncode) != Failure or b"Traceback" in Run.stderr):
		raise AssertionError((Run.stdout, Run.stderr))
	Result = json.loads(Run.stdout)
	assert Result["schema"] == "math-harness/v1"
	return Result


class HandoffTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.Root = self.Base / "谱 gap"
		self.Project = ["--project", self.Root]
		self.Note = dict(base=0, id="r-1", topic="Q1", kind="obstruction", finding="A < B",
			next="检查边界", evidence=["proof.lean"])
		self.Proof = self.Root / "proof.lean"
		self.Root.mkdir()
		self.Proof.write_text("-- draft", encoding="utf-8")

	def test_creation_and_legacy_resume(self):
		Other = self.Base / "new"
		Args = ["init", "--project", Other, "--title", "Spectra", "--question", "λ > 0?"]
		self.assertEqual(command(*Args)["survey_status"], "NOT_STARTED")
		self.assertIn("error", command(*Args, Failure=True))
		(self.Root / "whiteboard.md").write_text("现有笔记", encoding="utf-8")
		Brief = command("brief", *self.Project)
		self.assertEqual(Brief["pages"]["whiteboard.md"]["text"], "现有笔记")
		self.assertIn("resume", Brief["hint_topics"])
		self.assertEqual(Brief["revision"], 0)
		self.assertEqual(len(list(self.Root.iterdir())), 2)

	def test_hints_are_portable_and_not_injected(self):
		Topics = ["survey", "reuse", "proof", "compute", "correct", "lean", "resume", "handoff"]
		for Lang in ("zh", "en"):
			Root = self.Base / Lang
			command("init", "--project", Root, "--title", "Q1", "--question", "A?", "--lang", Lang)
			self.assertIn("](research_hints.md)", (Root / "AGENTS.md").read_text(encoding="utf-8"))
			Guide = command("read", "--project", Root, "--path", "research_hints.md")
			Text = Guide["text"]
			while(Guide["next_offset"] is not None):
				Guide = command("read", "--project", Root, "--path", "research_hints.md",
					"--offset", Guide["next_offset"])
				Text += Guide["text"]
			Sections = Text.split("\n## ")[1:]
			self.assertEqual([Part.split(" · ")[0] for Part in Sections], Topics)
			self.assertIn("https://github.com/xsoc1/math-frontier-digest", Sections[0])
			for Topic, Part in zip(Topics, Sections):
				Data = command("hint", Topic, "--lang", Lang)
				self.assertEqual(Part.strip(), Topic + " · " + Data["title"] + "\n\n" + Data["text"])
			Brief = command("brief", "--project", Root)
			self.assertEqual(Brief["revision"], 0)
			self.assertEqual(Brief["hint_topics"], Topics)
			self.assertNotIn("research_hints.md", Brief["pages"])
			self.assertNotIn("math-frontier-digest", json.dumps(Brief))
			self.assertFalse(Brief["drafts"])
		self.assertEqual(command("hint", "resume")["lang"], "zh")

	def test_replay_conflict_and_drift(self):
		def write(Note, Fail=False):
			return command("record", *self.Project, Data=Note, Failure=Fail)
		self.assertEqual(write(self.Note)["revision"], 1)
		self.assertIn("stale", write(dict(self.Note, id="parallel"), True)["error"])
		self.assertIn("different", write(dict(self.Note, finding="B"), True)["error"])
		self.assertEqual(write(dict(self.Note, base=1, id="r2"))["revision"], 2)
		self.Proof.write_text("-- new", encoding="utf-8")
		Retry = write(self.Note)
		self.assertEqual((Retry["status"], Retry["revision"], Retry["head"]), ("replayed", 1, 2))
		First = command("history", *self.Project, "--limit", 1)
		self.assertEqual(First["entries"][0]["files"]["proof.lean"], "changed")
		self.Proof.unlink()
		Older = command("history", *self.Project, "--before", First["before"])
		self.assertEqual(Older["entries"][0]["files"]["proof.lean"], "unavailable")
		self.assertIsNone(Older["before"])
		self.assertEqual(Older["entries"][0]["verdict"], "draft")

	def test_explicit_focus_is_replayed_but_does_not_change_the_claimed_task(self):
		File = self.Root/"state/claims.json"
		File.parent.mkdir()
		Rows = [dict(id=K,title=K,kind="question",text=K+"?",needs=[],files=[]) for K in ("First","Second")]
		File.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)),encoding="utf8")
		Note = dict(self.Note,focus="Second")
		command("record",*self.Project,Data=dict(Note,focus="missing"),Failure=True)
		self.assertTrue(command("record",*self.Project,Data=Note)["local_only"])
		self.assertFalse((self.Root/"state/handoffs").exists())
		self.assertEqual(command("record",*self.Project,Data=Note)["status"],"replayed")
		command("record",*self.Project,Data=dict(Note,focus="First"),Failure=True)
		def current(*Args):
			return command("brief",*self.Project,"--compact",*Args)["lean"]["desk_now"]["focus"]
		self.assertEqual(current(),"Second")
		F = self.Root/".research-state/assignments.json"
		F.parent.mkdir(exist_ok=True)
		Row = dict(repo="owner/study",repository=2,number=3,account="owner",reason="",body="",updated="a",title="a",focus="First")
		F.write_text(json.dumps(dict(schema="mathdesk/assignments-v1",items=[Row])),encoding="utf8")
		self.assertEqual(current(),"First")
		self.assertEqual(current("--claim","Second"),"Second")

	def test_recent_import_comes_from_the_recorded_version_without_extending_the_proof(self):
		self.Proof.write_text("import Mathlib\n")
		command("record",*self.Project,Data=self.Note)
		Next = self.Root/"Next.lean"
		Next.write_text("-- import Ignore\npublic import proof\n")
		command("record",*self.Project,Data=dict(self.Note,base=1,id="second",evidence=["Next.lean"]))
		OK = command("brief",*self.Project)
		self.assertEqual(OK["entries"][0]["imports"][0]["state"],"same")
		self.Proof.write_text("import New\n")
		Delta = command("brief",*self.Project,"--compact")
		self.assertEqual(Delta["entries"][0]["imports"][0]["state"],"changed")
		self.Proof.unlink()
		for Flags in ([],["--compact"]):
			Check = command("brief",*self.Project,*Flags)
			self.assertIn("proof.lean",str(Check["warnings"]))
			self.assertEqual(Check["entries"][0]["files"],{"Next.lean":"same"})
			self.assertEqual(Check["entries"][0]["verdict"],"draft")
			self.assertEqual(Check["entries"][0]["imports"][0]["state"],"unavailable")

	def test_active_stage_is_only_a_local_counter(self):
		Args = self.lean_fixture()
		command(*Args)
		File = self.Root/"state/lean-progress.json"
		Data = json.loads(File.read_bytes())
		Run = "b"*32
		Data["current"].update(status="checking",run=Run)
		File.write_text(json.dumps(Data))
		Log = self.Root/".research-state/verification"/(Run+".log")
		Log.parent.mkdir(parents=True,exist_ok=True)
		Log.write_bytes(b"lean-progress/v1 verify 0 1\nlean-progress/v1 recheck 1 1\nlean-progress/v1 wrong 0 1\n")
		Current = command("brief", *self.Project, "--compact")["lean"]["current"]
		self.assertEqual(Current["progress"],dict(phase="recheck",done=1,total=1))
		self.assertEqual(Current["status"],"checking")
		Log.write_bytes(b"lean-progress/v1 evidence 2 1\n")
		self.assertNotIn("progress",command("brief",*self.Project)["lean"]["current"])

	def lean_fixture(self):
		self.Targets = self.Root / "roots.json"
		self.Targets.write_text(json.dumps({"targets":[dict(id="root",file="Main.lean",
			declaration="Generic.result",expected_type="∀ n : Nat, 0 + n = n")]}),encoding="utf-8")
		self.Paper = self.Root / "result.md"
		self.Paper.write_text("Right identity for addition.",encoding="utf-8")
		return ["lean",*self.Project,"--claim","sum","--targets","roots.json","--proof","result.md"]

	def test_lean_planning_does_not_scan_the_paper_for_assertions(self):
		Args = self.lean_fixture()
		self.Paper.write_text("证明。\n这是定理，但不保证逆向成立。\n~~~\n反例\n~~~\n若 $n=0$，则基的大小为 1。",encoding="utf8")
		Plan = command(*Args)["lean"]
		self.assertEqual(Plan["status"],"planned")
		self.assertNotIn("attention",Plan)
		self.assertNotIn("declarations",Plan)

	def test_resume_frozen_lean_result(self):
		Args = self.lean_fixture()
		self.assertEqual(command(*Args)["lean"]["status"],"planned")
		self.assertEqual(command("brief",*self.Project)["lean"]["current"]["claim"],"sum")
		self.assertIn("pending",command(*Args,"--claim","other",Failure=True)["error"])
		self.assertIn("separate",command(*Args,"--output",self.Root,Failure=True)["error"])
		self.assertIn("error",command(*Args,"--targets","../roots.json",Failure=True))
		self.assertEqual(command("record",*self.Project,Data=self.Note)["status"],"recorded")
		self.Paper.write_text("Changed statement.",encoding="utf-8")
		self.assertIn("--revise",command(*Args,Failure=True)["error"])
		self.assertEqual(command(*Args,"--revise","fix statement")["lean"]["status"],"planned")
		self.Targets.write_text(self.Targets.read_text().replace("0 + n","1 + n"))
		self.assertIn("--revise",command(*Args,Failure=True)["error"])
		self.assertEqual(len(json.loads((self.Root/"state/lean-progress.json").read_bytes())["revisions"]),1)

	def test_suspend_and_restore_without_rebinding(self):
		Args = self.lean_fixture()
		First = command(*Args)["lean"]
		Switch = ["lean",*self.Project,"--claim","sum"]
		Pause = ["--suspend","math","--reason","Need induction","--until","induction lemma"]
		command(*Switch,*Pause)
		command(*Args,Failure=True)
		command(*Args,"--claim","another")
		Info = command("brief",*self.Project)["lean"]
		self.assertEqual(Info["current"]["claim"],"another")
		self.assertEqual(Info["suspended"][0]["until"],"induction lemma")
		command(*Switch,"--resume",Failure=True)
		command(*Switch,"--claim","another",*Pause)
		self.Paper.write_text("changed")
		self.assertEqual(command(*Switch,"--resume")["lean"],First)
		self.assertIn("--revise",command(*Args,Failure=True)["error"])
		File = self.Root/"state/lean-progress.json"
		Record = json.loads(File.read_bytes())
		self.assertEqual(Record["checked"],{})
		Record["current"]["status"] = "checking"
		File.write_text(json.dumps(Record))
		self.assertIn("reconcile",command(*Switch,*Pause,Failure=True)["error"])

	def test_living_sections_and_quarantine(self):
		import shutil
		shutil.copytree(REPO/"desktop/example",self.Root,dirs_exist_ok=True)
		def update(**Patch):
			return command("research",*self.Project,Data=Patch)["research"]
		Start = update(sync="*")
		self.assertEqual(Start,update(sync="*"))
		self.assertEqual(Start["revisit"],[])
		self.assertEqual(Start["main"],["T1","C1"])
		self.assertTrue(Start["gaps"])
		self.assertTrue((self.Root/"state/materials.json").exists())
		Revised = update(symbols=dict(L=dict(name="$L$",meaning="Laplacian")))
		self.assertEqual(len(Revised["revisit"]),1)
		self.assertFalse(update(sync=Revised["revisit"])["revisit"])
		Source = dict(path="proofs/modes.md",status="used",version="v1",locator="line 3",depends=["L1"])
		update(sources=dict(modes=Source),sync="*")
		Alert = update(sources=dict(modes=dict(Source,status="disputed")))
		self.assertEqual(Alert["affected"],["C1","L1","T1"])
		self.assertEqual(len(Alert["revisit"]),2)
		State = self.Root/"state/research.json"
		Saved = State.read_bytes()
		for Bad in [dict(sync="*"),dict(frontier=["unknown"]),dict(base=0,main=[]),dict(topics=dict(t=dict(
			path="../main.md",title="outsider",claims=["T1"]))),dict(sources=dict(modes=None))]:
			command("research",*self.Project,Data=Bad,Failure=True)
		self.assertEqual(Saved,State.read_bytes())
		self.assertNotIn("baseline",command("research",*self.Project,"--show")["research"])

	def git_example(self):
		import shutil
		shutil.copytree(REPO/"desktop/example",self.Root,dirs_exist_ok=True)
		subprocess.run(["git","init","--template=","-q",str(self.Root)],check=True)
		return self.Root/"docs/survey-github.md"

	def test_public_survey_follows_verified_sections(self):
		Page = self.git_example()
		def update(**Patch):
			return command("research",*self.Project,Data=Patch)["research"]
		self.assertEqual(update(sync="*")["github"]["status"],"current")
		First = Page.read_text(encoding="utf8")
		self.assertIn("](../proofs/spectrum.md)",First)
		self.assertIn('name="notation-L"',First)
		self.assertIn('name="source-modes"',First)
		self.assertIn("](../proofs/modes.md)",First)
		self.assertIn('name="question-Q2"',First)
		self.assertNotRegex(First,r"\]\(#(?:claim|topic|ref|sym)-")
		Index = self.Root/"state/research.json"
		Saved,Stamp = Index.read_bytes(),Page.stat().st_mtime_ns
		command("research",*self.Project,"--github")
		self.assertEqual((Saved,Stamp),(Index.read_bytes(),Page.stat().st_mtime_ns))
		Alert = update(symbols={"L":{"name":"$L$","meaning":"symmetric Laplacian"}})
		self.assertEqual(Alert["github"]["status"],"revisit")
		self.assertEqual(Page.read_text(encoding="utf8"),First)
		update(sync=Alert["revisit"])
		self.assertIn("symmetric Laplacian",Page.read_text(encoding="utf8"))
		self.assertEqual(subprocess.check_output(["git","ls-files"],cwd=self.Root),b"")

	def test_no_drive_false_alarm_in_display_math(self):
		Page = self.git_example()
		Paper = self.Root/"docs/living-survey.md"
		Formula = r"f:\mathbb{R} \to X"
		Paper.write_text("# Maps\n\n$$\n"+Formula+"\n$$\n",encoding="utf8")
		Report = command("research",*self.Project,Data={"sync":"*"})["research"]
		self.assertEqual(Report["github"]["status"],"current")
		self.assertIn(Formula,Page.read_text(encoding="utf8"))
		Paper.write_text("# Maps\n\n"+r"See C:\Users\private\original.pdf",encoding="utf8")
		Report = command("research",*self.Project,Data={"sync":"*"})["research"]
		self.assertEqual(Report["github"]["status"],"blocked")

	def test_git_local_only_is_exact_and_respects_bound_files(self):
		self.git_example()
		File = self.Root/".gitignore"
		File.write_bytes(b"# keep\r\n*.tmp\r\n!important.tmp")
		command("brief",*self.Project)
		self.assertEqual(File.read_bytes(),b"# keep\r\n*.tmp\r\n!important.tmp")
		for Name in ("work 1.log","work 2.log","important.tmp","other.lean"):
			(self.Root/Name).write_text("data")
		subprocess.run(["git","add","--","proof.lean"],cwd=self.Root,check=True)
		def hide(*Names,Failure=False):
			return command("research",*self.Project,"--local-only",*Names,Failure=Failure)
		hide("work 1.log")
		First = File.read_bytes()
		self.assertTrue(First.startswith(b"# keep\r\n*.tmp\r\n!important.tmp\r\n"))
		self.assertIn(b"/work 1.log\r\n",First)
		hide("work 1.log")
		for Name in ("proof.lean","proofs/spectrum.md","../outside","*.log","proofs","state/research.json"):
			hide("work 2.log",Name,Failure=True)
		self.assertEqual(File.read_bytes(),First)
		Hidden = subprocess.check_output(["git","check-ignore","--","work 1.log","work 2.log","important.tmp",
			"other.lean",".research-state/job.json","research/work/local/raw.pdf",".lake/packages/x",
			"proofs/spectrum.md"],cwd=self.Root).decode().splitlines()
		self.assertEqual(Hidden,["work 1.log",".research-state/job.json","research/work/local/raw.pdf",".lake/packages/x"])

	def test_protect_handwritten_and_keep_private_links_local(self):
		Page = self.git_example()
		Page.write_text("handwritten")
		def sync():
			return command("research",*self.Project,Data={"sync":"*"})["research"]["github"]
		Info = sync()
		self.assertEqual(Info["status"],"compare")
		Candidate = self.Root/Info["path"]
		Old = Candidate.read_bytes()
		Paper = self.Root/"docs/living-survey.md"
		Original = Paper.read_text(encoding="utf8")
		for Target in ("file:///D:/notes","../../outside","../.research-state/claims.lock","missing.md",
			"https://user:pw@example.org/test"):
			Paper.write_text(Original+"\n[private]("+Target+")",encoding="utf8")
			self.assertEqual(sync()["status"],"blocked",Target)
		Paper.write_text(Original,encoding="utf8")
		with (self.Root/".gitignore").open("a") as F:
			F.write("/proofs/spectrum.md\n")
		self.assertIn("ignored survey target",sync()["reason"])
		self.assertEqual(Candidate.read_bytes(),Old)
		self.assertEqual(Page.read_text(),"handwritten")

	def test_one_link_to_a_registered_issue_question_suggests_a_focus(self):
		Assignment = self.Root/".research-state/assignments.json"
		Assignment.parent.mkdir()
		Rows = []
		for Key in ("Left","Right"):
			Page = "research/results/"+Key+"/question.md"
			(self.Root/Page).parent.mkdir(parents=True)
			(self.Root/Page).write_text(Key)
			Rows.append(dict(id=Key,title=Key,text=Key,kind="question",files=[dict(role="note",path=Page)]))
		(self.Root/"state").mkdir()
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)))
		Url = "https://github.com/example/project/blob/main/research/results/"
		def read(Body, *Extra):
			Ticket = dict(repo="example/project",repository=1,account="test",number=1,title="Q",body=Body,updated="now",reason="")
			Assignment.write_text(json.dumps(dict(schema="mathdesk/assignments-v1",items=[Ticket])))
			return command("brief",*self.Project,*Extra)
		Body = Url+"Right/question.md"
		self.assertEqual(read(Body)["lean"]["desk_now"]["focus"],"Right")
		self.assertEqual(read(Body,"--claim","Left")["lean"]["desk_now"]["focus"],"Left")
		for Other in [Body+" "+Url+"Left/question.md",Body.replace("example/","other/")]:
			self.assertNotIn("suggested",read(Other)["assignments"]["current"])

	def test_intake_across_projects_is_discovery_only(self):
		Other = self.Base/"other"
		Other.mkdir()
		(Other/"README.md").write_text("convexity")
		(self.Root/"README.md").write_text("Laplacian")
		Feed = self.Base/"feed.json"
		Entries = [dict(date="2026-12-15",url="https://example.org/"+Word,title=Word) for Word in ("Laplacian","convexity")]
		Feed.write_text(json.dumps(Entries*2))
		Args = ["intake",*self.Project,"--project",Other,"--feed",Feed]
		Hits = command(*Args)["discovery"]
		self.assertEqual([[L["title"] for L in P["leads"]] for P in Hits],[["Laplacian"],["convexity"]])
		self.assertFalse((self.Root/".research-state").exists())
		self.assertFalse(command(*Args,"--since","2026-12-16")["discovery"][0]["leads"])
		Miss = command(*Args,"--query","not-found","--save")["discovery"][0]
		self.assertFalse(Miss["leads"])
		self.assertEqual(Miss["pending"],0)
		self.assertEqual(Miss["related"],Hits[0]["leads"])
		Exact = command(*Args,"--query","CONVEXITY")["discovery"][0]
		self.assertEqual([L["title"] for L in Exact["leads"]],["convexity"])
		self.assertEqual(Exact["related"],Hits[0]["leads"])
		command(*Args,"--save")
		self.assertFalse(command(*Args,"--save")["discovery"][0]["leads"])
		self.assertEqual(command("brief",*self.Project)["research"]["inbox"],Hits[0]["leads"])
		self.assertFalse((self.Root/"state/claims.json").exists())
		Entries[0]["version"]="v2"
		Feed.write_text(json.dumps(Entries))
		self.assertEqual(len(command(*Args)["discovery"][0]["leads"]),1)
		Feed.write_text("window.DIGEST={};throw Error()")
		command(*Args,Failure=True)

	def test_lean_resume_without_catalogue_or_compiler(self):
		command("record",*self.Project,Data=dict(self.Note,kind="lemma"))
		self.assertEqual(command("brief",*self.Project)["lean"]["inspect_first"],[dict(id="r-1",title="Q1")])
		Args = self.lean_fixture()
		command(*Args)
		Pathname = self.Root/"state/lean-progress.json"
		Data = json.loads(Pathname.read_bytes())
		Data["current"].update(status="checking",run="interrupted")
		Pathname.write_text(json.dumps(Data))
		self.assertEqual(command("brief",*self.Project)["lean"]["current"]["run"],"interrupted")
		self.assertIn("reconcile",command(*Args,"--output",self.Base/"logs",Failure=True)["error"])
		self.assertFalse((self.Base/"logs").exists())

	def test_auxiliary_check_does_not_hide_a_returned_paper(self):
		import hashlib
		Folder = self.Root/".research-state/lean-return"
		Folder.mkdir(parents=True)
		(self.Root/"state").mkdir()
		Rows = [dict(id=K,title=K,kind="lemma",needs=[],text=K,files=[dict(path="proof.lean",role="proof")])
			for K in ("main","paper")]
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)))
		(self.Root/"state/lean-progress.json").write_text(json.dumps(dict(schema="lean-progress/v1",checked={},last="aux")))
		command("research",*self.Project,Data={"main":["main"]})
		Note = dict(claim="paper",reason="count each image",verdict="CHANGES_REQUIRED",packet="a"*12)
		(Folder/"paper.json").write_text(json.dumps(dict(note=Note,statement="paper",
			proofs=[hashlib.sha256(self.Proof.read_bytes()).hexdigest()])))
		def resume(*Args):
			return command("brief",*self.Project,*Args)["lean"]
		View = resume()
		self.assertEqual(View["last_checked_targets"],"aux")
		self.assertEqual(View["desk_now"]["focus"],"paper")
		self.assertEqual(View["review_return"],Note)
		self.assertNotIn("review_return",resume("--claim","main"))
		self.Proof.write_text("edited")
		self.assertNotIn("review_return",resume())
		self.assertEqual(resume()["desk_now"]["focus"],"main")

	def test_brief_caps_a_long_chain_without_hiding_a_distant_gap(self):
		(self.Root/"state").mkdir()
		Rows = [dict(id=str(K),title="case",text="case",kind="lemma",
			needs=[str(K+1)] if K<11 else [],files=[dict(path="proof.lean" if K!=10 else "missing.lean",role="proof")])
			for K in range(12)]
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)))
		View = command("brief",*self.Project,"--claim","0")["lean"]["desk_now"]
		self.assertEqual(View["chain"],dict(total=12,strict=0,external=0,needs_check=12))
		self.assertEqual(View["inspect"],"10")
		self.assertEqual(View["closure"]["10"]["other"][0]["path"],"missing.lean")
		self.assertEqual((len(View["closure"]),View["omitted"]),(9,3))
		self.assertEqual(View["closure"]["0"]["unbound"],1)

	def test_brief_checks_only_relevant_versions_and_finds_a_broken_grandparent(self):
		import hashlib
		(self.Root/"state").mkdir()
		Rows = []
		for Key,Needs in [("source",[]),("middle",["source"]),("result",["middle"]),("other",[])]:
			File = self.Root/(Key+".md")
			File.write_text(Key)
			Rows.append(dict(id=Key,title=Key,kind="lemma",text="statement",needs=Needs,files=[
				dict(path=File.name,role="proof",sha256=hashlib.sha256(File.read_bytes()).hexdigest())]))
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)))
		(self.Root/"state/lean-progress.json").write_text(json.dumps(dict(schema="lean-progress/v1",checked={},last="result")))
		(self.Root/"other.md").unlink()
		def current(*Args):
			return command("brief",*self.Project,*Args)["lean"]["desk_now"]
		Before = current()
		self.assertEqual(list(Before["closure"]),["result","middle","source"])
		self.assertEqual(Before["chain"]["total"],3)
		self.assertNotIn("other",Before["closure"])
		self.assertEqual(Before["closure"]["middle"]["same"],1)
		self.assertEqual(current("--claim","other")["closure"]["other"]["other"][0]["state"],"unavailable")
		(self.Root/"source.md").write_text("modified")
		Changed = current()
		self.assertEqual(Changed["inspect"],"source")
		self.assertEqual(Changed["closure"]["source"]["other"],[dict(path="source.md",role="proof",state="changed")])
		self.assertEqual(Changed["closure"]["result"]["code"],"stale")
		self.assertEqual(Changed["closure"]["result"]["same"],1)
		(self.Root/"source.md").write_text("source")
		self.assertEqual(current(),Before)
		command("brief",*self.Project,"--claim","absent",Failure=True)
		self.assertFalse((self.Root/".research-state").exists())

	def test_lean_triage_uses_direct_premises_not_file_counts(self):
		(self.Root/"state").mkdir()
		Rows = [dict(id=str(I),title=str(I),kind="lemma",needs=["4"] if I<3 else []) for I in range(5)]
		Rows.append(dict(id="Q",title="question",kind="question"))
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)))
		Seen = command("brief",*self.Project)["lean"]["inspect_first"]
		self.assertEqual(len(Seen),3)
		self.assertEqual(Seen[0],dict(id="4",title="4",used_by=3))
		self.assertFalse((self.Root/"state/lean-progress.json").exists())

	@unittest.skipUnless(os.environ.get("LEAN_VERIFY_REAL_LEAN"),"requires actual local Lean")
	def test_exact_lean_feedback_before_next_result(self):
		Args = [*self.lean_fixture(),"--output",self.Base/"evidence","--direct",
			"--lean",os.environ["LEAN_VERIFY_REAL_LEAN"],"--lake",os.environ.get("LEAN_VERIFY_REAL_LAKE","lake")]
		Source = self.Root/"Main.lean"
		Source.write_text("theorem Generic.result (n : Nat) : n = n := rfl\n")
		Bad = command(*Args,Failure=True)["lean"]
		self.assertEqual(Bad["status"],"incomplete")
		Failure = json.loads(Path(Bad["log"]).read_bytes())
		self.assertIn("lean-progress/v1 verify 0 1",Path(Bad["diagnostics"]).read_text(encoding="utf8"))
		self.assertEqual(Failure["targets"][0]["machine"]["status"],"passed")
		self.assertFalse(Failure["targets"][0]["exact_root_passed"])
		self.assertIn("pending",command(*Args,"--claim","second",Failure=True)["error"])
		Source.write_text("theorem Generic.result (n : Nat) : 0 + n = n := Nat.zero_add n\n")
		Good = command(*Args)["lean"]
		self.assertEqual(Good["status"],"checked_targets")
		self.assertNotEqual(Bad["run"],Good["run"])
		self.assertTrue(Path(Bad["log"]).exists())
		Request = json.loads(Path(Good["handoff"]["request"]).read_bytes())
		self.assertEqual(Request["phase"],"author")
		self.assertEqual(Request["run"],Good["run"])
		self.assertEqual(Request["target_list_sha256"],Good["target_list_sha256"])
		self.assertEqual(command("brief",*self.Project)["lean"]["delivery"]["state"],"register")
		self.assertNotIn("current",command("brief",*self.Project)["lean"])
		self.assertEqual(command(*self.lean_fixture(),"--claim","second")["lean"]["status"],"planned")

	def review(self, **Request):
		return command("review",*self.Project,Data=Request)["review"]

	def test_batch_review_is_opt_in_and_retryable(self):
		self.assertNotIn("review",command("brief",*self.Project))
		Batch = self.Root/"state/review-batch.json"
		self.assertFalse(Batch.exists())
		Batch.parent.mkdir()
		for Name in ("old","second","check","revised","gap","duplicate","why"):
			(self.Root/(Name+".md")).write_text("# "+Name)
		Claims = Batch.parent/"claims.json"
		Claims.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[
			dict(id="A",title="statement",kind="lemma",files=[dict(path="old.md",role="note")])])))
		Original = Claims.read_bytes()
		Items = [dict(id="one",claim="A"),dict(id="two",source="second.md")]
		self.assertEqual(self.review(items=Items)["current"],Items[0])
		command("review",*self.Project,Data=dict(id="two",audit="duplicate.md"),Failure=True)
		self.review(id="one",audit="check.md")
		self.assertEqual(self.review(items=Items)["audited"],1)
		Paper = self.review(id="one",paper="revised.md")
		self.assertEqual(Paper["rewritten"],1)
		self.assertEqual(command("brief",*self.Project)["review"],Paper)
		Save = dict(id="one",decision="blocked",report="gap.md")
		Second = self.review(**Save)
		self.assertEqual(Second["current"],Items[1])
		Stamp = Batch.stat().st_mtime_ns
		self.assertEqual(self.review(**Save),Second)
		self.assertEqual(Stamp,Batch.stat().st_mtime_ns)
		Links = json.loads((Batch.parent/"materials.json").read_bytes())["items"]
		self.assertEqual([M["path"] for M in Links],["check.md","revised.md","gap.md"])
		Last = self.review(id="two",audit="duplicate.md",report="why.md",decision="archive")
		self.assertIsNone(Last["current"])
		self.assertEqual((Last["archived"],Last["revisit"],Last["author_covered"]),(1,["one"],0))
		Again = self.review(id="one",reopen=True)
		self.assertEqual(Again["current"]["paper"],"revised.md")
		self.assertNotIn("report",Again["current"])
		self.assertEqual(json.loads(Batch.read_bytes())["previous"][0]["report"],"gap.md")
		self.assertEqual(Claims.read_bytes(),Original)

	def test_prerequisite_returns_to_current_revision(self):
		for Name in ("a","b","audit","paper","audit2","gap"):
			(self.Root/(Name+".md")).write_text("# "+Name)
		self.review(items=[dict(id=K,source=K+".md") for K in ("a","b")])
		self.review(id="a",audit="audit.md",paper="paper.md")
		for _ in range(2):
			self.assertEqual(self.review(id="a",prerequisite="b")["return_to"],["a"])
		for Key in ("a","unknown"):
			command("review",*self.Project,Data=dict(id="b",prerequisite=Key),Failure=True)
		Result = self.review(id="b",audit="audit2.md",decision="blocked",report="gap.md")
		self.assertEqual(Result["current"]["paper"],"paper.md")
		self.assertEqual(Result["blocked"],1)
		self.assertEqual(self.review(id="a",prerequisite="b")["current"]["audit"],"audit2.md")

	def test_unblocked_paper_can_precede_unread_but_not_interrupt(self):
		for Name in ("a","b","audit","gap","audit2"):
			(self.Root/(Name+".md")).write_text("# "+Name)
		self.review(items=[dict(id=K,source=K+".md") for K in ("a","b")])
		self.review(id="a",audit="audit.md",decision="blocked",report="gap.md")
		self.assertEqual(self.review(id="a",reopen=True)["current"]["id"],"a")
		self.assertEqual(self.review(id="a",decision="blocked",report="gap.md")["current"]["id"],"b")
		self.review(id="b",audit="audit2.md")
		command("review",*self.Project,Data=dict(id="a",reopen=True),Failure=True)
		self.assertEqual(command("brief",*self.Project)["review"]["current"]["id"],"b")

	def test_bad_batch_never_shadows_a_host_or_fakes_coverage(self):
		Batch = self.Root/"state/review-batch.json"
		Batch.parent.mkdir()
		Queue = Batch.parent/"lean-queue.json"
		Queue.write_text("{}")
		Items = [dict(id="a",source="old.md")]
		for Name in ("old","audit","paper","report"):
			(self.Root/(Name+".md")).write_text("# "+Name)
		command("review",*self.Project,Data=dict(items=Items),Failure=True)
		self.assertFalse(Batch.exists())
		Queue.unlink()
		command("review",*self.Project,Data=dict(items=Items*2),Failure=True)
		self.review(items=Items)
		Before = Batch.read_bytes()
		for Update in [dict(paper="paper.md"),dict(audit="proof.lean"),dict(audit="../x.md"),
				dict(audit="old.md"),dict(audit="audit.md",lean="strict"),
				dict(audit="audit.md",paper="paper.md",decision="archive",report="report.md"),
				dict(audit="audit.md",paper="paper.md",decision="covered",report="report.md")]:
			command("review",*self.Project,Data=dict(id="a",**Update),Failure=True)
		self.assertEqual(Batch.read_bytes(),Before)
		Batch.write_text("{")
		self.assertTrue(command("brief",*self.Project)["warnings"])
		command("review",*self.Project,Data=dict(items=Items),Failure=True)
		self.assertEqual(Batch.read_text(),"{")

	@unittest.skipUnless(os.environ.get("LEAN_VERIFY_REAL_LEAN"),"requires actual local Lean")
	def test_review_requires_the_checked_bound_paper(self):
		Args = self.lean_fixture()
		self.Paper.write_text("# Zero on the left\n\nFor each natural n, 0 + n = n by induction on n.")
		for Name in ("old","audit","scope"):
			(self.Root/(Name+".md")).write_text("# "+Name)
		self.review(items=[dict(id="a",source="old.md")])
		(self.Root/"Main.lean").write_text("theorem Generic.result (n : Nat) : 0 + n = n := Nat.zero_add n\n")
		Claims = self.Root/"state/claims.json"
		Claims.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[
			dict(id="sum",kind="lemma",title="Zero on the left",text="For all natural n, 0+n=n.",
				files=[dict(path="result.md",role="proof",locator="L3"),dict(path="Main.lean",role="lean")])])))
		subprocess.run([*PYTHON,str(CLI.with_name("result_record.py")),str(self.Root),"--bind","sum"],check=True)
		self.review(id="a",audit="audit.md",paper="result.md",registered="sum")
		Update = dict(id="a",report="scope.md",decision="covered")
		command("review",*self.Project,Data=Update,Failure=True)
		command(*Args,"--output",self.Base/"check","--direct","--lean",os.environ["LEAN_VERIFY_REAL_LEAN"],
			"--lake",os.environ.get("LEAN_VERIFY_REAL_LAKE","lake"))
		Info = json.loads(subprocess.check_output([*PYTHON,str(CLI.with_name("result_record.py")),str(self.Root),"--evidence","sum"]))["sum"]
		self.assertEqual(Info["tier"],"unreviewed")
		self.assertTrue(Info["appendix"]["local"])
		self.assertEqual(Info["appendix"]["runs"][0]["title"],"Generic.result")
		Saved = self.Paper.read_bytes()
		self.Paper.write_text("different claim")
		command("review",*self.Project,Data=Update,Failure=True)
		self.Paper.write_bytes(Saved)
		Done = self.review(**Update)
		self.assertEqual((Done["author_covered"],Done["pending"]),(1,0))
		self.assertNotIn("formal",json.loads(Claims.read_bytes())["claims"][0])

	def test_two_writers(self):
		Processes = []
		for Id in ("a", "b"):
			PathIn = self.Base / (Id + ".json")
			PathIn.write_text(json.dumps(dict(self.Note, id=Id)))
			Processes.append(subprocess.Popen([*PYTHON, str(CLI), "record", *self.Project, "--input", PathIn],
				creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdout=subprocess.PIPE, stderr=subprocess.PIPE))
		Replies = [Proc.communicate(timeout=20) for Proc in Processes]
		self.assertEqual(sorted(P.returncode for P in Processes), [0, 1], Replies)
		self.assertEqual(len(command("history", *self.Project)["entries"]), 1)

	def test_scoped_documents_and_no_verdict(self):
		(self.Base / "outside.md").write_text("out")
		for Name in ("../outside.md", str(self.Proof), ".env", "proof.lean:stream", ".git/config.md"):
			self.assertIn("error", command("read", *self.Project, "--path", Name, Failure=True))
		for Bad in [dict(verdict="LEAN_STRICT"), dict(base=False), dict(evidence=["../outside.md"]),
				dict(usage={"input_tokens":-3}), dict(id="../x"), dict(kind="accepted")]:
			self.assertIn("error", command("record", *self.Project, Data=dict(self.Note, **Bad), Failure=True))
		self.assertEqual(command("brief", *self.Project)["revision"], 0)
		self.assertEqual(command("read", *self.Project, "--path", "proof.lean", "--offset", 3)["text"], "draft")

	def test_brief_surfaces_only_recent_unlinked_material(self):
		Root = self.Base/"init"
		Args = ["--project",Root]
		command("init",*Args,"--title","X","--question","A?")
		(Root/"notes").mkdir()
		for Name in ["finite.md","prompt.md","proof.lean"]:
			(Root/"notes"/Name).write_text("text")
		Key = "unlinked_materials"
		self.assertEqual(command("brief",*Args)[Key],["notes/finite.md"])
		self.assertFalse((Root/"state/materials.json").exists())
		Item = dict(path="notes/finite.md",claims=["Q1"],title="有限情形",usage="仅限有限维.",group="笔记")
		command("link",*Args,Data=dict(materials=[Item]))
		self.assertNotIn(Key,command("brief",*Args))
		(Root/"state/materials.json").write_text("incomplete")
		self.assertTrue(command("brief",*Args)["warnings"])

	def test_links_record_and_replay(self):
		Path = self.Root / "state"
		Path.mkdir()
		(Path / "claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",
			claims=[dict(id=K,title=K) for K in ["Q1","T1"]])))
		Reading = Path / "materials.json"
		(self.Root / "sample.csv").write_text("k,n\n1,1\n")
		Item = dict(path="sample.csv",group="实验数据",title="网格取值",usage="仅限有限样本.",claims=["Q1"])
		Request = dict(self.Note, materials=[Item])
		Bad = [dict(claims=["unknown"]),dict(usage=""),dict(group="证明"),
			dict(path="proof.lean"),dict(path="../other"),dict(path="empty.md"),
			dict(path="sub/file.md"),dict(path="prompt.md"),dict(path="absent.pdf")]
		for Name in ["empty.md","sub/.git","sub/file.md","prompt.md"]:
			File = self.Root/Name
			File.parent.mkdir(exist_ok=True)
			File.write_text("" if Name=="empty.md" else "content")
		for Diff in Bad:
			command("record",*self.Project,Data=dict(Request,materials=[Item,Item|Diff]),Failure=True)
			self.assertFalse(Reading.exists())
		self.assertEqual(command("record",*self.Project,Data=Request)["links_added"],1)
		Before = Reading.read_bytes()
		self.assertEqual(command("record",*self.Project,Data=Request)["status"],"replayed")
		command("record",*self.Project,Data=self.Note,Failure=True)
		Second = dict(materials=[dict(path=Item["path"],claims=["T1"])])
		command("record",*self.Project,Data=dict(self.Note,id="stale",**Second),Failure=True)
		command("link",*self.Project,Data=dict(materials=[Item|dict(usage="changed")]),Failure=True)
		self.assertEqual(Reading.read_bytes(),Before)
		for Count in [1,0]:
			self.assertEqual(command("link",*self.Project,Data=Second)["links_added"],Count)
		self.assertEqual(json.loads(Reading.read_bytes())["items"],[Item|dict(claims=["Q1","T1"])])
		History = command("history",*self.Project)
		self.assertEqual(History["revision"],1)
		self.assertEqual(History["entries"][0]["files"],{"proof.lean":"same"})

	def test_catalog_bridge(self):
		sys.path.insert(0, str(MANAGE))
		try:
			import research_library
			research_library.save_card(self.Root, dict(tool_id="test", title="Jacobian", content="A lead"))
			research_library.make_index(self.Root)
		finally:
			sys.path.pop(0)
		Config = self.Base / "projects.json"
		Config.write_text(json.dumps({"A": self.Root.name}), encoding="utf-8")
		Found = command("find", "--catalog", Config, "--query", "Jacobian")
		self.assertEqual(Found["discovery"]["hits"][0]["project"], "A")
		self.assertEqual(Found["verdict"], "leads_only")
		Local = command("reuse", *self.Project, "--query", "Jacobian")
		self.assertEqual(Local["discovery"]["hits"][0]["tool_id"], "test")

	def test_external_identity_without_redispatch(self):
		subprocess.run([*PYTHON, CLI.parent / "research_state.py", "register-external", *self.Project,
			"--job-id", "paper-1", "--provider", "example", "--request-key", "never-display"],
			capture_output=True, check=True)
		self.assertEqual(command("brief", *self.Project)["job_ids"], ["paper-1"])
		Reply = command("job", *self.Project, "--id", "paper-1")
		self.assertFalse(Reply["dispatched"])
		self.assertEqual(Reply["job"]["state"], "UNKNOWN")
		self.assertNotIn("never-display", str(Reply))

	def test_portable_board(self):
		Attack = "</script><script>alert('test')</script>"
		(self.Root / "research_hints.md").write_text("project-controlled guide", encoding="utf-8")
		command("record", *self.Project, Data=dict(self.Note, finding=Attack))
		Out = self.Base / "offline.html"
		command("board", *self.Project, "--out", Out)
		Html = Out.read_text(encoding="utf-8")
		self.assertNotIn(Attack, Html)
		self.assertIn("\\u003c/script>", Html)
		self.assertNotIn(str(self.Root), Html)
		self.assertNotIn("project-controlled guide", Html)
		self.assertIn(command("hint", "correct")["title"], Html)
		self.assertIn("https://github.com/xsoc1/math-frontier-digest", Html)
		command("board", *self.Project, "--out", Out, Failure=True)
		command("board", *self.Project, "--out", self.Root / "bad.html", Failure=True)

	def test_board_and_binding_use_same_bytes(self):
		from unittest import mock
		sys.path.insert(0, str(CLI.parent))
		try:
			import math_board
		finally:
			sys.path.pop(0)
		command("record", *self.Project, Data=self.Note)
		Original = math_board.harness.brief
		def edit_after_brief(*Args):
			Data = Original(*Args)
			self.Proof.write_text("-- late change", encoding="utf-8")
			return Data
		with mock.patch.object(math_board.harness, "brief", side_effect=edit_after_brief):
			Data = math_board.snapshot(self.Root)
		self.assertEqual(Data["entries"][0]["files"]["proof.lean"], "same")
		self.assertEqual(Data["documents"]["proof.lean"]["text"], "-- draft")

	def test_reject_linked_material(self):
		Outside = self.Base / "other.md"
		Outside.write_text("no")
		try:
			(self.Root / "link.md").symlink_to(Outside)
		except OSError:
			if(os.name != "nt"):
				raise
			Folder = self.Base / "folder"
			Folder.mkdir()
			Outside.rename(Folder / Outside.name)
			Run = subprocess.run(["cmd", "/d", "/c", "mklink", "/j", str(self.Root / "link"), str(Folder)],
				capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
			self.assertEqual(Run.returncode, 0)
			PathName = "link/other.md"
		else:
			PathName = "link.md"
		command("read", *self.Project, "--path", PathName, Failure=True)

	@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional mcp SDK")
	def test_stdio(self):
		from mcp import ClientSession, StdioServerParameters
		from mcp.client.stdio import stdio_client

		async def exercise(Writable):
			Server = StdioServerParameters(command=sys.executable, args=["-B", "-X", "utf8", str(CLI),
				"mcp", "--project", str(self.Root)] + (["--allow-record"] if Writable else []))
			async with stdio_client(Server) as Streams, ClientSession(*Streams) as Session:
				await Session.initialize()
				Names = {Tool.name for Tool in (await Session.list_tools()).tools}
				self.assertEqual(Names, {"math_brief", "math_history", "math_read", "math_job"} | ({"math_record"} if Writable else set()))
				self.assertTrue((await Session.call_tool("math_read", {"path":"../other.md"})).isError)
				if(Writable):
					Reply = await Session.call_tool("math_record", self.Note)
					self.assertFalse(Reply.isError, Reply)
					self.assertEqual(Reply.structuredContent["status"], "recorded")
				Resume = await Session.call_tool("math_brief", {})
				self.assertEqual(Resume.structuredContent["entries"][0]["note"], self.Note)

				Selected = await Session.call_tool("math_brief", {"claim":"paper"})
				self.assertEqual(Selected.structuredContent["lean"]["desk_now"]["focus"],"paper")
				self.assertNotIn("review_return",Selected.structuredContent)

		(self.Root/"state").mkdir()
		Row = dict(id="paper",title="Paper",kind="lemma",text="test",
			files=[dict(path="proof.lean",role="proof")],needs=[])
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[Row])))
		asyncio.run(exercise(True))
		asyncio.run(exercise(False))
		self.assertEqual(command("history", *self.Project)["entries"][0]["note"], self.Note)


if(__name__ == "__main__"):
	unittest.main()
