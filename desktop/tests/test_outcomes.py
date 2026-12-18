"""Reader safety and version boundaries, independent of any live project."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESK / "core"),str(DESK.parent / "plugins/math-research-workflow/scripts")]
import desk
import research_state
import result_record


class OutcomeTests(unittest.TestCase):
	def setUp(self):
		Temp = TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Root = Path(Temp.name).resolve()
		(self.Root/"state").mkdir()
		self.Rows = {}
		for Key, Needs in (("A",[]),("B",["A"]),("C",["B"]),("Q",[])):
			File = self.Root/(Key+".md")
			File.write_text("proof for "+Key,encoding="utf-8")
			Row = dict(id=Key,title=Key+" title",kind="lemma",text=Key+" statement",needs=Needs,
				files=[dict(path=File.name,role="proof",locator="L1",sha256=research_state.file_hash(File))])
			self.Rows[Key] = Row
			result_record.bind(Row,self.Rows)
		self.Rows["B"]["links"] = [dict(id="Q",type="question")]

	def snapshot(self):
		(self.Root/"state/claims.json").write_text(json.dumps({"schema":"mathdesk/claims-v1",
			"claims":list(self.Rows.values())}),encoding="utf-8")
		Data = desk.snapshot(self.Root)
		self.assertEqual(Data["warnings"],[])
		return {R["id"]:R for R in Data["claims"]}

	def codes(self):
		return [R["check"]["code"] for R in self.snapshot().values()]

	def test_context_and_titles_do_not_change_proof(self):
		self.Rows["A"]["title"]="New title"
		self.assertEqual(self.codes(),["none"]*4)
		Rows=self.snapshot()
		self.assertEqual(Rows["C"]["closure"],["C","B","A"])
		self.assertEqual(Rows["Q"]["context"],[dict(id="B",label="相关工作")])
		with self.assertRaises(ValueError):
			result_record.bind(self.Rows["A"],self.Rows)

	def test_stale_is_transitive_but_context_is_not_a_premise(self):
		self.Rows["A"]["text"]="New statement"
		self.assertEqual(self.codes(),["stale","stale","stale","none"])
		self.Rows["A"]["kind"]="withdrawn"
		self.assertEqual(self.codes(),["withdrawn","stale","stale","none"])

	def test_file_or_label_is_not_a_formal_review(self):
		Node=self.Rows["Q"]
		del Node["binding"]
		for Name,Role in (("test.lean","lean"),("LEAN.json","build")):
			File=self.Root/Name
			File.write_text('{"status":"LEAN_STRICT"}',encoding="utf-8")
			Node["files"].append(dict(path=Name,role=Role,sha256=research_state.file_hash(File)))
		self.assertEqual(self.codes()[-1],"pending")
		Node["formal"]=dict(root="Q",declaration="MadeUp",coverage="full",scope="all")
		result_record.bind(Node,self.Rows)
		self.assertEqual(self.codes()[-1],"stale")

	def test_line_and_premise_change_are_not_a_rename(self):
		self.Rows["B"]["files"][0]["locator"]="L2"
		self.assertEqual(self.codes(),["none","stale","stale","none"])
		self.Rows["B"]["files"][0]["locator"]="L1"
		self.Rows["B"]["needs"]=[]
		self.assertEqual(self.codes(),["none","stale","stale","none"])
