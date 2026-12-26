"""The flow adapter must remain offline by default and never promote a working draft."""
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import shutil
import subprocess
import sys
import unittest
from zipfile import ZipFile, ZipInfo

SOURCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SOURCE/"desktop/core"),str(SOURCE/"plugins/math-research-workflow/scripts")]
import delivery_flow as flow
import flow_assets as assets
import flow_exchange as exchange
import flow_materials as materials
import flow_release as release
import result_record as records
import desk


class FlowTests(unittest.TestCase):
	def setUp(self):
		Temp = TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.Root = self.Base/"shared study"
		shutil.copytree(SOURCE/"desktop/example",self.Root)

	def request(self, Op, **Fields):
		return dict(schema=flow.SCHEMA,operation=Op,**Fields)

	def apply(self, Op, **Fields):
		return flow.execute(self.Root,self.request(Op,**Fields))

	def git(self,*Args):
		return subprocess.run(["git","-c","user.name=Test","-c","user.email=test@example.org",
			"-c","core.autocrlf=false",*Args],cwd=self.Root,capture_output=True,check=True).stdout.decode().strip()

	def test_same_projection_in_reader_and_api_no_seal_from_a_draft(self):
		Before = sorted(self.Root.rglob("*"))
		Req = self.request("assets",claims=["T1"])
		Expected = flow.execute(self.Root,Req)
		self.assertEqual(Expected,desk.dispatch(dict(op="flow",root=str(self.Root),flow=Req),self.Base))
		[Row] = Expected["items"]
		self.assertEqual(Row["mode"],"reading")
		self.assertEqual(Row["needs"],["L1"])
		for Op in ("sources","pack","coverage","register","part"):
			Result = self.apply(Op,claims=["T1"])
			if(Op=="coverage"):
				self.assertFalse(Result["offers"])
			else:
				self.assertEqual(Result["status"],"blocked")
		self.assertEqual(Before,sorted(self.Root.rglob("*")))

	def test_local_asset_read_does_not_require_git_on_path(self):
		from unittest.mock import patch
		(self.Root/".git").mkdir()
		with patch("flow_materials.checks.git",side_effect=FileNotFoundError):
			Result = self.apply("assets")
		self.assertEqual(Result["status"],"ok")
		self.assertEqual(Result["repository"],"")

	def test_untrusted_fields_and_unrelated_outputs_fail_closed(self):
		for Bad in [dict(schema="flow-v2",operation="plan"),self.request("plan",confirm="0"*64),
			self.request("receive",source="local.zip"),self.request("pins",projects=["other"]),
			self.request("share",claims=["T1"]),self.request("part",claims=["T1","L1"]),
			self.request("assets",claims=["T1","T1"]),self.request("shell")]:
			with self.subTest(Body=Bad):
				self.assertEqual(flow.execute(self.Root,Bad)["status"],"blocked")
		Dest = self.Base/"draft.zip"
		Unexpected = flow.execute(self.Root,self.request("plan"),Output=Dest)
		self.assertEqual(Unexpected["status"],"blocked")
		self.assertFalse(Dest.exists())
		for Link in ("file:///private","https://github.com/org/repo/blob/main/mathdesk-result.zip"):
			self.assertEqual(self.apply("receive",link=Link)["status"],"blocked")

	def test_old_reports_cannot_supply_missing_authorisations(self):
		Old = dict(role="review",path="runs/first-user/report.json")
		Current = dict(role="review",path="runs/second-user/report.json")
		self.assertIs(records.report_file([Old,Current],"review","second"),Current)
		for Reports in ([Old],[Old,Current,Current]):
			with self.assertRaises(ValueError):
				records.report_file(Reports,"review","second")

	def test_whole_paper_requires_the_auxiliary_citation_original(self):
		from flow_impact import confirm_external
		Packet = dict(roots={"main":{"external_axioms":[]},"aux":{"external_axioms":["ref"]}},
			citations={"ref":dict(citation="source",declaration="ref",locator="p. 2",confirmation_sha256="a"*64)})
		for File in ([],[dict(role="source",state="same",sha256="a"*64)],[dict(role="axioms",state="changed",sha256="a"*64)]):
			with self.assertRaisesRegex(ValueError,"确认原件"):
				confirm_external(Packet,File)
		confirm_external(Packet,[dict(role="axioms",state="same",sha256="a"*64)])

	def test_same_content_does_not_excuse_different_premise_versions(self):
		A = dict(id="R",kind="result",needs=["P"],text="statement",binding=dict(version=2,parents={"P":"one"}))
		A["binding"]["content"] = records.signature(A)
		B = dict(A,binding=dict(A["binding"],parents={"P":"two"}))
		self.assertEqual(records.signature(A),records.signature(B))
		self.assertFalse(assets.same_version(A,B))
		self.assertFalse(exchange.reviewed_same(A,B))
		def pin(Repo):
			return dict(id="R",repository=Repo,version=A["binding"]["content"],parents=A["binding"]["parents"])
		C = dict(A,borrowed=dict(pin("middle"),upstream=pin("first")))
		self.assertEqual(set(assets.sources_for(C)),{"middle","first"})
		C["borrowed"]["upstream"]["upstream"] = pin("middle")
		with self.assertRaisesRegex(ValueError,"循环"):
			assets.sources_for(C)

	def test_central_citations_and_reading_material_survive_a_round_trip(self):
		import flow_catalogue as ledger
		import research_notes as notes
		import reading_materials as reading
		Ref = dict(title="Source",claims=["T1"],depends=["T1"],status="disputed",path="proofs/item.md")
		Material = dict(path="proofs/item.md",title="Old reading",group="笔记",usage="context")
		Rows = {"T1":dict(id="T1",research=dict(sources=dict(Original=Ref)),materials=[Material])}
		Target = dict(schema="mathdesk/claims-v1",claims=[])
		Old = {ledger.CLAIMS:(self.Root/ledger.CLAIMS).read_bytes()}
		Writes = {}
		ledger.prepare(self.Root,Rows,Target,Writes,Old)
		for Name,Body in Writes.items():
			(self.Root/Name).write_bytes(Body)
		self.assertEqual(notes.load(self.Root)[1]["sources"]["Original"],Ref)
		Items = reading.manifest_rows(self.Root,ledger.MATERIALS,8_000_000,reading.SCHEMA,"items")
		self.assertTrue(any(I["title"]=="Old reading" and I["claims"]==["T1"] for I in Items))
		Restored = {R["id"]:R for R in Target["claims"]}
		ledger.attach(self.Root,Restored)
		self.assertEqual(Restored,Rows)

	def test_thematic_part_does_not_become_a_proof_dependency(self):
		Key = dict(files=[],links=[dict(id="Q",type="part")])
		self.assertEqual(assets.parts(Key,{"Q":dict(files=[])}),[])
		Bound = dict(role="build",path="evidence/LEAN.json",sha256="1"*64)
		Key["files"].append(Bound)
		self.assertEqual(assets.parts(Key,{"Q":dict(files=[])}),[])
		self.assertEqual(assets.parts(Key,{"Q":dict(files=[Bound])}),["Q"])

	def test_interrupted_intake_preserves_existing_files(self):
		View = flow.view(self.Root)
		Old = (self.Root/exchange.CLAIMS).read_bytes()
		A,B = "papers/alpha.md","papers/zeta.md"
		(self.Root/B).parent.mkdir()
		(self.Root/B).write_bytes(b"original")
		with self.assertRaises(FileExistsError):
			exchange.commit_additions(View,{A:b"new",B:b"other"},{exchange.CLAIMS:Old})
		self.assertFalse((self.Root/A).exists())
		self.assertEqual((self.Root/B).read_bytes(),b"original")
		self.assertEqual((self.Root/exchange.CLAIMS).read_bytes(),Old)

	def test_unknown_archives_never_become_files(self):
		for Name in ("../outside.md","files/evidence/../../outside.md","files/other.md","files/aux.txt"):
			Stream = io.BytesIO()
			with ZipFile(Stream,"w") as Package:
				Package.writestr("manifest.json",b"{}")
				Entry = ZipInfo(Name)
				if(Name=="files/other.md"):
					Entry.external_attr = 0o120777<<16
				Package.writestr(Entry,b"test")
			with self.subTest(Name=Name),self.assertRaises(ValueError):
				exchange.unpack(Stream.getvalue())
		for Name in ("state/claims.json",".github/workflows/x.yml","x/lakefile.lean","x/AGENTS.md",
			"notes/../x.md","evidence/claim.json","docs/survey-github.md"):
			with self.subTest(Name=Name),self.assertRaises(ValueError):
				materials.material_path(Name)

	def test_module_inventory_follows_lean_imports_not_prose(self):
		Text = "module\n/- import Comment /- nested -/ -/\npublic import Space.A -- B\nimport C D\nexample : True := by trivial"
		self.assertEqual(list(materials.lean_imports(Text)),["Space.A","C","D"])
		for File in ("targets.json","a/targets-extra.json","a/tool-target.json","a/target.json"):
			self.assertTrue(records.target_name(File))
		self.assertFalse(records.target_name("untargeted.json"))
		self.assertEqual(release.lean_label("Lean (version 4.31.0, x86_64, Release)"),"Lean 4.31.0")

	def test_a_late_paper_cannot_reopen_or_clear_another_packets_feedback(self):
		import review_handoff as handoff
		Pathname = self.Root/exchange.CLAIMS
		Book = json.loads(Pathname.read_bytes())
		Row = next(R for R in Book["claims"] if R["id"]=="L1")
		records.bind(Row,{})
		Pathname.write_bytes(json.dumps(Book).encode())
		Active,Earlier = "a"*64,"a"*63+"b"
		handoff.remember(self.Root,dict(catalog="."),"L1",Active,"paper")
		Current = self.Root/".research-state/lean-return/L1.json"
		def feedback(Packet,Note):
			return handoff.feedback(self.Root,Row,dict(statement=Row["text"],proof_files={}),
				dict(packet_sha256=Packet),Note)
		self.assertFalse(feedback(Earlier,dict(reason="old")))
		self.assertFalse(Current.exists())
		self.assertTrue(feedback(Active,dict(reason="open")))
		self.assertFalse(feedback(Earlier,None))
		self.assertEqual(json.loads(Current.read_bytes())["note"]["reason"],"open")
		self.assertTrue(feedback(Active,None))
		self.assertFalse(Current.exists())

	def test_rejected_report_is_not_a_math_rejection_or_a_pending_reader(self):
		import review_handoff as handoff
		Pathname = self.Root/exchange.CLAIMS
		Book = json.loads(Pathname.read_bytes())
		Entry = next(R for R in Book["claims"] if R["id"]=="L1")
		records.bind(Entry,{})
		Pathname.write_bytes(json.dumps(Book).encode())
		Key = Entry["id"]
		Packet = "b"*64
		Info = dict(packet_sha256=Packet,kind="formal-readback",reviewer_id="external:one")
		handoff.remember(self.Root,dict(catalog="."),Key,Packet,"blind")
		def phase():
			return handoff.pointer(self.Root,Entry)["phase"]
		handoff.reviewer_event(self.Root,"dispatch",Info,Packet+"/packet.json")
		self.assertEqual(phase(),"blind_sent")
		handoff.reviewer_event(self.Root,"invalid",Info,None)
		self.assertEqual(phase(),"receipt")
		Second = dict(Info,reviewer_id="external:two")
		handoff.reviewer_event(self.Root,"dispatch",Second,Packet+"/packet.json")
		handoff.reviewer_event(self.Root,"invalid",Info,None)
		self.assertEqual(phase(),"blind_sent")
		handoff.reviewer_event(self.Root,"receive",dict(Second,verdict="APPROVED"),None)
		handoff.reviewer_event(self.Root,"invalid",Info,None)
		self.assertEqual(phase(),"compare")

	def test_peer_receives_same_proof_without_a_private_branch(self):
		# The pre-0.9.4 archive carries the bound draft signature, not draft contents.
		from copy import deepcopy
		from types import SimpleNamespace
		self.git("init","-q")
		self.git("remote","add","origin","https://github.com/team/math.git")
		Draft = dict(id="Draft",kind="lemma",title="x",text="statement",needs=[],author_ids=["writer"],
			files=[dict(role="proof",path="research/results/Draft/proof.md",locator="L3",sha256="a"*64)])
		records.bind(Draft,{})
		New = dict(Draft,id="Result",formal=dict(root="Draft",coverage="full"),
			files=[dict(Draft["files"][0],path="research/results/Result/proof.md"),
				dict(role="build",path="research/results/Result/verification/LEAN.json",sha256="b"*64)],
			links=[dict(type="corrects",id="Draft")])
		del New["binding"]
		records.bind(New,{})
		View = SimpleNamespace(root=self.Root,raw={},rows={})
		Original = dict(repository="team/math",records={"Result":New},context={"Draft":assets.version(Draft)})
		P = deepcopy(Original)
		exchange.resolve_context(View,P)
		R = P["records"]["Result"]
		self.assertEqual(R["links"],[])
		self.assertEqual(R["history_links"],[dict(id="Draft",type="corrects",sameProof=True,version=assets.version(Draft))])
		self.assertTrue(assets.same_version(New,R))
		self.assertNotIn("Draft",P["records"])
		View.raw["Draft"] = Draft
		View.rows["Draft"] = dict(files=[dict(role="proof",state="same")])
		exchange.resolve_context(View,dict(P,context={}))
		self.assertEqual(R,New)
		View.rows["Draft"]["files"][0]["state"] = "changed"
		with self.assertRaises(ValueError):
			exchange.resolve_context(View,deepcopy(Original))
		View.raw.clear()
		for Change in ("wording","locator","author","unrelated","repository","missing source","local files"):
			Packet = deepcopy(Original)
			Entry = Packet["records"]["Result"]
			if(Change=="wording"):
				Entry["text"] = "a stronger statement"
			if(Change=="locator"):
				Entry["files"][0]["locator"] = "L4"
			if(Change=="author"):
				Entry["author_ids"] = ["someone else"]
			if(Change=="unrelated"):
				Entry["links"][0]["type"] = "question"
			if(Change=="repository"):
				Packet["repository"] = "other/math"
			if(Change=="missing source"):
				Entry["files"].pop(0)
			if(Change=="local files"):
				(self.Root/"research/results/Draft").mkdir(parents=True)
			with self.subTest(Change=Change), self.assertRaises(ValueError):
				exchange.resolve_context(View,Packet)

	def test_flat_lake_targets_preserve_root_configuration(self):
		from types import SimpleNamespace
		import flow_lake
		Toolchain = self.Root/"lean-toolchain"
		Toolchain.write_text("leanprover/lean4:v4.31.0\n")
		File = self.Root/"lakefile.toml"
		Body = b'# Keep me\r\nname = "Book"\r\ndefaultTargets = ["Base"]\r\n[[lean_lib]]\r\nname = "Base"'
		File.write_bytes(Body)
		Pathname = "research/results/Study A/verification/Result.lean"
		Group = SimpleNamespace(imports={"Base":"Base.lean"},external={"Init"})
		Row = dict(files=[dict(path=Pathname,role="lean",sha256="a"*64)])
		Packet = dict(declarations=[dict(lean_version="Lean (version 4.31.0, Release)")],
			files={"Result.lean":"a"*64},roots={"r":dict(file="Result.lean")})
		def integrate(*Protected):
			return flow_lake.integrate(self.Root,Group,[(Row,Packet)],set(Protected))
		for Text in (Body+b'\n[[lean_lib]]\nname = "Result"\nsrcDir = "other"',
			Body+b'\nroots = ["Base.Sub"]\n',b"bad =",Body+b'\n[[lean_exe]]\nname = "result"'):
			File.write_bytes(Text)
			self.assertEqual(integrate()["status"],"manual")
			self.assertEqual(File.read_bytes(),Text)
		File.write_bytes(Body)
		self.assertEqual(integrate("lakefile.toml")["status"],"manual")
		Toolchain.write_text("leanprover/lean4:v4.35.0\n")
		self.assertEqual(integrate()["status"],"manual")
		Toolchain.write_text("leanprover/lean4:v4.31.0\n")
		Group.imports["Foreign"] = "elsewhere/Foreign.lean"
		self.assertEqual(integrate()["status"],"manual")
		self.assertEqual(File.read_bytes(),Body)
		del Group.imports["Foreign"]
		Result = integrate()
		if(sys.version_info<(3,11) and "tomli" in Result.get("reason","")):
			self.assertEqual(Result["status"],"manual")
			self.assertEqual(File.read_bytes(),Body)
			return
		self.assertEqual(Result["command"],"lake build Result")
		self.assertEqual(Result["added"],["Result"])
		New = File.read_bytes()
		self.assertTrue(New.startswith(Body))
		self.assertIn(b'srcDir = "research/results/Study A/verification"\r\n',New)
		self.assertEqual(integrate()["added"],[])
		self.assertEqual(File.read_bytes(),New)

	def test_a_title_change_is_not_a_new_proof(self):
		self.git("init","--quiet")
		self.git("add","--",".")
		self.git("commit","-qm","baseline")
		File = self.Root/exchange.CLAIMS
		Data = json.loads(File.read_bytes())
		Data["claims"][0]["title"] = "Reworded title"
		File.write_bytes(json.dumps(Data,ensure_ascii=False).encode())
		Result = self.apply("impact",base="HEAD",claims=["T1"])
		self.assertEqual(Result["items"][0]["action"],"display")
		Data["claims"][0]["text"] += " (different statement)"
		File.write_bytes(json.dumps(Data,ensure_ascii=False).encode())
		Result = self.apply("impact",base="HEAD",claims=["T1"])
		self.assertEqual(Result["items"][0]["action"],"recheck")
		self.assertEqual(self.git("diff","--cached","--name-only"),"")


if __name__=="__main__":
	unittest.main()
