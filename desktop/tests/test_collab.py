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
sys.path[:0] = [str(DESK/"core"),str(WORKFLOW)]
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
		self.assertEqual(wire.results.evidence(self.Root,Data,"L1")["L1"]["tier"],"natural")

	def test_stale_parent_and_history(self):
		self.check()
		(self.Root/"proofs/modes.md").write_text("revision")
		with self.assertRaisesRegex(ValueError,"变化"):
			self.check()
		H = self.op("history",packet=self.Task["packet"])
		self.assertFalse(H["current"])
		self.assertEqual(H["raw"],self.raw())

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
