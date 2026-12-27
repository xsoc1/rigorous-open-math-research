"""End-to-end checks on small local fixtures. No approvals are issued."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

Scripts = Path(__file__).resolve().parents[1]/"plugins/math-research-workflow/scripts"
sys.path.insert(0,str(Scripts))
import research_notes
import research_state
import result_record as results


class ReviewTests(unittest.TestCase):
	def setUp(self):
		Place = TemporaryDirectory()
		self.addCleanup(Place.cleanup)
		self.Root = Path(Place.name).resolve()
		self.Path = self.Root/"state/claims.json"
		self.Path.parent.mkdir()
		self.Row = dict(id="T",kind="lemma",author_ids=["author-A"],title="Square",text="Even squares.",needs=[],
			files=[dict(role="proof",path="proof.md",locator="§1")])
		self.Data = dict(schema="mathdesk/claims-v1",claims=[self.Row])
		(self.Root/"proof.md").write_text("proof",encoding="utf8")
		self.write()

	def write(self):
		self.Path.write_text(json.dumps(self.Data),encoding="utf8")

	def cli(self, Action, Key="T"):
		return subprocess.check_output([sys.executable,"-B","-X","utf8",str(Scripts/"result_record.py"),
			str(self.Root),Action,Key]).decode()

	def approve(self, Report):
		(self.Root/"review.json").write_text(json.dumps(Report),encoding="utf8")
		self.Row["files"].append(dict(role="review",path="review.json",locator="T"))
		self.write()
		return self.cli("--bind")

	def report(self):
		Inputs = json.loads(self.cli("--review-input"))
		self.assertFalse({"reviewer","verdict","author_ids","coverage","reason"}.intersection(Inputs))
		return dict(Inputs,reviewer="reader-B",verdict="APPROVED",coverage="full",reason="Parity checked.",citations=[])

	def test_reuse_once_and_suspend_disputed_dependency(self):
		S = dict(title="Parity",locator="Theorem 3",version="v1",status="used",impact="Only even integers.",
			url="https://example.org/article",claims=["T"],depends=["T"])
		research_notes.apply(self.Root,dict(sources=dict(paper=S)))
		Report = dict(self.report(),citations=["paper"])
		self.assertEqual(Report["references"]["paper"]["url"],S["url"])
		self.assertIn("已自然语言复核",self.approve(Report))
		Saved = self.Path.read_bytes()
		Info = json.loads(self.cli("--evidence","*"))["T"]
		self.assertEqual(Info["tier"],"natural")
		self.assertIn("复核所引",[R["source"] for R in Info["appendix"]["sources"]])
		self.assertEqual(Saved,self.Path.read_bytes())
		research_notes.apply(self.Root,dict(sources=dict(paper=dict(S,locator="p.2"))))
		self.assertEqual(json.loads(self.cli("--evidence"))["T"]["tier"],"unreviewed")
		research_notes.apply(self.Root,dict(sources=dict(paper=dict(S,status="disputed"))))
		self.assertEqual(json.loads(self.cli("--evidence"))["T"]["code"],"stale")

	def test_advisory_opinion_with_verification_note_is_not_a_grade(self):
		(self.Root/"verification.md").write_text("Verification status: draft\nScope: parity\nLean build: none",encoding="utf8")
		self.Row["files"].append(dict(role="note",path="verification.md"))
		self.write()
		Report = self.report()
		self.assertEqual(Report["inputs"][-1]["locator"],"核验说明")
		self.approve(Report)
		Info = json.loads(self.cli("--evidence"))["T"]
		self.assertEqual((Info["tier"],Info["code"]),("unreviewed","reported"))
		self.assertTrue(any("见证" in S for S in Info["appendix"]["limits"]))
		self.assertTrue(Info["appendix"]["reviews"])
		self.assertEqual(Info["verification"]["scope"],"parity")

	def test_author_and_legacy_review_cannot_promote_new_claim(self):
		Report = self.report()
		for Bad in [dict(Report,reviewer="AUTHOR-a"),dict(Report,reviewer="external:Author-A"),dict(Report,statement="Different"),dict(Report,coverage="partial"),
			dict(Report,citations=[dict(title="No location")]),dict(Report,inputs=[]),
			{K:V for K,V in Report.items() if K!="inputs"},
			dict(verdict="APPROVED",checked_paths=["proof.md"],packet_sha256="d"*64,
				claim_results=[dict(id="T-1",reason="checked",verdict="APPROVED")])]:
			with self.subTest(fields=list(Bad)):
				self.assertIn("未外部复核",self.approve(Bad))
				self.Row["files"].pop()

	def test_build_reused_with_changed_source_loses_closure(self):
		(self.Root/"new.lean").write_text("theorem result : True := trivial",encoding="utf8")
		(self.Root/"old.json").write_text(json.dumps(dict(ok=True,exit=0,name="result",
			source_sha256="0"*64,axioms=["propext"])),encoding="utf8")
		self.Row["files"].extend([dict(role="lean",path="new.lean",locator="result"),
			dict(role="build",path="old.json",locator="result")])
		self.write()
		self.cli("--bind")
		Info = json.loads(self.cli("--evidence"))["T"]
		self.assertEqual(Info["tier"],"unreviewed")
		self.assertFalse(Info["appendix"]["runs"])
		self.assertIn("old.json",Info["appendix"]["missing"])

	def test_draft_premise_is_not_a_version(self):
		self.Row["needs"]=["P"]
		with self.assertRaisesRegex(ValueError,"前提"):
			results.bind(self.Row,{"P":dict(id="P",files=[dict(role="proof",path="old.md")])})

	def test_unchecked_direct_citation_cannot_promote(self):
		S = dict(title="Parity",locator="Thm. 3",version="v1",status="used",impact="Parity",
			url="https://example.org/article",claims=["T"],depends=["T"])
		research_notes.apply(self.Root,dict(sources=dict(paper=S)))
		self.assertIn("未外部复核",self.approve(self.report()))

	def test_tex_cites_are_local_to_the_proof(self):
		import review_evidence
		Text = r"""Other \cite{a}
