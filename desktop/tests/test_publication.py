"""Read actual Git fixtures without modifying a project's files or index."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

Desk = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Desk/"core"), str(Desk.parent/"plugins/math-research-workflow/scripts")]
import desk
import integration
import publication
import public_delivery
import research_notes as notes


def names(Group):
	return {Folder+"/"+Name if Folder else Name for Folder,Names in Group for Name in Names}


class PublicationTests(unittest.TestCase):
	def setUp(self):
		Space = tempfile.TemporaryDirectory()
		self.addCleanup(Space.cleanup)
		self.Root = Path(Space.name).resolve()/"研究 folder"
		shutil.copytree(Desk/"example",self.Root)
		self.Page = self.Root/public_delivery.PAGE
		self.git("init","-q","--template=","-b","main")
		notes.apply(self.Root,dict(sync="*"))
		self.assertTrue(self.Page.exists())
		self.git("add","--","docs","README.md","research_map.md","proofs","state",".gitignore")
		self.git("commit","-qm","base")
		self.Base = self.git("rev-parse","HEAD")

	def git(self,*Args):
		return subprocess.check_output(["git","-C",str(self.Root),"-c","user.name=Fixture",
			"-c","user.email=fixture@example.invalid","-c","commit.gpgsign=false",*Args]).decode().strip()

	def pinned(self):
		Pin = dict(remote=self.Base,merged="",before="",number=0)
		with patch.object(integration,"pins",return_value=Pin):
			return integration.dispatch(self.Root,{},dict(op="board-versions",publication=True))["publication"]

	def test_public_local_pending_and_ignored_overlap(self):
		Ignore = self.Root/".gitignore"
		with Ignore.open("a") as F:
			F.write("/scratch/\n/proofs/modes.md\n/README.md\n")
		(self.Root/"scratch").mkdir()
		(self.Root/"scratch/本地 1.log").write_text("not sent")
		(self.Root/"new.md").write_text("not selected")
		(self.Root/"staged.md").write_text("local only")
		self.git("add","--","staged.md")
		self.git("rm","--cached","README.md")
		Status = self.git("status","--porcelain")
		View = self.pinned()
		self.assertIn("scratch/本地 1.log",names(View["ignored"]))
		self.assertEqual(names(View["tracked"]),{"staged.md"})
		self.assertIn("new.md",names(View["new"]))
		self.assertEqual(View["overlap"],["README.md"])
		self.assertIn("proofs/modes.md",names(View["matched"]))
		self.assertFalse(names(View["ignored"]) & names(View["remote"]))
		self.assertTrue({"proofs/modes.md","README.md"}<=names(View["remote"]))
		self.assertEqual(self.git("status","--porcelain"),Status)

	def test_independent_local_online_and_stale_sections(self):
		self.assertEqual(self.pinned()["survey"]["online"]["state"],"same")
		self.Page.write_text("manual edit",encoding="utf8")
		Status = self.pinned()["survey"]
		self.assertEqual(Status["page"]["state"],"different")
		self.assertEqual(Status["online"]["state"],"same")
		self.assertEqual(self.Page.read_text(),"manual edit")
		self.git("restore","--worktree","--",public_delivery.PAGE)
		Paper = self.Root/notes.PAPER
		with Paper.open("a",encoding="utf8") as F:
			F.write("\n\nNew argument.\n")
		Saved = (self.Root/notes.INDEX).read_bytes()
		Old = self.Page.read_bytes()
		Status = self.pinned()["survey"]
		self.assertEqual(len(Status["revisit"]),1)
		self.assertEqual(Status["online"]["state"],"unverified")
		self.assertEqual((self.Root/notes.INDEX).read_bytes(),Saved)
		self.assertEqual(self.Page.read_bytes(),Old)
		notes.apply(self.Root,dict(sync=Status["revisit"]))
		Status = self.pinned()["survey"]
		self.assertEqual(Status["page"]["state"],"same")
		self.assertEqual(Status["online"]["state"],"different")

	def test_offline_is_not_publication_and_no_repairs(self):
		self.Page.unlink()
		File = self.Root/".gitignore"
		File.unlink()
		with patch.object(public_delivery,"refresh",side_effect=AssertionError):
			Status = desk.dispatch(dict(op="publication",root=str(self.Root)),None)
		self.assertNotIn("online",Status["survey"])
		self.assertEqual(Status["survey"]["page"]["state"],"missing")
		self.assertFalse(Status["remote"])
		self.assertFalse(File.exists() or self.Page.exists())

	def test_legacy_order_and_source_drift(self):
		Head = "# Paper\n\n[proof](../proof.md)\n\n## Notation\n\n"
		A = '<a name="notation-a"></a>\n\nFirst\n\n'
		B = '<a name="notation-b"></a>\n\nSecond\n\n'
		self.assertEqual(publication.compare(Head+A+B,(Head+B+A).encode())["state"],"equivalent")
		self.assertEqual(publication.compare(Head+A+B,(Head+B+A+"correction").encode())["state"],"different")
		self.assertEqual(publication.compare(Head,Head.encode(),{})["state"],"broken")
