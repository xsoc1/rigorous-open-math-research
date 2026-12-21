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

	def test_same_handoff_registers_relation_once_and_tracks_its_target(self):
		self.R.pop("route")
		self.R.pop("files")
		self.R["kind"] = "open"
		self.Refute["links"] = [dict(type="related",id="B")]
		self.save()
		self.assertEqual(math_harness.brief(self.Root)["research"]["unlinked_counterexamples"],["Negative"])
		Item = dict(base=0,id="reduce",topic="Q",kind="reduction",finding="conditional",next="Check A",
			evidence=["paper.md"],map=dict(claim="First",route=dict(goal="Q",conditions=["A"],test="Which case?")))
		Old = result_record.signature(self.R)
		self.assertTrue(math_harness.record(self.Root,Item)["map_changed"])
		self.assertEqual(math_harness.record(self.Root,Item)["status"],"replayed")
		self.assertEqual(math_harness.brief(self.Root)["research"]["unlinked_counterexamples"],["Negative"])
		self.assertEqual(math_harness.brief(self.Root,Claim="Q")["research"]["unlinked_counterexamples"],["Negative"])
		self.assertEqual(math_harness.history(self.Root)["entries"][0]["files"]["paper.md"],"same")
		Saved = next(R for R in result_record.catalog(self.Root)["claims"] if R["id"]=="First")
		self.assertEqual(result_record.signature(Saved),Old)
		self.assertEqual(Saved["proposed_route"],Item["map"]["route"])
		self.assertNotIn("route",Saved)
		Bad = dict(Item,map=dict(claim="First",route=self.S["route"]))
		with self.assertRaises(ValueError):
			math_harness.record(self.Root,Bad)
		with self.assertRaises(ValueError):
			math_harness.record(self.Root,dict(Bad,id="other",base=1))
		self.assertEqual(math_harness.history(self.Root)["revision"],1)
		Map = dict(claim="Negative",refutes=["A"])
		math_harness.record(self.Root,dict(Item,id="objection",base=1,kind="counterexample",map=Map))
		Book = math_harness.brief(self.Root)["research"]
		self.assertEqual(Book["routes"]["focus"],"Negative")
		self.assertEqual(math_harness.brief(self.Root,Claim="Q")["research"]["routes"]["focus"],"Q")
		self.assertNotIn("unlinked_counterexamples",Book)
		self.assertEqual(Book["routes"]["refutes"],["A"])
		[Branch] = Book["routes"]["alternatives"]
		self.assertTrue(Branch["proposed"])
		self.assertEqual(Branch["signalsByTarget"],dict(A=["Negative"]))
		self.assertFalse(Branch["objections"] or Branch["verified"])
		S = desk.dispatch(dict(op="snapshot",root=str(self.Root),summary=True),self.Root/"cache")
		Rows = {R["id"]:R for R in S["claims"]}
		self.assertIn(dict(label="采用此条件",id="First"),Rows["A"]["context"])
		self.assertIn(dict(label="相关结果",id="B"),Rows["Negative"]["context"])
		self.assertEqual(Rows["First"]["closure"],["First"])
		self.assertNotIn("First",[D["id"] for D in S["lean"]["debt"]])
		self.assertFalse(routes.connect(self.Root,Map)["map_changed"])
		File = self.Folder/"claims.json"
		Body = File.read_bytes()
		for Change in (dict(claim="Negative",refutes=["B"]),dict(claim="A",refutes=["Q"]),
				dict(claim="Negative",refutes=["bad"]),dict(claim="A",route=dict(goal="A",conditions=["Q"],test="test"))):
			with self.assertRaises(ValueError):
				routes.connect(self.Root,Change)
			self.assertEqual(File.read_bytes(),Body)

	def test_map_link_preserves_module_material_and_identity(self):
		import json
		self.R.pop("route")
		self.Data["claims"].remove(self.R)
		self.save()
		Home = self.Root/"research"
		File = Home/"results"/"First"/"claim.json"
		File.parent.mkdir(parents=True)
		Marker = Home/"modules.json"
		Marker.write_bytes(research_state.json_bytes({"schema":"mathdesk/modules-v1"}))
		File.write_bytes(research_state.json_bytes(dict(self.R,research=dict(symbols={"x":dict(name="x",meaning="input")}))))
		Shared = (self.Folder/"claims.json").read_bytes()
		Record = dict(id="join",topic="Q",kind="reduction",finding="First",next="A",base=0,
			materials=[dict(path="paper.md",title="Reading",usage="Example",claims=["First"],group="手稿")],
			map=dict(claim="First",route=dict(goal="Q",conditions=["A"],example="X")))
		math_harness.record(self.Root,Record)
		R = json.loads(File.read_bytes())
		self.assertEqual(R["route"],Record["map"]["route"])
		self.assertEqual(R["research"]["symbols"]["x"]["meaning"],"input")
		self.assertEqual(R["materials"][0]["path"],"paper.md")
		self.assertEqual(Shared,(self.Folder/"claims.json").read_bytes())
		self.assertFalse((self.Folder/"materials.json").exists())
		self.assertEqual(math_harness.record(self.Root,Record)["status"],"replayed")

	def test_sync_only_related_sections_and_keep_separate_goals(self):
		import research_notes
		self.S["route"]["goal"]="Other"
		self.Data["claims"].append(self.Row("Other","question"))
		self.save()
		Paper = self.Root/"docs/living-survey.md"
		Paper.parent.mkdir()
		Paper.write_text("# Guide\n\nCurrent topics\n\n## First\n\n[Argument](#claim-First)\n\n## Second\n\n[Other](#claim-Second)\n")
		research_notes.apply(self.Root,dict(sync="*",frontier=["Other","Q"]))
		View = math_harness.brief(self.Root)["research"]
		self.assertEqual(View["routes"]["focus"],"Other")
		self.assertEqual({R["id"] for R in View["routes"]["goals"]},{"Other","Q"})
		# Only the text of an indirectly mentioned condition changes.
		self.A["text"]="A revised condition"
		(self.Folder/"claims.json").write_bytes(research_state.json_bytes(self.Data))
		self.assertEqual(math_harness.brief(self.Root)["research"]["revisit"],["First"])
		research_notes.apply(self.Root,dict(sync=["First"]))
		self.assertFalse(math_harness.brief(self.Root)["research"]["revisit"])
		self.Refute["text"]="A different counterexample"
		(self.Folder/"claims.json").write_bytes(research_state.json_bytes(self.Data))
		self.assertEqual(math_harness.brief(self.Root)["research"]["revisit"],["First"])

	def test_move_between_two_inputs_invalidates_only_the_attached_route(self):
		import research_notes
		self.save()
		Paper = self.Root/"docs/living-survey.md"
		Paper.parent.mkdir()
		Paper.write_text("# Front\n\nSurvey\n\n## Reduction\n\n[read](#claim-First)\n\n## Other\n\n[read](#claim-Second)\n")
		research_notes.apply(self.Root,dict(sync="*"))
		self.Refute["links"][0]["id"] = "B"
		(self.Folder/"claims.json").write_bytes(research_state.json_bytes(self.Data))
		V = math_harness.brief(self.Root,Claim="Negative")["research"]
		self.assertEqual(V["routes"]["alternatives"][0]["signalsByTarget"],{"B":["Negative"]})
		self.assertEqual(V["revisit"],["Reduction"])

	def test_counterexample_without_a_route_can_be_found_from_either_end(self):
		self.Data["claims"] = [self.A,self.Refute]
		self.save()
		(self.Folder/"research.json").unlink()
		for K in ("A","Negative"):
			View = math_harness.brief(self.Root,Claim=K)["research"]["routes"]
			self.assertEqual(View["alternatives"],[])
			self.assertEqual(View["counterexamples"],[dict(id="Negative",targets=["A"],verified=False)])

	def test_local_proposal_credit_and_stale_decision_are_not_evidence(self):
		self.save()
		Proposal = dict(claim="Split",proposal=dict(title="Split the interval",idea="Compare both sides.",by="Taylor",
			url="https://github.com/org/lab/issues/2",questions=[dict(id="Both",title="Endpoint",text="Endpoints agree.")]),
			route=dict(goal="Q",conditions=["Both","B"],test="Check zero length."))
		def change(**Item):
			return desk.dispatch(dict(op="route-update",map=Item,root=str(self.Root)),self.Root/"cache")
		def read():
			return {R["id"]:R for R in result_record.checked_rows(self.Root,result_record.catalog(self.Root),"*")}
		Before = read()
		V = change(**Proposal)["revision"]
		self.assertFalse(change(**Proposal)["map_changed"])
		Choice = dict(claim="Split",decision=dict(state="adopted",reason="Separates the endpoint."),revision=V)
		Current = change(**Choice)["revision"]
		self.assertFalse(change(**Choice)["map_changed"])
		with self.assertRaisesRegex(ValueError,"已变"):
			change(claim="Split",decision=dict(state="parked",reason="Another opinion."),revision=V)
		self.assertTrue(change(claim="First",credit="Split",revision=Current)["map_changed"])
		Rows = read()
		self.assertFalse(Rows["Split"]["issues"] or Rows["Both"]["issues"])
		self.assertEqual(Rows["Split"]["proposal"]["state"],"adopted")
		self.assertEqual(Rows["Split"]["check"]["code"],"none")
		self.assertEqual(result_record.signature(Before["First"]),result_record.signature(Rows["First"]))
		self.assertEqual(Rows["First"]["closure"],["First"])
		Resume = math_harness.brief(self.Root,Claim="Split")["research"]["routes"]
		self.assertEqual(Resume["revision"],Current)
		self.assertEqual(Resume["uses"],[dict(id="First",historical=False)])
		self.assertFalse(Resume["alternatives"][0]["verified"])
		Catalogue = result_record.catalog(self.Root)
		next(R for R in Catalogue["claims"] if R["id"]=="Both")["text"] += " Extra condition."
		self.Data = Catalogue
		self.save()
		P = read()["Split"]["proposal"]
		self.assertTrue(P["stale"] and P["uses"][0]["historical"])
		self.assertEqual(P["state"],"proposed")
		self.R = next(R for R in Catalogue["claims"] if R["id"]=="First")
		self.R["needs"] = ["Split"]
		with self.assertRaisesRegex(ValueError,"思路来源"):
			result_record.records(Catalogue)

	def test_modular_idea_can_be_offered_without_a_paper(self):
		Home = self.Root/"research"
		Home.mkdir()
		Marker = Home/"modules.json"
		Marker.write_bytes(research_state.json_bytes(dict(schema="mathdesk/modules-v1",question=self.Row("Q1","question"))))
		Before = Marker.read_bytes()
		Proposal = dict(claim="Try1",proposal=dict(title="Probe",idea="Vary t.",
			questions=[dict(id="Ask",title="Test",text="Is t bounded?")]),
			route=dict(goal="Q1",conditions=["Ask"],test="Start at zero."))
		V = routes.connect(self.Root,Proposal)["revision"]
		self.assertFalse(routes.connect(self.Root,Proposal)["map_changed"])
		self.assertEqual(Marker.read_bytes(),Before)
		self.assertFalse((self.Folder/"claims.json").exists())
		self.assertEqual(sorted(P.parent.name for P in Home.rglob("claim.json")),["Ask","Try1"])
		for State in ("adopted","parked"):
			V = routes.connect(self.Root,dict(claim="Try1",revision=V,decision=dict(state=State,reason=State)))["revision"]
		Record = math_harness.brief(self.Root,Claim="Try1")["research"]["routes"]
		self.assertEqual(Record["decision"]["state"],"parked")
		self.assertEqual(Record["revision"],V)
		Bad = dict(Proposal,claim="Try2",route=dict(goal="Q1",conditions=["Missing"],test="No references."))
		with self.assertRaises(ValueError):
			routes.connect(self.Root,Bad)
		self.assertFalse((Home/"results/Try2").exists())

	def test_fixed_goal_blocks_unreviewed_routes_and_cycles(self):
		import proof_assembly
		self.save()
		with self.assertRaisesRegex(ValueError,"类型"):
			proof_assembly.prepare(self.Root,"Q")
		Base = dict(result="Join",statement="Original statement",declaration="Sample.join",expected_type="Sample.Q")
		Status = routes.connect(self.Root,dict(claim="Q",assembly=dict(Base,via="First")))["assemblies"][0]
		self.assertEqual(Status["state"],"blocked")
		self.assertEqual(Status["first"]["id"],"First")
		with self.assertRaisesRegex(ValueError,"已固定"):
			routes.connect(self.Root,dict(claim="Q",assembly=dict(Base,via="Second")))
		self.assertFalse((self.Root/".research-state/assembly").exists())
		self.Data["claims"][0]["assembly"] = dict(Base,all=["A","B"])
		self.A["assembly"] = dict(Base,result="Cycle",all=["Q","B"])
		self.Data["claims"].remove(self.Refute)
		self.save()
		Status = proof_assembly.inspect_project(self.Root,"Q")[0]
		self.assertTrue(any("循环" in M["reason"] for M in Status["missing"]))
		self.assertNotIn("Join",Status["inputs"])
		self.assertFalse((self.Root/".research-state/assembly").exists())
