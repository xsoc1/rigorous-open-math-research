#!/usr/bin/env python3
"""Submission policy controls. Stand-ins here are not verification receipts."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

Plugins = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Plugins / "lean-verify/scripts"))
sys.path.insert(0, str(Plugins / "manage-math-research-program/skills/manage-math-research-program/scripts"))
import lean_submission as gate
from verify_lean_project import expression_constants
import research_review as review


class SubmissionTests(unittest.TestCase):
	def setUp(self):
		Space = tempfile.TemporaryDirectory()
		self.addCleanup(Space.cleanup)
		self.Root = Path(Space.name).resolve()
		(self.Root / "stage").mkdir()
		self.Fact = dict(id="T", kind="proof", statement="Claim", external_axioms=["Ext"])
		self.Brief = dict(goal="T", facts=[self.Fact])
		self.Cite = dict(manifest="cite", citation="Source", locator="p.3", confirmation="source",
			search="lookup", library_result="no_callable_match")
		self.Plan = dict(stage="stage", brief="brief.json", roots={"T": "result"},
			author_ids=["author"], citations={"Ext": self.Cite})
		for Name in ("result", "cite", "source", "lookup", "Main.lean", "input-snapshot.json"):
			(self.Root / Name).write_text(Name)

	def prepare(self):
		(self.Root / "plan").write_text(json.dumps(self.Plan))
		(self.Root / "stage/brief.json").write_text(json.dumps(self.Brief))
		return gate.prepare_inputs(self.Root, "plan", review)

	def test_verified_scope_distinguishes_existence_from_a_quantified_premise(self):
		from lean_scope import logical_view
		# (∃ x, P x) → Q vs. ∃ x, (P x → Q), displayed as the two arms of a conjunction.
		N = [["const",[S,[]]] for S in ["T","P","Q","Exists","And"]]
		N += [["bvar",0],["app",1,5],["app",3,0],["lam","default",0,6],["app",7,8],
			["forall","default",9,2],["forall","default",6,2],["lam","default",0,11],
			["app",7,12],["app",4,10],["app",14,13]]
		Term = dict(encoding="lean-expr-dag-v2",nodes=N,root=15)
		Tree,Text = logical_view(Term,review.describe_scope)
		self.assertEqual(review.describe_scope(Tree)[1],["some_if","some_case"])
		self.assertIn("(Q1:∃ T#0. P#6) → Q#2",Text)
		self.assertIn("(Q2:∃ T#0. (P#6 → Q#2))",Text)
		self.assertIsNone(logical_view(dict(Term,root=11),review.describe_scope))
		# The body uses the outer variable through a second binding.
		N += [["bvar",1],["app",1,16],["forall","default",0,17],
			["forall","default",0,18],["forall","default",19,2]]
		Tree,Text = logical_view(dict(Term,root=20),review.describe_scope)
		self.assertEqual(review.describe_scope(Tree)[1],["all_if"])
		self.assertIn("Q1:∀",Text)

	def test_scope_index_distinguishes_subjects_of_the_same_cardinality(self):
		from lean_scope import logical_view
		N = [["const",[S,[]]] for S in ["Eq","And","Set.encard","S","T","N","U"]]
		N += [["app",2,3],["app",2,4],["app",0,7],["app",9,5],["app",0,8],["app",11,5],
			["bvar",0],["forall","default",6,13]]
		N += [["app",1,10],["app",15,12],["forall","default",14,16]]
		Tree,Text = logical_view(dict(encoding="lean-expr-dag-v2",nodes=N,root=17),review.describe_scope)
		self.assertIn("Set.encard/S",Text)
		self.assertIn("Set.encard/T",Text)
		self.assertEqual(review.describe_scope(Tree)[1],["all_if"])

	def test_projection_conventions_for_tree_and_dag(self):
		C = ["const", ["x", []]]
		for Value in (["projection", "Prod", 0, C], {"nodes": [C, ["projection", "Prod", 0, 0]]}):
			self.assertEqual(expression_constants(Value), {"x"})
			self.assertEqual(expression_constants(Value, True), {"Prod", "x"})

	def test_all_facts_and_only_those_facts(self):
		for Roots in ({}, {"T": "result", "hidden": "result"}):
			with self.assertRaises(ValueError):
				gate.inventory(self.Brief, Roots)
		for Fields in (dict(kind="open"), dict(needs=["T"]), dict(related=["missing"]), dict(statement="")):
			with self.assertRaises(ValueError):
				gate.inventory(dict(self.Brief, facts=[dict(self.Fact, **Fields)]), self.Plan["roots"])
		self.Brief["facts"].append(self.Fact)
		with self.assertRaises(ValueError):
			self.prepare()

	def test_batch_index_cannot_relabel_or_omit_a_different_expected_type(self):
		ListPath = self.Root/"targets.json"
		Items = [dict(id=Id, declaration="t",file="Main.lean",expected_type=Ty) for Id,Ty in (("ok","True"),("bad","False"))]
		ListPath.write_text(json.dumps(dict(targets=Items)))
		Digest = gate.hash_bytes(ListPath.read_bytes())
		Records = [dict(id=Id,declaration="t",manifest="result",manifest_sha256="receipt",exact_root_passed=True) for Id in ("ok","bad")]
		Summary = dict(targets=Records,batch=dict(current=True),exact_root_passed=True,target_list=str(ListPath),target_list_sha256=Digest)
		Name = self.Root/"summary"
		Plan = dict(batches=["summary"])
		Name.write_text(json.dumps(Summary))
		_, Pins = gate.batch_roots(self.Root,Plan,review)
		T = dict(file="Main.lean",declaration="t",expected_type="True",universes=[],input_file_hashes={str(ListPath):Digest})
		gate.check_batch_contract(self.Root,Pins["ok"],"ok",T,Records[0])
		with self.assertRaisesRegex(ValueError,"original contract"):
			gate.check_batch_contract(self.Root,Pins["bad"],"bad",T,Records[0])
		for Invalid in (dict(Plan,roots=[["T","result"]]),dict(Plan,batches=["summary","summary"])):
			with self.assertRaises(ValueError):
				gate.batch_roots(self.Root,Invalid,review)
		Name.write_text(json.dumps(dict(Summary,targets=Records[1:])))
		with self.assertRaisesRegex(ValueError,"every original target"):
			gate.batch_roots(self.Root,Plan,review)

	def test_preview_never_compiles_and_exposes_unlisted_facts(self):
		self.Plan.pop("roots")
		self.Fact["body"]="@proof.md"
		(self.Root/"stage/proof.md").write_text("Proof.")
		(self.Root/"plan").write_text(json.dumps(self.Plan))
		(self.Root/"stage/brief.json").write_text(json.dumps(self.Brief))
		Preview = gate.prepare_inputs(self.Root,"plan",review,Preview=True)
		self.assertEqual(Preview["status"],"DRAFT")
		self.assertEqual(Preview["unlisted"],["T"])
		self.assertEqual(Preview["statements"][0]["proofs"],{"proof.md":"L1"})
		with self.assertRaises(ValueError):
			self.prepare()

	def test_public_definitions_travel_but_references_stay_out_of_blind_reading(self):
		Review = self.Root/"stage/review"
		Review.mkdir()
		(Review/"definitions.txt").write_text("def point := Nat")
		(Review/"references.md").write_text("Original reading, p. 7")
		(self.Root/"private.txt").write_text("def privateNotation := Unit")
		self.Plan["definitions"] = ["private.txt","stage/review/definitions.txt"]
		with patch.object(gate,"checked_target",side_effect=self.stub):
			Blind,_,Inputs,Staged,Summary,*_ = self.prepare()
		self.assertEqual([I["path"] for I in Blind["inputs"] if I["role"]=="definitions"],self.Plan["definitions"])
		self.assertIn("stage/review/references.md",Inputs)
		self.assertEqual(Summary["review_sources"],["review/definitions.txt","review/references.md"])
		self.assertNotIn("private.txt",Staged.values())
		Preview = gate.prepare_inputs(self.Root,"plan",review,Preview=True)
		self.assertTrue(any("review/definitions.txt" in Q["question"] for Q in Preview["attention"]))
		del self.Plan["definitions"]
		with patch.object(gate,"checked_target",side_effect=self.stub):
			Blind,*_ = self.prepare()
		self.assertEqual([I["path"] for I in Blind["inputs"] if I["role"]=="definitions"],["stage/review/definitions.txt"])
		self.Plan["definitions"] = ["stage/./review/references.md"]
		with self.assertRaisesRegex(ValueError,"not blind reading"):
			self.prepare()
		del self.Plan["definitions"]
		for PathText in ("@review/definitions.txt","@./review/definitions.txt"):
			self.Fact["body"] = PathText
			with self.assertRaisesRegex(ValueError,"blind definitions"):
				self.prepare()

	def test_prose_revision_keeps_exact_definition_path_only_for_identical_bytes(self):
		Name = "first/draft/review/definitions.txt"
		Current = "stage/review/definitions.txt"
		for PathName in (Name,Current):
			Path = self.Root/PathName
			Path.parent.mkdir(parents=True)
			Path.write_bytes(b"def point := Nat")
		self.Plan.update(review_index=2,definition_origin=Name)
		with patch.object(gate,"checked_target",side_effect=self.stub):
			Blind,_,Inputs,Staged,*_ = self.prepare()
		self.assertEqual([I["path"] for I in Blind["inputs"] if I["role"]=="definitions"],[Name])
		self.assertIn(Current,Staged.values())
		self.assertEqual(Inputs[Name]["sha256"],Inputs[Current]["sha256"])
		(self.Root/Current).write_bytes(b"def point := Int")
		with self.assertRaisesRegex(ValueError,"input changed"):
			self.prepare()
		self.Plan["definition_origin"] = "stage/review/references.md"
		with self.assertRaisesRegex(ValueError,"earlier staged definition"):
			self.prepare()

	def test_missing_fragments_and_unstaged_evidence(self):
		for Fields in (dict(body="@missing.tex"), dict(evidence=["../source"])):
			with self.assertRaises(ValueError):
				gate.check_material(dict(facts=[Fields]), {}, Path("."))

	def target(self, Extra, Kind="theorem", Status="matched", Stale=False):
		Raw = json.dumps(dict(project_root=str(self.Root), environment=dict(lean_version="test"),
			run_id="x", machine_verification_passed=True, input_hashes={"Main.lean":"digest"},
			target=dict(declaration="Ext" if Kind == "axiom" else "Result", kind=Kind,
				unexpected_axioms=Extra, comparison=dict(status=Status), identity_mismatches=[],
				unsafe_dependencies=[], unknown_dependencies=[], expected_statement=dict(axioms=[]),
				imported_modules={}, actual_type="True", universes=[], axioms=Extra,
				semantic_sha256="s", environment_sha256="e", type_sha256="t", module="Main",
				file="Main.lean", expected_type="True"),
			root_closure=dict(status="open", unproved_or_untrusted_leaves=Extra),
			evidence=dict(input_sha256="input", snapshot_sha256="snapshot", run_directory=str(self.Root)))).encode()
		Manifest = self.Root / "run"
		Manifest.write_bytes(Raw)
		Check = dict(manifest_sha256=gate.hash_bytes(Raw), exact_root_passed=not Extra,
			reasons=["root_not_closed"] if Extra else [])
		def checked(PathName, *, Capture):
			Capture.update(json.loads(PathName.read_bytes()))
			return Check
		with patch.object(gate, "recheck_manifest", side_effect=checked), \
			patch.object(gate, "current_module_resolution", return_value=["stale"] if Stale else []):
			return gate.checked_target(Manifest, False)[2]

	def test_relative_proof_never_upgrades_strict_closure(self):
		self.assertTrue(self.target([])["exact_root_passed"])
		self.assertFalse(self.target(["Ext"])["exact_root_passed"])

	def test_open_does_not_hide_mismatch_or_stale_imports(self):
		for Kw in (dict(Kind="axiom"), dict(Status="mismatched"), dict(Stale=True)):
			with self.assertRaises(ValueError):
				self.target(["Ext"], **Kw)
		for Hole in ("sorryAx", "Lean.trustCompiler", "Lean.ofReduceBool", "LeanVerifyV2.expected_statement"):
			with self.assertRaises(ValueError):
				self.target([Hole])

	def stub(self, File, Citation, Trace=None, Scopes=None):
		Name = "Ext" if Citation else "Result"
		Source = self.Root / "Main.lean"
		Digest = gate.hash_bytes(Source.read_bytes())
		Record = dict(declaration=Name, external_axioms=["Ext"], source_sha256=Digest,
			input_snapshot_sha256=gate.hash_bytes((self.Root / "input-snapshot.json").read_bytes()))
		return dict(declaration=Name), (self.Root, "snapshot"), Record, Source, {"Main.lean":Digest}, self.Root

	def test_both_evidence_requirements_and_exact_inventory(self):
		with patch.object(gate, "checked_target", side_effect=self.stub):
			Blind, Claims, _, _, Summary, *_ = self.prepare()
			self.assertEqual(Summary["status"], "LEAN_WITH_EXTERNAL_AXIOMS")
			self.assertEqual([C["id"] for C in Claims], ["fact:T", "citation:Ext", "coverage"])
			self.assertEqual([I["role"] for I in Blind["inputs"]], ["formal-statement"])
			for Values in (dict(library_result="available"), dict(search="source"), dict(locator=" ")):
				with patch.dict(self.Cite, Values), self.assertRaises(ValueError):
					self.prepare()
			with patch.dict(self.Fact, external_axioms=[]), self.assertRaises(ValueError):
				self.prepare()
			with patch.dict(self.Plan, citations={}), self.assertRaises(ValueError):
				self.prepare()
			(self.Root / "stage/extra.lean").write_text("theorem omitted : True := by sorry")
			with self.assertRaises(ValueError):
				self.prepare()

	def test_comparison_sheet_freezes_the_statement_proof_and_original(self):
		(self.Root / "stage/text.txt").write_text("Exact statement")
		(self.Root / "stage/proof.md").write_text("Exact proof")
		self.Fact.update(statement="@text.txt",body="@proof.md")
		with patch.object(gate,"checked_target",side_effect=self.stub):
			_, _, _, _, Summary, *_ = self.prepare()
			self.assertEqual(Summary["roots"]["T"]["statement"],"Exact statement")
			self.assertEqual(Summary["roots"]["T"]["proof_files"],{"proof.md":gate.hash_bytes(b"Exact proof")})
			self.assertEqual(Summary["citations"]["Ext"]["confirmation_sha256"],gate.hash_bytes(b"source"))
			self.assertEqual(Summary["roots"]["T"]["proof_locators"],{"proof.md":"L1"})
			self.Plan["proofs"] = {"T":{"proof.md":"L2"}}
			with self.assertRaisesRegex(ValueError,"outside staged text"):
				self.prepare()
			self.Plan["proofs"] = {"T":{"outside.md":"§1"}}
			with self.assertRaises(ValueError):
				self.prepare()

	def test_appendix_uses_each_roots_actual_axioms_and_reviewed_sources(self):
		Summary = dict(files={},roots={"A":dict(declaration="First",external_axioms=[]),
			"B":dict(declaration="Other",external_axioms=["Ext"])},
			declarations=[dict(declaration="First",axioms=[]),
				dict(declaration="Other",axioms=["propext","Ext"])],
			citations={"Ext":dict(citation="Book <2nd ed.>",locator="p.3, Thm. 1")})
		for Lang,Empty in (("zh","基础公理: 无"),("en","Foundations: None")):
			Page = gate.coverage_page(Summary,Lang).decode()
			self.assertIn("A · "+Empty,Page)
			self.assertIn("Book &lt;2nd ed.&gt; · p.3, Thm. 1",Page)
			self.assertIn("B | <code>Other</code> | <code>Ext</code>",Page)
			self.assertIn("propext",Page)
			self.assertNotIn("Classical.choice",Page)

	def test_desk_handoff_only_exports_matching_reports(self):
		Packet = self.Root/"export"
		Data = dict(catalog_goal="T",roots={"T":{"declaration":"Demo.t","external_axioms":[],"statement":"Scope"}},
			files={"brief.json":"test"})
		Reports = {}
		for Role in ("readback","review"):
			Data[Role] = Role
			Dir = self.Root/Role
			Dir.mkdir()
			Raw = json.dumps(dict(packet_sha256=Role)).encode()
			(Dir/"report.json").write_bytes(Raw)
			(Dir/"receipt.json").write_text(json.dumps(dict(report_sha256=gate.hash_bytes(Raw))))
			(Dir/"completion.json").write_bytes(b"private")
			Reports[Role] = Dir/"report.json"
		gate.desk_attachments(Packet,Data,self.Plan,Reports,review)
		self.assertFalse(list(Packet.rglob("completion.json")))
		self.assertEqual(len(list(Packet.rglob("report.json"))),2)
		self.assertEqual(review.read_json(Packet/"registration.json")["formal"]["declaration"],"Demo.t")
		Reports["review"].write_text("{}")
		with self.assertRaisesRegex(ValueError,"changed independent report"):
			gate.desk_attachments(self.Root/"second",Data,self.Plan,Reports,review)

	def test_auxiliary_links_stop_at_first_known_proof_per_branch(self):
		Wire = gate.workflow()
		Claims = [dict(id="Paper",needs=["P","Q"])]
		for K in "PQR":
			Claims.append(dict(id=K,formal=dict(declaration="Old."+K)))
		Brief = dict(claims=Claims)
		Roots = {K:dict(declaration="New."+K) for K in ["Paper","Lemma","Extra","Plain"]}
		Bodies = {"New.Paper":["New.Lemma","Old.Q"],"New.Lemma":["wrapper"],
			"wrapper":["Old.P"],"Old.P":["Old.R"],"Old.Q":["Old.R"],"New.Extra":["Old.R"],"New.Plain":[]}
		Trace = {K:dict(bodies=Bodies) for K in Bodies}
		def inspect():
			return gate.part_inputs(Wire,Brief,"Paper",Roots,Trace)
		self.assertEqual(inspect(),dict(Lemma=["P"],Extra=["R"],Plain=[]))
		Claims[0]["needs"].append("R")
		with self.assertRaisesRegex(ValueError,"not a direct"):
			inspect()
		Claims[0]["needs"].remove("R")
		Claims[0]["needs"].remove("P")
		with self.assertRaisesRegex(ValueError,"dependencies"):
			inspect()
		Claims[0]["needs"].append("P")
		Claims.append(dict(id="Other",formal=dict(declaration="Old.R")))
		with self.assertRaisesRegex(ValueError,"ambiguous"):
			inspect()
		Claims.pop()
		del Bodies["New.Plain"]
		with self.assertRaisesRegex(ValueError,"missing proof-term"):
			inspect()

	def test_module_set_excludes_unloaded_siblings_and_checks_loaded_file(self):
		Fact = dict(declaration="X.t",file="X.lean",source_sha256="x")
		Obj = str(self.Root/"lib"/"A.olean")
		Trace = dict(inputs={"X.lean":"x","A.lean":"a","Other.lean":"unused"},
			modules={"A":Obj},artifacts={"A":dict(path=Obj,sha256="loaded")},compiled={Obj:"loaded"})
		self.assertEqual(gate.module_inputs(Fact,Trace),{"X.lean":"x","A.lean":"a"})
		Trace["compiled"][Obj]="other"
		with self.assertRaisesRegex(ValueError,"compiled module"):
			gate.module_inputs(Fact,Trace)

	def test_premise_requires_body_use_and_exact_compiled_source(self):
		Pathname = str(self.Root/"lib/Old.olean")
		F = dict(declaration="Old.bound",file="Old.lean",source_sha256="p",run_id="before")
		T = dict(bodies={"new":["wrapper"],"wrapper":["Old.bound"]},modules={"Old":Pathname},
			artifacts={"Old":dict(path=Pathname,sha256="object")},compiled={Pathname:"object"},inputs={"Old.lean":"p"})
		def link():
			return gate.import_link(self.Root,"new",{"new":T},F)
		self.assertEqual(link()["use"],"via-proof")
		Evidence = {}
		gate.import_link(self.Root,"new",{"new":T},dict(F,manifest_sha256="prior"),Evidence)
		self.assertEqual(Evidence,dict(origin="same-build",source="Old.lean",source_sha256="p",
			module="Old",compiled_olean_sha256="object",loaded_olean_sha256="object",
			proof_use=["new","wrapper","Old.bound"],prior_run_id="before",prior_manifest_sha256="prior"))
		for Change in [dict(bodies={"new":[]}),dict(inputs={"Old.lean":"wrong"}),dict(artifacts={}),
			dict(modules={"Old":"other.olean"}),dict(compiled={Pathname:"wrong"})]:
			with patch.dict(T,Change),self.assertRaises(ValueError):
				link()

	def test_prebuilt_requires_original_sealed_output_not_similar_source(self):
		Lib = self.Root/"lean-verification-runs/before/lib"
		Lib.mkdir(parents=True)
		Pathname = str(Lib/"Old.olean")
		T = dict(bodies={"new":["bound"]},modules={"Old":Pathname},artifacts={"Old":dict(
			path=Pathname,sha256="object")},compiled={},inputs={})
		Manifest = self.Root/"run-manifest.json"
		Manifest.write_text(json.dumps(dict(run_id="before",target=dict(module="Old",declaration="bound",
			file="Old.lean"),input_hashes={"Old.lean":"p"},evidence=dict(compiled_artifacts={Pathname:"object"}))))
		F = dict(declaration="bound",file="Old.lean",source_sha256="p",run_id="before",
			manifest_sha256=gate.hash_bytes(Manifest.read_bytes()))
		def link():
			return gate.import_link(self.Root,"new",{"new":T},F)
		self.assertEqual(link()["origin"],"sealed-build")
		Evidence = {}
		gate.import_link(self.Root,"new",{"new":T},F,Evidence)
		self.assertEqual(Evidence["origin"],"sealed-build")
		self.assertEqual(Evidence["source_sha256"],"p")
		self.assertEqual(Evidence["compiled_olean_sha256"],Evidence["loaded_olean_sha256"])
		self.assertEqual(Evidence["proof_use"],["new","bound"])
		self.assertNotIn(str(self.Root),json.dumps(Evidence))
		with patch.dict(F,source_sha256="wrong"),self.assertRaises(ValueError):
			link()
		with patch.dict(T["artifacts"]["Old"],ir=["body","sig"]),self.assertRaisesRegex(ValueError,"IR artifacts"):
			link()
		(self.Root/"run-index.json").write_text('{"run_id":"other"}')
		self.assertEqual(link()["origin"],"sealed-build")
		Manifest.write_text("{}")
		with self.assertRaises(ValueError):
			link()
		Manifest = Lib.parent/"run-manifest.json"
		Manifest.write_text(json.dumps(dict(run_id="before",target=dict(module="Old",declaration="bound",
			file="Old.lean"),input_hashes={"Old.lean":"p"},evidence=dict(isolated_run=True,compiled_artifacts={Pathname:"object"}))))
		F["manifest_sha256"] = gate.hash_bytes(Manifest.read_bytes())
		with self.assertRaises(ValueError):
			link()
		def update():
			F["manifest_sha256"] = gate.hash_bytes(Manifest.read_bytes())
			(self.Root/"run-index.json").write_text(json.dumps(dict(schema="lean-isolated-run/v1",
				run_id="before",manifest_sha256=F["manifest_sha256"])))
		update()
		self.assertEqual(link()["origin"],"sealed-build")
		Run = json.loads(Manifest.read_bytes())
		for Sig in (None,"signature"):
			Compiled = Run["evidence"]["compiled_artifacts"]
			Compiled[str(Lib/"Old.ir")] = "body"
			if(Sig):
				Compiled[str(Lib/"Old.ir.sig")] = Sig
			Manifest.write_text(json.dumps(Run))
			update()
			Loaded = T["artifacts"]["Old"]
			with patch.dict(Loaded,ir=["body",Sig]):
				self.assertEqual(link()["origin"],"sealed-build")
			with patch.dict(Loaded,ir=["body","different"]),self.assertRaisesRegex(ValueError,"IR artifacts"):
				link()

	def test_unsigned_approval_file_does_not_count(self):
		(self.Root / "stage/report.json").write_text('{"verdict":"APPROVED"}')
		with self.assertRaises((OSError, ValueError)):
			gate.approved(self.Root, review, {}, "stage")


if(__name__ == "__main__"):
	unittest.main()
