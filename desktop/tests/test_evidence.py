import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

Desk = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Desk/"core"),str(Desk.parent/"plugins/math-research-workflow/scripts")]
import desk
import research_state
import result_record


class ReviewEvidence(unittest.TestCase):
	def setUp(self):
		Temp = TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Root = Path(Temp.name).resolve()
		(self.Root/"state").mkdir()
		self.Row = dict(id="T",author_ids=["writer"],title="有界性",text="Every element has a bound.",kind="lemma",needs=[],files=[])
		self.add("proof","proof.md","[Reference, Theorem 3](https://example.org/paper#page=10)\n\nProof.")
		self.Report = dict(result_record.review_input(self.Root,self.Row),reviewer="independent-reader",
			verdict="APPROVED",coverage="full",reason="Both cases checked.",
			citations=[dict(title="Original",locator="page 12",url="https://example.org/article")])

	def add(self, Role, Name, Text, Loc="L1"):
		Pathname = self.Root/Name
		Pathname.write_text(Text,encoding="utf8")
		self.Row["files"].append(dict(role=Role,path=Name,locator=Loc,sha256=research_state.file_hash(Pathname)))

	def read(self):
		if("binding" not in self.Row):
			result_record.bind(self.Row,{})
			(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[self.Row])),encoding="utf8")
		return desk.dispatch(dict(op="snapshot",root=str(self.Root),summary=True),self.Root)["claims"][0]

	def test_reviewed_proof_sources_export_and_drift(self):
		self.add("review","report.json",json.dumps(self.Report))
		Row = self.read()
		self.assertEqual(Row["check"]["tier"],"natural")
		Output = Path(self.Root.parent)/(self.Root.name+".zip")
		self.addCleanup(Output.unlink,missing_ok=True)
		desk.dispatch(dict(op="export",id="T",selection=[Row],root=str(self.Root),output=str(Output)),self.Root)
		with ZipFile(Output) as Z:
			Text = Z.read("README.md").decode()
			for S in ["已自然语言复核","Both cases checked.","page 12","https://example.org/paper#page=10","report.json"]:
				self.assertIn(S,Text)
		(self.Root/"proof.md").write_text("new proof",encoding="utf8")
		Changed = self.read()["check"]
		self.assertEqual((Changed["tier"],Changed["code"]),("unreviewed","stale"))

	def test_wrong_version_cannot_promote(self):
		self.Report["statement"]="another conclusion"
		self.add("review","report.json",json.dumps(self.Report))
		self.assertEqual(self.read()["check"]["tier"],"unreviewed")

	def test_partial_cannot_promote(self):
		self.Report["coverage"]="partial"
		self.add("review","report.json",json.dumps(self.Report))
		Info = self.read()["check"]
		self.assertEqual(Info["tier"],"unreviewed")
		self.assertTrue(Info["appendix"]["reviews"])

	def test_returned_review_and_local_compile_are_not_acceptance(self):
		self.add("review","review.md","解析审阅\n## Paper-1 · 退修\n\n[proof](proof.md)\n\ncheck\n独立审阅者: reader","Paper-1")
		self.add("lean","item.lean","theorem budget : True := trivial","budget")
		self.add("build","item.json",json.dumps(dict(ok=True,exit=0,name="budget",source_sha256=self.Row["files"][-1]["sha256"],
			axioms=["Classical.choice","Missing"],external={})), "budget")
		Info = self.read()["check"]
		self.assertEqual(Info["tier"],"unreviewed")
		A = Info["appendix"]
		self.assertTrue(A["local"])
		self.assertIn("Classical.choice",A["standard"])
		self.assertEqual(A["axioms"]["Missing"]["source"],"未附引文依据")

	def test_review_of_a_different_file_and_link_never_promotes(self):
		self.add("review","opinion.md","解析审阅\n## Paper-1 · 通过\n\n[other](other.md)\n\nok\n独立审阅者: reader","Paper-1")
		self.add("source","source.md","[Unsafe](https://username@example.org/)")
		Info = self.read()["check"]
		self.assertEqual(Info["tier"],"unreviewed")
		self.assertEqual(len(Info["appendix"]["sources"]),1)

	def test_exact_proof_location_cannot_follow_a_changed_manuscript(self):
		Request = dict(op="read",root=str(self.Root),path="proof.md",proofLine=3,proofDigest=self.Row["files"][0]["sha256"])
		self.assertEqual(desk.dispatch(Request,self.Root)["text"],"Proof.")
		with self.assertRaises(ValueError):
			desk.dispatch(dict(Request,proofLine=0),self.Root)
		(self.Root/"proof.md").write_text("Another\n\nProof.",encoding="utf8")
		with self.assertRaisesRegex(ValueError,"已变化"):
			desk.dispatch(Request,self.Root)

	def test_same_paper_requires_its_own_statements_and_votes(self):
		import review_evidence as evidence
		self.add("lean","M.lean","theorem t : True := trivial")
		Paper, Source = (F["sha256"] for F in self.Row["files"])
		self.Row["formal"] = dict(coverage="full",root="T")
		for F in self.Row["files"]:
			F["state"] = "same"
		D = dict(declaration="t",kind="theorem",actual_type="True",axioms=[],semantic_sha256="s",environment_sha256="e")
		T = dict(D, file="M.lean",statement="Claim",machine_verification_passed=True,
			exact_root_passed=True,proof_locators={"body.md":"L3"},proof_files={"body.md":Paper},source_sha256=Source)
		P = dict(roots={"T":T},files={"body.md":Paper,"M.lean":Source},declarations=[D])
		Votes = {K:dict(claim_results=[dict(id=Id,verdict="APPROVED")]) for K,Id in (("readback","1"),("review","fact:T"))}
		Votes["review"]["claim_results"].append(dict(id="coverage",verdict="APPROVED"))
		Sheet = evidence.proof_sheet(self.Row,P,Votes)
		self.assertEqual([(R["path"],R["locator"]) for R in Sheet],[("proof.md","L3")])
		self.assertFalse(evidence.proof_sheet(self.Row,P,dict(Votes,review={"claim_results":[]})))
		from flow_impact import matches_target
		T["file"] = "Sub\\M.lean"
		P["files"]["Sub/M.lean"] = P["files"].pop("M.lean")
		self.assertTrue(evidence.proof_sheet(self.Row,P,Votes))
		self.assertTrue(matches_target(T,dict(T,file="Sub/M.lean")))
		self.assertFalse(matches_target(T,dict(T,file="Other/M.lean")))
		T["proof_files"]["body.md"]="unrelated"
		self.assertFalse(evidence.proof_sheet(self.Row,P,Votes))

	def test_formal_limits_distinguish_type_and_manuscript_scopes(self):
		import review_evidence as evidence
		P = dict(readback="r",review="m",roots={"A":dict(declaration="a")},declarations=[dict(declaration="a",axioms=[])])
		Row = dict(formal=dict(root="A",declaration="a",coverage="partial"),files=[
			dict(path="r-first/report.json",role="readback"),dict(path="m-second/report.json",role="review")])
		Out = dict(reports=[],runs=[],limits=[])
		def read(Record):
			return json.dumps(dict(readback="type",claim_results=[],limitations=[Record["role"]+" only"]))
		evidence.formal(Row,P,dict(path="LEAN.json"),Out,read)
		self.assertEqual(Out["limits"],["类型盲读 · readback only","独立比对 · review only"])
