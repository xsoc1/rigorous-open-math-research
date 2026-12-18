"""Local fixtures only. The reader must not mutate the queue or grant seals."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
import desk
import review_batch


class BatchTests(unittest.TestCase):
	def setUp(self):
		Temp = TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Root = Path(Temp.name).resolve()
		for Name in ("a.md","new.md","audit.md","gap.md","source.md","b.md","c.md"):
			self.write(Name,"# "+Name)
		Rows = [dict(id=K,title="命题 "+K,text="text",kind="lemma",files=[dict(path=P,role="proof")])
			for K,P in (("X","a.md"),("Y","b.md"),("Z","b.md"),("V","new.md"))]
		self.write("state/claims.json",dict(schema="mathdesk/claims-v1",claims=Rows))

	def write(self, Name, Value):
		File = self.Root/Name
		File.parent.mkdir(parents=True,exist_ok=True)
		File.write_text(Value if isinstance(Value,str) else json.dumps(Value),encoding="utf8")

	def view(self):
		return desk.dispatch(dict(op="snapshot",root=str(self.Root),summary=True,reviews=True),None)["reviews"]

	def batch(self, *Items):
		self.write("state/review-batch.json",dict(schema="mathdesk/review-batch-v1",items=Items))

	def test_agent_updates_reach_desk_without_converting_a_rewrite_to_a_seal(self):
		CLI = DESK.parent/"plugins/math-research-workflow/scripts/math_harness.py"
		def send(**Data):
			Reply = subprocess.run([sys.executable,"-B",str(CLI),"review","--project",str(self.Root)],
				input=json.dumps(Data).encode(),capture_output=True,check=True)
			return json.loads(Reply.stdout)["review"]
		send(items=[dict(id="first",claim="X"),dict(id="other",source="b.md")])
		self.assertTrue(self.view()["items"][0]["active"])
		send(id="first",audit="audit.md",paper="new.md")
		One = self.view()["items"][0]
		self.assertTrue(One["audited"])
		self.assertEqual(One["paths"]["paper"],"new.md")
		self.assertEqual(One["lean"],"none")
		Reply = send(id="first",decision="blocked",report="gap.md")
		One,Two = self.view()["items"]
		self.assertEqual(One["decision"],"blocked")
		self.assertEqual(Reply["current"]["id"],Two["id"])
		self.assertTrue(Two["active"])

	def test_default_counts_claims_and_keeps_targets_separate(self):
		self.write("state/lean-progress.json",dict(schema="lean-progress/v1",
			checked={"X":dict(count=2)},current=dict(claim="Z",status="incomplete")))
		Before = {P:P.stat().st_mtime_ns for P in self.Root.rglob("*")}
		View = self.view()
		self.assertTrue(View["implicit"])
		Items = View["items"]
		self.assertEqual([I["id"] for I in Items],["X","Y","Z","V"])
		self.assertTrue(Items[2]["active"])
		self.assertEqual(Items[0]["targets"],2)
		self.assertTrue(all(I["lean"]=="none" and not I["audited"] for I in Items))
		self.assertEqual({P:P.stat().st_mtime_ns for P in self.Root.rglob("*")},Before)

	def test_explicit_batch_refresh_and_scope(self):
		Item = dict(id="one",claim="X")
		self.batch(Item,dict(id="two",title="只读手稿",source="c.md"))
		self.assertFalse(self.view()["items"][0]["audited"])
		Item.update(audit="audit.md",paper="new.md",decision="covered",report="gap.md",registered="V")
		self.batch(Item)
		View = self.view()
		self.assertFalse(View["implicit"])
		[New] = View["items"]
		self.assertTrue(New["audited"])
		self.assertEqual(New["paths"]["paper"],"new.md")
		self.assertEqual(New["lean"],"none")
		self.assertEqual(New["issues"],[])
		self.write("new.md","")
		[Missing] = self.view()["items"]
		self.assertNotIn("paper",Missing["paths"])
		self.assertEqual(Missing["lean"],"stale")

	def test_untrusted_batch_never_grants_a_verdict_or_reads_unlisted_files(self):
		self.write("private.lean","text")
		self.batch(dict(id="x",claim="X",audit="../audit.md",paper="private.lean",
			report="state/claims.json",decision="covered",lean="strict"))
		[Row] = self.view()["items"]
		self.assertEqual(Row["paths"],dict(source="a.md"))
		self.assertFalse(Row["audited"])
		self.assertEqual(Row["lean"],"none")
		self.assertTrue(Row["issues"])
		self.batch(dict(id="x",claim="X"),dict(id="x",claim="Z"))
		self.assertIn("error",self.view())
		self.write("state/review-batch.json","{")
		self.assertIn("error",self.view())
		self.assertNotIn("reviews",desk.dispatch(dict(op="snapshot",root=str(self.Root)),None))

	def test_seals_apply_only_to_the_bound_edition(self):
		Item = dict(id="x",claim="X",audit="audit.md",paper="new.md")
		self.batch(Item)
		Data = desk.snapshot(self.Root)
		for R in Data["claims"]:
			R["check"]["code"] = "strict" if R["id"]=="X" else "external"
		def code():
			return review_batch.project(self.Root,Data)["items"][0]["lean"]
		self.assertEqual(code(),"none")
		self.batch(dict(Item,registered="X"))
		self.assertEqual(code(),"stale")
		self.batch(dict(Item,registered="V"))
		self.assertEqual(code(),"external")
		self.batch(dict(Item,registered="V",decision="blocked"))
		self.assertEqual(code(),"stale")
		self.batch(dict(Item,registered="X",paper="a.md"))
		self.assertEqual(code(),"stale")

	def test_legacy_frozen_selection_is_not_whole_lean_queue(self):
		Map = ("original_id\tcurrent_id\tsection\tkind\treading\toriginal\n"
			"p\tX\tSeries\tmanuscript\ta.md\tsource.md\n"
			"q\tY\tSeries\tmanuscript\tb.md\tb.md\n"
			"r\tZ\tSeries\tanalytic-draft\tc.md\tc.md\n")
		self.write("state/history/old/reading-map.tsv",Map)
		Queue = dict(items=[dict(id=K,path=P) for K,P in (("q","b.md"),("p","source.md"),("r","c.md"))],
			active="q",proofs={"lemma":dict(id="p")},decisions={"p":dict(decision="blocked")},
			review2={"p":dict(audit="audit.md",paper="new.md",report="gap.md")})
		self.write("state/lean-queue.json",Queue)
		A,B = self.view()["items"]
		self.assertEqual((A["id"],A["active"],B["id"],B["audited"],B["steps"]),("q",True,"p",True,1))
		self.assertEqual(B["paths"]["original"],"source.md")
		self.assertEqual((B["decision"],B["lean"]),("blocked","none"))
		self.write("state/history/other/reading-map.tsv",Map)
		self.assertIn("error",self.view())
		self.batch(dict(id="a",claim="Y"))
		self.assertEqual(self.view()["items"][0]["id"],"a")
