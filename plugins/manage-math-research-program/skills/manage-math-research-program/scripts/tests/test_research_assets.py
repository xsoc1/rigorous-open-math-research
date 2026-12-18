"""Asset handoff tests. Synthetic receipts test binding, not mathematical correctness."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from argparse import Namespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_assets as assets
import research_catalog as catalog
import research_library as library
import research_corrections as corrections


class AssetTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.Registry = self.Base / "catalog.json"
		self.Registry.write_text('{"a":"a","b":"b","c":"c"}')
		for Alias in "abc":
			Root = self.Base / Alias
			Root.mkdir()
			library.save_card(Root, dict(tool_id="shared", title="positive boundary", content="x > 0", conditions=["x > 0"]))
			library.make_index(Root)
			self.op("pin", Alias, kind="method")

	def op(self, Command, Alias="a", **Kw):
		Key = Alias + ":shared" if len(Alias) == 1 else Alias
		return assets.run(self.Registry, Namespace(command=Command, key=Key, **Kw))

	def link(self, Left, Right, Kind="depends_on"):
		return self.op("link", Left, target=Right+":shared", relation=Kind, basis="first reduction, line 7")

	def promote(self, Reading=True):
		return self.op("promote", "a", consumer="b:shared", reason="tested transfer", reading=Reading)

	def test_no_merging_by_bytes_or_title(self):
		Index = self.op("inventory")
		self.assertEqual(Index["same_bytes"], [["a:shared","b:shared","c:shared"]])
		self.assertEqual(len(assets.load(self.Registry)["nodes"]), 3)
		self.link("b", "a", "method_analogy")
		(self.Base / "a/tools/shared.md").unlink()
		self.assertEqual(self.op("trace","b")["blocked"], {})
		self.assertEqual(len(catalog.catalog(self.Registry,"boundary")["hits"]), 2)

	def test_cascade_on_real_retraction_and_cycle_refusal(self):
		self.link("b","a")
		self.link("c","b")
		with self.assertRaisesRegex(ValueError, "cyclic"):
			self.link("a","c")
		self.assertEqual(len(catalog.catalog(self.Registry,"positive")["hits"]), 3)
		Root = self.Base / "a"
		Info = library.read_card(Root,"tools/shared.md")
		(Root / "e.txt").write_text("failed")
		corrections.register_issue(Root, dict(issue_id="old-a", origin="external", reporter="review",
			summary="counterexample", disposition="retracted", evidence=[dict(path="e.txt",locator="1")],
			targets=[dict(location=Info["location"],sha256=Info["sha256"])]))
		Trace = self.op("trace")
		self.assertEqual(len(Trace["consumers"]), 2)
		self.assertEqual(len(Trace["blocked"]), 3)
		self.assertFalse(catalog.catalog(self.Registry,"positive")["hits"])
		with self.assertRaises(ValueError):
			self.op("borrow","c",reading=True,out=self.Base/"no")

	def test_new_revision_does_not_fulfil_old_edge_or_inherit_approval(self):
		self.link("b","a")
		Old = self.op("trace")["revisions"][0]
		Root = self.Base / "a"
		library.save_card(Root, dict(content="y > 0",title="new",conditions=["y > 0"],
			evidence_status="CANDIDATE"), "tools/shared.md", Old.split("@")[1])
		library.make_index(Root)
		New = self.op("pin",kind="construction")
		self.assertNotEqual(New["revision"], Old)
		self.assertEqual(len(self.op("trace")["revisions"]), 2)
		self.assertFalse(self.op("trace",New["revision"])["consumers"])
		self.assertFalse(catalog.catalog(self.Registry,"positive",Name="b")["hits"])

	def test_archive_is_not_a_fallback_and_rejects_corruption(self):
		with self.assertRaises(ValueError):
			self.promote()
		self.link("b","a")
		Pack = self.promote()
		self.assertEqual(Pack,self.promote())
		Id = assets.revision(Pack["asset"])
		self.Registry.write_text('{"b":"b","c":"c"}')
		with self.assertRaises(ValueError):
			self.op("extract",Id,out=self.Base/"absent",history=False)
		Read = self.op("extract",Id,out=self.Base/"out",history=True)
		self.assertIn("HISTORY_ONLY",Read["trust"])
		with self.assertRaises(ValueError):
			self.op("extract",Id,out=self.Base/"out",history=True)
		assets.blob(assets.graph_path(self.Registry).parent, Pack["files"]["card.md"]).write_text("broken")
		with self.assertRaisesRegex(ValueError, "corrupt"):
			self.op("extract",Id,out=self.Base/"other",history=True)
		self.assertFalse((self.Base/"other").exists())

	def test_status_and_analogy_do_not_certify_proofs(self):
		self.link("b","a","method_analogy")
		with self.assertRaises(ValueError):
			self.promote(False)
		self.link("b","a")
		with self.assertRaises((KeyError,ValueError)):
			self.promote(False)
		self.assertFalse(self.op("shelf")["packages"])

	def test_lost_graph_not_empty(self):
		assets.graph_path(self.Registry).unlink()
		with self.assertRaisesRegex(ValueError, "missing graph"):
			catalog.catalog(self.Registry,"boundary")

	def test_lost_shelf_cannot_reenable_dependent(self):
		self.link("b", "a")
		(self.Base / "a/tools/shared.md").unlink()
		self.assertFalse(catalog.catalog(self.Registry,"positive",Name="b")["hits"])
		assets.graph_path(self.Registry).parent.rename(self.Base / "backup")
		with self.assertRaisesRegex(ValueError, "missing graph"):
			catalog.catalog(self.Registry,"positive",Name="b")
		with self.assertRaisesRegex(ValueError, "missing graph"):
			self.op("pin","b",kind="method")

	def proof(self, Reviewers):
		Root = self.Base / "a"
		Cert, Main, Brief = assets.PROOF
		(Root / Main).parent.mkdir(parents=True, exist_ok=True)
		(Root / Main).write_bytes(b"example : True := trivial")
		(Root / Brief).write_bytes(library.json_bytes(dict(facts=[dict(id="f",kind="proof",statement="True")])))
		Files = {Path(P).name: library.digest((Root/P).read_bytes()) for P in (Main, Brief)}
		Common = dict(declaration="result", semantic_sha256="semantic", environment_sha256="env")
		Record = dict(Common, file="Main.lean",source_sha256=Files["Main.lean"],external_axioms=[],
			expected_type="True",exact_root_passed=True,machine_verification_passed=True)
		(Root / Cert).write_bytes(library.json_bytes(dict(schema="lean-submission/v1",status="LEAN_STRICT",
			reviewers=Reviewers,readback="one",review="two",files=Files,roots={"f":Record},
			citations={},declarations=[dict(Common,axioms=[],lean_version="test")])))
		return Root, dict(evidence=[dict(path=P,locator="f" if P == Brief else "result",
			sha256=library.digest((Root/P).read_bytes())) for P in assets.PROOF])

	def test_proof_rejects_ambiguous_locators_in_any_order(self):
		Root, Row = self.proof(["A","B"])
		self.assertEqual(assets.proof_files(Root, Row)[1]["fact"], "f")
		for Ref in Row["evidence"]:
			Other = [dict(Ref,locator="other")]
			for Group in (Other + Row["evidence"], Row["evidence"] + Other):
				with self.assertRaisesRegex(ValueError, "unique proof reference"):
					assets.proof_files(Root, dict(evidence=Group))

	def test_inventory_flags_shared_source_not_an_implicit_dependency(self):
		Root, Row = self.proof(["A","B"])
		for Name in ("one","two"):
			library.save_card(Root, dict(tool_id=Name,title=Name,content=Name,
				evidence=[dict(Row["evidence"][1],locator=Name)]))
		library.make_index(Root)
		Group, = self.op("inventory")["shared_lean_sources"].values()
		self.assertEqual(set(Group.values()), {"one","two"})
		self.assertEqual(assets.load(self.Registry)["edges"], [])

	def test_reviewer_identities_must_be_two_distinct_strings(self):
		for Ids in ("AB", {"A":1, "B":2}, ["A","A"], ["A"," "], ["A",0], ["A","B","A"], ["A"," A"]):
			with self.subTest(Ids=Ids), self.assertRaisesRegex(ValueError, "two distinct"):
				assets.proof_files(*self.proof(Ids))

	def test_display_fallback_does_not_silence_inherited_conditions(self):
		Root = self.Base / "a"
		PathValue = Root / "index/tools.json"
		Index = library.read_json(PathValue)
		Card = Index["items"][0]
		Card.update(metadata_view="old",kind="made-up-method",summary="fabricated")
		PathValue.write_text(json.dumps(Index))
		self.assertFalse(catalog.catalog(self.Registry,"fabricated",Name="a")["hits"])
		Lead, = catalog.catalog(self.Registry,"positive",Name="a")["hits"]
		self.assertIn("kind",Lead["ignored_index_labels"])
		Card["field_provenance"]["conditions"]["body_sha256"] = "wrong"
		PathValue.write_text(json.dumps(Index))
		self.assertFalse(catalog.catalog(self.Registry,"positive",Name="a")["hits"])


if(__name__ == "__main__"):
	unittest.main()
