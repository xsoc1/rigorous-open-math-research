"""Offline boundary tests. No external GitHub or model account."""
from pathlib import Path
import base64
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parents[2]/"core"),str(DESK/"core"),str(DESK.parent/"plugins/math-research-workflow/scripts")]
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
			baseRefOid="b"*40,baseRefName="main",baseRef=dict(target=dict(oid="b"*40)),changedFiles=2,__typename__="PullRequest")
		self.Item["__typename"] = self.Item.pop("__typename__")
		self.Spec = dict(selected=["A","B"],goal="research",auto=True)
		self.Files = {"a.md":b"a","b.md":b"b","p.md":b"prerequisite"}
		self.Data = {"schema":"mathdesk/claims-v1","claims":[dict(id=K,title=K,kind="lemma",text=K,
			needs=["P"] if K=="A" else [],files=[dict(path=K.lower()+".md",role="proof",locator="L1")]) for K in "ABP"]}

	def test_truncated_review_uses_pinned_text_blob_only(self):
		Oid = "e"*40
		Body = ("核验\n"*74000).encode()
		Head = self.Item["headRefOid"]
		Items = [(Head,"brief.json"),(Head,"verification/LEAN.json")]
		Large = dict(oid=Oid,isBinary=False,isTruncated=True,byteSize=len(Body),text="核验")
		Rows = dict(p0=dict(isBinary=False,isTruncated=False,byteSize=2,text="{}"),p1=Large)
		Rest = dict(sha=Oid,encoding="base64",size=len(Body),content=base64.encodebytes(Body).decode())
		with patch.object(board,"verify",return_value=Rows),patch.object(gh,"api",return_value=Rest) as Get:
			self.assertEqual(queue.blobs(self.Config,Items),dict(zip(Items,[b"{}",Body])))
			Get.assert_called_once_with("repos/org/math/git/blobs/"+Oid)
			for Fields in (dict(sha="a"*40),dict(size=2),dict(content="YQ=="),dict(content="***"),
				dict(content="/w=="),dict(encoding="utf-8")):
				Get.return_value = dict(Rest,**Fields)
				with self.assertRaises(ValueError):
					queue.blobs(self.Config,Items)
			Get.reset_mock()
			for Fields in (dict(isBinary=True),dict(oid="../other"),dict(byteSize=2_000_001)):
				Rows["p1"] = dict(Large,**Fields)
				with self.assertRaises(ValueError):
					queue.blobs(self.Config,Items)
			Get.assert_not_called()

	def test_review_accepts_full_receipt_but_diff_keeps_preview_limit(self):
		Head = self.Item["headRefOid"]
		Pair = (Head,"verification/LEAN.json")
		Body = b'{"text":"' + b'x'*2_000_001 + b'"}'
		Oid = "e"*40
		Size = len(Body)
		Blob = dict(oid=Oid,isBinary=False,isTruncated=True,byteSize=Size,text="")
		Rest = dict(sha=Oid,encoding="base64",size=Size,content=base64.encodebytes(Body).decode())
		with patch.object(board,"verify",return_value=dict(p0=Blob)),patch.object(gh,"api",return_value=Rest) as Get:
			with self.assertRaisesRegex(ValueError,"预览"):
				queue.blobs(self.Config,[Pair])
			Get.assert_not_called()
			self.assertEqual(queue.blobs(self.Config,[Pair],Limits=queue.EVIDENCE)[Pair],Body)
			Blob["byteSize"] = wire.INPUT_LIMIT+1
			with self.assertRaisesRegex(ValueError,"送审"):
				queue.blobs(self.Config,[Pair],Limits=queue.EVIDENCE)
			self.assertEqual(Get.call_count,1)

	def test_evidence_image_is_pinned_as_bytes_not_a_text_preview(self):
		Pair = (self.Item["headRefOid"],"paper/figure.png")
		Raw = b"\x89PNG\0"
		Blob = dict(oid="f"*40,isBinary=True,isTruncated=False,byteSize=len(Raw),text=None)
		Rest = dict(sha=Blob["oid"],encoding="base64",size=len(Raw),content=base64.b64encode(Raw).decode())
		with patch.object(board,"verify",return_value=dict(p0=Blob)),patch.object(gh,"api",return_value=Rest) as Get:
			with self.assertRaises(ValueError):
				queue.blobs(self.Config,[Pair])
			Get.assert_not_called()
			self.assertEqual(queue.blobs(self.Config,[Pair],Limits=queue.EVIDENCE,Media=True)[Pair],Raw)
			with self.assertRaises(ValueError):
				queue.blobs(self.Config,[(Pair[0],"proof.md")],Limits=queue.EVIDENCE,Media=True)

	def test_packet_failure_is_visible_and_retriable(self):
		Folder = self.Store/"queue"/"4"
		with patch.object(queue,"blobs",side_effect=ValueError("原件不完整")):
			with self.assertRaisesRegex(ValueError,"原件不完整"):
				queue.update(Folder,self.Config,self.Item,self.Spec,True)
		Data = queue.status(Folder)
		self.assertEqual(Data["problem"],"原件不完整")
		self.assertNotIn("packet",Data)
		self.assertNotIn("preparing",Data)
		Accepted = self.run_watch(Folder)
		self.assertNotIn("problem",Accepted)
		self.assertIn("packet",Accepted)

	def test_link_only_sources_follow_prerequisites_on_compare(self):
		Pull = queue.pull(self.Config,self.Item)
		Source = dict(status="used",title="Flow",version="edition 1",locator="Lemma 4",depends=["P"],url="https://example.org/flow")
		Book = dict(sources=dict(flow=Source,background=dict(Source,depends=[]),local=dict(Source,path="library/read.md")))
		self.Files["state/research.json"] = wire.state.json_bytes(Book)
		with patch.object(queue,"blobs",side_effect=self.get):
			Rows = {R["id"]:R for R in queue.compare(self.Config,Pull,[])}
		self.assertEqual(Rows["A"]["linkOnly"],{"flow":"Flow · edition 1"})
		self.assertEqual(Rows["P"]["linkOnly"],Rows["A"]["linkOnly"])
		self.assertNotIn("linkOnly",Rows["B"])

	def get(self,Config,Queries,*,Limits=None,Media=False):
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

	def test_activity_uses_open_decisions_and_real_work_only(self):
		Issue = dict(number=1,state="OPEN",title="Research proposal: choose a constant",assignees=dict(nodes=[]))
		Issue["__typename"] = "Issue"
		Failed = dict(self.Item,commits=dict(nodes=[dict(commit=dict(statusCheckRollup=dict(state="FAILURE")))]))
		Data = dict(items=[Issue,dict(Issue,number=2,title="unclaimed"),dict(Issue,number=3,state="CLOSED"),Failed,
			dict(self.Item,number=5),dict(self.Item,number=6,isDraft=True),dict(self.Item,number=7,state="MERGED"),
			dict(self.Item,number=8),dict(Issue,number=9,title="work",assignees=dict(nodes=[dict(login="a")])),
			dict(self.Item,number=10,state="MERGED",mergedAt="2026-12-18")],
			jobs={8:dict(report=dict(verdict="CHANGES_REQUIRED"))})
		G = board.activity(Data)
		self.assertEqual({K:[R["number"] for R in V] for K,V in G.items()},
			dict(decision=[1,4,8],review=[5],work=[6,9],merged=[10,7]))
		self.assertEqual([R["tab"] for R in G["decision"]],["overview","checks","review"])

	def test_checks_match_both_commits_and_link_current_failure(self):
		P = queue.pull(self.Config,self.Item)
		Link = "https://github.com/org/math/actions/runs/83"
		Run = dict(id=1,head_sha=P["head"],app=dict(slug="github-actions"),html_url=Link,
			pull_requests=[dict(number=4,head=dict(sha=P["head"]),base=dict(sha=P["base"]))],
			output=dict(annotations_count=0),conclusion="success",name="Research evidence")
		Broken = dict(Run,id=2,output=dict(annotations_count=1),conclusion="failure")
		Note = dict(path="a.md",start_line=8,message="missing evidence",annotation_level="failure")
		with patch.object(gh,"api",side_effect=[dict(check_runs=[Broken,Run,dict(Run,id=3,app=dict(slug="other"))]),[Note]]):
			Info = queue.checks(P)
			self.assertEqual((Info["state"],Info["url"],Info["annotations"][0]["line"]),("failure",Link,8))
		Runner = dict(Note,path=".github",message="Process completed with exit code 1.")
		with patch.object(gh,"api",side_effect=[dict(check_runs=[Broken]),[Runner,dict(Note,message="Lean %3A old")]]):
			R = queue.checks(P)["annotations"]
			self.assertEqual([N["message"] for N in R],["Lean : old"])
		with patch.object(gh,"api",return_value=dict(check_runs=[Run])):
			self.assertEqual(queue.checks(dict(P,base="f"*40))["state"],"unmatched")
			self.assertEqual(queue.checks(dict(P,head="f"*40))["state"],"missing")

	def test_dependency_slice_matches_a_single_review_and_includes_contract(self):
		self.Data["claims"][0].update(text="a + b ≤ N",interface=dict(inputs=[],output="a + b ≤ N"))
		P = queue.pull(self.Config,self.Item)
		with patch.object(queue,"blobs",side_effect=self.get):
			Packet,_,Both = queue.packet(self.Config,P,["A","B"],"research")
			self.assertIn("interface",next(R for R in Packet["claims"] if R["id"]=="A"))
			for K in "AB":
				self.assertEqual(queue.packet(self.Config,P,[K],"research")[2][K],Both[K])
			self.Files["p.md"] = b"new premise"
			New,_,_ = queue.packet(self.Config,P,["A","B"],"research",Both)
			self.assertEqual(New["selected"],["A"])
			self.assertEqual({R["id"] for R in New["claims"]},{"P","A"})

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

	def test_unchanged_does_not_authorize_a_pending_or_returned_review(self):
		File = self.Store/"queue/4"
		First = self.run_watch(File)
		P,_ = wire.unpack(Path(First["path"]).read_bytes())
		Out = Path(First["path"]).parent/"report.json"
		self.Item["headRefOid"] = "c"*40
		self.Data["claims"][0]["title"] = "Title edit"
		Current = self.refresh()
		self.assertTrue(Current["unchanged"])
		def check():
			with patch.object(queue,"blobs",side_effect=self.get):
				queue.require_approved(File,self.Config,Current)
		with self.assertRaises(ValueError):
			check()
		def send(Verdict):
			Out.write_bytes(wire.state.json_bytes(dict(packet_sha256=First["packet"],checked_paths=list(P["inputs"]),
				verdict=Verdict,limitations=[],findings=[] if Verdict=="APPROVED" else ["fixture issue"],
				claim_results=[dict(id=K,verdict=Verdict,reason="test fixture") for K in P["selected"]])))
		send("CHANGES_REQUIRED")
		with self.assertRaises(ValueError):
			check()
		send("APPROVED")
		check()
		self.Files["state/research.json"] = wire.state.json_bytes(dict(schema="mathdesk/research-v1",
			revision=1,main=[],frontier=[],topics={},symbols={},sources=dict(
				objection=dict(status="disputed",depends=["P"],title="Disputed input",
					version="first edition",locator="Lemma 1",impact="premise",url="https://example.org/input"))))
		with self.assertRaisesRegex(ValueError,"争议来源"):
			check()
		del self.Files["state/research.json"]
		self.Files["p.md"] = b"changed"
		with self.assertRaises(ValueError):
			check()

	def test_automatic_packet_checks_actual_helpers_and_supplemental_premises(self):
		A = self.Data["claims"][0]
		A.update(formal=dict(root="A"),needs=[],paper_needs={"P":"a"*64})
		Entry,Helper = b"import Helper",b"def h := 2"
		Digest = wire.state.digest
		Inputs = {"A.lean":Digest(Entry),"Helper.lean":Digest(Helper)}
		Seal = wire.state.json_bytes(dict(review_index=3,catalog_goal="G",files=Inputs,
			roots=dict(A=dict(file="A.lean",source_inputs=Inputs))))
		for Name,Role,Raw in [("A.lean","lean",Entry),("LEAN.json","build",Seal)]:
			A["files"].append(dict(path=Name,role=Role,locator="entry",sha256=Digest(Raw)))
			self.Files[Name] = Raw
		self.Files["Helper.lean"] = Helper
		with patch.object(queue,"blobs",side_effect=self.get):
			Pr = queue.pull(self.Config,self.Item)
			def packet(Previous=None):
				return queue.packet(self.Config,Pr,["A"],"research",Previous)
			P,_,Versions = packet()
			self.assertIn("Helper.lean",P["inputs"])
			self.assertIn("p.md",P["inputs"])
			self.Files["p.md"] = b"other premise"
			self.assertNotEqual(Versions,packet(Versions)[2])
			self.Files["Helper.lean"] = b"new contents"
			with self.assertRaises(ValueError):
				packet(Versions)
			del self.Files["Helper.lean"]
			with self.assertRaises(ValueError):
				packet(Versions)
			self.Files["Helper.lean"] = b"changed and rebound"
			A["files"].append(dict(path="Helper.lean",role="lean",locator="helper",
				sha256=Digest(self.Files["Helper.lean"])))
			with self.assertRaisesRegex(ValueError,"封装"):
				packet(Versions)
			A["files"].pop()
		File = self.Store/"queue/4"
		self.Files["Helper.lean"] = Helper
		First = self.run_watch(File)
		self.Item["headRefOid"] = "c"*40
		del self.Files["Helper.lean"]
		self.assertIn("problem",self.refresh())
		self.Item["headRefOid"] = "d"*40
		self.Files["Helper.lean"] = Helper
		Recovered = self.refresh()
		self.assertTrue(Recovered["unchanged"])
		self.assertEqual(Recovered["prior"],{"A":First["packet"],"B":First["packet"]})

	def test_live_target_replaces_stale_base_on_unchanged_head(self):
		File = self.Store/"queue/4"
		First = self.run_watch(File)
		Ready = dict(action="ready",number=4)
		Pr = dict(self.Item,isDraft=True)
		with patch.object(board,"verify",return_value=dict(item=Pr)) as Check:
			Plan = board.change(self.Root,self.Config,Ready)
			self.assertIn("baseRef{target{oid}}",Check.call_args.args[1])
			self.Item["baseRef"]["target"]["oid"] = "c"*40
			Target = board.change(self.Root,self.Config,Ready)["target"]
			self.assertEqual(Plan["target"]["baseRefOid"],"b"*40)
			self.assertEqual(Target["baseRefOid"],"c"*40)
			self.assertEqual(queue.current(self.Config,4)["base"],"c"*40)
			Advanced = board.live_item(dict(Pr,isDraft=False,reviewDecision="APPROVED",
				commits=dict(nodes=[dict(commit=dict(statusCheckRollup=dict(state="SUCCESS")))])))
			self.assertEqual(board.activity(dict(items=[Advanced]))["decision"],
				[dict(number=4,reason="目标分支已更新",tab="checks")])
			Pr["baseRef"] = None
			with self.assertRaisesRegex(ValueError,"目标分支"):
				board.change(self.Root,self.Config,Ready)
			Pr["state"] = "MERGED"
			self.assertEqual(board.live_item(Pr)["baseRefOid"],"b"*40)
		Second = self.refresh()
		self.assertEqual(Second["pr"]["base"],"c"*40)
		self.assertEqual(Second["submitted"],["A","B"])
		self.assertNotEqual(First["packet"],Second["packet"])
		self.assertEqual(self.refresh()["packet"],Second["packet"])

	def test_review_pin_reads_real_target_on_rest(self):
		Base = dict(ref="stable/v1",sha="b"*40,repo=dict(full_name="org/math",id=1729,visibility="private"))
		Pr = dict(base=Base,number=4,state="open",head=dict(sha="a"*40),user=dict(login="author"),draft=False,changed_files=2)
		Target = dict(ref="refs/heads/stable/v1",object=dict(type="commit",sha="c"*40))
		with patch.object(gh,"api",side_effect=[Pr,Target]) as Api:
			self.assertEqual(gh.pin("https://github.com/org/math/pull/4")["base"],"c"*40)
			self.assertEqual(Api.call_args.args[0],"repos/org/math/git/ref/heads/stable/v1")
		with patch.object(gh,"api",return_value=dict(Target,ref="refs/heads/main")),self.assertRaises(ValueError):
			gh.live_base("org/math",Base)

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
		Loaded = queue.status(File)
		self.assertEqual(Loaded["report"]["packet_sha256"],First["packet"])
		self.assertEqual(set(Loaded["targets"]),{"A","B"})
		self.assertEqual(Loaded["targets"]["A"]["proof"],dict(role="proof",path="a.md",locator="L1"))
		Packet,_ = wire.unpack(Path(First["path"]).read_bytes())
		Body = gh.render(Packet,dict(packet=First["packet"],report=Loaded["report"],status=[],trust="ADVISORY"),"COMMENT",[])
		self.assertIn("https://github.com/org/math/blob/"+"a"*40+"/a.md#L1",Body)

	def test_identity_guard_and_missing_access(self):
		for Field in ("visibility","account","repository","base"):
			C = {**self.Config,Field:"changed"}
			with patch.object(board,"graph",return_value=(C,{})),self.assertRaises(ValueError):
				board.verify(self.Config)
		for Value in ("org/../repo","https://evil.invalid/org/repo","https://user:pass@github.com/org/repo"):
			with self.assertRaises(ValueError):
				board.repo_name(Value)
		self.assertEqual(board.repo_name("git@github.com:org/math.git"),"org/math")

	def test_lost_draft_response_only_recovers_a_unique_matching_pr(self):
		Plan = dict(config=self.Config,action="draft",title="上界",body="a\nb",number=0,
			head="a"*40,base="b"*40,source="fork/math",ref="fork:branch")
		Item = dict(self.Item,**{"headRefName":"branch","headRepository":{"nameWithOwner":"fork/math"},
			"isDraft":True,"author":{"login":"reader"},"title":"上界","body":"a\r\nb","url":"https://github.com/org/math/pull/4"})
		Found = {"drafts":{"nodes":[Item],"pageInfo":{"hasNextPage":False}}}
		with patch.object(board,"perform",side_effect=ValueError("timeout")) as Send, \
			patch.object(board,"verify",return_value=Found) as Read:
			Accepted = board.send(self.Store,Plan)
			self.assertEqual(Accepted,dict(action="draft",number=4,url=Item["url"]))
			self.assertEqual(board.send(self.Store,Plan),Accepted)
			self.assertEqual((Send.call_count,Read.call_count),(1,1))
			for Change in (dict(isDraft=False),dict(author=None),dict(title="X"),dict(body="X"),
				dict(headRefOid="c"*40),dict(headRefName="other"),dict(baseRefOid="d"*40),
				dict(baseRefName="next"),dict(baseRef=None),dict(headRepository=None)):
				Found["drafts"]["nodes"] = [dict(Item,**Change)]
				with self.assertRaises(ValueError):
					board.recover_draft(Plan)
			for Nodes in ([],[Item,Item]):
				Found["drafts"]["nodes"] = Nodes
				with self.assertRaises(ValueError):
					board.recover_draft(Plan)
			Found["drafts"].update(nodes=[Item],pageInfo=dict(hasNextPage=True))
			with self.assertRaisesRegex(ValueError,"不重复发送"):
				board.send(self.Store/"other",Plan)
			with self.assertRaisesRegex(ValueError,"不重复发送"):
				board.send(self.Store/"other",Plan)
			self.assertEqual(Send.call_count,2)

	def test_fork_validation_and_pin(self):
		def info(Key):
			return dict(target=dict(oid=Key*40))
		Form = dict(action="draft",title="test",ref="other:proof")
		Remote = dict(parent=dict(databaseId=1729),candidate=info("c"))
		Active = dict(nodes=[],pageInfo=dict(hasNextPage=False))
		with patch.object(board,"verify",return_value=dict(baseline=info("a"),active=Active)),patch.object(board,"graph",return_value=({},Remote)):
			Plan = board.change(self.Root,self.Config,Form)
			self.assertEqual(Plan["head"],"c"*40)
			Active["nodes"].append(dict(number=42,headRepository=dict(nameWithOwner="other/math")))
			with self.assertRaisesRegex(ValueError,"#42"):
				board.change(self.Root,self.Config,Form)
			Active["nodes"].clear()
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
