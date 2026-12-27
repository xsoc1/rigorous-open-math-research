"""Portable review end-to-end, using synthetic reports, local Git, no external account."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
WORKFLOW = DESK.parent/"plugins/math-research-workflow/scripts"
sys.path[:0] = [str(Path(__file__).resolve().parents[2]/"core"),str(DESK/"core"),str(WORKFLOW)]
import agent_review as wire
import collab
import pr_review as gh
import desk


class PortableReview(unittest.TestCase):
	def setUp(self):
		Tmp = tempfile.TemporaryDirectory()
		self.addCleanup(Tmp.cleanup)
		self.Dir = Path(Tmp.name)
		self.Root = self.Dir/"work"
		shutil.copytree(DESK/"example",self.Root)
		self.Index = self.Root/"state/claims.json"
		D = wire.claims(self.Root)
		for Row in D["claims"]:
			Row["author_ids"] = ["writer"]
		self.Index.write_bytes(wire.state.json_bytes(D))
		self.Before = self.Index.read_bytes()
		self.prepare()

	def op(self, Op, **Fields):
		return desk.dispatch(dict(root=str(self.Root),op="review-"+Op,**Fields),self.Dir/"cache")

	def prepare(self, Goal="research", Pr=None):
		self.Task = self.op("preview",selected=["T1"],goal=Goal,pr=Pr)
		self.R = dict(packet_sha256=self.Task["packet"],checked_paths=self.Task["inputs"],verdict="APPROVED",
			claim_results=[dict(id="T1",verdict="APPROVED",reason="diagonalization",citations=[])],findings=[],limitations=[])

	def raw(self):
		return json.dumps(self.R)

	def witness(self, Name="reader"):
		return dict(reviewer=Name,attested=True,reference="record:42",packet_sha256=self.Task["packet"],
			report_sha256=wire.state.digest(self.raw().encode()))

	def check(self, Name="reader"):
		return self.op("import",**self.Task,raw=self.raw(),witness=self.witness(Name) if Name else None)

	def test_mistyped_packet_is_not_repaired_or_accepted(self):
		self.R["packet_sha256"] += self.Task["packet"][:31]
		with self.assertRaisesRegex(ValueError,"64"):
			self.check()
		self.R["packet_sha256"] = "1"*64
		with self.assertRaisesRegex(ValueError,"版本不符"):
			self.check()

	def test_packet_cli_and_advisory(self):
		Zip = self.Dir/"review.zip"
		self.op("export",**self.Task,output=str(Zip))
		with self.assertRaises(FileExistsError):
			self.op("export",**self.Task,output=str(Zip))
		P,Files = wire.unpack(Zip.read_bytes())
		self.assertEqual(P["claims"][0]["id"],"L1")
		self.assertEqual(P["selected"],["T1"])
		self.assertEqual(set(Files),{"proofs/proofs/modes.md","proofs/proofs/spectrum.md"})
		self.assertIn(self.Task["packet"],self.op("prompt",**self.Task))
		self.assertEqual(wire.prompt(P,dict(reversed(list(Files.items())))),self.op("prompt",**self.Task))
		Pathname = self.Dir/"report.json"
		Run = subprocess.run([sys.executable,"-B",str(WORKFLOW/"agent_review.py"),"receive","--packet",str(Zip),
			"--out",str(Pathname)],input=self.raw().encode(),capture_output=True)
		self.assertEqual(Run.returncode,0,Run.stderr)
		self.assertEqual(Pathname.read_text(),self.raw())
		self.R["trust"] = "APPROVED"
		self.R["attested"] = True
		self.assertEqual(self.check(None)["action"],"COMMENT")
		with self.assertRaisesRegex(ValueError,"自审"):
			self.check("External:Writer")
		self.assertEqual(self.check()["action"],"APPROVE")
		self.check()
		self.assertEqual(self.op("list")[0]["count"],1)
		self.assertEqual(self.Index.read_bytes(),self.Before)

	def test_witness_and_binding(self):
		Data = wire.claims(self.Root)
		Lemma = next(R for R in Data["claims"] if R["id"]=="L1")
		(self.Root/"verification.md").write_text("核验状态：自查\n核验范围：引理\nLean 编译：无源码",encoding="utf8")
		Lemma["files"][0]["locator"] = "L1"
		Lemma["files"].append(dict(role="note",path="verification.md",locator="核验说明"))
		self.Before = wire.state.json_bytes(Data)
		self.Index.write_bytes(self.Before)
		self.prepare()
		task = self.op("preview",selected=["L1"],goal="research")
		self.Task = task
		self.R.update(packet_sha256=task["packet"],checked_paths=task["inputs"])
		self.R["claim_results"][0]["id"] = "L1"
		Result = self.check()
		Doc = self.Root/"opinion.json"
		self.op("natural",**task,reportId=Result["reportId"],claim="L1",witness=self.witness(),output=str(Doc))
		self.assertEqual(self.Index.read_bytes(),self.Before)
		Data = wire.claims(self.Root)
		R = next(R for R in Data["claims"] if R["id"]=="L1")
		R["files"].append(dict(path="opinion.json",role="review",locator="reason"))
		for F in R["files"]:
			F["sha256"] = wire.state.file_hash(self.Root/F["path"])
		wire.results.bind(R,{"L1":R})
		Info = wire.results.evidence(self.Root,Data,"L1")["L1"]
		self.assertEqual((Info["tier"],Info["code"]),("natural","reported"))
		self.assertEqual(Info["verification"]["scope"],"引理")
		Opinion = json.loads(Doc.read_bytes())
		Opinion["attestation"]["packet_sha256"] = "d"*64
		Doc.write_bytes(wire.state.json_bytes(Opinion))
		R.pop("binding")
		R["files"][-1]["sha256"] = wire.state.file_hash(Doc)
		wire.results.bind(R,{"L1":R})
		self.assertEqual(wire.results.evidence(self.Root,Data,"L1")["L1"]["tier"],"unreviewed")

	def test_new_opinion_does_not_follow_a_changed_premise_before_binding(self):
		Data = wire.claims(self.Root)
		Row = next(R for R in Data["claims"] if R["id"]=="L1")
		Row["files"][0]["locator"] = "L1"
		for Key in ("First","Other"):
			Source = self.Root/(Key+".md")
			Source.write_text(Key,encoding="utf8")
			Parent = dict(id=Key,title=Key,text=Key,kind="lemma",needs=[],author_ids=["writer"],
				files=[dict(role="proof",path=Source.name,locator="L1",sha256=wire.state.file_hash(Source))])
			wire.results.bind(Parent,{})
			Data["claims"].append(Parent)
		Row["needs"] = ["First"]
		self.Index.write_bytes(wire.state.json_bytes(Data))
		self.Task = self.op("preview",selected=["L1"],goal="research")
		self.R.update(packet_sha256=self.Task["packet"],checked_paths=self.Task["inputs"])
		self.R["claim_results"][0]["id"] = "L1"
		Report = self.check()["natural"]["L1"]
		Output = self.Root/"opinion.json"
		Output.write_bytes(wire.state.json_bytes(Report))
		Row["files"].append(dict(path=Output.name,role="review",locator="reason"))
		for F in Row["files"]:
			F["sha256"] = wire.state.file_hash(self.Root/F["path"])
		for Key,Tier in (("First","natural"),("Other","unreviewed")):
			Row["needs"] = [Key]
			Row.pop("binding",None)
			wire.results.bind(Row,{R["id"]:R for R in Data["claims"]})
			self.assertEqual(wire.results.evidence(self.Root,Data,"L1")["L1"]["tier"],Tier)

	def test_stale_parent_and_history(self):
		self.check()
		(self.Root/"proofs/modes.md").write_text("revision")
		with self.assertRaisesRegex(ValueError,"变化"):
			self.check()
		H = self.op("history",packet=self.Task["packet"])
		self.assertFalse(H["current"])
		self.assertEqual(H["raw"],self.raw())

	def test_live_history_retains_report_and_detects_attachment_or_premise_changes(self):
		First = self.check()
		self.R["claim_results"][0]["reason"] = "second review"
		self.check()
		H = self.op("refresh",packet=self.Task["packet"],reportId=First["reportId"])
		self.assertEqual(H["rows"][0]["count"],2)
		self.assertNotIn("versions",H["rows"][0])
		self.assertTrue(H["past"]["current"])
		self.assertEqual(json.loads(H["past"]["raw"])["claim_results"][0]["reason"],"diagonalization")
		Missing = self.op("refresh",packet=self.Task["packet"],reportId="0"*64)
		self.assertIn("error",Missing)
		self.assertNotIn("past",Missing)
		Data = wire.claims(self.Root)
		T = next(R for R in Data["claims"] if R["id"]=="T1")
		(self.Root/"note.txt").write_text("new data")
		T["files"].append(dict(role="data",path="note.txt"))
		self.Index.write_bytes(wire.state.json_bytes(Data))
		Past = self.op("refresh",packet=self.Task["packet"])["past"]
		self.assertFalse(Past["current"])
		self.assertIn("附件"," ".join(Past["changes"]))
		T["files"].pop()
		(self.Root/"proofs/modes.md").write_text("new lemma")
		self.Index.write_bytes(wire.state.json_bytes(Data))
		Past = self.op("refresh",packet=self.Task["packet"])["past"]
		self.assertFalse(Past["current"])
		self.assertIn("前提"," ".join(Past["changes"]))

	def test_current_return_is_local_versioned_and_not_a_grade(self):
		self.R.update(verdict="INCOMPLETE",limitations=["missing boundary case"])
		self.R["claim_results"][0].update(verdict="INCOMPLETE",reason="zero rows")
		self.check(None)
		def note():
			return wire.current_return(self.Root,"T1",self.Dir/"cache")
		self.assertIn("zero rows",note()["reason"])
		self.assertIn("missing boundary case",note()["reason"])
		self.assertEqual(note()["limitations"],["missing boundary case"])
		self.assertIsNone(wire.current_return(self.Root,"L1",self.Dir/"cache"))
		self.assertIsNone(wire.current_return(self.Root,"T1",self.Dir/"other"))
		Proof = self.Root/"proofs/modes.md"
		Original = Proof.read_bytes()
		Proof.write_text("different version")
		self.assertIsNone(note())
		Proof.write_bytes(Original)
		self.R.update(verdict="APPROVED",limitations=[])
		self.R["claim_results"][0].update(verdict="APPROVED",reason="now covered")
		self.check(None)
		self.assertIsNone(note())
		self.assertEqual(self.Index.read_bytes(),self.Before)

	def test_long_summary_preserves_a_complete_coverage_finding(self):
		Issue = "Proof L29: prove the count for each fixed image, not just the total."
		self.R.update(verdict="CHANGES_REQUIRED",findings=[Issue])
		self.R["claim_results"] = [dict(id="coverage",verdict="CHANGES_REQUIRED",reason="matches the source; "*29)]
		Note = wire.return_note(self.R,"T1")
		self.assertIn(Issue,Note["reason"])
		self.assertLessEqual(len(Note["reason"]),520)
		self.assertEqual(Note["reasons"][0]["reason"],self.R["claim_results"][0]["reason"])

	def test_original_line_requires_a_unique_matching_version(self):
		Path = "research/results/A/verification/Foo.lean"
		File = dict(role="lean",path=Path,sha256="a"*64)
		Here = "review/draft/Foo.lean"
		Problem = "Counterexample: " + "somewhere "*100
		Issue = dict(path=Here,line=69,required_change="Limit the claim.",problem=Problem)
		self.R.update(verdict="CHANGES_REQUIRED",findings=[Issue])
		self.R["claim_results"] = [dict(id="premises:aux",verdict="CHANGES_REQUIRED",reason="Review the source. "*80)]
		def project(Files):
			return wire.return_note(self.R,"T1",Files=Files,Inputs={Here:File},Stage="review/draft")
		Note = project([File])
		self.assertIn("Foo.lean:69",Note["reason"])
		self.assertEqual(Note["reasons"],[dict(claim="premises:aux",reason=self.R["claim_results"][0]["reason"])])
		self.assertLessEqual(len(Note["reason"]),520)
		self.assertEqual(Note["findings"][0]["problem"],Problem)
		self.assertEqual(Note["findings"][0]["location"],dict(path=Path,line=69,digest=File["sha256"]))
		for Files in ([dict(File,sha256="b"*64)],[File,dict(File,path="other/verification/Foo.lean")]):
			self.assertNotIn("location",project(Files)["findings"][0])
		for Name,Line in [(Here,True),(Here,-1),("../Foo.lean",69),("review/draft/missing",69)]:
			Issue.update(path=Name,line=Line)
			self.assertNotIn("location",project([File])["findings"][0])
		Issue.update(path=Here,line=5,locator="L69")
		self.assertNotIn("location",project([File])["findings"][0])
		import review_handoff
		moved = review_handoff.current_note(Note,dict(files=[dict(File,sha256="b"*64)]))
		self.assertNotIn("location",moved["findings"][0])
		self.assertEqual(moved["findings"][0]["problem"],Problem)

	def test_lean_finding_precedes_generic_review_limits(self):
		Issue = dict(claim_id="coverage",path="appendix.md",locator="L5",reason="Include the missing hypothesis.")
		self.R.update(verdict="CHANGES_REQUIRED",findings=[Issue],limitations=["Limited to frozen inputs."*30])
		self.R["claim_results"] = [dict(id="coverage",verdict="CHANGES_REQUIRED",reason="See source.")]
		Note = wire.return_note(self.R,"T1")
		self.assertIn("appendix.md L5",Note["reason"])
		self.assertIn(Issue["reason"],Note["reason"])
		self.assertLessEqual(len(Note["reason"]),520)
		# Some independent reviewers return the requested change separately.
		Issue.pop("reason")
		Issue.update(problem="Scope too broad. "*40,required_change="Use the finite encoding.")
		Updated = wire.return_note(self.R,"T1")["reason"]
		self.assertTrue(Updated.startswith("appendix.md L5"))
		self.assertIn(Issue["required_change"],Updated)
		self.assertIn("Scope too broad",Updated)
		self.assertLessEqual(len(Updated),520)
		# The public review interchange format still requires plain string findings.
		self.R["claim_results"][0]["id"] = "T1"
		with self.assertRaisesRegex(ValueError,"findings"):
			self.check(None)

	def test_link_only_reference_is_advisory_and_outside_the_packet(self):
		Ref = dict(title="Flow",locator="L5",version="v1",status="used",impact="bound",
			claims=["L1"],depends=["L1"],url="https://example.org/flow")
		Book = self.Root/"state/research.json"
		Data = json.loads(Book.read_bytes())
		Data["sources"]["flow"] = Ref
		Book.write_bytes(wire.state.json_bytes(Data))
		self.prepare()
		self.assertEqual(self.Task["linkOnly"],{"flow":"Flow · v1"})
		Zip = self.Dir/"pending.zip"
		self.op("export",**self.Task,output=str(Zip))
		P,_ = wire.unpack(Zip.read_bytes())
		self.assertNotIn("linkOnly",P)
		self.assertEqual(wire.identity(P),self.Task["packet"])
		Ref["path"] = "sources/flow.md"
		Book.write_bytes(wire.state.json_bytes(Data))
		with self.assertRaises((FileNotFoundError,ValueError)):
			self.prepare()
		File = self.Root/Ref["path"]
		File.parent.mkdir(exist_ok=True)
		File.write_text("source")
		self.prepare()
		self.assertEqual(self.Task["linkOnly"],{})
		self.assertIn(Ref["path"],self.Task["inputs"])

	def test_reject_incomplete_or_mixed_approval(self):
		for Edit in (dict(checked_paths=[]),dict(packet_sha256="other"),dict(claim_results=[]),
			dict(limitations=["unread source"]),dict(findings=["gap"])):
			self.prepare()
			self.R.update(Edit)
			with self.assertRaises(ValueError):
				self.check()
		self.prepare()
		self.R.update(verdict="CHANGES_REQUIRED",findings=["spectrum.md: wrong index"])
		self.R["claim_results"][0]["verdict"] = "CHANGES_REQUIRED"
		self.assertEqual(self.check()["action"],"REQUEST_CHANGES")
		self.R.update(verdict="INCOMPLETE",limitations=["missing source"],findings=[])
		self.R["claim_results"][0]["verdict"] = "INCOMPLETE"
		self.assertEqual(self.check()["action"],"COMMENT")

	def test_incomplete_formal_and_unknown_authors(self):
		for Goal in ["strict","formal"]:
			self.prepare(Goal)
			D = self.check()
			self.assertEqual(D["action"],"COMMENT")
			self.assertIn("Lean",str(D["blocks"]))
		self.Index.write_bytes((DESK/"example/state/claims.json").read_bytes())
		self.prepare()
		with self.assertRaisesRegex(ValueError,"作者"):
			self.check()

	def test_partial_and_relative_are_not_strict(self):
		for Goal,Code,Action in (("formal","partial","COMMENT"),("formal","external","APPROVE"),
				("strict","external","COMMENT"),("strict","strict","APPROVE")):
			self.prepare(Goal)
			E = dict(code=Code,tierLabel=Code,tier="lean" if Code!="partial" else "unreviewed",
				issues=[],appendix=dict(missing=[]),assumptions=["source"] if Code=="external" else [])
			with patch.object(wire.results,"evidence",return_value={"T1":E}):
				self.assertEqual(self.check()["action"],Action)

	def test_frozen_formal_readback_keeps_isolation_and_verified_identity(self):
		sys.path.insert(0,str(DESK.parent/"plugins/manage-math-research-program/skills/manage-math-research-program/scripts"))
		import research_review as manage
		(self.Root/"type.txt").write_text("theorem test : True")
		Task = manage.create_packet(self.Root,dict(kind="formal-readback",author_ids=["author-context"],
			claims=[dict(id="T",declaration="test")],inputs=[dict(path="type.txt",role="formal-statement")]))
		Source = self.Root/Task["packet"]
		P,Files = wire.frozen(Source)
		P,Files = wire.unpack(wire.archive(P,Files))
		self.assertEqual(wire.identity(P),Task["packet_sha256"])
		self.assertNotIn("author-context",wire.prompt(P,Files))
		self.assertEqual(set(Files),{"inputs/type.txt"})
		self.R.update(packet_sha256=wire.identity(P),checked_paths=["type.txt"])
		self.R["claim_results"][0]["id"] = "T"
		with self.assertRaisesRegex(ValueError,"盲读"):
			wire.report_for(P,self.raw().encode())
		self.R.update(readback="True holds.")
		self.assertEqual(wire.report_for(P,self.raw().encode())["readback"],"True holds.")
		(Source.parent/"inputs/type.txt").write_text("changed")
		with self.assertRaisesRegex(ValueError,"变更"):
			wire.frozen(Source)

	def test_frozen_quantified_packet_keeps_the_scope_checks_in_both_transports(self):
		Tools = DESK.parent/"plugins/manage-math-research-program/skills/manage-math-research-program/scripts"
		with patch.object(sys,"path",[str(Tools),*sys.path]):
			import research_review as manage
		(self.Root/"shape.json").write_text("[]")
		Claim = dict(id="T",declaration="test",scope=["∧",["→",["∃",0,1],2],["∀",0,3]])
		Task = manage.create_packet(self.Root,dict(kind="formal-readback",author_ids=["author-context"],
			claims=[Claim],inputs=[dict(path="shape.json",role="formal-statement")]))
		P,Files = wire.frozen(self.Root/Task["packet"])
		P,Files = wire.unpack(wire.archive(P,Files))
		Prompt = wire.prompt(P,Files)
		self.assertIn("scope_roles",Prompt)
		self.assertNotIn("author-context",Prompt)
		self.R.update(packet_sha256=wire.identity(P),checked_paths=["shape.json"],readback="One conditional and one universal conclusion.")
		self.R["claim_results"][0].update(id="T",scope_roles=dict(exists=["Q1"],premises=[]))
		with self.assertRaisesRegex(ValueError,"quantifier scope mismatch"):
			wire.report_for(P,self.raw().encode())
		self.R["claim_results"][0]["scope_roles"]["premises"] = ["Q1"]
		Saved = wire.report_for(P,self.raw().encode())
		self.assertEqual(Saved["claim_results"][0]["scope_roles"],dict(exists=["Q1"],premises=["Q1"]))
		manage.check_report(manage.read_json(self.Root/Task["packet"]),Task["packet_sha256"],Saved)

	def test_hardened_transport(self):
		P,Files = wire.prepare(self.Root,["T1"])
		Files[next(iter(Files))] = b"changed"
		with self.assertRaisesRegex(ValueError,"不匹配"):
			wire.unpack(wire.archive(P,Files))
		for Name in ["../proof","a\\b","x:y","/abs","a//b"]:
			with self.assertRaises(ValueError):
				wire.safe_name(Name)
		with self.assertRaises(ValueError):
			wire.parse('{"verdict":"a","verdict":"b"}')
		with self.assertRaises(ValueError):
			gh.target("https://other.example/o/r/pull/2")

	@unittest.skipUnless(shutil.which("git"),"needs local git")
	def test_pr_pinned_check_submission_and_idempotence(self):
		def git(*Args):
			return subprocess.check_output(["git","-c","user.name=test","-c","user.email=test@example.org",
				"-c","commit.gpgsign=false","-c","core.autocrlf=false",*Args],cwd=self.Root).decode().strip()
		git("init","-q")
		git("add",".")
		git("commit","-qm","fixture")
		Head = git("rev-parse","HEAD")
		Url = "https://github.com/x/y/pull/5"
		Pr = dict(repo="x/y",number=5,head=Head,base="b"*40,visibility="private",author="writer",repository=1,draft=False,count=1)
		self.prepare(Pr=Pr)
		Result = self.check()
		Fields = dict(**self.Task,url=Url,reportId=Result["reportId"],witness=self.witness())
		Writes = []
		def remote(Route,Body=None):
			if(Route=="user"):
				return dict(login="maintainer")
			if("/files?" in Route):
				return [dict(filename="proofs/spectrum.md",status="modified")]
			if(Body):
				Writes.append(Body)
				return dict(id=3)
			return dict(user=dict(login="maintainer"),state="APPROVED",commit_id=Head,html_url="fixture")
		with patch.object(gh,"cli",return_value="mock"),patch.object(gh,"pin",return_value=Pr) as Pin, \
				patch.object(gh,"github",return_value=[dict(bucket="pass")]),patch.object(gh,"api",side_effect=remote):
			Preview = self.op("github",**Fields)
			self.assertEqual(Preview["action"],"APPROVE")
			Pin.return_value = dict(Pr,base="a"*40)
			with self.assertRaisesRegex(ValueError,"已更新"):
				self.op("publish",**Fields,confirmed=Preview)
			Pin.return_value = Pr
			with self.assertRaisesRegex(ValueError,"重新确认"):
				self.op("publish",**Fields,confirmed=dict(Preview,account="wrong"))
			for _ in range(2):
				self.assertEqual(self.op("publish",**Fields,confirmed=Preview)["commit"],Head)
			self.assertEqual(len(Writes),1)
			self.assertEqual(Writes[0]["commit_id"],Head)
