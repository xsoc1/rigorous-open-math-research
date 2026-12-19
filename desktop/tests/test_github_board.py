"""Offline boundary tests. No external GitHub or model account."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
import agent_review as wire
import github_board as board
import pr_review as gh
import review_queue as queue


class BoardTests(unittest.TestCase):
	def setUp(self):
		T = tempfile.TemporaryDirectory()
		self.addCleanup(T.cleanup)
		self.Root = Path(T.name)
		self.Store = self.Root/"store"
		self.Config = dict(repo="org/math",repository=1729,visibility="private",account="reader",base="main",permission="WRITE")
		self.Item = dict(number=4,state="OPEN",author=dict(login="author"),isDraft=False,headRefOid="a"*40,
			baseRefOid="b"*40,changedFiles=2,__typename__="PullRequest")
		self.Item["__typename"] = self.Item.pop("__typename__")
		self.Spec = dict(selected=["A","B"],goal="research",auto=True)
		self.Files = {"a.md":b"a","b.md":b"b","p.md":b"prerequisite"}
		self.Data = {"schema":"mathdesk/claims-v1","claims":[dict(id=K,title=K,kind="lemma",text=K,
			needs=["P"] if K=="A" else [],files=[dict(path=K.lower()+".md",role="proof",locator="L1")]) for K in "ABP"]}

	def get(self,Config,Queries):
		Head = self.Item["headRefOid"]
		Files = dict(self.Files)
		Files["state/claims.json"] = wire.state.json_bytes(self.Data)
		return {(Rev,Name):Files[Name] for Rev,Name in Queries if Rev==Head and Name in Files}

	def run_watch(self,File):
		with patch.object(queue,"blobs",side_effect=self.get),patch.object(queue,"current",return_value=queue.pull(self.Config,self.Item)):
			queue.update(File,self.Config,self.Item,self.Spec,True)
		return queue.status(File)

	def refresh(self):
		with patch.object(queue,"blobs",side_effect=self.get),patch.object(queue,"current",return_value=queue.pull(self.Config,self.Item)):
			return queue.refresh(self.Store,self.Config,dict(items=[self.Item]))["jobs"][4]

	def test_one_read_selects_the_newest_item_and_preserves_explicit_detail(self):
		Issue = {"__typename":"Issue","number":2,"updatedAt":"2026-12-18T11:00:00Z"}
		Pr = dict(self.Item,updatedAt="2026-12-18T15:00:00Z")
		A,B = dict(Issue,body="question"),dict(Pr,body="proof")
		def page(Row):
			return dict(pageInfo=dict(hasNextPage=False),nodes=[Row])
		Data = dict(issues=page(Issue),pullRequests=page(Pr),issuePreview=page(A),prPreview=page(B))
		with patch.object(board,"verify",return_value=Data) as Api:
			self.assertEqual(board.rows(self.Config)["detail"]["body"],"proof")
			self.assertEqual(Api.call_count,1)
			self.assertIn("prPreview:",Api.call_args.args[1])
			Issue["updatedAt"] = "2026-12-19T00:00:00Z"
			self.assertEqual(board.rows(self.Config)["detail"]["body"],"question")
			Data["issuePreview"] = page(dict(A,number=18))
			self.assertIsNone(board.rows(self.Config)["detail"])
			Data["item"] = B
			self.assertEqual(board.rows(self.Config,4)["detail"]["number"],4)
			self.assertNotIn("prPreview:",Api.call_args.args[1])
			Data["issues"]["nodes"] = Data["pullRequests"]["nodes"] = []
			del Data["item"]
			self.assertIsNone(board.rows(self.Config)["detail"])

	def test_workspace_overview_reads_local_survey_without_github(self):
		with patch.object(board,"graph",side_effect=AssertionError("remote during local comparison")):
			Info = board.dispatch(self.Root,dict(op="board-status",overview=True),self.Store)
		self.assertIsNone(Info["config"])
		self.assertEqual(Info["survey"]["page"]["state"],"missing")
		self.assertNotIn("online",Info["survey"])

	def test_version_delta_and_cancellation(self):
		File = self.Store/"queue/4"
		First = self.run_watch(File)
		self.assertEqual(self.refresh()["packet"],First["packet"])
		self.Item["headRefOid"] = "c"*40
		self.Data["claims"][0]["title"] = "Title edit"
		self.assertTrue(self.refresh()["unchanged"])
		self.assertEqual(wire.work(File,[])["state"],"IDLE")
		self.Item["headRefOid"] = "d"*40
		self.Files["p.md"] = b"new premise"
		Second = self.refresh()
		self.assertEqual(Second["submitted"],["A"])
		P,Inputs = wire.unpack(Path(Second["path"]).read_bytes())
		self.assertEqual(P["selected"],["A"])
		self.assertEqual(len(Inputs),2)
		self.assertTrue(Path(First["path"]).is_file())
		self.assertNotEqual(First["packet"],Second["packet"])
		queue.dispatch(self.Root,self.Store,self.Config,"cancel",dict(number=4))
		self.assertEqual(wire.work(File,[])["state"],"IDLE")

	def test_stale_reader_and_closed_pr(self):
		File = self.Store/"queue/4"
		First = self.run_watch(File)
		self.Item["state"] = "CLOSED"
		D = queue.refresh(self.Store,self.Config,dict(items=[self.Item]))
		self.assertTrue(D["jobs"][4]["paused"])
		self.assertNotIn("packet",D["jobs"][4])
		self.assertEqual(wire.work(File,[])["state"],"IDLE")
		self.assertTrue(Path(First["path"]).is_file())

	def test_external_work_is_one_shot(self):
		File = self.Store/"queue/4"
		First = self.run_watch(File)
		self.assertEqual(wire.work(File,[])["state"],"PENDING")
		Agent = self.Root/"fixture.py"
		Agent.write_text('import sys,json\ns=sys.stdin.buffer.read().decode().split("## manifest.json")[0]\n'
			't=json.loads(s[s.index("{"):]);t["limitations"]=["fixture"]\n'
			'for i in t["claim_results"]:i["reason"]="fixture"\nprint(json.dumps(t))\n')
		Cmd = ["--",sys.executable,"-B",str(Agent)]
		self.assertEqual(wire.work(File,Cmd)["trust"],"ADVISORY")
		Agent.write_text("raise RuntimeError()")
		self.assertEqual(wire.work(File,Cmd)["state"],"RETURNED")
		self.assertEqual(queue.status(File)["report"]["packet_sha256"],First["packet"])

	def test_identity_guard_and_missing_access(self):
		for Field in ("visibility","account","repository","base"):
			C = {**self.Config,Field:"changed"}
			with patch.object(board,"graph",return_value=(C,{})),self.assertRaises(ValueError):
				board.verify(self.Config)
		for Value in ("org/../repo","https://evil.invalid/org/repo","https://user:pass@github.com/org/repo"):
			with self.assertRaises(ValueError):
				board.repo_name(Value)
		self.assertEqual(board.repo_name("git@github.com:org/math.git"),"org/math")

	def test_fork_validation_and_pin(self):
		def info(Key):
			return dict(target=dict(oid=Key*40))
		Form = dict(action="draft",title="test",ref="other:proof")
		Remote = dict(parent=dict(databaseId=1729),candidate=info("c"))
		with patch.object(board,"verify",return_value=dict(baseline=info("a"))),patch.object(board,"graph",return_value=({},Remote)):
			Plan = board.change(self.Root,self.Config,Form)
			self.assertEqual(Plan["head"],"c"*40)
			Remote["parent"]["databaseId"] = 42
			with self.assertRaises(ValueError):
				board.change(self.Root,self.Config,Form)

	def test_ambiguous_success_not_reposted(self):
		Plan = dict(config=self.Config,action="comment",body="text",number=1)
		with patch.object(board,"perform",side_effect=ValueError("timeout")) as Write:
			with self.assertRaises(ValueError):
				board.send(self.Store,Plan)
			with self.assertRaisesRegex(ValueError,"不重复发送"):
				board.send(self.Store,Plan)
			self.assertEqual(Write.call_count,1)

	def test_approval_downgraded_for_author(self):
		Pr = queue.pull(self.Config,self.Item)
		with patch.object(gh,"api",return_value=dict(login="author")),patch.object(gh,"cli",return_value="fake"), \
			patch.object(gh,"scope",return_value=[]),patch.object(gh,"pin",return_value=Pr),patch.object(gh,"render",return_value="preview"):
			D = gh.preview(self.Root,"",{"pr":Pr},dict(action="APPROVE",blocks=[]))
			self.assertTrue(D["writable"])
			self.assertEqual(D["action"],"COMMENT")
