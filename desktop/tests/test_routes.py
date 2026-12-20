"""Routes are alternatives for readers, not inferred theorem dependencies."""
from pathlib import Path
import sys
import tempfile
import unittest

Desk = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Desk/"core"),str(Desk.parent/"plugins/math-research-workflow/scripts")]
import agent_review
import claim_changes
import desk
import math_harness
import research_routes as routes
import research_state
import result_record
import start_project


class RouteTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Root = Path(Temp.name)
		self.Folder = self.Root/"state"
		self.Folder.mkdir()
		(self.Root/"paper.md").write_text("An implication, not a proof of its hypotheses.")
		self.Row = lambda K,T="open":result_record.unit(K,K,"Statement of "+K,T)
		self.A = self.Row("A")
		self.R = self.Row("First","result")
		self.R.update(route=dict(goal="Q",conditions=["A","B"],test="Is the domain nonempty?"),
			files=[dict(role="proof",path="paper.md",locator="L1")])
		self.S = self.Row("Second","lemma")
		self.S.update(route=dict(goal="Q",conditions=["C"],example="X"))
		self.Refute = self.Row("Negative","counterexample")
		self.Refute.update(links=[dict(type="refutes",id="A")])
		self.Data = dict(schema="mathdesk/claims-v1",
			claims=[self.Row("Q","question"),self.A,self.Row("B"),self.Row("C"),self.Row("X","lemma"),self.R,self.S,self.Refute])

	def save(self):
		(self.Folder/"claims.json").write_bytes(research_state.json_bytes(self.Data))
		(self.Folder/"research.json").write_bytes(research_state.json_bytes(dict(
			schema="mathdesk/research-v1",revision=0,main=["First"],frontier=["A"],sources={},symbols={},topics={})))

	def test_draft_not_evidence(self):
		self.save()
		S = desk.dispatch(dict(op="snapshot",summary=True,root=str(self.Root)),self.Root/"cache")
		self.assertFalse(S["warnings"])
		A,B = S["research"]["routes"]
		self.assertEqual(A["missing"],["A","B"])
		self.assertFalse(A["objections"] or A["verified"] or B["sample"])
		self.assertEqual(math_harness.brief(self.Root,Claim="A")["research"]["routes"]["alternatives"][0]["via"],"First")
		P, Files = agent_review.prepare(self.Root,["First"])
		self.assertEqual(len(P["claims"]),1)
		self.assertEqual(P["claims"][0]["needs"],[])
		self.assertEqual(P["claims"][0]["reduction"]["conditions"][0]["text"],self.A["text"])
		self.assertEqual(P,agent_review.unpack(agent_review.archive(P,Files))[0])
		self.assertNotIn("A",result_record.checked_rows(self.Root,self.Data,"First")[0]["closure"])

	def test_stop_one_branch_and_keep_the_goal_open(self):
		Rows = result_record.records(self.Data)
		for R in Rows:
			if(R["id"]!="Q"):
				R.update(check=dict(tier="lean",code="strict",routeReviewed=True,challengesReviewed=True))
		First,Second = routes.outline(Rows)
		self.assertEqual(First["objections"],{"A":["Negative"]})
		self.assertFalse(Second["objections"])
		self.assertTrue(Second["sample"])
		self.assertNotIn("check",Rows[0])
		A,B = routes.outline(Rows,["Negative","X"])
		self.assertFalse(A["objections"] or B["sample"])
		Rows[-1]["check"]["challengesReviewed"]=False
		WithHint = routes.outline(Rows)[0]
		self.assertFalse(WithHint["objections"])
		self.assertEqual(WithHint["signals"],["Negative"])
		Rows[-1]["check"]["challengesReviewed"]=True
		Rows[-1]["check"]["code"]="external"
		self.assertFalse(routes.outline(Rows)[0]["objections"])

	def test_goal_refutation_reaches_every_alternative_but_does_not_edit_the_goal(self):
		self.Refute["links"][0]["id"] = "Q"
		Rows = result_record.records(self.Data)
		Rows[-1].update(check=dict(tier="lean",code="strict",challengesReviewed=True))
		self.assertEqual([R["objections"] for R in routes.outline(Rows)],[{"Q":["Negative"]}]*2)
		self.assertEqual(Rows[0]["kind"],"question")

	def test_route_contract_changes_without_rewriting_its_proof(self):
		self.save()
		Rows = lambda:{R["id"]:R for R in result_record.records(self.Data)}
		Old = Rows()
		P,_ = agent_review.prepare(self.Root,["First"])
		self.A["text"] = "Weakened condition"
		self.save()
		New = Rows()
		P2,_ = agent_review.prepare(self.Root,["First"])
		self.assertNotEqual(agent_review.identity(P),agent_review.identity(P2))
		self.assertEqual(result_record.signature(Old["First"]),result_record.signature(New["First"]))
		Delta = next(C for C in claim_changes.compare(Old,New) if C["id"]=="First")
		self.assertIn("拆题与适用条件",Delta["tags"])
		self.assertEqual(Delta["previous"]["reduction"]["conditions"][0]["text"],"Statement of A")

		Rebuttal = next(C for C in claim_changes.compare(Old,New) if C["id"]=="Negative")
		self.assertIn("反例针对的陈述",Rebuttal["tags"])
		self.assertEqual(Rebuttal["previous"]["challenges"][0]["text"],"Statement of A")
		self.assertEqual(Rebuttal["challenges"][0]["text"],self.A["text"])

	def test_routes_without_a_survey_and_withdrawal(self):
		self.save()
		(self.Folder/"research.json").unlink()
		self.assertEqual(len(math_harness.brief(self.Root)["research"]["routes"]["alternatives"]),2)
		self.R["kind"] = "withdrawn"
		self.assertEqual([R["via"] for R in routes.outline(result_record.records(self.Data))],["Second"])
		self.Data["claims"][0]["kind"] = "withdrawn"
		self.assertFalse(routes.outline(result_record.records(self.Data)))

	def test_reject_bad_roles_and_circular_splits(self):
		for Conditions in ([],["A","A"],["unknown"],["Q"],["First"]):
			self.R["route"]["conditions"] = Conditions
			with self.assertRaises(ValueError):
				result_record.records(self.Data)
		self.R["route"]["conditions"] = ["A"]
		self.S["route"].update(goal="A",conditions=["Q"])
		with self.assertRaisesRegex(ValueError,"循环"):
			result_record.records(self.Data)
		self.S["route"].update(goal="Q",conditions=["C"])
		self.R["needs"] = ["A"]
		with self.assertRaises(ValueError):
			result_record.records(self.Data)

	def test_trusted_reader_gets_the_same_parser(self):
		self.assertIn(".github/mathdesk/research_routes.py",start_project.ci_files())
