"""Protocol invariants tested through ordinary CLI, desktop and exchange paths."""
from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SOURCE/"desktop/core"),str(SOURCE/"plugins/math-research-workflow/scripts")]
import desk
import delivery_flow as flow
import flow_release as release
import flow_assets as assets
import flow_exchange as exchange
import flow_materials as materials
import result_form as forms
import result_record as results
import research_check as reader
import research_state as state
import claim_changes
import research_routes as routes
import research_kernel as kernel
import flow_github
import public_delivery


class KernelTests(unittest.TestCase):
	def setUp(self):
		Space = TemporaryDirectory()
		self.addCleanup(Space.cleanup)
		self.place = Path(Space.name).resolve()
		self.root = self.place/"project"
		self.root.mkdir()

	def put(self, Name, Data):
		File = self.root/Name
		File.parent.mkdir(parents=True,exist_ok=True)
		File.write_bytes(state.json_bytes(Data) if isinstance(Data,dict) else Data.encode())
		return File

	def initialize(self, Modular=True):
		Rows = []
		for Key in ("Q","A","B"):
			Name = "questions/"+Key+".md"
			self.put(Name,"# "+Key+"\n\nAll positive integers.\n")
			Rows.append(dict(id=Key,title=Key,kind="question",text="All positive integers.",needs=[],
				files=[dict(role="note",path=Name,locator="L1")]))
		if(Modular):
			self.put("research/modules.json",dict(schema="mathdesk/modules-v1"))
			for Row in Rows:
				self.put("research/results/"+Row["id"]+"/claim.json",Row)
		else:
			self.put("state/claims.json",dict(schema="mathdesk/claims-v1",claims=Rows))
		self.put("README.md","# Research\n")
		self.put("research/results/E/proof.md","# Counterexample\n\nThe integer two suffices.\n")
		self.put("research/results/E/verification.md","核验状态：自查\n\n核验范围：正整数\n\nLean 编译：无源码\n")
		return dict(id="E",title="Example",text="There is an even integer.",kind="counterexample",needs=[],
			files=[dict(path="research/results/E/proof.md",role="proof",locator="L1"),
				dict(path="research/results/E/verification.md",role="note",locator="核验说明")],
			links=[dict(id="Q",type="refutes"),dict(id="A",type="related"),dict(id="B",type="related")])

	def cli(self, *Args, Request=None):
		return subprocess.run([sys.executable,"-I","-B","-X","utf8",SOURCE/"cli/mathdesk.py","result",self.root,*Args],
			input=state.json_bytes(Request) if Request else None,capture_output=True,cwd=SOURCE)

	def test_changed_counterexample_target_cannot_bind_from_preview(self):
		Row = self.initialize()
		First = self.cli("--draft","E","--input","-",Request=Row)
		self.assertEqual(First.returncode,0,First.stderr)
		Pathname = self.root/json.loads(First.stdout)["draft"]
		self.put("questions/Q.md","# Q\n\nOnly the integer one.\n")
		Bad = self.cli("--bind","E","--input",Pathname)
		self.assertNotEqual(Bad.returncode,0)
		self.assertIn("Q",(Bad.stdout+Bad.stderr).decode())
		self.assertFalse((self.root/"research/results/E/claim.json").exists())

	def test_order_is_not_a_new_registration(self):
		Row = self.initialize()
		Bound = self.cli("--bind","E","--input","-",Request=Row)
		self.assertEqual(Bound.returncode,0,Bound.stderr)
		View = flow.view(self.root)
		Bundle = materials.Collection(View,["E"])
		Source = deepcopy(Bundle.records["E"])
		for Links in permutations(Source["links"]):
			Current = Bundle.records["E"] = dict(Source,links=list(Links))
			with self.subTest(order=[L["id"] for L in Links]):
				self.assertTrue(assets.same_version(Source,Current))
				self.assertEqual(claim_changes.change_tags(Source,Current,set()),[])
				self.assertTrue(exchange.same_registration(Source,Current,"",View.raw))
				Raw,_ = exchange.pack(Bundle)
				_,Writes,_,Added = exchange.receive(View,Raw)
				self.assertFalse(Added)
				self.assertFalse(Writes)
		Other = dict(Source,links=Source["links"][:-1])
		self.assertFalse(exchange.same_registration(Source,Other,"",View.raw))

	def git(self, *Args):
		return subprocess.run(["git","-c","user.name=Local","-c","user.email=test@example.org",
			"-c","core.autocrlf=false",*Args],cwd=self.root,capture_output=True,check=True).stdout.decode().strip()

	def baseline(self):
		self.git("init","-q")
		self.git("add","--","README.md","research/modules.json","questions",
			"research/results/Q","research/results/A","research/results/B")
		self.git("commit","-qm","before")

	def test_context_cartesian(self):
		# Independent oracle: reading links do not define the statement. All
		# three route endpoints and the statement targeted by a revision do.
		Fixed = {"question","goal","condition","example","refutes","corrects"}
		Reading = {"related","generalizes","specializes","source"}
		for Modular,Role in product((True,False),sorted(Fixed|Reading)):
			self.root = self.place/(str(Modular)+"-"+Role)
			Row = self.initialize(Modular)
			Row["links"] = []
			Row["kind"] = "counterexample" if Role=="refutes" else "result"
			if(Role in ("goal","condition","example")):
				Target = "Q" if Role=="goal" else "A"
				Row["route"] = dict(goal=Target,conditions=["Q" if Role=="condition" else "B"])
				if(Role=="example"):
					Row["route"]["example"] = "Q"
				else:
					Row["route"]["test"] = "Compare the endpoints."
			else:
				Row["links"].append(dict(id="Q",type=Role))
			Saved = forms.checkpoint(self.root,Row,Save=False)["basis"]
			Index = {R["id"]:R for R in results.catalog(self.root)["claims"]}
			Page = self.root/"questions/Q.md"
			Original = Page.read_bytes()
			for Change in ("same","heading","statement","page","unrelated"):
				with self.subTest(layout=Modular,edge=Role,change=Change):
					Local = deepcopy(Index)
					Page.write_bytes(Original if Change!="page" else b"Only the first order.\n")
					if(Change=="heading"):
						Local["Q"]["title"] = "Better wording"
					if(Change=="statement"):
						Local["Q"]["text"] = "Only at order one."
					if(Change=="unrelated"):
						Local["Unused"] = dict(Local["Q"],id="Unused",text="Other result")
					New = deepcopy(Row)
					for F in New["files"]:
						F["sha256"] = Saved["files"][F["path"]]
					results.bind(New,Local,self.root)
					self.assertEqual(results.evidence_needs(New),[])
					if(Role in Fixed and Change in ("statement","page")):
						with self.assertRaisesRegex(ValueError,"Q"):
							forms.check_basis(self.root,New,Local,Saved,"-")
					else:
						forms.check_basis(self.root,New,Local,Saved,"-")

	def test_editor_form_and_reader_agree_on_changed_targets(self):
		for Modular,Kind in product((False,True),("corrects","refutes","question")):
			with self.subTest(layout=Modular,role=Kind):
				self.root = self.place/("edit-"+Kind+str(Modular))
				Row = self.initialize(Modular)
				Row["links"] = [dict(id="Q",type=Kind)]
				if(Kind!="refutes"):
					Row["kind"] = "result"
				File = self.root/"state/claims.json"
				Call = dict(Row,op="register",root=str(self.root),module=Modular,
					base="" if Modular else str(File.stat().st_mtime_ns))
				Call["files"] = [dict(F,stamp=str((self.root/F["path"]).stat().st_mtime_ns)) for F in Row["files"]]
				Preview = desk.dispatch(dict(Call,preview=True),self.place)
				Page = self.root/"questions/Q.md"
				Original = Page.read_bytes()
				Page.write_bytes(b"Just one.")
				with self.assertRaisesRegex(ValueError,"Q"):
					desk.dispatch(dict(Call,basis=Preview["basis"]),self.place)
				self.assertNotIn("E",[R["id"] for R in results.catalog(self.root)["claims"]])
				Page.write_bytes(Original)
				self.assertEqual(desk.dispatch(dict(Call,basis=Preview["basis"]),self.place),"E")
				Raw = next(R for R in results.catalog(self.root)["claims"] if R["id"]=="E")
				self.assertNotIn("draft_basis",Raw)
				self.assertEqual(Raw["binding"]["content"],Preview["basis"]["content"])
				self.assertFalse(flow.view(self.root).reason("E"))
				Page.write_bytes(b"Just one.")
				self.assertIn("Q",flow.view(self.root).reason("E"))
				Check = reader.check(self.root)
				self.assertFalse(Check["ok"])
				self.assertTrue(any("Q" in I["reason"] for I in Check["checks"]["links"]["issues"]))

	def test_proof_order_context_and_transfer_are_independent(self):
		Row = self.initialize()
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Original = flow.view(self.root).raw["E"]
		for Kind in ("title","advice","statement","premise","parent-version","attachment","retarget"):
			with self.subTest(change=Kind):
				New = deepcopy(Original)
				if(Kind=="title"):
					New["title"] += " (short)"
				if(Kind=="advice"):
					New["materials"] = [dict(path="notes/reading.md")]
				if(Kind=="statement"):
					New["text"] = "A different statement"
				if(Kind=="premise"):
					New["needs"] = ["Q"]
				if(Kind=="parent-version"):
					New["binding"]["parents"] = dict(Q="x")
				if(Kind=="attachment"):
					New["files"][0]["locator"] = "L3"
				if(Kind=="retarget"):
					New["links"][0]["id"] = "A"
				self.assertEqual(assets.same_version(Original,New),Kind in ("title","advice","retarget"))
				self.assertEqual(exchange.reviewed_same(Original,New),Kind in ("title","advice"))

	def test_markdown_json_and_desk_share_the_same_binding_and_failure(self):
		Seen = []
		for Format in ("markdown","json","editor"):
			self.root = self.place/Format
			Row = self.initialize()
			if(Format=="editor"):
				Args = dict(Row,op="register",module=True,root=str(self.root),base="")
				Args["files"] = [dict(F,stamp=str((self.root/F["path"]).stat().st_mtime_ns)) for F in Row["files"]]
				Draft = desk.dispatch(dict(Args,draft=True),self.place)
				def commit():
					return desk.dispatch(dict(Args,basis=Draft["basis"]),self.place)
			else:
				if(Format=="markdown"):
					Text = "# Example\n成果编号：E\n相关结果：B、A\n反例针对：Q\n@@陈述\nThere is an even integer.\n"
					Pathname = self.place/"single.md"
					Pathname.write_text(Text,encoding="utf8")
					Initial = self.cli("--draft","E","--input",Pathname)
				else:
					Initial = self.cli("--draft","E","--input","-",Request=Row)
				self.assertEqual(Initial.returncode,0,Initial.stderr)
				Draft = json.loads(Initial.stdout)
				def commit():
					R = self.cli("--bind","E","--input",self.root/Draft["draft"])
					if(R.returncode):
						raise ValueError(R.stderr.decode())
					return "E"
			Page = self.root/"questions/Q.md"
			Original = Page.read_bytes()
			Page.write_bytes(b"Only one order.")
			with self.assertRaisesRegex(ValueError,"Q"):
				commit()
			Page.write_bytes(Original)
			self.assertEqual(commit(),"E")
			Seen.append(json.loads((self.root/"research/results/E/claim.json").read_bytes()))
		for Row in Seen:
			self.assertEqual(Row["kind"],"counterexample")
			self.assertEqual(Row["relation_versions"],Seen[0]["relation_versions"])
			self.assertTrue(exchange.reviewed_same(Seen[0],Row))

	def test_packet_matrix_across_old_and_new_projects(self):
		for A,B in product((False,True),repeat=2):
			self.root = self.place/("source-"+str(A)+str(B))
			Row = self.initialize(A)
			Sender = self.root
			self.root = self.place/("reader-"+str(A)+str(B))
			self.initialize(B)
			Receiver = self.root
			self.root = Sender
			# Reader materials exist independently. Equal paths are not proof of equal content.
			self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
			Packet = self.place/(Sender.name+".zip")
			Request = dict(schema=flow.SCHEMA,operation="receive")
			Packed = flow.execute(Sender,dict(schema=flow.SCHEMA,operation="pack",claims=["E"]),Output=Packet)
			self.assertEqual(Packed["status"],"saved",Packed.get("error"))
			Peek = flow.execute(Receiver,Request,Source=Packet)
			self.assertEqual(Peek["status"],"preview",Peek.get("error"))
			self.assertEqual(Peek["records"][0]["refutes"],["Q"])
			Target = Receiver/"questions/Q.md"
			Before = Target.read_bytes()
			Target.write_bytes(b"Revised question.")
			with self.subTest(sender=A,receiver=B):
				Failed = flow.execute(Receiver,Request,Source=Packet,Confirm=Peek["token"])
				self.assertEqual(Failed["status"],"blocked")
			self.assertNotIn("E",[R["id"] for R in results.catalog(Receiver)["claims"]])
			Target.write_bytes(Before)
			Applied = flow.execute(Receiver,Request,Source=Packet,Confirm=Peek["token"])
			self.assertEqual(Applied["status"],"applied",Applied.get("error"))
			self.assertEqual(flow.execute(Receiver,Request,Source=Packet)["status"],"unchanged")
			Return = self.place/(Receiver.name+".zip")
			Again = flow.execute(Receiver,dict(schema=flow.SCHEMA,operation="pack",claims=["E"]),Output=Return)
			self.assertEqual(Again["status"],"saved")
			self.assertEqual(flow.execute(Sender,Request,Source=Return)["status"],"unchanged")

	def test_one_target_can_have_two_roles(self):
		Row = self.initialize()
		Row.update(kind="result",route=dict(goal="Q",conditions=["A","B"],test="Both?"),
			links=[dict(type="corrects",id="B")])
		Saved = forms.checkpoint(self.root,Row,Save=False)["basis"]
		Index = {R["id"]:R for R in results.catalog(self.root)["claims"]}
		for F in Row["files"]:
			F["sha256"] = Saved["files"][F["path"]]
		for Mode,Conditions in [("same",["B","A"]),("lost",["A"])]:
			Candidate = dict(Row,route=dict(Row["route"],conditions=Conditions))
			results.bind(Candidate,Index,self.root)
			if(Mode=="lost"):
				with self.assertRaisesRegex(ValueError,"B|条件"):
					forms.check_basis(self.root,Candidate,Index,Saved,"-")
			else:
				forms.check_basis(self.root,Candidate,Index,Saved,"-")

	def test_appending_a_challenge_preserves_existing_pins(self):
		Row = self.initialize()
		Row["links"] = [dict(type="corrects",id="Q")]
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Original = {R["id"]:R for R in results.records(results.catalog(self.root))}
		Target = self.root/"questions/Q.md"
		Old = Target.read_bytes()
		Update = dict(claim="E",refutes=["B"])
		Before = (self.root/"research/results/E/claim.json").read_bytes()
		Target.write_bytes(b"Only at order two")
		with self.assertRaisesRegex(ValueError,"Q"):
			routes.connect(self.root,Update)
		self.assertEqual((self.root/"research/results/E/claim.json").read_bytes(),Before)
		Target.write_bytes(Old)
		self.assertTrue(routes.connect(self.root,Update)["map_changed"])
		Now = {R["id"]:R for R in results.records(results.catalog(self.root))}
		self.assertEqual(list(claim_changes.history_issues(Original,Now,[],[])),[])
		self.assertEqual(set(Now["E"]["relation_versions"]),{"corrects:Q","refutes:B"})
		Incomplete = deepcopy(Now)
		del Incomplete["E"]["relation_versions"]["refutes:B"]
		self.assertTrue(list(claim_changes.history_issues(Original,Incomplete,[],[])))
		for Value in (Original,Now):
			Value["E"].pop("relation_versions")
		Now["E"]["links"][0]["id"] = "A"
		self.assertTrue(list(claim_changes.history_issues(Original,Now,[],[])))

	def test_stale_challenge_never_spends_a_proof_grade(self):
		R = dict(id="E",challenges=[dict(id="Q",text="For all x")],route_issue="Question changed",
			check=dict(tier="lean",code="strict",challengesReviewed=True))
		self.assertFalse(next(routes.objections([R]))["verified"])
		self.assertEqual(R["check"]["code"],"strict")

	def test_git_conversion_cannot_substitute_the_staged_blob(self):
		Row = self.initialize()
		self.put(".gitattributes","*.md text eol=lf\n")
		self.baseline()
		self.git("add",".gitattributes")
		self.git("commit","-qm","Normalize Markdown")
		Original = self.root/Row["files"][0]["path"]
		Original.write_bytes(Original.read_bytes().replace(b"\n",b"\r\n"))
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Preview = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="test/lf",claims=["E"]))
		self.assertEqual(Preview["status"],"blocked")
		self.assertIn("proof.md",Preview["error"])

	def test_claimed_workspace_cannot_hide_a_registered_hold(self):
		self.initialize()
		Registry = self.place/"registered"
		Registry.mkdir()
		Other = self.place/"other"
		Other.mkdir()
		with patch.object(flow.review,"registered_workspace",return_value=Registry):
			with patch.object(assets,"workspace_holds",return_value={"Q":"Check source"}) as Held:
				View = flow.view(self.root,Cache=Other)
				Held.assert_called_once_with(View,Registry)

	def test_partial_push_reports_the_remote_head_without_repeating_the_write(self):
		Detail = dict(checks=dict(ok=True,review=["E"]),branch="topic/test",title="Example",base="a"*40)
		Account = dict(repository="team/project",base="main")
		with patch.object(flow_github,"push",return_value="b"*40) as Pushed, \
			patch.object(flow_github,"check_target",side_effect=ValueError("主线已变化")):
			with self.assertRaisesRegex(ValueError,"topic/test.*bbbbbbb"):
				flow_github.send_pull(self.root,Account,Detail)
			Pushed.assert_called_once()

	def test_private_legacy_index_does_not_supply_public_attachment_metadata(self):
		Row = self.initialize(False)
		self.git("init","-q")
		self.put("reading/extract.md","Public text")
		Row["reading_refs"] = {"materials":["reading/extract.md"]}
		self.put("state/materials.json",dict(schema="mathdesk/materials-v1",items=[dict(
			title="Private note",usage="For the author",claims=["E"],group="笔记",path="reading/extract.md")]))
		Registry = json.loads((self.root/"state/claims.json").read_bytes())
		Registry["claims"].append(Row)
		self.put("state/claims.json",Registry)
		Bound = self.cli("--bind","E")
		self.assertEqual(Bound.returncode,0,Bound.stderr)
		Args = dict(schema=flow.SCHEMA,operation="pack",claims=["E"])
		self.assertEqual(flow.execute(self.root,Args)["status"],"preview")
		self.put(".gitignore","/state/materials.json\n")
		Bad = flow.execute(self.root,Args)
		self.assertEqual(Bad["status"],"blocked")
		self.assertIn("state/materials.json",Bad["error"])

	def test_private_definition_cannot_move_via_another_article(self):
		Row = self.initialize(False)
		self.git("init","-q")
		File = self.root/"state/claims.json"
		Book = json.loads(File.read_bytes())
		Book["claims"][1]["reading_refs"] = {"symbols":["x"]}
		self.put("state/claims.json",Book)
		import research_notes
		research_notes.apply(self.root,dict(symbols=dict(x=dict(name="x",meaning="Private context"))))
		(self.root/Row["files"][0]["path"]).write_bytes(b"# Proof\nSee [x](#sym-x).\n")
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Args = dict(schema=flow.SCHEMA,operation="pack",claims=["E"])
		self.assertEqual(flow.execute(self.root,Args)["status"],"preview")
		self.put(".gitignore","/state/research.json\n")
		Bad = flow.execute(self.root,Args)
		self.assertEqual(Bad["status"],"blocked")
		self.assertIn("state/research.json",Bad["error"])

	def test_unchanged_page_is_not_part_of_the_plan(self):
		Row = self.initialize()
		self.put(public_delivery.PAGE,public_delivery.MARK+"\n# Previously published\n")
		self.baseline()
		self.git("add",public_delivery.PAGE)
		self.git("commit","-qm","old index")
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		self.put(".gitignore","/docs/living-survey.md\n")
		Args = dict(schema=flow.SCHEMA,operation="stage",claims=["E"],branch="test/small",base="HEAD")
		Preview = flow.execute(self.root,Args)
		self.assertEqual(Preview["status"],"preview",Preview.get("error"))
		self.assertNotIn(public_delivery.PAGE,Preview["paths"])

	def test_pushed_branch_is_known_even_if_ref_readback_times_out(self):
		Info = dict(repository="team/project",account="user",actor=1,base="main")
		def local_git(_Folder, *Args, **Options):
			if("rev-parse" in Args):
				return "b"*40
			return ""
		with patch.object(flow_github,"check_target"),patch.object(flow_github,"git",side_effect=local_git), \
			patch.object(flow_github,"gh",side_effect=subprocess.TimeoutExpired("gh",5)):
			with self.assertRaisesRegex(ValueError,"topic/test.*bbbbbbbb"):
				flow_github.push(self.root,Info,"topic/test","Example")

	def test_confirmation_rechecks_publication_policy(self):
		Row = self.initialize()
		self.baseline()
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Workspace = self.place/"desk"
		Workspace.mkdir()
		Request = dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="test/policy",claims=["E"])
		Preview = flow.execute(self.root,Request,Cache=Workspace)
		self.assertEqual(Preview["plan"],"prepared")
		self.put(".gitignore","/research_map.md\n")
		Dest = self.place/"frozen"
		Stopped = flow.execute(self.root,Request,Cache=Workspace,Output=Dest,Confirm=Preview["token"])
		self.assertEqual(Stopped["status"],"blocked")
		self.assertIn("research_map.md",Stopped["error"])
		self.assertFalse(Dest.exists())

	def test_crossed_review_uses_statements_and_not_condition_order(self):
		First = dict(goal=dict(id="Q",text="Every order"),conditions=[dict(id="A",text="All x"),dict(id="B",text="All y")])
		Swapped = dict(First,conditions=deepcopy(First["conditions"][::-1]))
		self.assertTrue(kernel.reviewed_scope("reduction",First,Swapped))
		Swapped["conditions"][0]["text"] = "Some y"
		self.assertFalse(kernel.reviewed_scope("reduction",First,Swapped))

	def test_only_a_matching_plan_can_supply_generated_pages(self):
		Row = self.initialize()
		self.baseline()
		self.assertEqual(self.cli("--bind","E","--input","-",Request=Row).returncode,0)
		Workspace = self.place/"desk"
		Workspace.mkdir()
		Stage = dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="topic/one",claims=["E"])
		Plan = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="plan",base="HEAD"))
		Group = next(R for R in Plan["groups"] if R["id"]=="E")
		Original = self.git("status","--porcelain")
		Preview = flow.execute(self.root,Stage,Cache=Workspace)
		self.assertEqual(Preview["status"],"preview",Preview.get("error"))
		self.assertEqual(Preview["plan"],"prepared")
		self.assertEqual(Group["claims"],Preview["claims"])
		self.assertEqual(self.git("status","--porcelain"),Original)
		Receipt, = (Workspace/"delivery-plans").glob("*.json")
		Data = json.loads(Receipt.read_bytes())
		self.assertFalse(any(N.endswith("proof.md") for N in Data["generated"]))
		def confirm(Where, **Changes):
			return flow.execute(self.root,dict(Stage,**Changes),Cache=Workspace,Output=self.place/Where,Confirm=Preview["token"])
		self.assertEqual(confirm("wrong",branch="topic/two")["status"],"blocked")
		self.assertFalse((self.place/"wrong").exists())
		with patch.object(release,"assemble",side_effect=AssertionError("reassembled")), \
			patch.object(release,"check_files",wraps=release.check_files) as Check:
			Accepted = confirm("fresh")
			self.assertEqual(Accepted["plan"],"reused",Accepted)
			Check.assert_called_once()
		self.assertEqual(Accepted["paths"],Preview["paths"])
		Data["generated"]["README.md"] = "Not in this delivery."
		Receipt.write_bytes(state.json_bytes(Data))
		Actual = confirm("rebuilt")
		self.assertEqual(Actual["plan"],"rebuilt")
		self.assertEqual((self.place/"rebuilt/README.md").read_bytes(),(self.root/"README.md").read_bytes())
		self.put("questions/Q.md","Other text")
		self.assertEqual(confirm("stale")["status"],"blocked")
		self.assertFalse((self.place/"stale").exists())


if __name__=="__main__":
	unittest.main()
