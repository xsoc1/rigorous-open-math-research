"""Review requests and handoffs, with GitHub writes isolated at the API boundary."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
import agent_review as review
import github_board as board
import issue_assignments as tasks
import issue_handoff as handoff
import math_harness as harness
import review_invite as invite
import review_snapshot as snapshot


class Collaboration(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Dir = Path(Temp.name)
		self.Root = self.Dir/"repo"
		self.Root.mkdir()
		self.Config = dict(repo="org/lab",permission="ADMIN",account="alice",repository=17,visibility="private",base="main")
		self.Alice = dict(login="alice",id="a")
		self.Bob = dict(login="bob",id="b")
		self.Carol = dict(login="carol",id="c")
		self.Info = dict(hasIssuesEnabled=True,defaultBranchRef=dict(target=dict(oid="f"*40)),
			people=dict(nodes=[self.Alice,self.Bob],pageInfo=dict(hasNextPage=False)))
		self.Read = dict(number=9,title="题目",body="旧范围",updatedAt="a",state="OPEN",assignees=dict(nodes=[self.Alice]))
		self.Source = "https://github.com/org/lab/issues/9"

	def git(self,*Args):
		return subprocess.run(["git","-c","user.name=Tester","-c","user.email=test@example.org",*Args],
			cwd=self.Root,check=True,capture_output=True).stdout.decode().strip()

	def commit(self,Message):
		self.git("add","--","state","proof.md")
		self.git("commit","-m",Message)
		return self.git("rev-parse","HEAD")

	def project(self):
		self.git("init","--initial-branch=main")
		(self.Root/"state").mkdir()
		self.Index = self.Root/"state/claims.json"
		self.Paper = self.Root/"proof.md"
		self.Paper.write_bytes(b"Proof.\n")
		self.Row = dict(id="A",title="Theorem @other [link](#1)",kind="lemma",author_ids=["writer"],
			text="The statement.",files=[dict(path="proof.md",role="proof",locator="L1")],needs=[])
		self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[])))
		self.Base = self.commit("base")
		self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[self.Row])))
		self.Head = self.commit("new")
		self.Info["defaultBranchRef"]["target"]["oid"] = self.Head
		self.Issue = dict(goal="research",selected=["A"],packet=review.identity(review.prepare(self.Root,["A"])[0]))

	def pull(self):
		self.Info.update(people=dict(pageInfo=dict(hasNextPage=False),
			edges=[dict(node=U,permission=P) for U,P in ((self.Alice,"ADMIN"),(self.Bob,"WRITE"),(self.Carol,"WRITE"),
				(dict(login="viewer",id="v"),"READ"))]),
			item=dict(state="OPEN",isDraft=False,author=self.Carol,number=4,headRefOid=self.Head,
				baseRefOid=self.Base,baseRef=dict(target=dict(oid=self.Base)),changedFiles=2,
				reviewRequests=dict(nodes=[],pageInfo=dict(hasNextPage=False))))
		self.Info["item"]["__typename"] = "PullRequest"
		return dict(number=4,head=self.Head,base=self.Base,goal="strict",selected=["A"])

	def test_published_links_and_unpublished_local_edit(self):
		self.project()
		with patch.object(board,"verify",return_value=self.Info),patch.object(board.gh,"api",side_effect=AssertionError):
			V = invite.preview(self.Root,self.Config,self.Issue)
			self.assertEqual(V["users"],{"bob":"b"})
			self.assertIn("/blob/"+self.Head+"/proof.md#L1",V["plan"]["body"])
			self.assertNotIn("@other",V["plan"]["body"])
			self.Paper.write_bytes(b"Personal notes, not yet committed.\n")
			self.Issue["packet"] = review.identity(review.prepare(self.Root,["A"])[0])
			with self.assertRaisesRegex(ValueError,"本地不同"):
				invite.preview(self.Root,self.Config,self.Issue)

	def test_assigned_issue_is_read_back_and_not_sent_twice(self):
		self.project()
		with patch.object(board,"verify",return_value=self.Info):
			V = invite.preview(self.Root,self.Config,self.Issue)
			Request = dict(confirmed=V["plan"],users={"bob":"b"})
			Plan = invite.confirm(self.Config,Request,V)
			for Users in ({"bob":"renamed"},{"mallory":"c"},{"alice":"a"},{}):
				with self.assertRaises(ValueError):
					invite.confirm(self.Config,dict(Request,users=Users),V)
			Remote = dict(number=9,user=self.Alice,title=Plan["title"],body=Plan["body"],html_url=self.Source,
				assignees=[dict(login="bob",node_id="b")])
			with patch.object(board.gh,"api",side_effect=[dict(number=9),Remote]) as Api:
				A = board.send(self.Dir,Plan)
				self.assertEqual(A["reviewers"],["bob"])
				self.assertEqual(A,board.send(self.Dir,Plan))
				self.assertEqual(Api.call_count,2)
				self.assertEqual(Api.call_args_list[0].args[1]["assignees"],["bob"])

	def test_pull_request_rechecks_author_version_and_pending_requests(self):
		self.project()
		Query = self.pull()
		with patch.object(board,"verify",return_value=self.Info):
			V = invite.preview(self.Root,self.Config,Query)
			self.assertEqual(V["users"],{"bob":"b"})
			Plan = invite.confirm(self.Config,dict(confirmed=V["plan"],users={"bob":"b"}),V)
			Comment = dict(id=2,user=self.Alice,body=Plan["body"],html_url="https://github.com/org/lab/pull/4#issuecomment-2")
			Result = dict(state="open",draft=False,head=dict(sha=self.Head),base=dict(ref="main"),
				requested_reviewers=[dict(login="bob",node_id="b")])
			with patch.object(board.gh,"api",side_effect=[Comment,Comment,{},Result]),patch.object(board.gh,"live_base",return_value=self.Base):
				self.assertEqual(invite.perform(Plan)["reviewers"],["bob"])
			with patch.object(board.gh,"api",side_effect=[Comment,Comment,ValueError("timeout")]):
				self.assertIn("未能确认",invite.perform(Plan)["warning"])
			self.Info["item"]["reviewRequests"]["nodes"] = [dict(requestedReviewer=self.Bob)]
			self.assertFalse(invite.preview(self.Root,self.Config,Query)["users"])
			self.Info["item"]["isDraft"] = True
			with self.assertRaisesRegex(ValueError,"草稿"):
				invite.preview(self.Root,self.Config,Query)
			self.Info["item"].update(isDraft=False,headRefOid="5"*40)
			with self.assertRaisesRegex(ValueError,"版本"):
				invite.preview(self.Root,self.Config,Query)

	def test_status_uses_committed_review_and_originals_not_current_badge(self):
		self.project()
		Query = self.pull()
		with patch.object(board,"verify",return_value=self.Info):
			self.assertEqual(snapshot.status(self.Root,self.Config,Query)[0]["check"]["tier"],"unreviewed")
			Report = dict(review.results.review_input(self.Root,self.Row),reviewer="external",coverage="full",
				verdict="APPROVED",reason="Checked both directions.",citations=[])
			(self.Root/"state/check.json").write_bytes(review.state.json_bytes(Report))
			self.Row["files"].append(dict(path="state/check.json",role="review",locator="L1"))
			for F in self.Row["files"]:
				F["sha256"] = review.state.file_hash(self.Root/F["path"])
			review.results.bind(self.Row,{})
			self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[self.Row])))
			Query["head"] = self.Info["item"]["headRefOid"] = self.commit("evidence")
			self.Paper.write_bytes(b"Changed after the review.")
			self.assertEqual(snapshot.status(self.Root,self.Config,Query)[0]["check"]["tier"],"natural")
			Query["head"] = self.Info["item"]["headRefOid"] = self.commit("drift")
			self.assertEqual(snapshot.status(self.Root,self.Config,Query)[0]["check"]["tier"],"unavailable")
			with self.assertRaisesRegex(ValueError,"已变化"):
				snapshot.status(self.Root,self.Config,dict(Query,head=self.Head))
			self.Info["item"]["baseRefOid"] = self.Info["item"]["baseRef"]["target"]["oid"] = Query["base"] = self.Head
			self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[])))
			Query["head"] = self.Info["item"]["headRefOid"] = self.commit("remove")
			self.assertEqual(snapshot.status(self.Root,self.Config,Query)[0]["check"]["tierLabel"],"已移除")

	def test_claim_is_ordered_local_and_closed_or_changed_items_pause(self):
		self.git("init","--initial-branch=main")
		def Add(N,Text):
			Item = dict(self.Read,number=N,body=Text)
			with patch.object(handoff,"ticket",return_value=Item):
				return handoff.save(self.Root,self.Config,N,Item)
		with self.assertRaisesRegex(ValueError,"忽略"):
			Add(9,"a")
		self.assertFalse((self.Root/tasks.PATH).exists())
		(self.Root/".gitignore").write_text("/.research-state/\n")
		self.assertEqual(Add(9,"first")["position"],1)
		self.assertEqual(Add(10,"next")["position"],2)
		self.assertEqual(Add(9,"first")["position"],1)
		a = harness.brief(self.Root)["assignments"]
		self.assertEqual(a["current"]["excerpt"],"first")
		self.assertEqual(a["queued"][0]["number"],10)
		Data = dict(items=[dict(self.Read,number=10)])
		Data["items"][0]["__typename"] = "Issue"
		with patch.object(handoff,"ticket",return_value=dict(self.Read,body="new")):
			handoff.refresh(self.Root,self.Config,Data)
		self.assertEqual(tasks.brief(self.Root)["current"]["number"],10)
		self.assertEqual(Add(9,"new")["position"],2)
		handoff.pause(self.Root,self.Config)
		self.assertIsNone(tasks.brief(self.Root)["current"])
		self.assertEqual(len(tasks.brief(self.Root)["paused"]),2)
		self.assertNotIn(".research-state",self.git("status","--porcelain"))

	def test_remove_is_local_only_and_corrupt_input_is_preserved(self):
		with patch.object(handoff,"ticket",return_value=self.Read):
			handoff.save(self.Root,self.Config,9,self.Read)
		handoff.local_action(self.Root,self.Config,dict(number=9,op="board-task-remove"))
		self.assertIsNone(tasks.brief(self.Root))
		File = self.Root/tasks.PATH
		File.write_text("not a task")
		with self.assertRaises(ValueError),patch.object(handoff,"ticket",return_value=self.Read):
			handoff.save(self.Root,self.Config,9,self.Read)
		self.assertEqual(File.read_text(),"not a task")
