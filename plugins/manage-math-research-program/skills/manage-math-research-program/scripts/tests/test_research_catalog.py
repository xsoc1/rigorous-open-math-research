#!/usr/bin/env python3
"""Cross-project discovery uses live cards and the existing correction gate."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_catalog as desk
import research_corrections as corrections
import research_library as library


class CatalogTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.File = self.Base / "work.json"
		self.Root = self.Base / "a"
		self.File.write_text('{"a":"a","b":"b"}')
		for Name in "ab":
			Root = self.Base / Name
			Root.mkdir()
			(Root / "lemma.txt").write_text("lemma")
			self.Card = library.save_card(Root, dict(tool_id="same", title="Jacobian 极限环筛选",
				conditions=["bounded"], content="A reading hint", evidence=[dict(path="lemma.txt", locator="1")]))
			library.make_index(Root)

	def test_aliases_literal_queries_and_warm_path(self):
		self.assertEqual(desk.catalog(self.File)["sync"]["written"], 2)
		with mock.patch.object(desk, "pointers", side_effect=AssertionError), mock.patch.object(library, "read_card", wraps=library.read_card) as Read:
			Hits = desk.catalog(self.File, "jacOBian 极限环", 1)
			self.assertEqual(Read.call_count, 1)
			self.assertTrue(Hits["more_candidates"])
		self.assertEqual([Hit["project"] for Hit in desk.catalog(self.File, "筛选")["hits"]], ["a", "b"])
		self.assertEqual(desk.catalog(self.File, "极限", Name="b")["hits"][0]["conditions"], ["bounded"])
		self.assertFalse(desk.catalog(self.File, '" OR *')["hits"])
		with self.assertRaises(ValueError):
			desk.catalog(self.File, " ", 1)

	def test_changed_row_removal_and_project_retirement(self):
		desk.catalog(self.File)
		New = library.save_card(self.Root, dict(tool_id="added", content="Tauberian"))
		library.make_index(self.Root)
		Result = desk.catalog(self.File, "Tauberian")
		self.assertEqual(Result["sync"]["written"], 1)
		self.assertEqual(Result["sync"]["unchanged"], ["b"])
		self.assertEqual(Result["hits"][0]["tool_id"], "added")
		(self.Root / New["location"]).unlink()
		library.make_index(self.Root)
		self.File.write_text('{"a":"a"}')
		Result = desk.catalog(self.File, "Tauberian")
		self.assertEqual(Result["sync"]["removed"], 2)
		self.assertEqual(Result["sync"]["written"], 0)
		self.assertFalse(Result["hits"])

	def test_one_validation_per_locked_batch_and_no_reuse_after_unlock(self):
		library.save_card(self.Root, dict(content="Jacobian of a second map", evidence=[dict(path="lemma.txt", locator="1")]))
		library.make_index(self.Root)
		with mock.patch.object(corrections, "read_versions", wraps=corrections.read_versions) as Reads:
			self.assertEqual(len(desk.catalog(self.File, "Jacobian", Name="a")["hits"]), 2)
			self.assertEqual(Reads.call_count, 1)
			(self.Root / "lemma.txt").write_text("correction")
			self.assertFalse(desk.catalog(self.File, "Jacobian", Name="a")["hits"])
			self.assertEqual(Reads.call_count, 2)
		with library.writer_lock(library.library_root(self.Root)):
			self.assertFalse(desk.catalog(self.File, "Jacobian", Name="a")["hits"])

	def test_failure_in_read_batch_does_not_leak_the_snapshot(self):
		with self.assertRaisesRegex(ValueError, "test interrupt"):
			with corrections.read_batch(self.Root):
				with mock.patch.object(corrections, "load_store", wraps=corrections.load_store) as Load:
					corrections.store_for_read(self.Base / "b")
					Load.assert_called_once_with(self.Base / "b")
				raise ValueError("test interrupt")
		with mock.patch.object(corrections, "load_store", wraps=corrections.load_store) as Load:
			corrections.store_for_read(self.Root)
			Load.assert_called_once_with(self.Root)

	def test_stale_card_and_stale_evidence_never_return(self):
		desk.catalog(self.File)
		(self.Root / self.Card["location"]).write_text("different")
		(self.Base / "b/lemma.txt").write_text("changed")
		Result = desk.catalog(self.File, "Jacobian")
		self.assertEqual(len(Result["withheld"]), 2)
		self.assertFalse(Result["hits"])

	def test_retraction_with_stale_index_and_cache(self):
		desk.catalog(self.File)
		Index = self.Root / desk.INDEX
		Bytes = Index.read_bytes()
		(self.Root / "audit.txt").write_text("wrong applicability")
		corrections.register_issue(self.Root, dict(issue_id="audit-a", origin="external", reporter="test",
			summary="Invalid claim", disposition="retracted", evidence=[dict(path="audit.txt", locator="1")],
			targets=[dict(location=self.Card["location"], sha256=self.Card["sha256"])]))
		Index.write_bytes(Bytes)
		Result = desk.catalog(self.File, "Jacobian")
		self.assertEqual([Hit["project"] for Hit in Result["hits"]], ["b"])
		self.assertIn("REUSE_BLOCKED", Result["withheld"][0]["reason"])

	def test_unavailable_project_and_forged_title(self):
		desk.catalog(self.File)
		Index = self.Root / desk.INDEX
		Index.write_text("malformed")
		Result = desk.catalog(self.File, "Jacobian")
		self.assertIn("a", Result["sync"]["unavailable"])
		self.assertEqual(len(Result["hits"]), 1)
		Other = self.Base / "b" / desk.INDEX
		Data = library.read_json(Other)
		Data["items"][0]["title"] = "fiction"
		Other.write_text(json.dumps(Data))
		self.assertFalse(desk.catalog(self.File, "fiction", Force=True)["hits"])


if(__name__ == "__main__"):
	unittest.main()