Proof \cite[Thm.2]{b}
\bibitem{a} Other source
\bibitem{b} Used source
\end{thebibliography}"""
		Items = list(review_evidence.citations(dict(path="all.tex",locator="L2-L2"),Text))
		self.assertEqual([C["title"] for C in Items],["Used source"])

	def test_partial_to_full_and_recycled_report(self):
		# This stand-in tests the receiver, not Lean or the independence of real reviewers.
		Files = self.Row["files"] = []
		Blobs = {}
		def add(Role, Name, Data):
			Blobs[Name] = Data
			Hash = research_state.digest(json.dumps(Data).encode())
			Files.append(dict(role=Role,path=Name,sha256=Hash,state="same",locator="§1"))
			return Hash
		Proof = add("proof","proof.md","original")
		Source = add("lean","A.lean","source")
		Confirm = add("axioms","paper.txt","confirmation")
		Root = dict(file="A.lean",declaration="A",statement="One local inequality",expected_type="True",
			semantic_sha256="1"*64,environment_sha256="2"*64,machine_verification_passed=True,
			exact_root_passed=False,external_axioms=["Ext"],proof_files={"proof.md":Proof},proof_locators={"proof.md":"§1"})
		Strict = dict(Root,declaration="B",external_axioms=[],exact_root_passed=True)
		Packet = dict(schema="lean-submission/v1",roots={"a":Root,"b":Strict},review="3"*64,readback="4"*64,
			reviewers=["one","two"],status="LEAN_WITH_EXTERNAL_AXIOMS",files={"proof.md":Proof,"A.lean":Source},
			declarations=[dict(Root,kind="theorem",actual_type="True",axioms=["Ext"]),
				dict(Strict,kind="theorem",actual_type="True",axioms=[])],
			citations=dict(Ext=dict(declaration="Ext",citation="Article",locator="p.3",confirmation_sha256=Confirm)))
		add("build","LEAN.json",Packet)
		for Role,Who in (("review","one"),("readback","two")):
			add(Role,Packet[Role]+"-"+Who+"/report.json",dict(verdict="APPROVED",packet_sha256=Packet[Role],
				readback="assertion",claim_results=[dict(id=K,verdict="APPROVED") for K in
					("fact:a","fact:b","citation:Ext","coverage")]))
		self.Row["formal"] = dict(root="a",declaration="A",scope="one step",coverage="partial",assumptions={"Ext":"source"})
		results.bind(self.Row,{})
		def check():
			return results.receipt(self.Row,lambda F:Blobs[F["path"]])
		self.assertEqual(check(),"partial")
		self.Row["formal"]["coverage"]="full"
		with self.assertRaises(ValueError):
			check()
		self.Row["text"]=Root["statement"]
		self.assertEqual(check(),"external")
		Files[0]["locator"]="§2"
		with self.assertRaises(ValueError):
			check()
		Files[0]["locator"]="§1"
		Files[2]["sha256"]="7"*64
		with self.assertRaises(ValueError):
			check()
		self.Row["formal"].update(root="b",declaration="B",assumptions={})
		self.assertEqual(check(),"strict")
		Packet["declarations"][1]["quantifiers"] = dict(total=2,exists=["Q1"],premises=["Q1"])
		Blind = Blobs[Packet["readback"]+"-two/report.json"]
		Blind["claim_results"].append(dict(id="2",verdict="APPROVED",
			scope_roles=dict(exists=["Q1"],premises=["Q1"])))
		with self.assertRaises(ValueError):
			check()
		Decision = dict(id="scope:B",verdict="APPROVED")
		Blobs[Packet["review"]+"-one/report.json"]["claim_results"].append(Decision)
		with self.assertRaises(ValueError):
			check()
		Decision["reason"] = "The existential is inside the antecedent."
		self.assertEqual(check(),"strict")
		Marks = Packet["declarations"][1].pop("quantifiers")
		with self.assertRaises(ValueError):
			check()
		Packet["declarations"][1]["quantifiers"] = Marks
		Blind["claim_results"][-1]["scope_roles"]["premises"] = []
		with self.assertRaises(ValueError):
			check()
		Blind["claim_results"][-1]["scope_roles"]["premises"] = ["Q1"]
		Files[0]["sha256"]="8"*64
		with self.assertRaises(ValueError):
			check()
