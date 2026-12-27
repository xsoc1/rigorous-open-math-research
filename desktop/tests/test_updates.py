"""Local regression tests for previewed branch and release operations."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parents[2]/"core"),str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
import desktop_release as releases
import github_board as board
import integration
import pr_actions
import pr_review as gh
import review_queue
import upstream


class ReleaseTests(unittest.TestCase):
	def test_public_build_lookup_needs_no_github_login(self):
		from urllib.error import HTTPError
		with patch.object(gh,"cli",return_value=None),patch.object(releases,"urlopen",
			side_effect=HTTPError("https://api.github.com",403,"rate limit",{},None)) as Fetch:
			with self.assertRaisesRegex(ValueError,"限制版本查询"):
				releases.latest()
			self.assertEqual(Fetch.call_args.args[0].full_url,"https://api.github.com/repos/"+releases.REPO+"/releases?per_page=30")
		with patch.object(gh,"cli",return_value="gh"),patch.object(releases.subprocess,"run",
			return_value=subprocess.CompletedProcess([],0)),patch.object(gh,"api",return_value=[]) as Api:
			with self.assertRaisesRegex(ValueError,"正式版"):
				releases.latest()
			Api.assert_called_once_with("repos/"+releases.REPO+"/releases?per_page=30")

	def test_tag_asset_and_numeric_order(self):
		def release(Version):
			Tag = "mathdesk-v"+Version
			Link = releases.PAGE+"/download/"+Tag+"/MathDesk.exe"
			return dict(tag_name=Tag,prerelease=False,draft=False,published_at="2026-12-19T10:00:00Z",
				assets=[dict(name="MathDesk.exe",state="uploaded",browser_download_url=Link,size=80)])
		Wrong = release("5.0.0")
		Wrong["assets"][0]["browser_download_url"] = "https://example.org/MathDesk.exe"
		Ignore = [Wrong,dict(release("1.0.0"),draft=True),dict(release("2.0.0"),prerelease=True),
			dict(release("3.0.0"),assets=[]),dict(release("4.0.0"),tag_name="plugin-4.0.0")]
		with self.assertRaises(ValueError):
			releases.stable(Ignore)
		Found = releases.stable(Ignore+[release("0.9.9"),release("0.10.1")])
		self.assertEqual(Found["version"],"0.10.1")
		self.assertEqual(Found["download"],releases.PAGE+"/download/mathdesk-v0.10.1/MathDesk.exe")


class MergeTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Home = Path(Temp.name)
		self.Config = dict(repo="test/demo",permission="WRITE",repository=3,account="maintainer",base="main",visibility="private")
		self.Form = dict(action="merge",number=1,head="1"*40,base="2"*40)
		self.Item = dict(number=1,state="OPEN",author=dict(login="author"),headRefOid=self.Form["head"],headRefName="feature",
			baseRefOid=self.Form["base"],baseRefName="main",baseRef=dict(target=dict(oid=self.Form["base"])),title="Test",
			changedFiles=2,updatedAt="time",mergeable="MERGEABLE",mergeStateStatus="CLEAN",reviewDecision=None,isDraft=False,
			latestReviews=dict(nodes=[]),headRepository=dict(nameWithOwner=self.Config["repo"]),
			commits=dict(nodes=[dict(commit=dict(statusCheckRollup=dict(state="SUCCESS")))]))
		self.Item["__typename"] = "PullRequest"
		self.Data = dict(isArchived=False,checker=dict(oid="7"*40),item=self.Item,mergeCommitAllowed=True,squashMergeAllowed=True)
		self.Diff = dict(ahead_by=2,behind_by=0)

	def plan(self,Ci="success",Job=None):
		with patch.object(board,"verify",return_value=self.Data),patch.object(gh,"api",return_value=self.Diff), \
			patch.object(review_queue,"checks",return_value=dict(state=Ci)),patch.object(review_queue,"status",return_value=Job):
			return pr_actions.inspect(self.Config,1,self.Form,self.Home)

	def test_declines_unsafe_or_stale_revision(self):
		for K,V in [("isDraft",True),("mergeable","CONFLICTING"),("reviewDecision","REVIEW_REQUIRED"),
			("mergeStateStatus","BLOCKED"),("headRefOid","a"*40),("baseRef",dict(target=dict(oid="c"*40))),
			("latestReviews",dict(nodes=[dict(state="CHANGES_REQUESTED")]))]:
			with self.subTest(field=K),patch.dict(self.Item,{K:V}),self.assertRaises(ValueError):
				self.plan()
		for Ci in ("failure","queued","unmatched","missing"):
			with self.subTest(state=Ci),self.assertRaises(ValueError):
				self.plan(Ci)
		with patch.dict(self.Config,permission="READ"),self.assertRaises(ValueError):
			self.plan()
		with self.assertRaises(ValueError):
			self.plan(Job=dict(pr=review_queue.pull(self.Config,self.Item),report=dict(verdict="CHANGES_REQUIRED")))
		with self.assertRaises(ValueError):
			self.plan(Job=dict(pr=review_queue.pull(self.Config,self.Item),unchanged=True))
		with patch.dict(self.Diff,behind_by=1),self.assertRaises(ValueError):
			self.plan()

	def test_legacy_project_and_explicit_squash(self):
		self.Data.update(checker=None,mergeCommitAllowed=False)
		Plan = self.plan("missing")
		self.assertEqual((Plan["method"],Plan["check"]),("squash","missing"))
		self.Form["method"] = "rebase"
		with self.assertRaises(ValueError):
			self.plan()

	def test_remote_only_update_pins_current_head(self):
		self.Form["action"] = "updateBranch"
		self.Diff.update(behind_by=1)
		with patch.dict(self.Item,headRepository=dict(nameWithOwner="other/demo")),self.assertRaises(ValueError):
			self.plan()
		Plan = self.plan()
		Read = dict(number=1,base=dict(ref="main"),html_url="https://github.com/test/demo/pull/1")
		with patch.object(gh,"github",return_value={"message":"accepted"}) as Send,patch.object(gh,"api",return_value=Read):
			self.assertTrue(board.perform(Plan)["requested"])
			self.assertIn("update-branch",str(Send.call_args))
			self.assertIn(b"expected_head_sha",Send.call_args.args[1])

	def test_request_pins_head_and_checks_merged_parent(self):
		Plan = self.plan()
		Merged = "9"*40
		Read = dict(number=1,merged=True,head=dict(sha=Plan["head"]),base=dict(ref="main"),
			merge_commit_sha=Merged,html_url="https://github.com/test/demo/pull/1")
		with patch.object(gh,"github",return_value=dict(sha=Merged,merged=True)) as Send, \
			patch.object(gh,"api",side_effect=[Read,dict(parents=[dict(sha="d"*40),dict(sha=Plan["head"])])]):
			self.assertTrue(board.perform(Plan)["baseChanged"])
			self.assertEqual(gh.review.parse(Send.call_args.args[1]),dict(sha=Plan["head"],merge_method="merge"))


class LocalUpdates(unittest.TestCase):
	def setUp(self):
		T = tempfile.TemporaryDirectory()
		self.addCleanup(T.cleanup)
		self.P = Path(T.name)
		self.C = dict(repo="org/demo",base="main")
		self.run_git("init","--initial-branch=main")
		self.run_git("remote","add","origin","https://github.com/org/demo.git")
		(self.P/"file.md").write_text("a")
		self.run_git("add","file.md")
		self.run_git("commit","-m","one")
		self.Head = self.run_git("rev-parse","HEAD")
		self.run_git("switch","-c","next")
		(self.P/"file.md").write_text("b")
		self.run_git("commit","-am","two")
		self.New = self.run_git("rev-parse","HEAD")
		self.run_git("switch","main")

	def run_git(self,*Args):
		return subprocess.run(["git","-c","user.name=Tests","-c","user.email=t@example.invalid",*Args],
			cwd=self.P,capture_output=True,text=True,check=True).stdout.strip()

	def test_dirty_or_changed_after_preview_is_not_updated(self):
		with patch.object(integration,"pins",return_value=dict(remote=self.New)):
			Plan = upstream.inspect(self.P,self.C)
			self.assertTrue(Plan["allowed"])
			(self.P/"file.md").write_text("preserve")
			with self.assertRaises(ValueError):
				upstream.apply(self.P,self.C,Plan,self.P/".git")
			self.assertEqual((self.P/"file.md").read_text(),"preserve")
			self.assertEqual(self.Head,self.run_git("rev-parse","HEAD"))

	def test_other_branches_and_mismatch_are_read_only(self):
		with patch.object(integration,"pins",return_value=dict(remote=self.New)):
			self.run_git("remote","set-url","origin","https://github.com/org/not-demo.git")
			self.assertFalse(upstream.inspect(self.P,self.C)["allowed"])
			self.run_git("switch","-c","work")
			self.assertFalse(upstream.inspect(self.P,self.C)["allowed"])
