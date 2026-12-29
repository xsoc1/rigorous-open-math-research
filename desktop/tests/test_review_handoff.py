"""Review requests and handoffs, with GitHub writes isolated at the API boundary."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parents[2]/"core"),str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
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

	def test_route_pr_lists_its_contributor_separately_from_proofs(self):
		import research_routes
		self.project()
		Query = self.pull()
		Idea = dict(claim="Idea",proposal=dict(title="A different approach",idea="Test on one interval.",by="Ada",
			questions=[dict(id="Step",title="Large intervals",text="Do both endpoints agree?")]),
			route=dict(goal="A",conditions=["Step"],test="Try the constant case."))
		research_routes.connect(self.Root,Idea)
		Query["base"] = self.Info["item"]["baseRefOid"] = self.Info["item"]["baseRef"]["target"]["oid"] = self.Head
		Query["head"] = self.Info["item"]["headRefOid"] = self.commit("idea")
		self.Info["item"].update(createdAt="2026-01-09T00:00:00Z",url="https://github.com/org/lab/pull/4")
		with patch.object(board,"verify",return_value=self.Info):
			[Item] = snapshot.status(self.Root,self.Config,Query)
		self.assertEqual(Item["id"],"Idea")
		self.assertNotIn("check",Item)
		P = Item["proposal"]
		self.assertEqual((P["credit"]["by"],P["submitter"],P["credit"]["state"]),("Ada","carol","proposed"))
		self.assertEqual(P["reduction"]["conditions"][0]["id"],"Step")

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

	def test_pr_lists_misplaced_fields_and_removals_together(self):
		self.project()
		self.Base = self.Head
		self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",
			claims=[dict(self.Row,id="B",dependencies=["A"])])))
		self.Head = self.commit("replace with invalid new submission")
		Query = self.pull()
		with patch.object(board,"verify",return_value=self.Info):
			Rows = {R["id"]:R for R in snapshot.status(self.Root,self.Config,Query)}
		self.assertIn("state/claims.json",Rows["B"]["issues"][0])
		self.assertEqual(Rows["A"]["check"]["tierLabel"],"已移除")
		with self.assertRaisesRegex(ValueError,"dependencies.*移除"):
			snapshot.check_registration(self.Root,self.Config,self.Base,self.Head)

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

	def test_assigned_question_is_local_and_preserves_the_end_of_the_issue(self):
		Body = "Opening\n"+("x"*2200)+"\nKeep the last condition"
		First = dict(self.Read,number=9,body=Body)
		Question = dict(id="Q",kind="question",title="Goal",text="Bound?",needs=[],files=[])
		Index = self.Root/"state/claims.json"
		Index.parent.mkdir(exist_ok=True)
		Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[Question])))
		with patch.object(handoff,"ticket",return_value=First):
			handoff.save(self.Root,self.Config,9,First,"Q")
			with self.assertRaises(ValueError):
				handoff.save(self.Root,self.Config,9,First,"Unknown")
		Info = harness.brief(self.Root)
		Current = Info["assignments"]["current"]
		self.assertEqual(Info["lean"]["desk_now"]["focus"],"Q")
		self.assertTrue(Current["truncated"])
		self.assertTrue(Current["excerpt"].startswith("Opening"))
		self.assertTrue(Current["excerpt"].endswith("Keep the last condition"))
		self.assertLessEqual(len(Current["excerpt"]),1600)
		self.assertEqual(tasks.read(self.Root)[1][0]["body"],Body)

	def test_claim_preview_locks_question_and_does_not_send_it_to_github(self):
		Question = dict(id="Q",kind="open",text="Other?",title="Other",needs=[],files=[])
		Index = self.Root/"state/claims.json"
		Index.parent.mkdir()
		Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[Question])))
		Home = board.folder(self.Root,self.Dir)
		Home.mkdir(parents=True)
		(Home/"connection.json").write_bytes(review.state.json_bytes(self.Config))
		Item = dict(self.Read,id="9",__typename="Issue")
		Form = dict(action="claim",number=9,updatedAt="a",handoff=True,focus="Q")
		def request(Op,**More):
			return board.dispatch(self.Root,dict(op="board-"+Op,config=self.Config,form=Form,**More),self.Dir)
		with patch.object(board,"verify",return_value=dict(item=Item)),patch.object(board,"perform",return_value={"url":self.Source}) as Send:
			Preview = request("plan")
			self.assertEqual(Preview["focus"],"Q")
			self.assertFalse((self.Root/tasks.PATH).exists())
			with self.assertRaisesRegex(ValueError,"重新预览"):
				request("send",confirmed=dict(Preview,focus="Other"))
			Send.assert_not_called()
			self.assertEqual(request("send",confirmed=Preview)["assignment"]["focus"],"Q")
			self.assertNotIn("focus",Send.call_args.args[0])
			self.assertEqual(tasks.brief(self.Root)["current"]["focus"],"Q")
			Form.update(focus="Missing")
			with self.assertRaisesRegex(ValueError,"问题"):
				request("plan")
			Send.assert_called_once()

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

	def targets(self, supplement=False):
		self.project()
		self.Row["files"].extend([dict(path="A.lean",role="lean",locator="a"),dict(path="targets.json",role="build",locator="targets")])
		(self.Root/"A.lean").write_bytes(b"theorem a : True := True.intro\ntheorem b : True := True.intro\n")
		for Key,Name in [("A","targets.json"),("B","extra-targets.json")]:
			Data = dict(targets=[dict(id=Key,file="A.lean",declaration=Key.lower(),expected_type="True")])
			(self.Root/Name).write_bytes(review.state.json_bytes(Data))
		if(supplement):
			self.Row["files"].append(dict(path="extra-targets.json",role="build",locator="targets"))
		for F in self.Row["files"]:
			F["sha256"] = review.state.file_hash(self.Root/F["path"])
		review.results.bind(self.Row,{"A":self.Row})
		self.Index.write_bytes(review.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[self.Row])))
		self.git("add","--","A.lean","targets.json","extra-targets.json")
		self.Head = self.commit("author")

	def test_return_overrides_preparation_everywhere_and_expires_on_change(self):
		import project_view
		self.targets(True)
		Folder = self.Root/".research-state/lean-return"
		Folder.mkdir(parents=True)
		Feedback = dict(note=dict(claim="A",reason="state the domain",verdict="CHANGES_REQUIRED",packet="a"*12),
			statement=self.Row["text"],proofs=[review.state.file_hash(self.Paper)])
		(Folder/"A.json").write_bytes(review.state.json_bytes(Feedback))
		Query = self.pull()
		def check():
			return harness.execute_scoped(harness.parser()[0].parse_args(
				["delivery","--project",str(self.Root),"--claim","A"]))["delivery"]["items"][0]
		Advice = check()
		self.assertEqual(Advice["state"],"revise")
		for View in [harness.brief(self.Root),project_view.read(self.Root)]:
			self.assertEqual(View["lean"]["desk_now"]["state"],Advice["state"])
			self.assertIn(Advice["action"],View["lean"]["desk_now"]["next"])
			self.assertEqual(View["lean"]["review_return"],Feedback["note"])
		with patch.object(board,"verify",return_value=self.Info):
			Row = snapshot.status(self.Root,self.Config,Query)[0]
			self.assertEqual(Row["delivery"]["state"],"revise")
			self.assertEqual(Row["check"]["tier"],"unreviewed")
			with self.assertRaisesRegex(ValueError,"仅选择"):
				snapshot.status(self.Root,self.Config,Query,{"A":{}})
		self.Paper.write_text("Changed version")
		self.assertEqual(check()["state"],"files")
		self.assertNotIn("review_return",harness.brief(self.Root)["lean"])

	def test_queue_progress_is_version_bound_and_never_confers_approval(self):
		import review_handoff as flow
		self.targets(True)
		Plan = dict(catalog="repo")
		def current():
			Data = harness.brief(self.Root)["lean"]
			self.assertEqual(Data["desk_now"]["chain"]["strict"],0)
			return Data["desk_now"]["state"]
		Blind,Paper = "a"*64,"b"*64
		def dispatch(Packet):
			flow.notify(self.Dir,"dispatch",{},"packets/"+Packet+"/packet.json")
		def receive(Packet,Kind):
			Event = dict(verdict="APPROVED",kind=Kind,packet_sha256=Packet)
			flow.notify(self.Dir,"receive",Event)
			self.assertNotIn("handoff_warning",Event)
		flow.remember(self.Dir,Plan,"A",Blind,"blind")
		dispatch(Blind)
		self.assertEqual(current(),"blind_sent")
		receive(Blind,"formal-readback")
		self.assertEqual(current(),"compare")
		flow.remember(self.Dir,Plan,"A",Paper,"paper")
		dispatch(Paper)
		receive(Blind,"formal-readback")
		self.assertEqual(current(),"paper_sent")
		receive(Paper,"mathematics")
		self.assertEqual(current(),"seal")
		flow.remember(self.Dir,Plan,"A",Paper,"bind")
		self.assertEqual(current(),"bind")
		self.assertEqual(review.results.evidence(self.Root,review.claims(self.Root),"A")["A"]["tier"],"unreviewed")
		self.Paper.write_text("The version under review has changed.")
		self.assertEqual(current(),"files")

	def test_successor_is_a_migration_hint_not_a_new_grade(self):
		import review_handoff
		def row(Key,*Parents):
			return dict(id=Key,kind="lemma",links=[dict(id=P,type="corrects") for P in Parents])
		Rows = [row("A"),row("B","A"),row("C","B")]
		self.assertEqual(review_handoff.replacements(Rows,{"C"}),{"A":"C","B":"C"})
		self.assertFalse(review_handoff.replacements(Rows,set()))
		self.assertNotIn("A",review_handoff.replacements(Rows+[row("D","A")],{"C","D"}))
		self.assertFalse(review_handoff.replacements([row("A","B"),row("B","A")],{"B"}))
		Rows.append(dict(id="example",kind="counterexample",links=[dict(type="refutes",id="C")]))
		self.assertFalse(review_handoff.replacements(Rows,{"C"}))

	def test_supplement_requires_registration_for_formal_review(self):
		self.targets()
		Query = self.pull()
		with patch.object(board,"verify",return_value=self.Info):
			S = snapshot.status(self.Root,self.Config,Query)[0]
			self.assertEqual(S["inventory"]["unlisted"],["B"])
			self.assertEqual(S["delivery"]["state"],"targets")
			with self.assertRaisesRegex(ValueError,"extra-targets.json"):
				invite.preview(self.Root,self.Config,Query)
		with self.assertRaisesRegex(ValueError,"extra-targets.json"):
			review.prepare(self.Root,["A"],"formal")
		P,_ = review.prepare(self.Root,["A"],"research")
		self.assertNotIn("extra-targets.json",P["inputs"])
		import research_check
		Check = research_check.check(self.Root,self.Base)["checks"]["files"]
		self.assertTrue(any(F["path"]=="extra-targets.json" for F in Check["issues"]))

	def test_draft_invitation_requires_explicit_coordination_only(self):
		self.project()
		Q = dict(self.pull(),draft=True)
		self.Info["item"]["isDraft"] = True
		with patch.object(board,"verify",return_value=self.Info):
			V = invite.preview(self.Root,self.Config,Q)
			Plan = invite.confirm(self.Config,dict(confirmed=V["plan"],users={"bob":"b"}),V)
			self.assertTrue(Plan["body"].startswith("@bob\n"))
			self.assertNotIn("@other",Plan["body"])
			Comment = dict(id=2,user=self.Alice,body=Plan["body"],html_url="https://github.com/org/lab/pull/4#issuecomment-2")
			with patch.object(board.gh,"api",side_effect=[Comment,Comment]) as Api:
				self.assertTrue(invite.perform(Plan)["discussion"])
				self.assertEqual(Api.call_count,2)
				self.assertNotIn("requested_reviewers",str(Api.call_args_list))
			self.Info["item"]["isDraft"] = False
			with self.assertRaisesRegex(ValueError,"草稿"):
				invite.preview(self.Root,self.Config,Q)

	def test_preparation_is_not_a_blind_review_or_an_approval(self):
		import proof_delivery, review_queue
		self.targets(True)
		Query = self.pull()
		self.Info["item"]["isDraft"] = True
		Home = board.folder(self.Root,self.Dir)
		Body = review.state.json_bytes(self.Config)
		review.state.atomic_write(Home/"connection.json",Body)
		Store = Home/review.state.digest(Body)
		with patch.object(board,"verify",return_value=self.Info):
			with patch.object(board.gh,"api",side_effect=AssertionError):
				Request = dict(Query,config=self.Config,op="board-prepare")
				Result = board.dispatch(self.Root,Request,self.Dir)
				self.assertEqual(board.dispatch(self.Root,Request,self.Dir),Result)
				self.assertEqual(proof_delivery.requests(self.Root,self.Dir)[0]["claims"],["A"])
				self.assertEqual(review.work(Path(Result["queue"]),[])["state"],"IDLE")
				self.assertEqual(review.parse(Path(Result["sheet"]).read_bytes())["tasks"]["A"]["unmapped"][0]["id"],"B")
			self.Info["item"]["headRefOid"] = "8"*40
			review_queue.refresh(Store,self.Config,dict(items=[self.Info["item"]]))
			self.assertFalse(proof_delivery.requests(self.Root,self.Dir))
			with self.assertRaisesRegex(ValueError,"版本"):
				board.dispatch(self.Root,Request,self.Dir)
		self.assertFalse(self.Row.get("formal"))

	def test_private_stage_requires_real_anchors_and_never_overwrites(self):
		import proof_delivery
		self.targets(True)
		Out = self.Dir/"stage"
		R = proof_delivery.focused(self.Root,review.claims(self.Root),["A"])[0]
		self.assertEqual(proof_delivery.prepare(self.Root,R,Out,{})["status"],"unmapped")
		self.assertFalse(Out.exists())
		Ans = dict(facts=dict(B=dict(statement="Second assertion.",proofs={"proof.md":"L1"})))
		for Place in (self.Root/"outside",self.Dir):
			with self.assertRaises(ValueError):
				proof_delivery.prepare(self.Root,R,Place,Ans)
		with self.assertRaises(ValueError):
			proof_delivery.prepare(self.Root,R,Out,dict(facts=dict(A=dict(statement="changed"))))
		Result = proof_delivery.prepare(self.Root,R,Out,Ans)
		self.assertEqual(set(Result["facts"]),{"A","B"})
		self.assertEqual(Result["status"],"draft")
		self.assertFalse((Out/"LEAN.json").exists())
		with self.assertRaises(ValueError):
			proof_delivery.prepare(self.Root,R,Out,Ans)

	def test_revision_only_links_the_selected_unchanged_definitions(self):
		import proof_delivery
		self.targets(True)
		R = proof_delivery.focused(self.Root,review.claims(self.Root),["A"])[0]
		Ans = dict(facts=dict(B=dict(statement="Second assertion.",proofs={"proof.md":"L1"})),
			definitions="terms.txt")
		Terms = self.Dir/"terms.txt"
		Terms.write_bytes(b"def point := Nat")
		def plan(Name,Prior=None):
			Out = self.Dir/Name
			proof_delivery.prepare(self.Root,R,Out,Ans,Prior)
			return review.parse((Out/"plan.json").read_bytes())
		First = plan("first")
		Second = plan("second",First)
		self.assertEqual(Second["definition_origin"],"first/draft/review/definitions.txt")
		self.assertEqual(plan("third",Second)["definition_origin"],Second["definition_origin"])
		Terms.write_bytes(b"def point := Int")
		self.assertNotIn("definition_origin",plan("different",Second))

	def test_frozen_task_keeps_independent_input_and_report_identity(self):
		import collab
		Raw = b"[]"
		Packet = dict(schema="research-review-packet/v1",kind="formal-readback",author_ids=["author"],
			claims=[dict(id="1",declaration="Demo.a")],
			inputs={"types.json":dict(role="formal-statement",snapshot="inputs/types.json",sha256=review.state.digest(Raw))})
		def packet():
			Data = review.state.json_bytes(Packet)
			Dir = self.Dir/review.state.digest(Data)
			review.state.atomic_write(Dir/"packet.json",Data)
			review.state.atomic_write(Dir/"inputs/types.json",Raw)
			return dict(op="review-frozen-open",frozen=str(Dir/"packet.json"))
		Args = packet()
		Reply = collab.isolated(self.Dir/"store",Args)
		self.assertEqual(Reply["state"],"PENDING")
		self.assertEqual(Reply,collab.isolated(self.Dir/"store",Args))
		P,Files = review.unpack(Path(Reply["task"]).read_bytes())
		self.assertIsNone(P["pr"])
		self.assertNotIn("author_ids",P)
		self.assertEqual(Files,{"inputs/types.json":Raw})
		# Each plugin works in its own install directory. Keep the small shared
		# checker in lockstep and exercise the documented standalone entry point.
		Tools = DESK.parent/"plugins/manage-math-research-program/skills/manage-math-research-program/scripts"
		Scripts = Path(review.__file__).parent
		self.assertEqual((Scripts/"frozen_scope.py").read_text(encoding="utf8").split("\n",1)[1],
			(Tools/"review_scope.py").read_text(encoding="utf8"))
		Packet["claims"][0]["scope"] = ["→",["∃",0,1],2]
		File = packet()["frozen"]
		Out = self.Dir/"blind.zip"
		subprocess.run([sys.executable,"-E","-B","-X","utf8",Scripts/"agent_review.py","export-frozen",
			"--packet",File,"--out",Out],cwd=self.Dir,check=True,capture_output=True)
		P,Files = review.unpack(Out.read_bytes())
		self.assertEqual(P["claims"],Packet["claims"])
		self.assertNotIn("author_ids",P)
		Packet["inputs"]["types.json"]["role"]="proof"
		with self.assertRaisesRegex(ValueError,"盲读"):
			collab.isolated(self.Dir/"store",packet())
