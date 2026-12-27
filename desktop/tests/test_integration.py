"""Real Git objects, simulated network. The integration reader may not alter Git state."""
import copy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

Desk = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parents[2]/"core"),str(Desk/"core"),str(Desk.parent/"plugins/math-research-workflow/scripts")]
import integration
import merged_results as merged
import research_notes as notes
import research_state as state
import result_record as record


class IntegrationTests(unittest.TestCase):
	def setUp(self):
		Space = tempfile.TemporaryDirectory()
		self.addCleanup(Space.cleanup)
		self.Base = Path(Space.name).resolve()/"base"
		(self.Base/"state").mkdir(parents=True)
		self.add(self.Base,"A",[])

	def add(self, Root, Key, Parents, Name=None):
		Doc = merged.document(Root,merged.CLAIMS) or dict(schema="mathdesk/claims-v1",claims=[])
		Body = (Key+" proof").encode()
		File = Name or Key+".md"
		(Root/File).write_bytes(Body)
		R = dict(id=Key,title=Key+" title",text=Key+" statement",kind="lemma",needs=Parents,
			files=[dict(path=File,role="proof",locator="proof",sha256=state.file_hash(Root/File))])
		record.bind(R,{V["id"]:V for V in Doc["claims"]})
		Doc["claims"].append(R)
		(Root/merged.CLAIMS).write_bytes(state.json_bytes(Doc))

	def test_an_ignored_local_helper_is_not_a_remote_original(self):
		from types import SimpleNamespace
		View = SimpleNamespace(root=self.Base,remote={},local={})
		(self.Base/"Helper.lean").write_text("def v := 3")
		Inputs = {"A":{"Helper.lean":state.file_hash(self.Base/"Helper.lean")}}
		self.assertEqual(integration.Snapshot.source_issues(View,Inputs),{"A"})

	def test_supplement_correction_survives_focused_reuse(self):
		self.add(self.Base,"B",[])
		self.add(self.Base,"G",["A"])
		Doc = merged.document(self.Base,merged.CLAIMS)
		A,B,G = Doc["claims"]
		B["links"] = [dict(type="corrects",id="A")]
		G["formal"] = dict(root="G",declaration="G",scope="whole",coverage="full")
		G["paper_needs"] = {"B":record.signature(B)}
		del G["binding"]
		record.bind(G,{"A":A,"B":B})
		(self.Base/merged.CLAIMS).write_bytes(state.json_bytes(Doc))
		Rows = merged.index(Doc)
		Rows["B"].pop("links")
		ById = {R["id"]:R for R in merged.catalog(Rows,Rows,{"B.md"})}
		self.assertFalse(ById["G"]["checkable"])
		self.assertEqual(ById["G"]["needs"],["A"])
		Report = merged.reuse(self.Base,"G")
		self.assertEqual({R["id"] for R in Report["chain"]},{"A","B","G"})
		self.assertIn("A · 已有更正或反驳，请先核对修订",Report["blockers"])

	def test_three_way_keeps_parallel_claims_without_writing(self):
		Left,Right = [Path(shutil.copytree(self.Base,self.Base.parent/K)) for K in ("left","right")]
		for R,K in [(Left,"B"),(Right,"C")]:
			self.add(R,K,["A"])
			(R/merged.READING).write_bytes(state.json_bytes(merged.materials.manifest([
				dict(group="手稿",usage="source",title="original",claims=[K],path="A.md")])))
		Candidate = merged.combine(self.Base,Left,Right)
		self.assertEqual(set(merged.index(Candidate[merged.CLAIMS])),{"A","B","C"})
		self.assertEqual(Candidate[merged.READING]["items"][0]["claims"],["B","C"])
		self.assertEqual(merged.combine(self.Base,Left,Right),Candidate)
		self.assertNotIn("C",merged.index(merged.document(Left,merged.CLAIMS)))
		self.add(Right,"B",["C"])
		with self.assertRaisesRegex(ValueError,"同编号"):
			merged.combine(self.Base,Left,Right)

	def test_original_collision_and_deleted_premise(self):
		Other = Path(shutil.copytree(self.Base,self.Base.parent/"other"))
		(Other/"A.md").write_text("other")
		with self.assertRaisesRegex(ValueError,"原件内容冲突"):
			merged.combine(self.Base,self.Base,Other)
		self.add(Other,"B",["A"])
		Rows = merged.index(merged.document(Other,merged.CLAIMS))
		Delta = merged.catalog(Rows,{"B":Rows["B"]},set())
		self.assertEqual(Delta[0]["status"],"前提待核")
		self.assertFalse(Delta[0]["checkable"])
		Check = merged.reuse(Other,"B")
		self.assertEqual(Check["status"],"仅供研究")
		self.assertTrue(any("A.md" in S for S in Check["blockers"]))

	def test_dispute_not_title_invalidates_downstream(self):
		self.add(self.Base,"B",["A"])
		Rows = merged.index(merged.document(self.Base,merged.CLAIMS))
		Remote = copy.deepcopy(Rows)
		Remote["A"]["title"] = "clearer"
		self.assertEqual(merged.changes(Rows,Remote,set()),set())
		Remote["B"]["links"] = [dict(type="refutes",id="A")]
		self.assertFalse(any(R["checkable"] for R in merged.catalog(Rows,Remote,set())))
		self.assertEqual(merged.changes(Rows,Rows,{"A.md"}),{"A"})
		After = merged.catalog(Rows,Rows,set(),Rows,Drift={"A"})
		self.assertEqual([R["status"] for R in After],["合入后已变化","前提待核"])

	def test_survey_integrity_is_portable(self):
		(self.Base/"docs").mkdir()
		(self.Base/notes.PAPER).write_text("# Survey\n\n[statement](#claim-A)",encoding="utf8")
		notes.apply(self.Base,dict(sync="*"))
		Proof = self.Base/"A.md"
		os.utime(Proof,(100,100))
		self.assertFalse(notes.summary(self.Base)["revisit"])
		Proof.write_bytes(b"Z proof")
		os.utime(Proof,(100,100))
		self.assertTrue(notes.summary(self.Base)["revisit"])

	def test_snapshot_keeps_worktree_and_distinguishes_merge_from_tip(self):
		def git(*Args):
			return subprocess.check_output(["git","-C",str(self.Base),"-c","user.name=Fixture",
				"-c","user.email=fixture@example.invalid","-c","commit.gpgsign=false",*Args]).decode().strip()
		def commit():
			git("add",".")
			git("commit","-qm","snapshot")
			return git("rev-parse","HEAD")
		git("init","-q","-b","main")
		Before = commit()
		self.add(self.Base,"B",["A"])
		Merge = commit()
		(self.Base/"A.md").write_text("changed")
		Head = commit()
		(self.Base/"local.md").write_text("work in progress")
		git("add","local.md")
		(self.Base/"local.md").write_text("unstaged")
		Raw = git("status","--porcelain")
		Saved = dict(remote=Head,merged=Merge,before=Before,number=5)
		def run(Op, **Kw):
			with patch.object(integration,"pins",return_value=dict(Saved)):
				return integration.dispatch(self.Base,{},dict(op="board-"+Op,number=5,**Kw))
		Data = run("versions")
		self.assertNotIn("error",Data)  # Reserved for fatal failures by the native bridge.
		self.assertEqual(Data["warning"],"")
		self.assertEqual(Data["rows"][0]["status"],"前提待核")
		self.assertEqual(next(F for F in Data["files"] if F["path"]=="local.md")["work"],"AM")
		Pin = Data["pin"]
		with self.assertRaises(ValueError):
			run("reuse",pin=Pin,key="B")
		with self.assertRaises(ValueError):
			run("file",pin=Pin,path="../a",view="work")
		with self.assertRaises(ValueError):
			run("file",pin=dict(Pin,head=Before),path="B.md",view="pr")
		self.assertIn("+B proof",run("file",pin=Pin,path="B.md",view="pr")["text"])
		self.assertEqual((git("status","--porcelain"),git("rev-parse","HEAD")),(Raw,Head))
