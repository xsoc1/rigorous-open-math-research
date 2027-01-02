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
import agent_review as review
import proof_delivery
import research_check
import verification_note
import review_snapshot
import merged_results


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

	def test_counterexample_context_identifies_target_premises(self):
		from types import SimpleNamespace
		Target = dict(id="Goal",needs=["Premise"],text="statement",files=[],binding=dict(version=2,parents={"Premise":"a"*64}))
		Target["binding"]["content"] = records.signature(Target)
		Claim = dict(id="C",links=[dict(type="refutes",id="Goal")])
		Group = SimpleNamespace(publish=False,repository="",commit="",keys=["C"],records={"C":Claim},paths={},
			view=SimpleNamespace(raw={"Goal":Target}),context={"Goal"})
		_,Incoming = exchange.pack(Group)
		View = SimpleNamespace(raw=Group.view.raw,rows={"Goal":Target})
		exchange.resolve_context(View,Incoming)
		Target["binding"]["parents"]["Premise"] = "b"*64
		with self.assertRaisesRegex(ValueError,"前提版本"):
			exchange.resolve_context(View,Incoming)
		Target["text"] = "other statement"
		with self.assertRaisesRegex(ValueError,"原绑定"):
			exchange.pack(Group)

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
		self.assertEqual(assets.parts(Key,{"Q":dict(files=[Bound])}),[])
		Key["formal"] = dict(root="Lemma")
		self.assertEqual(assets.parts(Key,{"Q":dict(files=[Bound],formal=dict(root="Theorem"))}),["Q"])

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

	def test_supplement_only_input_is_a_paper_requirement_not_a_theorem_premise(self):
		from types import SimpleNamespace
		from copy import deepcopy
		P = dict(id="P",title="P",text="given",kind="lemma",needs=[],files=[dict(path="p.md",role="proof",sha256="a"*64)])
		records.bind(P,{})
		Link = dict(version=assets.version(P))
		Main = dict(id="M",title="Main",kind="result",text="main",needs=[],files=[],formal=dict(root="G"))
		Sheet = dict(review_index=3,catalog_goal="G",roots=dict(G=dict(premises={}),A=dict(premises={"P":Link})))
		records.attach_paper_needs(Main,Sheet)
		records.bind(Main,{"P":P})
		self.assertEqual(Main["needs"],[])
		self.assertEqual(Main["binding"]["parents"],{})
		self.assertEqual(records.evidence_needs(Main),["P"])
		self.assertEqual(records.paper_needs(Sheet,"A"),{})
		self.assertFalse(records.drift(Main,{"P":P}))
		self.assertTrue(records.drift(Main,{"P":dict(P,text="different")}))
		View = SimpleNamespace(raw={"P":P},reason=lambda key,**options:"",rows={"M":Main,"P":P})
		self.assertEqual(assets.Library.closure(View,["M"],False),["M","P"])
		self.assertEqual(exchange.dependencies(View,{"M":Main}),{"M","P"})
		with self.assertRaisesRegex(ValueError,"缺少随附前提"):
			exchange.check_inventory(dict(records={"M":deepcopy(Main)},roots=["M"]),{})

	def test_import_recipe_is_literal_data_not_an_example(self):
		Body = b'MODULES = ("Main/Entry", "Draft/Helper",)'
		for Fake in [b'"""\n'+Body+b'\n"""',b'# '+Body,b'if ready:\n    '+Body,
			Body+b'\n'+Body,b'MODULES = ("Main/Entry", f"{name}/Helper")',
			b'MODULES = ("Main/Entry", "../Helper")',b'MODULES = probe()']:
			self.assertEqual(materials.literal_modules(Fake),set())
		self.assertEqual(materials.literal_modules(Body+b'\nraise RuntimeError()'),
			{"research/results/Main/verification/Entry.lean","research/results/Draft/verification/Helper.lean"})

	def test_legacy_import_requires_the_edition_not_a_loose_file(self):
		from types import SimpleNamespace
		Base = "research/results/Main/verification/"
		Folder = self.Root/Base
		Folder.mkdir(parents=True)
		(Folder/"LEAN.json").write_text("{}")
		Digest = records.state.file_hash(Folder/"LEAN.json")
		(Folder/"Helper.lean").write_bytes(b"import Mathlib\n")
		Draft = self.Root/"research/results/Draft/verification"
		Draft.mkdir(parents=True)
		(Draft/"Other.lean").write_text("unrelated")
		(Draft/"Share.lean").write_text("declared import")
		self.git("init","-q")
		self.git("add","--","research/results")
		self.git("commit","-qm","archived")
		(Folder/"replay.py").write_text('MODULES = ("Main/Entry","Draft/Share",)\nraise RuntimeError()')
		self.git("add","--",Base+"replay.py")
		self.git("commit","-qm","add reproduction list for unchanged receipt")
		Row = dict(formal=dict(root="Entry"),files=[dict(role="build",path=Base+"LEAN.json",sha256=Digest)])
		Group = materials.Collection.__new__(materials.Collection)
		Group.root,Group.keys,Group.commit,Group.pins = self.Root,["M"],self.git("rev-parse","HEAD"),{}
		Group.view = SimpleNamespace(rows={"M":Row})
		Group.targets = {"M":dict(file="Entry.lean")}
		Group.legacy_imports = []
		Other = self.Root/"notes/Helper.lean"
		Other.parent.mkdir(exist_ok=True)
		Other.write_text("unreviewed")
		with self.assertRaisesRegex(ValueError,"旧稿同版"):
			Group.legacy_source(["notes/Helper.lean"],"Helper")
		with self.assertRaisesRegex(ValueError,"旧稿同版"):
			Group.legacy_source(["research/results/Draft/verification/Other.lean"],"Other")
		Shared = "research/results/Draft/verification/Share.lean"
		self.assertEqual(Group.legacy_source([Shared],"Share")[0],Shared)
		File,Pin = Group.legacy_source([Base+"Helper.lean"],"Helper")
		self.assertEqual(Pin,records.state.file_hash(self.Root/File))
		(Folder/"Helper.lean").write_text("new source")
		self.assertNotEqual(Pin,records.state.file_hash(self.Root/File))

	def test_source_overlay_is_seeded_from_selected_declarations_only(self):
		from types import SimpleNamespace
		Folder = self.Root/"papers"
		Folder.mkdir()
		def source(Name, Body):
			Pathname = Folder/Name
			Pathname.write_text(Body,encoding="utf8")
			return dict(path="papers/"+Name,sha256=records.state.file_hash(Pathname),role="lean",state="same")
		Entry = source("Entry.lean","import Base\n")
		Base = source("Base.lean","import Mathlib\n")
		Other = source("Other.lean","import Sibling\n")
		Notes = self.Root/"notes"
		Notes.mkdir(exist_ok=True)
		(Notes/"Base.lean").write_text("unrelated draft")
		(Notes/"Sibling.lean").write_text("earlier draft")
		Packet = dict(roots={"A":dict(source_sha256=Entry["sha256"],file="Entry.lean",declaration="A",
			external_axioms=[],expected_type="True",source_inputs={"Entry.lean":Entry["sha256"],"Base.lean":Base["sha256"]})})
		Seal = dict(source("LEAN.json",json.dumps(Packet)),role="build")
		Claim = dict(id="A",title="A",text="True",files=[Entry,Seal],formal=dict(root="A"))
		Paper = dict(formal=dict(root="A"),files=[Entry,Base,Other,Seal])
		View = SimpleNamespace(root=self.Root,reported=set(),tree={},rows={"A":Claim,"paper":Paper},
			raw={"A":Claim,"paper":Paper},closure=lambda Keys,Parts,*,SourcesOnly,Publish:["A","paper"] if SourcesOnly else [])
		Info = materials.sources(View,["A"])
		self.assertEqual(Info["paths"],["Base.lean","Entry.lean"])
		self.assertEqual(Info["external"],["Mathlib"])
		self.assertEqual(Info["imports"],["import Entry"])
		(Folder/"lean-toolchain").write_text("leanprover/lean4:v4.35.0")
		self.assertEqual(materials.sources(View,["A"])["toolchain"],"leanprover/lean4:v4.35.0")
		(Folder/"older").mkdir()
		(Folder/"older/lean-toolchain").write_text("leanprover/lean4:v4.31.0")
		Paper["files"][-1] = dict(source("older/LEAN.json",json.dumps(Packet)),role="build")
		Mixed = materials.sources(View,["A"],self.Base/"export")
		self.assertIsNone(Mixed["toolchain"])
		self.assertIn("重新编译",Mixed["notice"])
		self.assertEqual([T["claims"] for T in Mixed["toolchains"]],[["paper"],["A"]])
		self.assertEqual(sorted(P.name for P in (self.Base/"export").iterdir()),["Base.lean","Entry.lean"])
		Bad = self.Base/"no-output"
		(Folder/"Base.lean").write_text("different version")
		with self.assertRaisesRegex(ValueError,"原件已变化"):
			materials.sources(View,["A"],Bad)
		self.assertFalse(Bad.exists())

	def test_mixed_overlay_keeps_each_consumers_local_and_external_imports(self):
		from types import SimpleNamespace
		def paper(Key, Tool, Exact, Helper, Module="Core", Extra=None):
			Folder = self.Root/Key
			Folder.mkdir(exist_ok=True)
			(Folder/"lean-toolchain").write_text(Tool)
			Files = []
			def add(Name, Body, Role="lean"):
				Pathname = Folder/Name
				Pathname.parent.mkdir(exist_ok=True)
				Pathname.write_text(Body,encoding="utf8")
				Files.append(dict(role=Role,path=Key+"/"+Name,sha256=records.state.file_hash(Pathname)))
				return Files[-1]["sha256"]
			Name = Key+".lean"
			Entry = add(Name,"import "+Module+"\n")
			Inputs = {Name:Entry}
			if(Helper):
				Local = materials.relative_module(Module)
				Inputs[Local] = add(Local,Helper)
			if(Extra):
				Inputs["Premise.lean"] = add("Premise.lean",Extra)
			Fact = dict(file=Name,declaration=Key,source_sha256=Entry,expected_type="True",external_axioms=[])
			Packet = dict(catalog_goal=Key,roots={Key:Fact})
			if(Exact):
				Packet.update(review_index=3,files=Inputs)
				Fact.update(source_inputs=Inputs,premises={})
			add("LEAN.json",json.dumps(Packet),"build")
			return dict(id=Key,title=Key,text="True",files=Files,formal=dict(root=Key))
		Rows = {"New":paper("New","v4.35",True,"def value := 1")}
		View = SimpleNamespace(root=self.Root,reported=set(),tree={},rows=Rows,raw=Rows,
			closure=lambda Keys,Parts,*,SourcesOnly,Publish:Keys)
		Bad = self.Base/"bad"
		for Exact,Helper,Why in [(False,"def value := 0","版本不一致"),(True,"","遮蔽")]:
			Rows["Old"] = paper("Old","v4.31",Exact,Helper)
			with self.assertRaisesRegex(ValueError,Why):
				materials.sources(View,["Old","New"],Bad)
			self.assertFalse(Bad.exists())
		Rows["Old"] = paper("Old","v4.31",False,"def value := 1")
		self.assertEqual(materials.sources(View,["New","Old"])["paths"],["Core.lean","New.lean","Old.lean"])
		# Only the old receipt still names its helper. The other selected paper's
		# unused namesake is not authority to replace that import.
		Rows["Old"] = paper("Old","v4.31",False,"def value := 0",Module="Lib.Core")
		Rows["New"] = paper("New","v4.35",True,"def value := 1",Module="Lib.Core")
		Old = Rows["Old"]["files"]
		OldSeal = self.Root/Old[-1]["path"]
		Packet = json.loads(OldSeal.read_bytes())
		Packet["files"] = {r"Lib\Core.lean":Old.pop(1)["sha256"]}
		OldSeal.write_bytes(json.dumps(Packet).encode())
		Old[-1]["sha256"] = records.state.file_hash(OldSeal)
		with self.assertRaisesRegex(ValueError,"版本不一致"):
			materials.sources(View,["Old","New"],Bad)
		Helper = Rows["New"]["files"][1]
		Rows["New"] = paper("New","v4.35",True,"",Module="Mathlib")
		Rows["New"]["files"].append(Helper)
		with self.assertRaisesRegex(ValueError,"版本不一致"):
			materials.sources(View,["Old","New"],Bad)
		# A transitive premise's external import must stay external as well.
		Rows["Premise"] = paper("Premise","v4.35",True,"")
		Rows["New"] = paper("New","v4.35",True,"def value := 1")
		Rows["Old"] = paper("Old","v4.31",False,"",Module="Premise")
		Rows["Old"]["needs"] = ["Premise"]
		View.closure = lambda Keys,Parts,*,SourcesOnly,Publish:[*Keys,*Rows["Old"]["needs"]]
		for Copy in (None,"import Core\n"):
			Rows["New"] = paper("New","v4.35",True,"def value := 1",Extra=Copy)
			with self.assertRaisesRegex(ValueError,"Premise.*遮蔽"):
				materials.sources(View,["Old","New"],Bad)
			self.assertFalse(Bad.exists())

	def test_full_collection_keeps_a_helper_that_is_not_a_separate_claim(self):
		from types import SimpleNamespace
		Folder = self.Root/"papers"
		Folder.mkdir()
		Files = []
		def save(Name, Body, Role):
			F = Folder/Name
			F.write_text(Body,encoding="utf8")
			Item = dict(path="papers/"+Name,role=Role,sha256=records.state.file_hash(F))
			Files.append(Item)
			return Item["sha256"]
		Entry = save("A.lean","import Base\n","lean")
		Helper = save("Base.lean","import Mathlib\n","lean")
		Inputs = {"A.lean":Entry,"Base.lean":Helper}
		Packet = dict(catalog_goal="A",review_index=3,files=Inputs,roots=dict(
			A=dict(file="A.lean",source_inputs=Inputs,premises={})))
		save("LEAN.json",json.dumps(Packet),"build")
		Row = dict(id="A",formal=dict(root="A"),files=Files)
		View = SimpleNamespace(root=self.Root,reported=set(),tree={},ledgers={},rows={"A":Row},raw={"A":Row},
			before={},closure=lambda Keys,Parts,*,SourcesOnly,Publish:list(Keys))
		Bundle = materials.Collection(View,["A"])
		self.assertEqual(set(Bundle.paths),{F["path"] for F in Files})
		self.assertEqual(Bundle.imports,{"Base":"papers/Base.lean"})
		# Another claim may own a namesake of an external package. It is
		# not a local module of A's frozen compilation.
		(Folder/"Mathlib.lean").write_text("def unrelated := 2")
		View.lean_files = {"Mathlib.lean":["papers/Mathlib.lean"]}
		View.eligible = []
		Overlay = materials.Collection(View,["A"],WithParts=False,SourcesOnly=True)
		self.assertIsNone(Overlay.resolve_import("Mathlib"))
		self.assertNotIn("papers/Mathlib.lean",Overlay.paths)

	def test_reviewed_parts_require_their_own_inputs_not_every_other_section(self):
		Entry,Helper,Unrelated = ("a"*64,"b"*64,"c"*64)
		Packet = dict(catalog_goal="Whole",files={"lib/Step.lean":Entry,"Core.lean":Helper,"Sibling.lean":Unrelated},
			roots=dict(Step=dict(file="lib/Step.lean",source_inputs={"lib/Step.lean":Entry,"Core.lean":Helper}),
				Whole=dict(file="Sibling.lean",source_inputs={"Sibling.lean":Unrelated})))
		Files = [dict(path="edition/"+Name,role="lean",sha256=Digest) for Name,Digest in Packet["files"].items()]
		Row = dict(formal=dict(root="Step"),files=Files[:1])
		def state(Name, Digest):
			return "unavailable" if Name=="edition/Core.lean" else "same"
		Report = records.checked_sources(Row,Packet,{Helper:{"loose/Core.lean"}},state)
		self.assertEqual(Report,dict(total=2,problems=[dict(file="Core.lean",path="edition/Core.lean",state="unavailable")]))
		Bound = {"edition/lib/Step.lean":(Entry,b"import Core\n")}
		self.assertEqual(records.checked_sources(Row,Packet,{},state,Bound)["problems"][0]["chain"],
			["lib/Step.lean","Core.lean"])
		Independent = dict(formal=dict(root="Whole"),files=Files)
		self.assertEqual(records.checked_sources(Independent,Packet,{},state)["total"],3)
		Packet["roots"]["Step"]["source_inputs"]["../escape.lean"] = Helper
		with self.assertRaises(ValueError):
			records.checked_sources(Row,Packet,{},state)

	def test_central_lean_root_requires_matching_staged_path_and_version(self):
		Name = "formal/old/Width.lean"
		Pin = "a"*64
		Fact = dict(file="Width.lean",source_sha256=Pin,source_inputs={"Width.lean":Pin})
		Packet = dict(review_index=3,catalog_goal="A",roots={"A":Fact},files={Name:Pin})
		Row = dict(files=[dict(path=Name,sha256=Pin,role="lean")],formal=dict(root="A"))
		self.assertEqual(records.source_files(Packet,Row)["Width.lean"],Pin)
		self.assertEqual(list(records.source_locations(Row,Packet,{})),[("Width.lean",Name,Pin)])
		Packet["files"] = {"another/Width.lean":Pin}
		self.assertNotIn("Width.lean",records.source_files(Packet,Row))
		Packet["files"] = {Name:"b"*64}
		self.assertNotIn("Width.lean",records.source_files(Packet,Row))

	def test_nested_source_pins_drive_staging_pr_impact_and_incremental_checks(self):
		import claim_changes
		A,B,C = ("a"*64,"b"*64,"c"*64)
		Inputs = {"Sub/A.lean":A,r"Lib\Core.lean":B}
		Packet = dict(catalog_goal="G",review_index=3,files={**Inputs,"C.lean":C},
			roots=dict(A=dict(file="Sub/A.lean",source_inputs=Inputs),
				C=dict(file="C.lean",source_inputs={"C.lean":C})))
		Raw = records.state.json_bytes(Packet)
		Seal = dict(path="edition/LEAN.json",sha256=records.state.digest(Raw),role="build")
		def part(Key):
			File = Packet["roots"][Key]["file"]
			return dict(id=Key,kind="lemma",needs=[],formal=dict(root=Key),
				files=[Seal,dict(path="edition/"+File,sha256=Packet["files"][File],role="lean")])
		Index = {K:part(K) for K in ("A","C")}
		Index["D"] = dict(id="D",kind="lemma",title="D",needs=["A"],files=[])
		Helper = "edition/Lib/Core.lean"
		(self.Root/"edition").mkdir()
		(self.Root/Seal["path"]).write_bytes(Raw)
		self.assertEqual(records.pinned_files(Index,["A"],{Seal["path"]:Raw}.get),
			{"edition/Sub/A.lean":A,Helper:B})
		Uses = claim_changes.lean_changes(Index,{Helper},Root=self.Root)
		self.assertEqual(Uses,{"A"})
		# The seal directory is not always the module root.
		Seal["path"] = "edition/Sub/LEAN.json"
		def read(Names):
			self.assertEqual(Names,[Seal["path"]])
			return {Seal["path"]:Raw}
		self.assertEqual(claim_changes.lean_changes(Index,{Helper},read),Uses)
		for R in Index.values():
			R.update(title=R["id"],text="True",gap="")
		Rows = claim_changes.compare(Index,Index,{Helper},Lean=Uses)
		self.assertEqual({R["id"] for R in Rows if R["changed"]},{"A","D"})
		self.assertFalse(claim_changes.lean_changes(Index,{"notes.md"},self.fail))
		for Invalid in ("Lib/Core.lean",r"..\Outside.lean",r"D:\Other.lean","C:/Other.lean","/tmp/O.lean"):
			with self.subTest(Invalid=Invalid),self.assertRaises(ValueError):
				records.module_inputs(dict(source_inputs={**Inputs,Invalid:B}))

	def test_external_module_uses_the_frozen_anchor_not_a_shorter_copy(self):
		A,B = "a"*64,"b"*64
		Entry = dict(path="paper/Result.lean",role="lean",sha256=A)
		File = dict(path="other/original/Core.lean",role="lean",sha256=B)
		Row = dict(formal=dict(root="Result"),files=[Entry])
		Parent = dict(id="P",files=[File])
		Index = {"P":Parent,"Q":dict(id="Q",files=[dict(File,path="q/Core.lean")])}
		Link = dict(source="Core.lean",source_sha256=B,version=records.signature(Parent),anchors=[File])
		Fact = dict(file="Result.lean",source_inputs={"Result.lean":A,"Core.lean":B},premises={"P":Link})
		Packet = dict(roots={"Result":Fact},files={"Result.lean":A},catalog_goal="Result")
		self.assertIn(("Core.lean",File["path"],B),list(records.source_locations(Row,Packet,Index)))
		Support = dict(path="other/original/H.lean",role="lean",sha256="d"*64)
		Parent["files"].append(Support)
		Link["version"] = records.signature(Parent)
		Fact["source_inputs"]["H.lean"] = Support["sha256"]
		self.assertIn(("H.lean",Support["path"],Support["sha256"]),list(records.source_locations(Row,Packet,Index)))
		Link["anchors"] = Index["Q"]["files"]
		with self.assertRaises(ValueError):
			list(records.source_locations(Row,Packet,Index))
		Fact["premises"] = {}
		self.assertIn(("Core.lean","paper/Core.lean",B),list(records.source_locations(Row,Packet,Index)))

	def test_imported_part_recovers_its_own_helpers_without_including_siblings(self):
		from types import SimpleNamespace
		def original(Pathname,Body):
			File = self.Root/Pathname
			File.parent.mkdir(exist_ok=True,parents=True)
			File.write_bytes(Body)
			return dict(path=Pathname,sha256=records.state.digest(Body),
				role="lean" if Pathname.endswith(".lean") else "build")
		A = original("paper/A.lean",b"import P\n")
		P = original("prior/P.lean",b"import H\n")
		H = original("prior/H.lean",b"import Mathlib\n")
		G = original("prior/G.lean",b"import P\n")
		def inputs(*Files):
			return {Path(F["path"]).name:F["sha256"] for F in Files}
		Paper = dict(review_index=3,catalog_goal="G",files=inputs(G,P,H),roots={
			"P":dict(file="P.lean",source_inputs=inputs(P,H)),
			"G":dict(file="G.lean",source_inputs=inputs(G,P,H))})
		Seal = original("prior/LEAN.json",records.state.json_bytes(Paper))
		Part = dict(id="P",formal=dict(root="P"),files=[P,Seal])
		Link = dict(version=records.signature(Part),source="P.lean",source_sha256=P["sha256"],
			receipt_sha256=Seal["sha256"],anchors=[P])
		for Kind in ("same-build","sealed-build"):
			with self.subTest(Kind=Kind):
				Use = dict(file="A.lean",source_inputs=inputs(A,P,H) if Kind=="same-build" else inputs(A,P),
					source_sha256=A["sha256"],premises={"P":dict(Link,origin=Kind)},declaration="A",expected_type="True",external_axioms=[])
				Consumer = dict(review_index=3,catalog_goal="A",files=inputs(A),roots={"A":Use})
				Proof = original("paper/LEAN.json",records.state.json_bytes(Consumer))
				R = dict(id="A",formal=dict(root="A"),title="A",text="True",files=[A,Proof],needs=["P"])
				Index = {"A":R,"P":Part}
				View = SimpleNamespace(root=self.Root,reported=set(),tree={},rows=Index,raw=Index,before={},
					closure=lambda Keys,Parts,*,SourcesOnly,Publish:["A","P"])
				Overlay = materials.sources(View,["A"])
				self.assertEqual(Overlay["paths"],["A.lean","H.lean","P.lean"])
				self.assertEqual(Overlay["supportFiles"],["H.lean"])
				self.assertEqual([(i["level"],i["file"]) for i in Overlay["sourceDetails"]],[("self","A.lean"),("direct","P.lean")])
				self.assertEqual(records.pinned_files(Index,["A"],lambda N:(self.Root/N).read_bytes()),
					{F["path"]:F["sha256"] for F in (A,P,H)})
				import claim_changes
				self.assertEqual(claim_changes.lean_changes(Index,{"prior/H.lean"},Root=self.Root),{"A","P"})
		# The same prebuilt parent on an old release has no per-root list.
		# Follow P's actual import H, not the unused registered sibling G.
		Legacy = dict(files=inputs(P,H,G),roots={"P":dict(file="P.lean")})
		Old = original("prior/LEAN.json",records.state.json_bytes(Legacy))
		Part["files"] = [P,H,G,Old]
		Use["premises"]["P"].update(version=records.signature(Part),receipt_sha256=Old["sha256"])
		R["files"] = [A,original("paper/LEAN.json",records.state.json_bytes(Consumer))]
		self.assertEqual(materials.sources(View,["A"])["paths"],["A.lean","H.lean","P.lean"])
		(self.Root/H["path"]).write_bytes(b"changed")
		with self.assertRaisesRegex(ValueError,"原件已变化"):
			materials.sources(View,["A"])

	def test_checked_empty_set_is_not_a_missing_or_modified_premise_table(self):
		Old = dict(roots={"A":dict(declaration="A")})
		records.check_proof_index(Old,{})
		Fact = dict(declaration="A",file="A.lean",source_sha256="c"*64,source_inputs={"A.lean":"c"*64},premises={})
		Sheet = dict(roots={"A":Fact},review_index=3,catalog_goal="A",citations={},status="LEAN_STRICT")
		def checked_path():
			Blob = (json.dumps(Sheet,ensure_ascii=False,sort_keys=True,indent="\t")+"\n").encode()
			return ".lean-verify/checks/"+records.state.digest(Blob)[:24]+".json"
		Proof = dict(checked_paths=[checked_path()],claim_results=[dict(id="fact:A",verdict="APPROVED")])
		records.check_proof_index(Sheet,Proof)
		del Fact["premises"]
		with self.assertRaises(ValueError):
			records.check_proof_index(Sheet,Proof)
		Fact["premises"] = {"P":dict(declaration="P",proof_use=["A","P"],source="P.lean",source_sha256="d"*64)}
		Fact["source_inputs"]["P.lean"] = "d"*64
		Proof["checked_paths"] = [checked_path()]
		with self.assertRaises(ValueError):
			records.check_proof_index(Sheet,Proof)
		Proof["claim_results"].append(dict(id="premises:A",verdict="APPROVED"))
		records.check_proof_index(Sheet,Proof)
		Fact["premises"]["P"]["proof_use"] = ["Other","P"]
		with self.assertRaises(ValueError):
			records.check_proof_index(Sheet,Proof)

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
		self.assertEqual(materials.history_form(New,{"Draft":Draft}),R)
		Edges = [dict(type="related",id="Q"),*New["links"]]
		self.assertTrue(exchange.same_registration(dict(New,links=Edges),dict(New,links=Edges[::-1]),"team/math",{"Draft":Draft}))
		self.assertTrue(exchange.same_registration(R,New,"team/math",{"Draft":Draft}))
		Mistake = dict(R,history_links=[dict(R["history_links"][0],version="d"*64)])
		self.assertFalse(exchange.same_registration(Mistake,New,"team/math",{"Draft":Draft}))
		Plain = {K:V for K,V in New.items() if K!="formal"}
		self.assertEqual(materials.history_form(Plain,{"Draft":Draft})["history_links"],R["history_links"])
		self.assertTrue(assets.same_version(New,R))
		self.assertNotIn("Draft",P["records"])
		View.raw["Draft"] = Draft
		View.rows["Draft"] = dict(files=[dict(role="proof",state="same")])
		exchange.resolve_context(View,dict(P,context={}))
		self.assertEqual(R,New)
		# A correction and a counterexample can share a paper without sharing targets.
		import research_routes
		View.raw["Q"] = dict(id="Q",kind="question",text="Question",files=[])
		Mixed = deepcopy(New)
		Mixed["links"].append(dict(type="refutes",id="Q"))
		research_routes.pin_links(self.Root,Mixed,View.raw)
		Pinned = deepcopy(Mixed["relation_versions"])
		Peer = SimpleNamespace(root=self.Root,raw={"Q":View.raw["Q"]},rows={"Q":dict(files=[])})
		Pack = dict(Original,records={"Result":Mixed})
		exchange.resolve_context(Peer,Pack)
		self.assertIn("refutes:Q",Mixed["relation_versions"])
		exchange.resolve_context(View,dict(Pack,context={}))
		self.assertEqual(Mixed["relation_versions"],Pinned)
		research_routes.check_links(self.Root,Mixed,View.raw)
		Analytic = dict(R,links=[],history_links=[dict(id="Draft",type="corrects",sameProof=True,version=assets.version(Draft))])
		Analytic.pop("formal")
		exchange.resolve_context(View,dict(P,context={},records={"Result":Analytic}))
		self.assertEqual(Analytic["links"],New["links"])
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


class NoteTest(unittest.TestCase):
	def setUp(self):
		Temp = TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.base = Path(Temp.name).resolve()
		self.root = self.base/"paper"
		self.folder = self.root/"research/results/Root"
		self.folder.mkdir(parents=True)
		(self.root/"research/modules.json").write_text('{"schema":"mathdesk/modules-v1"}',encoding="utf8")
		self.git("init","-q")
		self.git("add","research/modules.json")
		self.git("commit","-q","-m","start")
		self.dest = self.base/"received"
		shutil.copytree(self.root,self.dest)

	def git(self,*Args):
		return subprocess.run(["git","-c","user.name=Local","-c","user.email=test@example.org",
			"-c","core.autocrlf=false",*Args],cwd=self.root,capture_output=True,check=True).stdout.decode().strip()

	def flow(self, Action, Root=None, Fields=None, **Options):
		return flow.execute(Root or self.root,dict(schema=flow.SCHEMA,operation=Action,
			claims=["Root"],**(Fields or {})) if Action!="receive" else dict(schema=flow.SCHEMA,
				operation=Action),**Options)

	def manuscript(self, Compile, Source=False, *, Link=False, Targets=False, Needs=(), Extra=()):
		Text = "对所有实数 x，都有 x²≥0。"
		Paper = "# 实数的平方非负\n\n"+Text+"\n由实数的全序及乘法的保序性即得。\n"
		if((self.root/"research/survey/bounds.md").exists()):
			Paper += "[bounds](../../survey/bounds.md)\n"
		(self.folder/"proof.md").write_text(Paper,encoding="utf8")
		Files = [dict(path="research/results/Root/proof.md",role="proof",locator="L3–4")]
		if(Source):
			(self.folder/"Proof.lean").write_text("import Mathlib\ntheorem square (x : ℝ) : 0 ≤ x^2 := by positivity\n",encoding="utf8")
			Files.append(dict(path="research/results/Root/Proof.lean",role="lean",locator="L2"))
		if(Link):
			(self.folder/"Scratch.lean").write_text("-- personal scratch",encoding="utf8")
			with (self.folder/"proof.md").open("a",encoding="utf8") as Paper:
				Paper.write("[仅供本地阅读](Scratch.lean)\n")
		Spec = dict(id="Root",kind="result",title="实数的平方非负",text=Text,needs=list(Needs),files=Files)
		Files.extend(Extra)
		if(Targets):
			Spec["author_ids"] = ["Alice"]
			Target = dict(id="Root",declaration="square",expected_type="∀ x : ℝ, 0 ≤ x^2",file="Proof.lean")
			(self.folder/"targets.json").write_text(json.dumps(dict(targets=[Target])),encoding="utf8")
			Files.append(dict(role="build",path="research/results/Root/targets.json",locator="Root"))
		(self.folder/"claim.json").write_text(json.dumps(Spec),encoding="utf8")
		if(Compile):
			(self.folder/"verification.md").write_text(
				"# 核验说明\n\n核验状态：未外部复核\n\n核验范围：仅作者自查，未作独立复审。\n\nLean 编译："+Compile+"\n",encoding="utf8")
		return subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root),
			"--bind","Root"],capture_output=True,cwd=SOURCE)

	def test_borrowed_routes_need_original_scope_and_retain_provenance(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.git("remote","add","origin","https://github.com/team/research.git")
		Old = self.folder/"claim.json"
		Row = json.loads(Old.read_bytes())
		Row["route"] = dict(goal="Question",conditions=["Limit"],test="Boundary")
		Row["links"] = [dict(type="question",id="Question"),dict(type="related",id="Limit"),dict(type="related",id="Background")]
		Old.write_bytes(records.state.json_bytes(Row))
		for K in ("Limit","Question","Background"):
			Pathname = self.folder.parent/K/"claim.json"
			Pathname.parent.mkdir()
			Pathname.write_bytes(records.state.json_bytes(dict(id=K,title=K,kind="question",text="All parameters")))
		Zip = self.base/"scoped.zip"
		self.assertEqual(self.flow("pack",Output=Zip)["status"],"saved")
		shutil.copytree(self.root/"research/results",self.dest/"research/results",dirs_exist_ok=True)
		File = self.dest/"research/results/Root/claim.json"
		View = flow.view(self.dest)
		History = [dict(L,version=records.signature(View.raw[L["id"]])) for L in Row["links"]]
		Borrow = dict(repository="team/research",id="Root",version=Row["binding"]["content"],parents={},context=[])
		Saved = dict(Row,borrowed=Borrow,links=[])
		File.write_bytes(records.state.json_bytes(Saved))
		self.assertIn("重新打包",self.flow("pack",Root=self.dest)["error"])
		Pins = flow.execute(self.dest,dict(schema=flow.SCHEMA,operation="pins"),Source=self.root)
		self.assertEqual(Pins["items"][0]["status"],"hold")
		Borrow["context"] = History
		File.write_bytes(records.state.json_bytes(Saved))
		Preview = self.flow("receive",Root=self.dest,Source=Zip)
		self.assertEqual(Preview.get("pinnedRoutes"),["Root"],Preview)
		Apply = self.flow("receive",Root=self.dest,Source=Zip,Confirm=Preview["token"])
		self.assertEqual(Apply["status"],"applied",Apply)
		Item = json.loads(File.read_bytes())
		self.assertEqual(Item.pop("route_context").keys(),{"Limit","Question"})
		self.assertEqual(Item,Saved)
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Zip)["status"],"unchanged")
		self.git("add","research")
		self.git("commit","-qm","original")
		File = self.folder.parent/"Limit/claim.json"
		File.write_bytes(records.state.json_bytes(dict(json.loads(File.read_bytes()),text="Only one")))
		self.sibling("New")
		Stage = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="test/reuse",claims=["Root","New"]))
		self.assertEqual(Stage["status"],"blocked")
		self.assertIn("Limit",Stage["error"])

	def test_repair_missing_borrowed_scope_in_workspace_only_from_same_version(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.git("remote","add","origin","https://github.com/team/source.git")
		File = self.folder/"claim.json"
		Row = json.loads(File.read_bytes())
		Row["route"] = dict(goal="Goal",conditions=["Limit"],test="Boundary")
		File.write_bytes(records.state.json_bytes(Row))
		for K in ("Goal","Limit"):
			Pathname = self.folder.parent/K/"claim.json"
			Pathname.parent.mkdir()
			Pathname.write_bytes(records.state.json_bytes(dict(id=K,title=K,kind="question",text="All parameters")))
		Zip = self.base/"scoped.zip"
		self.assertEqual(self.flow("pack",Output=Zip)["status"],"saved")
		shutil.copytree(self.root/"research/results",self.dest/"research/results",dirs_exist_ok=True)
		Saved = self.dest/"research/results/Root/claim.json"
		Borrow = dict(repository="team/source",id="Root",version=Row["binding"]["content"],parents={},context=[])
		Saved.write_bytes(records.state.json_bytes(dict(Row,borrowed=Borrow)))
		(self.base/"workspace.json").write_bytes(records.state.json_bytes(dict(projects=[str(self.root),str(self.dest)])))
		self.assertIn("重新打包",self.flow("pack",Root=self.dest,Cache=self.base)["error"])
		def receive(**Options):
			return self.flow("receive",Root=self.dest,Source=Zip,Cache=self.base,**Options)
		Original = Pathname.read_bytes()
		Pathname.write_bytes(records.state.json_bytes(dict(json.loads(Original),text="Narrower domain")))
		self.assertIn("Limit",receive()["error"])
		Pathname.write_bytes(Original)
		Preview = receive()
		self.assertEqual(Preview.get("pinnedRoutes"),["Root"],Preview)
		Paper = self.folder/"proof.md"
		Content = Paper.read_bytes()
		Paper.write_bytes(b"Different")
		self.assertEqual(receive(Confirm=Preview["token"])["status"],"blocked")
		self.assertNotIn("route_context",json.loads(Saved.read_bytes()))
		Paper.write_bytes(Content)
		self.assertEqual(receive(Confirm=Preview["token"])["status"],"applied")
		self.assertEqual(receive()["status"],"unchanged")
		self.assertEqual(json.loads(Saved.read_bytes())["borrowed"],Borrow)

	def test_local_route_recovery_checks_condition_file_and_reading_history(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Limit")
		for Key in ("Goal","Background"):
			Dir = self.folder.parent/Key
			Dir.mkdir()
			(Dir/"claim.json").write_bytes(records.state.json_bytes(dict(id=Key,title=Key,text=Key,kind="question")))
		Claim = self.folder/"claim.json"
		Row = json.loads(Claim.read_bytes())
		Row["route"] = dict(goal="Goal",conditions=["Limit"],test="All parameters")
		Row["links"] = [dict(type="related",id="Background")]
		Claim.write_bytes(records.state.json_bytes(Row))
		Package = self.base/"local.zip"
		self.assertEqual(self.flow("pack",Output=Package)["status"],"saved")
		for K in ("Limit","Goal","Background"):
			shutil.copytree(self.folder.parent/K,self.dest/"research/results"/K)
		Pick = self.flow("borrow",Root=self.dest,Source=self.root)
		self.assertEqual(Pick["status"],"preview",Pick)
		self.assertEqual(self.flow("borrow",Root=self.dest,Source=self.root,Confirm=Pick["token"])["status"],"applied")
		Local = self.dest/"research/results/Root/claim.json"
		Old = json.loads(Local.read_bytes())
		del Old["route_context"]
		self.assertTrue(Old["borrowed"]["repository"].startswith("local:"))
		self.assertEqual(Old["borrowed"]["context"][0]["id"],"Background")
		Local.write_bytes(records.state.json_bytes(Old))
		def receive(**Options):
			return self.flow("receive",Root=self.dest,Source=Package,Cache=self.base,**Options)
		self.assertEqual(receive()["status"],"blocked")
		(self.base/"workspace.json").write_bytes(records.state.json_bytes(dict(projects=[str(self.root),str(self.dest)])))
		Preview = receive()
		self.assertEqual(Preview["status"],"preview",Preview)
		Proof = self.folder.parent/"Limit/proof.md"
		Raw = Proof.read_bytes()
		Proof.write_bytes(b"different original")
		self.assertIn("Limit",receive(Confirm=Preview["token"])["error"])
		self.assertEqual(json.loads(Local.read_bytes()),Old)
		Proof.write_bytes(Raw)
		self.assertEqual(receive(Confirm=Preview["token"])["status"],"applied")
		New = json.loads(Local.read_bytes())
		self.assertEqual(set(New.pop("route_context")),{"Goal","Limit"})
		self.assertEqual(New,Old)
		self.assertEqual(receive()["status"],"unchanged")

	def test_shared_existing_symbols_and_a_source_only_reading_edge(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_text("# Survey\n## Shared\nInitial.\n## Further\nInitial.\n")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state")
		self.git("commit","-qm","survey")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Claim = self.folder/"claim.json"
		Row = json.loads(Claim.read_bytes())
		Row["links"] = [dict(type="source",id="Other")]
		Row["research"] = dict(symbols={"x":dict(name="x",meaning="real")})
		Claim.write_bytes(records.state.json_bytes(Row))
		Plan = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Plan["joint"][0]["claims"],["Other","Root"])
		Page.write_text("# Survey\n## Shared\n[x](#sym-x) [A](#claim-Root)\n## Further\n[x](#sym-x)\n\n[B](#claim-Other)\n")
		notes.apply(self.root,dict(sync=["Shared","Further"]))
		Args = dict(schema=flow.SCHEMA,operation="stage",claims=["Other","Root"],base="HEAD",branch="test/scope")
		Preview = flow.execute(self.root,Args)
		self.assertEqual(Preview["status"],"preview",Preview)
		Copy = self.base/"stage"
		self.assertEqual(flow.execute(self.root,Args,Confirm=Preview["token"],Output=Copy)["status"],"staged")
		Out = self.base/"other.zip"
		Sent = flow.execute(Copy,dict(schema=flow.SCHEMA,operation="pack",claims=["Other"]),Output=Out)
		self.assertEqual(Sent["status"],"saved",Sent)
		with ZipFile(Out) as Z:
			self.assertIn("x",json.loads(Z.read("manifest.json"))["records"]["Other"]["research"]["symbols"])

	def test_marker_and_interrupted_registration_recovery(self):
		from unittest.mock import patch
		import project_modules as modules
		state = records.state
		Marker = {modules.MARKER:state.json_bytes(dict(schema="mathdesk/modules-v1",
			question=dict(id="Q1",kind="question",text="Goal",title="Goal")))}
		with self.assertRaisesRegex(ValueError,"编号已存在"):
			modules.require_new_key(self.root,"q1",["Old"],Marker,True)
		if((self.folder.parent/"root").exists()):
			with self.assertRaisesRegex(ValueError,"Root"):
				modules.require_new_key(self.root,"root",[],Marker,True)
		Real = Path.unlink
		Target = self.folder/"member.md"
		Attempts = []
		def busy(P,*Args,**Kw):
			if(P==Target):
				Attempts.append(P)
				if(len(Attempts)==1):
					raise PermissionError("busy")
			return Real(P,*Args,**Kw)
		with patch.object(Path,"unlink",busy),self.assertRaisesRegex(ValueError,"abort"):
			with state.registration([(Target,b"new",None)]):
				raise ValueError("abort")
		self.assertFalse(Target.exists())
		self.assertEqual(len(Attempts),2)

	def test_route_pins_are_retained_on_repeat_and_legacy_scope_is_not_guessed(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		P = self.folder/"claim.json"
		Claim = json.loads(P.read_bytes())
		Claim["route"] = dict(goal="Goal",conditions=["Only"],test="Check endpoints")
		P.write_bytes(records.state.json_bytes(Claim))
		for Key in ("Goal","Only"):
			Folder = self.folder.parent/Key
			Folder.mkdir()
			(Folder/"claim.json").write_bytes(records.state.json_bytes(dict(id=Key,title=Key,text=Key,kind="question",files=[])))
		self.git("add","research")
		self.git("commit","-qm","old route")
		Packet = self.base/"scope.zip"
		self.assertEqual(self.flow("pack",Output=Packet)["status"],"saved")
		Legacy = self.base/"legacy"
		Index = Legacy/"state/claims.json"
		Index.parent.mkdir(parents=True)
		Index.write_bytes(records.state.json_bytes(records.catalog(self.root)))
		for F in Claim["files"]:
			Dest = Legacy/F["path"]
			Dest.parent.mkdir(parents=True,exist_ok=True)
			shutil.copyfile(self.root/F["path"],Dest)
		for Root in (self.root,Legacy):
			View = self.flow("receive",Root=Root,Source=Packet)
			self.assertEqual(View.get("pinnedRoutes"),["Root"],View)
			self.assertEqual(View["added"],[])
			self.assertEqual(self.flow("receive",Root=Root,Source=Packet,Confirm=View["token"])["status"],"applied")
			Current = next(R for R in records.catalog(Root)["claims"] if R["id"]=="Root")
			self.assertEqual(Current["binding"],Claim["binding"])
			self.assertEqual(set(Current["route_context"]),{"Goal","Only"})
			self.assertEqual(self.flow("receive",Root=Root,Source=Packet)["status"],"unchanged")
		Before = "HEAD"
		P.write_bytes(records.state.json_bytes(Claim))
		Local = self.folder.parent/"Only/claim.json"
		Local.write_bytes(records.state.json_bytes(dict(json.loads(Local.read_bytes()),text="Another")))
		self.assertFalse(research_check.check(self.root,Before)["ok"])
		# The original project must not be replaced by whatever a second borrower reads.
		Prior = dict(id="Root",version=Claim["binding"]["content"],parents={})
		P.write_bytes(records.state.json_bytes(dict(Claim,borrowed=dict(Prior,repository="org/repo",context=[],
			upstream=dict(Prior,repository="original/repo",context=[dict(id="Only",version="f"*64)])))))
		self.assertIn("Only",self.flow("pack")["error"])
		Old = dict(Claim,links=[dict(id="Only",type="related")])
		Condition = dict(id="Only",kind="result",text="same",needs=["P"],binding=dict(version=2,parents={"P":"a"*64}))
		from types import SimpleNamespace
		Target = SimpleNamespace(root=self.root,raw={"Goal":dict(id="Goal",kind="question",text="G"),"Only":Condition})
		Pins = {K:records.signature(Row) for K,Row in Target.raw.items()}
		with self.assertRaisesRegex(ValueError,"前提"):
			exchange.resolve_context(Target,dict(repository="",records={"Root":Old},context=Pins))

	def test_anchor_and_chapter_dependencies_are_checked_before_staging(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_bytes(b"# Study\n\n## Bound\nOld.\n")
		Book = self.root/"manual.md"
		Book.write_text("Main")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state","manual.md")
		self.git("commit","-qm","intro")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Ref = dict(title="Source",path="refs/study.pdf",url="https://example.org/article",claims=["Other"],depends=["Other"],status="used",locator="p.4",version="v1",impact="bounds")
		(self.root/"refs").mkdir()
		(self.root/"refs/study.pdf").write_bytes(b"Source")
		Page.write_bytes(b"# Study\n\n## Bound\n[Root](#claim-Root) [Ref](#ref-book) [Guide](../manual.md)\n")
		notes.apply(self.root,dict(sync=["Bound"],sources=dict(book=Ref)))
		Book.write_text("Edited")
		Fields = dict(base="HEAD",branch="test/anchor")
		Plan = self.flow("plan",Fields=dict(base="HEAD"))
		Root = next(g for g in Plan["groups"] if g["id"]=="Root")
		self.assertEqual({x["kind"] for x in Root["references"]},{"joint","sync"})
		self.assertFalse(Plan["joint"])
		Book.write_text("Main")
		Other = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Other["joint"][0]["appendix"][0]["owners"],["Other"])
		Claim = self.folder/"claim.json"
		Raw = json.loads(Claim.read_bytes())
		def proof(Text):
			(self.folder/"proof.md").write_bytes(Text)
			Item = dict(Raw)
			Item.pop("binding")
			Item["files"][0]["sha256"] = records.state.digest(Text)
			records.bind(Item,{})
			Claim.write_bytes(records.state.json_bytes(Item))
		proof(b"[source](../../../refs/study.pdf)\n")
		notes.apply(self.root,dict(sync=["Bound"]))
		Both = dict(Fields,claims=["Root","Other"])
		self.assertEqual(flow.execute(self.root,dict(schema=flow.SCHEMA,operation="stage",**Both))["status"],"preview")
		proof(b"x"*2_100_000+b"\n[symbol](#sym-absent)")
		notes.apply(self.root,dict(sync=["Bound"]))
		self.assertIn("sym-absent",str(self.flow("plan",Fields=dict(base="HEAD"))))
		Stop = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="stage",**Both))
		self.assertEqual(Stop["status"],"blocked")
		self.assertIn("sym-absent",Stop["error"])

	def test_new_note_and_materials_rollback_together(self):
		from unittest.mock import patch
		import reading_materials as reading
		state = records.state
		Proof = self.folder/"proof.md"
		Proof.write_bytes(b"Proof")
		Raw = dict(kind="result",id="Root",title="Title",text="Claim",files=[dict(role="proof",path=Proof.relative_to(self.root).as_posix())])
		Note = self.folder/"verification.md"
		Fields = dict(status="self",scope="boundary",build="none")
		with patch("os.fsync",side_effect=OSError("disk full")),self.assertRaises(OSError):
			with verification_note.author_note(self.root,Raw,Fields):
				self.fail("the failed note must not be visible")
		self.assertFalse(Note.exists())
		self.assertEqual(list(self.folder.iterdir()),[Proof])
		Item = self.root/"research/work/local/ref.md"
		Item.parent.mkdir(parents=True)
		Item.write_bytes(b"Local")
		Row = dict(Raw,write_note=Fields,materials=[dict(path="research/work/local/ref.md",title="Draft",group="笔记",usage="details")])
		Real = state.atomic_write
		def interrupt(Pathname,*Args,**Kw):
			if(Pathname.name=="claim.json"):
				self.assertTrue((self.root/reading.PRIVATE).is_file())
				raise OSError("final write refused")
			return Real(Pathname,*Args,**Kw)
		with patch.object(sys,"argv",["result",str(self.root),"--bind","Root","--input","-"]),patch.object(records,"candidate",return_value=Row),patch.object(state,"atomic_write",side_effect=interrupt):
			with self.assertRaisesRegex(OSError,"final write refused"):
				records.main()
		for P in (Note,self.root/reading.PRIVATE,self.folder/"claim.json"):
			self.assertFalse(P.exists())

	def test_route_endpoints_are_checked_before_exchange_and_are_not_premises(self):
		def question(Folder,K,Text):
			P = Folder/"research/results"/K/"claim.json"
			P.parent.mkdir(exist_ok=True)
			P.write_bytes(records.state.json_bytes(dict(id=K,title=K,text=Text,kind="question",needs=[],files=[])))
		for K in ("Goal","Condition","Example"):
			question(self.root,K,"All parameters")
			question(self.dest,K,"All parameters")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		File = self.folder/"claim.json"
		Old = json.loads(File.read_bytes())
		Route = dict(goal="Goal",conditions=["Condition"],example="Example")
		# A project made by the previous release has no route pins or redundant links.
		File.write_bytes(records.state.json_bytes(dict(Old,route=Route)))
		Packet = self.base/"route.zip"
		self.assertEqual(self.flow("pack",Output=Packet)["status"],"saved")
		Manifest,Blobs = exchange.unpack(Packet.read_bytes())
		self.assertEqual(set(Manifest["context"]),{"Goal","Condition","Example"})
		self.assertEqual(Manifest["records"]["Root"]["route_context"]["Goal"]["text"],"All parameters")
		self.assertEqual(Manifest["records"]["Root"]["needs"],[])
		self.assertNotIn("route_context",json.loads(File.read_bytes()))
		Wrong = dict(Manifest,context={})
		with self.assertRaisesRegex(ValueError,"Goal"):
			exchange.check_inventory(Wrong,Blobs)
		Good = self.flow("receive",Root=self.dest,Source=Packet)
		self.assertEqual(Good["status"],"preview",Good)
		self.assertEqual(len(Good["routeContext"]),3)
		for K in ("Goal","Condition","Example"):
			question(self.dest,K,"Only one parameter")
			Stop = self.flow("receive",Root=self.dest,Source=Packet,Confirm=Good["token"])
			self.assertEqual(Stop["status"],"blocked")
			self.assertIn(K,Stop["error"])
			self.assertNotIn("token",Stop)
			Diff = Stop["routeDifference"]
			self.assertEqual((Diff["id"],Diff["current"],Diff["incoming"]),(K,"Only one parameter","All parameters"))
			Borrow = self.flow("borrow",Root=self.dest,Source=self.root)
			self.assertEqual(Borrow["routeDifference"],Diff)
			self.assertFalse((self.dest/"research/results/Root/claim.json").exists())
			question(self.dest,K,"All parameters")
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet,Confirm=Good["token"])["status"],"applied")
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet)["status"],"unchanged")
		Saved = json.loads((self.dest/"research/results/Root/claim.json").read_bytes())
		self.assertNotIn("text",Saved["route_context"]["Goal"])
		question(self.dest,"Condition","Only one parameter")
		Check = research_check.check(self.dest)
		self.assertFalse(Check["ok"])
		self.assertIn("Condition",str(Check["checks"]))

	def test_route_page_drift_after_preview_and_on_legacy_base(self):
		for Folder in (self.root,self.dest):
			for Key in ("Goal","Condition"):
				P = Folder/"research/results"/Key
				P.mkdir()
				(P/"claim.json").write_bytes(records.state.json_bytes(dict(id=Key,kind="question",title=Key,
					text="Valid for all orders",files=[dict(path="questions.md",role="note",locator="L2")])))
			(Folder/"questions.md").write_bytes(b"# Study\nAll positive orders\n## More\nPrivate note\n")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		File = self.folder/"claim.json"
		Legacy = dict(json.loads(File.read_bytes()),route=dict(goal="Goal",conditions=["Condition"],test="Boundary"))
		File.write_bytes(records.state.json_bytes(Legacy))
		self.git("add",".")
		self.git("commit","-qm","legacy route with separate reading page")
		Packet = self.base/"pages.zip"
		self.assertEqual(self.flow("pack",Output=Packet)["status"],"saved")
		Manifest,_ = exchange.unpack(Packet.read_bytes())
		self.assertNotIn("Private note",str(Manifest))
		Here = self.dest/"questions.md"
		Here.write_bytes(b"# Study\r\nAll positive orders\r\n## More\r\nAnother note\r\n")
		Preview = self.flow("receive",Root=self.dest,Source=Packet)
		self.assertEqual(Preview["status"],"preview",Preview)
		self.assertTrue(all(Item["pageStatus"]=="pinned" for Item in Preview["routeContext"]))
		Changed = b"# Study\nOnly order one\n## More\nPrivate note\n"
		Here.write_bytes(Changed)
		for Op,Input in (("receive",Packet),("borrow",self.root)):
			Rejected = self.flow(Op,Root=self.dest,Source=Input,Confirm=Preview["token"])
			self.assertEqual(Rejected["status"],"blocked",Rejected)
			self.assertTrue(Rejected["routeDifference"]["page"])
			self.assertNotIn("token",Rejected)
		self.assertEqual(list((self.dest/"research/results/Root").iterdir()),[])
		Here.write_bytes((self.root/"questions.md").read_bytes())
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet,Confirm=Preview["token"])["status"],"applied")
		Here.write_bytes(Changed)
		self.assertIn("题面",self.flow("pack",Root=self.dest)["error"])
		self.assertIn("题面",str(research_check.check(self.dest)["checks"]["links"]))
		(self.root/"questions.md").write_bytes(Changed)
		Report = research_check.check(self.root,"HEAD")
		self.assertEqual(Report["checks"]["impact"]["state"],"fail",Report)
		self.assertIn("题面",str(Report["checks"]["impact"]))

	def test_legacy_intake_remembers_its_local_question_section(self):
		import research_routes as routes
		for Folder in (self.root,self.dest):
			for Key in ("Goal","Condition"):
				D = Folder/"research/results"/Key
				D.mkdir()
				Suffix = ".md" if Key=="Condition" else ".pdf"
				(D/("question"+Suffix)).write_bytes(b"# All\n## Details\nAny degree\n# Else\n" if Key=="Condition" else b"%PDF-\xff")
				(D/"claim.json").write_bytes(records.state.json_bytes(dict(id=Key,kind="question",text=Key,title=Key,
					files=[dict(role="note",path=(D.relative_to(Folder)/("question"+Suffix)).as_posix(),locator="L1")])))
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Path = self.folder/"claim.json"
		Path.write_bytes(records.state.json_bytes(dict(json.loads(Path.read_bytes()),
			route=dict(goal="Goal",conditions=["Condition"],test="Boundary"))))
		File = self.base/"route.zip"
		self.flow("pack",Output=File)
		Manifest,Files = exchange.unpack(File.read_bytes())
		del Manifest["records"]["Root"]["route_pages"]
		with ZipFile(File,"w") as Z:
			Z.writestr("manifest.json",records.state.json_bytes(Manifest))
			for Name,Raw in Files.items():
				Z.writestr("files/"+Name,Raw)
		Preview = self.flow("receive",Root=self.dest,Source=File)
		self.assertEqual({R["pageStatus"] for R in Preview["routeContext"]},{"registration"})
		self.assertEqual(self.flow("receive",Root=self.dest,Source=File,Confirm=Preview["token"])["status"],"applied")
		Page = self.dest/"research/results/Condition/question.md"
		Page.write_bytes(Page.read_bytes()+b"Separate\n")
		Again = self.flow("pack",Root=self.dest)
		self.assertEqual({R["pageStatus"] for R in Again["routeContext"]},{"registration"})
		Page.write_bytes(Page.read_bytes().replace(b"Any degree",b"Only degree two"))
		self.assertEqual(self.flow("pack",Root=self.dest)["status"],"blocked")
		Q = dict(id="Goal",title="Scope",text="Scope",kind="question",files=[])
		records.bind(Q,{})
		with self.assertRaisesRegex(ValueError,"原绑定"):
			routes.endpoint_version(dict(Q,text="Other"),{})

	def test_overview_goal_is_independent_of_background_edits(self):
		import research_routes as routes
		Name = "state/overview.md"
		Row = dict(id="Q1",kind="question",files=[dict(role="note",path=Name)])
		def version(Goal,Background):
			Doc = "## Research goal\n"+Goal+"\n\n## Background\n"+Background
			return routes.page_version(self.root,Row,Blobs={Name:Doc.encode()})
		self.assertEqual(version("All d","old"),version("All d","new"))
		self.assertNotEqual(version("All d","new"),version("d = 3","new"))

	def test_question_link_without_a_reduction_uses_the_actual_page(self):
		for Folder in (self.root,self.dest):
			P = Folder/"research/results/Q"
			P.mkdir()
			(P/"claim.json").write_bytes(records.state.json_bytes(dict(id="Q",kind="question",title="Q",text="Question",
				files=[dict(role="note",path="research/results/Q/question.md")])))
			(P/"question.md").write_bytes(b"All integers\n")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Claim = self.folder/"claim.json"
		Claim.write_bytes(records.state.json_bytes(dict(json.loads(Claim.read_bytes()),links=[dict(type="question",id="Q")])))
		self.git("add","research")
		self.git("commit","-qm","original page")
		Path = self.base/"active.zip"
		self.assertEqual(self.flow("pack",Output=Path)["status"],"saved")
		Peer = self.base/"third"
		shutil.copytree(self.dest,Peer)
		Move = self.flow("borrow",Root=Peer,Source=self.root)
		self.assertEqual(self.flow("borrow",Root=Peer,Source=self.root,Confirm=Move["token"])["status"],"applied")
		State = flow.execute(Peer,dict(schema=flow.SCHEMA,operation="pins"),Source=self.root)
		self.assertEqual(State["items"][0]["status"],"current",State)
		(self.dest/"research/results/Q/question.md").write_bytes(b"Positive integers\n")
		Reply = self.flow("receive",Root=self.dest,Source=Path)
		self.assertTrue(Reply["routeDifference"]["page"])
		(self.dest/"research/results/Q/question.md").write_bytes(b"All integers\n")
		Ready = self.flow("receive",Root=self.dest,Source=Path)
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Path,Confirm=Ready["token"])["status"],"applied")
		Q = self.dest/"research/results/Q/claim.json"
		Q.write_bytes(records.state.json_bytes(dict(json.loads(Q.read_bytes()),text="A different problem")))
		self.assertEqual(self.flow("pack",Root=self.dest)["status"],"blocked")
		(self.root/"research/results/Q/question.md").write_bytes(b"Positive integers\n")
		self.assertEqual(self.flow("pack")["status"],"blocked")
		self.assertEqual(self.flow("borrow",Root=self.dest,Source=self.root)["status"],"blocked")

	def test_plan_names_missing_or_changed_route_instead_of_treating_it_as_history(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		for K in ("Goal","Condition"):
			Dir = self.folder.parent/K
			Dir.mkdir()
			(Dir/"claim.json").write_bytes(records.state.json_bytes(dict(id=K,title=K,text="every x",kind="question")))
		File = self.folder/"claim.json"
		Row = json.loads(File.read_bytes())
		Row["route"] = dict(goal="Goal",conditions=["Condition"],test="identity")
		File.write_bytes(records.state.json_bytes(Row))
		def check(Name):
			Out = self.flow("plan",Fields=dict(base="HEAD"))
			self.assertFalse(Out["ready"])
			self.assertIn(Name,Out["groups"][0]["reason"])
			Bad = self.flow("stage",Fields=dict(base="HEAD",branch="test/missing"))
			self.assertIn(Name,Bad["error"])
		check("Goal")
		self.git("add","research/results/Goal","research/results/Condition")
		self.git("commit","-qm","shared question")
		self.assertEqual(self.flow("plan",Fields=dict(base="HEAD"))["ready"],1)
		File = self.folder.parent/"Condition/claim.json"
		File.write_bytes(records.state.json_bytes(dict(json.loads(File.read_bytes()),text="some x")))
		check("Condition")

	def sibling(self, Key, Needs=()):
		Other = self.folder.parent/Key
		Other.mkdir()
		Original = json.loads((self.folder/"claim.json").read_bytes())
		Row = dict(Original,id=Key,title=Key,text=Key,needs=list(Needs),files=[dict(F) for F in Original["files"]])
		for Field in ("binding","route","route_context","links"):
			Row.pop(Field,None)
		for F in Row["files"]:
			Source = self.root/F["path"]
			F["path"] = F["path"].replace("/Root/","/"+Key+"/")
			shutil.copyfile(Source,self.root/F["path"])
		records.bind(Row,{"Root":Original})
		(Other/"claim.json").write_bytes(records.state.json_bytes(Row))

	def test_appendix_placement_follows_claims_and_survives_standalone_transfer(self):
		import research_notes as notes
		Intro = self.root/notes.PAPER
		Intro.parent.mkdir()
		Intro.write_bytes(b"# Study\n")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state")
		self.git("commit","-qm","study")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Chapter = self.root/"research/survey/bounds.md"
		Chapter.parent.mkdir()
		Chapter.write_text("## Bounds\n[X][xs] [Root](#claim-Root)\n\n"
			"[Y](#sym-y) [Other](#claim-Other) [source](#ref-article)\n\n"
			"[both](#sym-z) [root](#claim-Root) [other](#claim-Other)\n\n[xs]: #sym-x\n",encoding="utf8")
		notes.apply(self.root,dict(sync=["Bounds"],symbols={K:dict(name=K,meaning=K) for K in "xyz"},
			sources=dict(article=dict(title="Article",claims=["Root"],depends=["Root"],url="https://example.org",
				status="used",locator="1",version="v1",impact="bounds"))))
		Plan = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="plan",base="HEAD"))
		Picks = {I["key"]:I["owners"] for I in Plan["joint"][0]["appendix"]}
		self.assertEqual(Picks,{"sym-x":["Root"],"sym-y":["Other"],"sym-z":["Other","Root"],"ref-article":["Root"]})
		Request = dict(schema=flow.SCHEMA,operation="stage",claims=["Other","Root"],branch="test/two",base="HEAD")
		for Owners in ({"sym-z":[]},{"ref-article":["Other"]},{"sym-z":["Wrong"]},{"sym-no":["Other"]}):
			self.assertEqual(flow.execute(self.root,dict(Request,owners=Owners))["status"],"blocked")
		Preview = flow.execute(self.root,Request)
		self.assertEqual(Preview["status"],"preview",Preview)
		Dest = self.base/"combined"
		Changed = flow.execute(self.root,dict(Request,owners={"sym-z":["Root"]}),Confirm=Preview["token"],Output=Dest)
		self.assertEqual(Changed["status"],"blocked")
		self.assertFalse(Dest.exists())
		self.assertEqual(flow.execute(self.root,Request,Confirm=Preview["token"],Output=Dest)["status"],"staged")
		for Key,Terms in (("Root",{"x","z"}),("Other",{"y","z"})):
			Out = self.base/(Key+".zip")
			Sent = flow.execute(Dest,dict(schema=flow.SCHEMA,operation="pack",claims=[Key]),Output=Out)
			self.assertEqual(Sent["status"],"saved",Sent)
			with ZipFile(Out) as Z:
				Extra = json.loads(Z.read("manifest.json"))["records"][Key]["research"]
			self.assertEqual(set(Extra["symbols"]),Terms)
			self.assertEqual("sources" in Extra,Key=="Root")

	def test_standalone_citation_and_existing_owner_survive_joint_edit(self):
		import research_notes as notes
		Intro = self.root/notes.PAPER
		Intro.parent.mkdir()
		Intro.write_bytes(b"# Study\n")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state")
		self.git("commit","-qm","survey")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Claim = self.folder/"claim.json"
		Data = json.loads(Claim.read_bytes())
		Data["research"] = dict(symbols=dict(depth=dict(name="K",meaning="first stable index")))
		Claim.write_bytes(records.state.json_bytes(Data))
		Chapter = self.root/"research/survey/bounds.md"
		Chapter.parent.mkdir()
		Chapter.write_bytes(b"## Bounds\n[Root](#claim-Root) and [Other](#claim-Other)\n\nNotation: [K](#sym-depth).\n")
		Ref = dict(title="Study",claims=["Root"],depends=[],url="https://example.org",
			status="read",locator="Lemma 1",version="v1",impact="motivation")
		notes.apply(self.root,dict(sync=["Bounds"],sources=dict(article=Ref)))
		def exported(Root,Key,Name):
			Out = self.base/(Name+".zip")
			Request = dict(schema=flow.SCHEMA,operation="pack",claims=[Key])
			Packed = flow.execute(Root,Request,Output=Out)
			self.assertEqual(Packed["status"],"saved",Packed)
			return exchange.unpack(Out.read_bytes())[0]["records"][Key].get("research",{})
		Before = exported(self.root,"Root","before")
		self.assertEqual(Before["sources"]["article"],Ref)
		self.assertNotIn("symbols",exported(self.root,"Other","alone"))
		Plan = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="plan",base="HEAD"))
		Option = next(A for A in Plan["joint"][0]["appendix"] if A["id"]=="depth")
		self.assertEqual((Option["owners"],Option["known"],Option["optional"]),([],["Root"],True))
		Request = dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="test/joint",claims=["Root","Other"])
		Preview = flow.execute(self.root,Request)
		self.assertEqual(Preview["status"],"preview",Preview)
		self.assertEqual(flow.execute(self.root,dict(Request,owners={"sym-depth":["Other"]}))["status"],"preview")
		Dest = self.base/"draft"
		Out = flow.execute(self.root,dict(Request,owners={"sym-depth":[]}),Confirm=Preview["token"],Output=Dest)
		self.assertEqual(Out["status"],"staged",Out)
		self.assertEqual(exported(Dest,"Root","after"),Before)
		self.assertNotIn("symbols",exported(Dest,"Other","after-other"))

	def test_proof_symbol_and_citation_coowner_are_checked_on_receipt(self):
		import research_notes as notes
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		P = self.folder/"proof.md"
		P.write_bytes(b"[radius](#sym-x)")
		File = self.folder/"claim.json"
		Data = json.loads(File.read_bytes())
		Data.pop("binding")
		Data["files"][0]["sha256"] = records.state.file_hash(P)
		records.bind(Data,{})
		File.write_bytes(records.state.json_bytes(Data))
		Ref = dict(title="Reading",claims=["Root","Other"],depends=[],url="https://example.org",
			status="read",locator="Lemma 1",version="v1",impact="motivates")
		notes.apply(self.root,dict(symbols=dict(x=dict(name="x",meaning="radius")),sources=dict(article=Ref)))
		Out = self.base/"proof-symbol.zip"
		self.assertEqual(self.flow("pack",Output=Out)["status"],"saved")
		Doc = exchange.unpack(Out.read_bytes())[0]
		self.assertIn("Other",Doc["context"])
		self.assertIn("x",Doc["records"]["Root"]["research"]["symbols"])
		Other = self.dest/"research/results/Other/claim.json"
		Other.parent.mkdir()
		Other.write_bytes(records.state.json_bytes(dict(id="Other",kind="question",title="Other",text="Unrelated")))
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Out)["status"],"blocked")
		self.assertFalse((self.dest/"research/results/Root/claim.json").exists())

	def test_same_paper_can_add_a_reading_file_without_losing_it_on_reexport(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		File = self.folder/"claim.json"
		Row = json.loads(File.read_bytes())
		Local = self.dest/File.relative_to(self.root)
		def transfer(Tag):
			Packet = self.base/(Tag+".zip")
			self.assertEqual(self.flow("pack",Output=Packet)["status"],"saved")
			Preview = self.flow("receive",Root=self.dest,Source=Packet)
			self.assertEqual(Preview["status"],"preview",Preview)
			self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet,Confirm=Preview["token"])["status"],"applied")
			self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet)["status"],"unchanged")
		transfer("old")
		Saved = Local.read_bytes()
		M = dict(path="notes/read.md",group="笔记",title="Supplement",usage="example")
		(self.root/"notes").mkdir()
		(self.root/M["path"]).write_bytes(b"An example")
		File.write_bytes(records.state.json_bytes(dict(Row,materials=[M])))
		transfer("extra")
		self.assertEqual(Local.read_bytes(),Saved)
		Copy = self.base/"back.zip"
		self.assertEqual(self.flow("pack",Root=self.dest,Output=Copy)["status"],"saved")
		Packed,Files = exchange.unpack(Copy.read_bytes())
		self.assertEqual(Packed["records"]["Root"]["materials"],[M])
		self.assertEqual(Files[M["path"]],b"An example")

	def test_borrow_two_consumers_of_one_citation_separately(self):
		import research_notes as notes
		self.git("remote","add","origin","https://github.com/team/source.git")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Ref = dict(title="Same article",claims=["Root","Other"],depends=[],url="https://example.org",
			status="read",locator="Lemma 1",version="v1",impact="idea")
		def take(Dest,Key):
			Request = dict(schema=flow.SCHEMA,operation="borrow",claims=[Key])
			Preview = flow.execute(Dest,Request,Source=self.root)
			self.assertEqual(Preview["status"],"preview",Preview)
			Added = flow.execute(Dest,Request,Source=self.root,Confirm=Preview["token"])
			self.assertEqual(Added["status"],"applied",Added)
			return Request
		Early = self.base/"earlier"
		shutil.copytree(self.dest,Early)
		for K in ("Root","Other"):
			take(Early,K)
		notes.apply(self.root,dict(sources=dict(shared=Ref)))
		for Dest in (Early,self.dest):
			for Key in ("Root","Other"):
				Request = take(Dest,Key)
			self.assertEqual(notes.load(Dest)[1]["sources"]["shared"],Ref)
		notes.apply(self.root,dict(sources=dict(shared=dict(Ref,version="v2"))))
		Conflict = flow.execute(self.dest,Request,Source=self.root)
		self.assertEqual(Conflict["status"],"blocked")
		self.assertEqual(notes.load(self.dest)[1]["sources"]["shared"],Ref)

	def test_registered_source_details_show_paths_without_pruning_the_closure(self):
		self.assertEqual(self.manuscript("编译通过",True).returncode,0)
		self.sibling("Middle",["Root"])
		self.sibling("Top")
		File = self.folder.parent/"Top/claim.json"
		Top = json.loads(File.read_bytes())
		Top.pop("binding")
		Top["needs"] = ["Middle"]
		Index = {R["id"]:R for R in records.catalog(self.root)["claims"]}
		records.bind(Top,Index)
		File.write_bytes(records.state.json_bytes(Top))
		[Item] = flow.execute(self.root,dict(schema=flow.SCHEMA,operation="assets",claims=["Top"]))["items"]
		self.assertEqual([I["level"] for I in Item["sourceDetails"]],["self","direct","indirect"])
		self.assertEqual([I["id"] for I in Item["sourceDetails"][-1]["chain"]],["Top","Middle","Root"])

	def test_reading_links_block_only_the_wrong_selection(self):
		File = self.root/"docs/manual.md"
		File.parent.mkdir()
		File.write_bytes(b"Instructions\n")
		self.git("add","docs")
		self.git("commit","-qm","manual")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Parent = self.folder
		self.sibling("Other")
		Doc = Parent/"verification.md"
		with Doc.open("a",encoding="utf8") as F:
			F.write("\n[Other](../Other/proof.md)\n[Manual](../../../docs/manual.md)\n`[not a link](missing.md)`\n")
		Record = Parent/"claim.json"
		Row = json.loads(Record.read_bytes())
		Row.pop("binding")
		for F in Row["files"]:
			if(F["path"].endswith("verification.md")):
				F["sha256"] = records.state.file_hash(Doc)
		records.bind(Row,{})
		Record.write_bytes(records.state.json_bytes(Row))
		Plan = dict(schema=flow.SCHEMA,operation="plan",base="HEAD")
		File.write_bytes(b"Different\n")
		Mismatch = flow.execute(self.root,Plan)
		Root = next(R for R in Mismatch["groups"] if R["id"]=="Root")
		self.assertEqual({R["kind"] for R in Root["references"]},{"joint","sync"})
		self.assertTrue(all(R["line"]>0 for R in Root["references"]))
		self.assertFalse(Mismatch["joint"])
		self.assertEqual(Mismatch["ready"],1)
		File.write_bytes(b"Instructions\n")
		Good = flow.execute(self.root,Plan)
		Root = next(R for R in Good["groups"] if R["id"]=="Root")
		self.assertEqual(Root["includedIn"],["Other","Root"])
		self.assertEqual(Good["joint"][0]["claims"],["Other","Root"])
		self.assertFalse(Row["needs"])

	def test_sibling_sources_are_not_direct_proof_premises(self):
		Rows = {"A":dict(id="A",paper_needs={"B":"ref"}),"B":dict(id="B",needs=["C"]),"C":dict(id="C")}
		Trace = assets.source_details(Rows,["A"],[("C","C.lean"),("B","B.lean")])
		self.assertEqual([R["level"] for R in Trace],["paper","paper"])

	def test_math_spans_do_not_create_links_or_mask_unfinished_prose(self):
		from manuscript_checks import prose
		Warnings = []
		Raw = r"""[Coefficient](#claim-Root) $[z^l w^l](wP+zQ)/(1-U)$
The series $[z^j](H)
/(1-U)$ and \([z](y)\).
$$
[z](P)
$$
\[
[z](P)
\]
~~~text
$[z](not-a-link)
~~~
[valid $x$](proof.md)

$x [real](missing.md)"""
		self.assertEqual(len(prose(Raw)),len(Raw))
		self.assertEqual(list(research_check.document_links(Raw,"docs/read.md",Warnings)),[
			(1,"#claim-Root",("claim","Root")),(13,"proof.md","docs/proof.md"),(15,"missing.md","docs/missing.md")])
		self.assertEqual([I for I,_ in Warnings],[15])
		Warnings = []
		Text = '[step](proof.md "title")\n[read][p]\n[p]: appendix.md\n\\]'
		self.assertEqual(list(research_check.document_links(Text,"docs/test.md",Warnings)),[
			(1,"proof.md","docs/proof.md"),(3,"appendix.md","docs/appendix.md")])
		self.assertEqual(Warnings[0][0],4)

	def test_draft_keeps_its_actual_premise_and_not_its_title(self):
		import result_form
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Where = self.folder/"claim.json"
		Parent = json.loads(Where.read_bytes())
		P = self.folder.parent/"Next"/"proof.md"
		P.parent.mkdir()
		P.write_bytes(b"# Next\nProof.\n")
		Row = dict(id="Next",kind="lemma",title="Next",text="Next step",needs=["Root"],files=[
			dict(role="proof",path="research/results/Next/proof.md",locator="L2")],
			write_note=dict(status="Author",scope="Paper",build="none"))
		First = result_form.checkpoint(self.root,Row)
		Args = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root),
			"--bind","Next","--input",str(self.root/First["draft"])]
		Revised = dict(Parent,text="For positive integers.")
		del Revised["binding"]
		records.bind(Revised,{})
		Where.write_bytes(records.state.json_bytes(Revised))
		Bad = subprocess.run(Args,capture_output=True)
		self.assertNotEqual(Bad.returncode,0)
		self.assertIn("直接前提",(Bad.stdout+Bad.stderr).decode())
		self.assertFalse((P.parent/"verification.md").exists())
		Where.write_bytes(records.state.json_bytes(dict(Parent,title="Better title")))
		subprocess.run(Args,capture_output=True,check=True)
		self.assertNotIn("draft_basis",json.loads((P.parent/"claim.json").read_bytes()))

	def test_json_defaults_are_the_same_for_preflight_and_registration(self):
		(self.folder/"proof.md").write_bytes(b"# Title\nProof.\n")
		Row = dict(id="Root",kind="result",text="A statement.",title="Title",needs=[],
			files=[dict(role="proof",path="research/results/Root/proof.md")],
			write_note=dict(status="Self",scope="Paper",build="none"))
		def submit(Mode, Object):
			return subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),
				"result",str(self.root),Mode,"Root","--input","-"],input=records.state.json_bytes(Object),capture_output=True)
		Draft = json.loads(submit("--draft",Row).stdout)
		Saved = json.loads((self.root/Draft["draft"]).read_bytes())
		self.assertEqual(Saved["files"][0]["locator"],"L1")
		self.assertNotEqual(submit("--bind",dict(Saved,text="Edited.")).returncode,0)
		self.assertFalse((self.folder/"claim.json").exists())
		Success = submit("--bind",Row)
		self.assertEqual(Success.returncode,0,Success.stderr)

	def test_explicit_tables_and_pinned_parent_are_not_local_substitutes(self):
		import result_form
		Table = self.folder/"a table.tsv"
		Table.write_bytes(b"x\ty\n1\t2\n")
		Name = "research/results/Root/a table.tsv"
		self.assertEqual(self.manuscript("无源码",Extra=[dict(path=Name,role="data",locator="All")]).returncode,0)
		F = self.folder.parent/"Next"/"proof.md"
		F.parent.mkdir()
		F.write_bytes(b"# Next\n[table][a][read](read.md)\n[a]: ../Root/a%20table.tsv\n\n[reading](read.md)\n"
			b"\n`[example](fake.csv)`\n[remote](https://example.org/y.csv)\n")
		Form = "# Next\n成果编号：Next\n核验状态：自查\nLean 编译：无源码\n@@陈述\nAll terms.\n@@范围\nPaper."
		def preview(Fields):
			return result_form.checkpoint(self.root,result_form.parse(self.root,"Next",Form.replace("@@陈述",Fields+"\n@@陈述")),Save=False)
		self.assertEqual([I["target"] for I in preview("")["advice"]],[Name])
		self.assertFalse(preview("直接前提：Root")["advice"])
		self.assertFalse(preview("随稿数据："+Name)["advice"])
		Changed = F.with_suffix(".markdown")
		Changed.write_bytes(b"# Proof\n> [Rows](\n>   <../Root/a table.tsv>)\n")
		Row = result_form.parse(self.root,"Next",Form)
		Row.pop("write_note")
		Row["files"][0]["path"] = Changed.relative_to(self.root).as_posix()
		Row["files"][1]["path"] = "research/results/Next/review-note.md"
		shutil.copyfile(self.folder/"verification.md",F.parent/"review-note.md")
		Problem = result_form.checkpoint(self.root,Row,Save=False)["advice"][0]
		self.assertEqual((Problem["target"],Problem["line"]),(Name,2))
		Q = self.folder.parent/"Q/claim.json"
		Q.parent.mkdir()
		Q.write_bytes(records.state.json_bytes(dict(id="Q",kind="question",title="Goal",text="Does it follow?")))
		Row = result_form.parse(self.root,"Next",Form.replace("@@陈述","所属问题：Q\n待证条件：Root\n@@陈述")+" \n@@检验\nWhen does this apply?")
		Preview = result_form.checkpoint(self.root,Row,Save=False)
		self.assertEqual(Preview["basis"]["parents"],{})
		(self.folder/"proof.md").write_bytes(b"# Altered\n")
		with self.assertRaisesRegex(ValueError,"Root/proof.md"):
			result_form.checkpoint(self.root,Row,Save=False)

	def test_joint_section_is_additive_and_both_ends_choose(self):
		import research_notes as notes
		for Root in (self.root,self.dest):
			Intro = Root/notes.PAPER
			Intro.parent.mkdir()
			Intro.write_bytes(b"# Study\n")
			notes.apply(Root,dict(sync="*"))
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.sibling("Other")
		Page = "research/survey/Root.md"
		Pathname = self.root/Page
		Pathname.parent.mkdir(exist_ok=True)
		Pathname.write_bytes(b"## Bound\n\n[Proof][r] [symbol][s]\n\n[r]: #claim-Root\n[s]: #sym-x\n[unused]: #claim-Other\n")
		(Pathname.parent/"Combined.md").write_bytes(b"## Mixed\n\n[A](#claim-Root)\n\n> [B][b][A](#claim-Root)\n>\n> [b]: #claim-Other\n")
		(Pathname.parent/"other.md").write_bytes(b"## Other\n\n[Proof](#claim-Root)\n")
		notes.apply(self.root,dict(sync="*",symbols=dict(x=dict(name="x",meaning="a real number"))))
		for Include in (False,True):
			Zip = self.base/("joint.zip" if Include else "solo.zip")
			Pack = self.flow("pack",Fields=dict(withSurvey=Include),Output=Zip)
			self.assertEqual(Pack["status"],"saved",Pack)
			with ZipFile(Zip) as Z:
				self.assertEqual([N for N in Z.namelist() if "/survey/" in N],["files/"+Page] if Include else [])
		def receive(Include, Token=None):
			return flow.execute(self.dest,dict(schema=flow.SCHEMA,operation="receive",withSurvey=Include),
				Source=Zip,Confirm=Token)
		Read = receive(False)
		Joint = receive(True)
		self.assertNotIn(Page,Read["paths"])
		self.assertIn(Page,Joint["paths"])
		self.assertEqual(receive(False,Joint["token"])["status"],"blocked")
		self.assertFalse((self.dest/"research/results/Root/claim.json").exists())
		self.assertEqual(receive(False,Read["token"])["status"],"applied")
		self.assertFalse((self.dest/Page).exists())
		Preview = receive(True)
		self.assertEqual(Preview["added"],[])
		self.assertEqual(receive(True,Preview["token"])["status"],"applied")
		self.assertEqual((self.dest/Page).read_bytes(),Pathname.read_bytes())
		self.assertTrue((self.dest/Page).with_suffix(".sync.json").is_file())
		self.assertEqual(receive(True)["status"],"unchanged")
		self.assertFalse(notes.summary(self.dest)["revisit"])
		Book = notes.survey(self.dest,notes.load(self.dest)[1],notes.claims(self.dest))
		self.assertIn(b"[r]: ../research/results/Root/proof.md",
			notes.public_delivery.render(self.dest,Book,notes.claims(self.dest),{},notes.LINK))

	def test_chapter_namespace_does_not_authorize_unrequested_data(self):
		Shelf = self.root/"research/survey"
		Shelf.mkdir()
		(Shelf/"table.tsv").write_bytes(b"x\ty\n")
		self.assertEqual(self.manuscript("无源码",Extra=[dict(path="research/survey/table.tsv",role="data",locator="L1")]).returncode,0)
		Zip = self.base/"paper.zip"
		self.assertEqual(self.flow("pack",Output=Zip)["status"],"saved")
		self.assertIn("research/survey/table.tsv",self.flow("receive",Root=self.dest,Source=Zip)["paths"])
		Group = materials.Collection(flow.view(self.root),["Root"])
		for Name in ("Other.md","Root.sync.json"):
			Group.paths["research/survey/"+Name] = b"local"
			with self.assertRaisesRegex(ValueError,"综述或同步记录"):
				exchange.pack(Group)
			Group.paths.pop("research/survey/"+Name)

	def test_question_brief_prefers_recent_results_not_a_proof_cone(self):
		import math_harness
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Q = self.folder.parent/"Order"/"claim.json"
		Q.parent.mkdir()
		(Q.parent/"question.md").write_bytes(b"All orders")
		Q.write_bytes(records.state.json_bytes(dict(id="Order",title="Orders",kind="question",text="All orders",files=[
			dict(role="note",path="research/results/Order/question.md",locator="L1")])))
		for Key in ("Root","Zed","First"):
			if(Key!="Root"):
				self.sibling(Key)
			P = self.folder.parent/Key/"claim.json"
			P.write_bytes(records.state.json_bytes(dict(json.loads(P.read_bytes()),links=[dict(type="question",id="Order")])))
			self.git("add","research")
			self.git("commit","-qm",Key)
		self.sibling("Unrelated",["Root"])
		Brief = math_harness.compact(math_harness.brief(self.root,Claim="Order"))["question_work"]
		self.assertEqual(Brief["count"],3)
		self.assertEqual([R["id"] for R in Brief["results"]],["First","Zed"])
		self.assertEqual(Brief["query"][-2:],["--query","Order"])
		self.assertTrue((self.root/Brief["original"]).is_file())
		self.assertNotIn("question_work",math_harness.brief(self.root,Claim="First"))

	def test_swallowed_paragraph_advice_leaves_real_links_visible(self):
		import result_form
		Bad = "# Proof\n$$\nx+y\n>\nSee [table](x.tsv).\n\n$$\nx $z$\n"
		Hints = result_form.inspect("proof.md",Bad.encode())
		self.assertEqual([H["line"] for H in Hints],[2,7])
		self.assertIn("x+y",Hints[0]["excerpt"])
		self.assertEqual(list(research_check.document_links(Bad,"proof.md")),[(5,"x.tsv","x.tsv")])
		self.assertFalse(result_form.inspect("proof.md",b"> $$\n> x\n> $$\n\n~~~\n$$\n>\n~~~\n$$\nx\n> 0\n$$\n"))

	def test_markdown_draft_edits_before_binding_and_writes_only_one_survey(self):
		import research_notes as notes
		Intro = self.root/notes.PAPER
		Intro.parent.mkdir()
		Intro.write_bytes(b"# A study\n")
		notes.apply(self.root,dict(sync="*"))
		for K in ("Question","Condition"):
			P = self.folder.parent/K/"claim.json"
			P.parent.mkdir()
			(P.parent/"question.md").write_bytes(b"All positive orders")
			P.write_bytes(records.state.json_bytes(dict(id=K,kind="question",text=K,title=K,files=[
				dict(role="note",path=P.parent.relative_to(self.root).as_posix()+"/question.md",locator="L1")])))
		Proof = self.folder/"proof.md"
		Proof.write_bytes(b"# Claim\n$x$  \n")
		Args = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root)]
		Form = subprocess.check_output(Args+["--template","Root","--question","Question","--condition","Condition","--markdown"]).decode("utf8")
		self.assertIn("待证条件：Condition",Form)
		Form = Form.replace("核验状态：","核验状态：作者自查").replace("@@陈述","@@陈述\n"+r"$x\ge0$").replace(
			"@@检验","@@检验\nCheck the sign.").replace("@@范围","@@范围\n仅正文。").replace(
			"@@综述",'@@综述\nSign argument. [Step](../results/Root/proof.md#step "title")\n\n[Proof][Step $x$]\n\n[Step $x$]: ../results/Root/proof.md')
		def submit(Mode, Text=Form):
			return subprocess.run(Args+[Mode,"Root","--input","-"],input=Text.encode(),capture_output=True)
		Draft = submit("--draft")
		self.assertEqual(Draft.returncode,0,Draft.stderr)
		First = json.loads(Draft.stdout)
		self.assertEqual(First["advice"][0]["line"],2)
		self.assertNotIn(".research-state",self.git("status","--porcelain","--untracked-files=all"))
		self.assertNotEqual(submit("--bind",Form.replace("成果编号：Root","成果编号：Other")).returncode,0)
		Proof.write_bytes(b"# Claim\n$x$\n")
		New = json.loads(submit("--draft").stdout)
		self.assertNotEqual(New["draft"],First["draft"])
		self.assertTrue((self.root/First["draft"]).is_file())
		self.assertEqual(New["advice"],[])
		for Name in ("claim.json","verification.md"):
			self.assertFalse((self.folder/Name).exists())
		self.assertNotEqual(submit("--bind",Form+"\n## Duplicate\n").returncode,0)
		self.assertFalse((self.folder/"claim.json").exists())
		self.assertFalse((self.folder/"verification.md").exists())
		Condition = self.folder.parent/"Condition"/"question.md"
		Condition.write_bytes(b"Order one only")
		Wrong = submit("--bind")
		self.assertNotEqual(Wrong.returncode,0)
		self.assertIn("Condition/question.md",(Wrong.stderr+Wrong.stdout).decode())
		self.assertFalse((self.folder/"verification.md").exists())
		Condition.write_bytes(b"All positive orders")
		self.assertEqual(submit("--draft",Form.replace("Sign argument.","Updated argument.")).returncode,0)
		Earlier = submit("--bind")
		self.assertNotEqual(Earlier.returncode,0)
		self.assertIn("综述",(Earlier.stdout+Earlier.stderr).decode())
		self.assertFalse((self.root/"research/survey/Root.md").exists())
		self.assertEqual(submit("--draft",Form.replace(r"$x\ge0$",r"$x>0$")).returncode,0)
		self.assertNotEqual(submit("--bind").returncode,0)  # Same originals, different form.
		self.assertEqual(submit("--draft").returncode,0)
		Ok = submit("--bind")
		self.assertEqual(Ok.returncode,0,Ok.stderr)
		Row = json.loads((self.folder/"claim.json").read_bytes())
		self.assertNotIn("draft_basis",Row)
		self.assertEqual(Row["text"],r"$x\ge0$")
		self.assertEqual(Row["needs"],[])
		self.assertEqual(set(Row["route_pages"]),{"Condition","Question"})
		self.assertTrue((self.root/"research/survey/Root.sync.json").is_file())
		Book = notes.survey(self.root,notes.load(self.root)[1],notes.claims(self.root))
		Public = notes.public_delivery.render(self.root,Book,notes.claims(self.root),{},notes.LINK)
		self.assertIn(b'[Step](../research/results/Root/proof.md#step "title")',Public)
		self.assertIn(b"[Step $x$]: ../research/results/Root/proof.md",Public)
		self.assertNotEqual(submit("--draft").returncode,0)

	def test_existing_notes_must_choose_one_outcome_and_prior_json_remains_readable(self):
		self.assertNotEqual(self.manuscript("编译通过，编译失败",True).returncode,0)
		self.assertNotEqual(self.manuscript("passed; failed.",True).returncode,0)
		import result_form
		self.assertEqual(result_form.inspect("data.txt","均值".encode("utf-16")),[])
		P = self.folder/"claim.json"
		(self.folder/"verification.md").write_text("核验状态：作者自查\n核验范围：计算\nLean 编译：编译通过（Lean 4.35）",encoding="utf8")
		Args = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root)]
		Old = json.loads(P.read_bytes())
		P.unlink()
		Process = subprocess.run(Args+["--bind","Root","--input","-"],input=json.dumps(Old).encode("utf-16"),capture_output=True)
		self.assertEqual(Process.returncode,0,Process.stderr)

	def test_scoped_template_and_single_choice_note_do_not_replace_existing_files(self):
		for P in [self.root,self.dest]:
			if(P==self.dest):
				(P/"research/modules.json").unlink()
			(P/"state").mkdir()
			(P/"state/claims.json").write_bytes(records.state.json_bytes({"schema":"mathdesk/claims-v1","claims":[
				dict(id="Goal",kind="question",title="Goal",text="Why?")]}))
			Args = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(P)]
			Row = json.loads(subprocess.check_output(Args+["--template","Root","--question","Goal"]))
			self.assertEqual(Row["links"],[dict(type="question",id="Goal")])
			Proof = P/Row["files"][0]["path"]
			Proof.parent.mkdir(exist_ok=True,parents=True)
			Proof.write_text("Proof")
			Note = Proof.parent/"verification.md"
			Row.update(title="Root",text="Statement",write_note=dict(status="self",scope="lemma",build="none"))
			def bind(Claim):
				return subprocess.run(Args+["--bind","Root","--input","-"],input=json.dumps(Claim).encode(),capture_output=True)
			for Test in [dict(Row,needs=["Missing"]),dict(Row,write_note=dict(Row["write_note"],build="passed")),
				dict(Row,write_note=dict(Row["write_note"],build="无源码/未编译"))]:
				self.assertNotEqual(bind(Test).returncode,0)
				self.assertFalse(Note.exists())
			Note.write_bytes(b"Author's note")
			self.assertNotEqual(bind(Row).returncode,0)
			self.assertEqual(Note.read_bytes(),b"Author's note")
			Note.unlink()
			Ok = bind(Row)
			self.assertEqual(Ok.returncode,0,Ok.stderr)
			self.assertIn("Lean 编译：无源码",Note.read_text(encoding="utf8"))
			Bound = next(C for C in records.catalog(P)["claims"] if C["id"]=="Root")
			self.assertNotIn("write_note",Bound)
			self.assertEqual(records.evidence(P,records.catalog(P),"Root")["Root"]["code"],"reported")

	def test_appendix_relocation_and_missing_entries_do_not_rebind_the_proof(self):
		import research_notes as notes
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Original,Issued = self.base/"author.zip",self.base/"merged.zip"
		self.flow("pack",Output=Original)
		Claim = self.folder/"claim.json"
		Row = json.loads(Claim.read_bytes())
		Entries = {"sources":{"book":dict(title="Book",claims=["Root"],depends=["Root"],status="used",
			url="https://example.org",locator="Thm 3",impact="bounds",version="v1")},
			"symbols":{"r":dict(name="r",meaning="radius")}}
		def pack(File):
			Claim.write_text(json.dumps(dict(Row,research=Entries)),encoding="utf8")
			self.assertEqual(self.flow("pack",Output=File)["status"],"saved")
		pack(Issued)
		# Old packages cannot delete a reference added at publication.
		self.assertEqual(self.flow("receive",Source=Original)["status"],"unchanged")
		def take(File):
			return self.flow("receive",Root=self.dest,Source=File)
		self.flow("receive",Root=self.dest,Source=Original,Confirm=take(Original)["token"])
		Local = self.dest/Claim.relative_to(self.root)
		Before = Local.read_bytes()
		Preview = take(Issued)
		self.assertEqual(Preview["paths"],[notes.INDEX])
		self.assertEqual(Preview["added"],[])
		self.assertEqual({i["key"] for i in Preview["supplements"]},{"r","book"})
		self.assertFalse((self.dest/notes.INDEX).exists())
		self.flow("receive",Root=self.dest,Source=Issued,Confirm=Preview["token"])
		self.assertEqual(Local.read_bytes(),Before)
		self.assertEqual(take(Issued)["status"],"unchanged")
		Shared = (self.dest/notes.INDEX).read_bytes()
		RoundTrip = self.base/"back.zip"
		self.assertEqual(self.flow("pack",Root=self.dest,Output=RoundTrip)["status"],"saved")
		with ZipFile(RoundTrip) as Bundle:
			self.assertEqual(json.loads(Bundle.read("manifest.json"))["records"]["Root"]["research"],Entries)
		self.assertEqual(self.flow("receive",Source=RoundTrip)["status"],"unchanged")
		# Even a newly arriving claim reuses an identical central entry instead of defining it twice.
		Local.unlink()
		Preview = take(Issued)
		self.assertEqual(Preview["added"],["Root"])
		self.flow("receive",Root=self.dest,Source=Issued,Confirm=Preview["token"])
		self.assertEqual(json.loads(Local.read_bytes()),Row)
		for I,(Item,Field,Value) in enumerate(((Entries["symbols"]["r"],"meaning","diameter"),
			(Entries["sources"]["book"],"version","v2"),(Entries["sources"]["book"],"depends",[]))):
			Was = Item[Field]
			Item[Field] = Value
			Other = self.base/("conflict%d.zip"%I)
			pack(Other)
			Diff = take(Other)
			self.assertEqual(Diff["status"],"blocked")
			self.assertTrue(Diff["appendixDifference"]["changes"])
			self.assertEqual((self.dest/notes.INDEX).read_bytes(),Shared)
			Item[Field] = Was

	def test_matching_definition_without_its_article_link_and_bound_index(self):
		import research_notes as notes
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Symbols = dict(symbols=dict(x=dict(name="x",meaning="real")))
		Original,Issued = self.base/"before.zip",self.base/"after.zip"
		self.flow("pack",Output=Original)
		Source = self.folder/"claim.json"
		Source.write_bytes(json.dumps(dict(json.loads(Source.read_bytes()),research=Symbols)).encode())
		self.flow("pack",Output=Issued)
		def receive(File,**Options):
			return self.flow("receive",Root=self.dest,Source=File,**Options)
		receive(Original,Confirm=receive(Original)["token"])
		notes.apply(self.dest,Symbols)
		Preview = receive(Issued)
		self.assertEqual(Preview["status"],"preview")
		self.assertTrue(Preview["supplements"][0]["linkOnly"])
		self.assertEqual(Preview["supplements"][0]["owners"],["Root"])
		Index = self.dest/notes.INDEX
		Before = Index.read_bytes()
		# An unrelated proof has since pinned the central index itself.
		Other = self.dest/"research/results/Other/claim.json"
		Other.parent.mkdir()
		Archive = dict(id="Other",kind="result",title="Index",text="The cited file.",
			files=[dict(path=notes.INDEX,role="data",sha256=records.state.file_hash(Index))])
		records.bind(Archive,{})
		Other.write_bytes(json.dumps(Archive).encode())
		Held = receive(Issued,Confirm=Preview["token"])
		self.assertEqual(Held["status"],"blocked")
		self.assertIn("Other",Held["error"])
		self.assertEqual(Index.read_bytes(),Before)
		Other.unlink()
		self.assertEqual(receive(Issued,Confirm=Preview["token"])["status"],"applied")
		self.assertEqual(receive(Issued)["status"],"unchanged")
		Current = self.dest/Source.relative_to(self.root)
		Data = json.loads(Current.read_bytes())
		Forwarded = self.base/"forward.zip"
		self.assertEqual(self.flow("pack",Root=self.dest,Output=Forwarded)["status"],"saved")
		with ZipFile(Forwarded) as Z:
			self.assertEqual(json.loads(Z.read("manifest.json"))["records"]["Root"]["research"],Symbols)
		# Same content ID is not sufficient if a different premise version is restored.
		Bound = Data["binding"]
		Bound["parents"] = {"Prior":"a"*64}
		import flow_catalogue
		with self.assertRaisesRegex(ValueError,"前提版本"):
			flow_catalogue.include_supplements(self.dest,{"Root":Data})

	def test_shared_symbol_survives_joint_export_and_new_rows_cannot_change_other_sources(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		import flow_catalogue
		import research_notes as notes
		Row = json.loads((self.folder/"claim.json").read_bytes())
		Symbol = {"symbols":{"x":dict(name="x",meaning="real")}}
		Target = dict(schema="mathdesk/claims-v1",claims=[])
		Other = dict(Row,id="Other")
		del Other["binding"]
		records.bind(Other,{})
		(self.dest/"research/modules.json").unlink()
		for R in (Row,Other):
			Writes = {}
			flow_catalogue.prepare(self.dest,{R["id"]:dict(R,research=Symbol)},Target,Writes,{})
			for Name,Data in Writes.items():
				File = self.dest/Name
				File.parent.mkdir(parents=True,exist_ok=True)
				File.write_bytes(Data)
		for F in Row["files"]:
			shutil.copyfile(self.root/F["path"],self.dest/F["path"])
		Packet = self.base/"joint.zip"
		Sent = flow.execute(self.dest,dict(schema=flow.SCHEMA,operation="pack",claims=["Root","Other"]),Output=Packet)
		self.assertEqual(Sent["status"],"saved",Sent)
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Packet)["status"],"unchanged")
		New = dict(Row,id="New",research={"sources":{"paper":dict(title="Paper",status="disputed",
			url="https://example.org",impact="recheck",claims=["Other"],depends=["Other"])}})
		del New["binding"]
		records.bind(New,{})
		Current = (self.dest/notes.INDEX).read_bytes()
		with self.assertRaisesRegex(ValueError,"本批以外"):
			exchange.proposal(flow.view(self.dest),{"Root":Row,"New":New},{})
		self.assertEqual((self.dest/notes.INDEX).read_bytes(),Current)

	def test_single_input_checks_note_and_sources_before_creating_either_layout(self):
		for Project,Modular in ((self.root,True),(self.dest,False)):
			if(not Modular):
				(Project/"research/modules.json").unlink()
			Args = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(Project)]
			Row = json.loads(subprocess.check_output(Args+["--template","Root"]))
			self.assertEqual(Row["id"],"Root")
			self.assertNotIn("claims",Row)
			Folder = Project/("research/results/Root" if Modular else "notes/Root")
			Target = Folder/"claim.json" if Modular else Project/"state/claims.json"
			Folder.mkdir(parents=True,exist_ok=True)
			self.assertEqual(Project/Row["files"][0]["path"],Folder/"proof.md")
			Row.update(title="nonnegative",text="x*x ≥ 0")
			(Folder/"proof.md").write_text("Square")
			(Folder/"verification.md").write_text("Verification status: self\nScope: algebra\nLean build: passed\n")
			(Folder/"Square.lean").write_text("-- source")
			Row["files"][1]["locator"] = "全文"
			Hidden = Project/".private/proof.md"
			Hidden.parent.mkdir()
			Hidden.write_bytes(b"hidden")
			def submit(Item):
				return subprocess.run(Args+["--bind","Root","--input","-"],capture_output=True,input=json.dumps(Item).encode())
			def reject(Item,Hint):
				Run = submit(Item)
				self.assertNotEqual(Run.returncode,0)
				self.assertIn(Hint,(Run.stdout+Run.stderr).decode())
				self.assertFalse(Target.exists())
			reject(dict(schema="mathdesk/claims-v1",claims=[Row]),"claims")
			reject(dict(Row,files=[dict(Row["files"][0],path=".private/proof.md"),Row["files"][1]]),"非隐藏")
			(Project/"AGENTS.md").write_bytes(b"guidance")
			reject(dict(Row,files=[dict(Row["files"][0],path="AGENTS.md"),Row["files"][1]]),"指令")
			reject(Row,".lean")
			Row["files"].append(dict(path=(Folder/"Square.lean").relative_to(Project).as_posix(),role="source"))
			reject(Row,"lean")
			Row["files"][-1]["role"] = "lean"
			Ok = submit(Row)
			self.assertEqual(Ok.returncode,0,Ok.stderr)
			self.assertIn("已登记",Ok.stdout.decode())
			Saved = Target.read_bytes()
			Bound = json.loads(Saved) if Modular else json.loads(Saved)["claims"][0]
			self.assertEqual(Bound["files"][1]["locator"],"核验说明")
			self.assertNotEqual(submit(Row).returncode,0)
			self.assertEqual(Target.read_bytes(),Saved)
			if(not Modular):
				Alias = dict(Row,id="Self",files=[*Row["files"],dict(path="state/claims.json",role="data")])
				Run = subprocess.run(Args+["--bind","Self","--input","-"],capture_output=True,input=json.dumps(Alias).encode())
				self.assertNotEqual(Run.returncode,0)
				self.assertIn("登记文件",(Run.stdout+Run.stderr).decode())
				self.assertEqual(Target.read_bytes(),Saved)

	def test_preflight_leaves_bad_metadata_editable_and_defaults_single_proof(self):
		File = self.folder/"claim.json"
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Item = json.loads(File.read_bytes())
		Item.pop("binding")
		Item["files"] = [dict(role="proof",path="research/results/Root/proof.md")]
		def test(Expected):
			Raw = json.dumps(Item).encode()
			File.write_bytes(Raw)
			Cmd = [sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root),"--bind","Root"]
			Run = subprocess.run(Cmd,capture_output=True,cwd=SOURCE)
			if(Expected):
				self.assertNotEqual(Run.returncode,0)
				self.assertIn(Expected,(Run.stdout+Run.stderr).decode())
				self.assertEqual(Raw,File.read_bytes())
			else:
				self.assertEqual(Run.returncode,0,Run.stderr)
		Item["research"] = {"sources":[]}
		test("research.sources")
		del Item["research"]
		Item["links"] = [{"id":"A","rel":"question"}]
		test("links[0].type")
		del Item["links"]
		Item["needs"] = ["Parent","Parent"]
		test("needs")
		del Item["needs"]
		Item["dependencies"] = [{"id":"A"}]
		test("dependencies → needs")
		del Item["dependencies"]
		Item["refutes"] = ["A"]
		test("refutes → links")
		del Item["refutes"]
		Item["custom_field"] = {"refutes":"not a claim field"}
		Item["kind"] = "theorem"
		test(None)
		Bound = json.loads(File.read_bytes())
		self.assertEqual((Bound["kind"],Bound["files"][0]["locator"]),("result","L1"))
		self.assertEqual(self.flow("plan",Fields=dict(base="HEAD"))["ready"],1)
		self.assertTrue(research_check.check(self.root,"HEAD")["ok"])

	def test_misplaced_relations_cannot_travel_as_an_empty_binding(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		File = self.folder/"claim.json"
		self.git("add","research")
		self.git("commit","-qm","registered")
		Base = self.git("rev-parse","HEAD")
		# This is the shape an older client could bind; no canonical edge has changed.
		Broken = dict(json.loads(File.read_bytes()),dependencies=[{"id":"Proof"}],refutes=["Goal"])
		File.write_bytes(json.dumps(Broken).encode())
		self.git("add","research")
		self.git("commit","-qm","ignored fields")
		Report = research_check.check(self.root,Base)
		self.assertFalse(Report["ok"])
		self.assertFalse(Report["changes"][0]["eligible"])
		self.assertIn("dependencies",Report["changes"][0]["relationIssue"])
		self.assertEqual(Report["checks"]["links"]["issues"][0]["path"],"research/results/Root/claim.json")
		with self.assertRaisesRegex(ValueError,"dependencies.*refutes"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		self.assertEqual(self.flow("plan",Fields=dict(base=Base))["ready"],0)
		Pack = self.flow("pack")
		self.assertEqual(Pack["status"],"blocked")
		self.assertIn("dependencies",Pack["error"])
		with self.assertRaisesRegex(ValueError,"dependencies"):
			records.review_input(self.root,Broken)
		with self.assertRaisesRegex(ValueError,"dependencies"):
			review.prepare(self.root,["Root"])
		self.assertEqual(self.flow("assets")["items"][0]["mode"],"reading")
		with self.assertRaisesRegex(ValueError,"refutes"):
			exchange.proposal(assets.Library(self.dest),{"Root":Broken},{})
		# A pre-existing mistake stays visible but cannot block an unrelated branch.
		self.assertTrue(research_check.check(self.root,"HEAD")["ok"])
		# A new proof cannot promote the faulty dependency by referring to it.
		Other = self.folder.parent/"New"
		Other.mkdir()
		Next = dict(id="New",title="New",kind="lemma",text="then",files=Broken["files"],needs=["Root"])
		(Other/"claim.json").write_text(json.dumps(Next),encoding="utf8")
		New = next(R for R in research_check.check(self.root,"HEAD")["changes"] if R["id"]=="New")
		self.assertFalse(New["eligible"])
		self.assertIn("Root",New["relationIssue"])
		Run = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root),
			"--review-input","New"],capture_output=True,cwd=SOURCE)
		self.assertNotEqual(Run.returncode,0)
		self.assertIn("dependencies",Run.stderr.decode())

	def test_legacy_bad_edge_does_not_block_a_correction_or_authorize_rewriting_it(self):
		import research_routes
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Pathname = self.folder/"claim.json"
		Old = dict(json.loads(Pathname.read_bytes()),kind="counterexample")
		del Old["binding"]
		records.bind(Old,{})
		Old["refutes"] = ["Q1"]
		Pathname.write_bytes(json.dumps(Old).encode())
		self.git("add","research")
		self.git("commit","-qm","old mistake")
		self.folder = self.folder.parent/"Fix"
		self.folder.mkdir()
		Fix = dict(Old,id="Fix",links=[dict(type="corrects",id="Root")])
		del Fix["refutes"],Fix["binding"]
		Fix["files"] = []
		for F in Old["files"]:
			File = F["path"].replace("/Root/","/Fix/")
			shutil.copyfile(self.root/F["path"],self.root/File)
			Fix["files"].append(dict(F,path=File))
		records.bind(Fix,{})
		(self.folder/"claim.json").write_bytes(json.dumps(Fix).encode())
		Check = research_check.check(self.root,"HEAD")
		self.assertTrue(Check["ok"],Check["checks"])
		self.assertEqual(Check["checks"]["links"]["state"],"warn")
		Before = Pathname.read_bytes()
		with self.assertRaisesRegex(ValueError,"refutes"):
			research_routes.connect(self.root,dict(claim="Root",refutes=["Fix"]))
		self.assertEqual(Pathname.read_bytes(),Before)
		# A relation error must not mask an unrelated removal or point at a fictional central ledger.
		Pathname.unlink()
		Marker = self.root/"research/modules.json"
		Marker.write_bytes(json.dumps(dict(schema="mathdesk/modules-v1",
			question=dict(id="Q1",kind="question",title="Goal",text="?",dependencies=["X"]))).encode())
		Base = self.git("rev-parse","HEAD")
		for Dangling in [True,False]:
			if(not Dangling):
				(self.folder/"claim.json").unlink()
				(self.root/"state").mkdir(exist_ok=True)
				(self.root/"state/materials.json").write_text(json.dumps(dict(schema="mathdesk/materials-v1",
					items=[dict(claims=["Root"],path="old.md",group="笔记",title="Old",usage="context")])),encoding="utf8")
				self.git("add","state/materials.json")
			self.git("add","research")
			self.git("commit","-qm","broken relations")
			Check = research_check.check(self.root,Base)["checks"]
			self.assertEqual(Check["impact"]["state"],"fail")
			self.assertIn("research/modules.json",[P["path"] for P in Check["links"]["issues"]])
			with self.assertRaises(ValueError) as Error:
				review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
			self.assertIn("research/modules.json",str(Error.exception))
			self.assertIn("移除",str(Error.exception))
			if(Dangling):
				self.assertIn("research/results/Root/claim.json",str(Error.exception))

	def test_proof_with_unrecognized_kind_cannot_skip_submission(self):
		self.assertEqual(self.manuscript(None).returncode,0)
		Path = self.folder/"claim.json"
		Path.write_text(json.dumps(dict(json.loads(Path.read_bytes()),kind="theorem")),encoding="utf8")
		Base = self.git("rev-parse","HEAD")
		self.git("add","research")
		self.git("commit","-qm","unsupported kind")
		self.assertFalse(research_check.check(self.root,Base)["ok"])
		with self.assertRaisesRegex(ValueError,"kind"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		Report = self.flow("plan",Fields=dict(base=Base))
		self.assertEqual((Report["changed"],Report["ready"]),(1,0))
		self.assertIn("kind",Report["groups"][0]["reason"])

	def test_private_reading_and_ticket_stay_local_on_repeat_and_after_receive(self):
		import math_harness as harness
		import reading_materials as reading
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Private = "research/work/local/attempt.md"
		Path = self.root/Private
		Path.parent.mkdir(parents=True)
		Path.write_text("trial")
		File = self.folder/"claim.json"
		Before = File.read_bytes()
		Item = dict(path=Private,claims=["Root"],title="trial",group="笔记",usage="check a case")
		Note = dict(id="try",base=0,topic="case",kind="obstruction",finding="no",next="retry",evidence=[Private],materials=[Item])
		self.assertTrue(harness.record(self.root,Note)["local_only"])
		self.assertEqual(harness.record(self.root,Note)["status"],"replayed")
		self.assertEqual(harness.history(self.root)["entries"][0]["files"][Private],"same")
		self.assertEqual(reading.reader_rows(self.root),[Item])
		self.assertEqual(File.read_bytes(),Before)
		Next = dict(Note,id="more",base=1,evidence=["research/results/Root/proof.md"])
		self.assertTrue(harness.record(self.root,Next)["local_only"])
		Archive = self.base/"private.zip"
		with self.assertRaisesRegex(ValueError,"本机交接"):
			desk.claims.export(self.root,desk.snapshot(self.root,Summary=True),"交接:more",Archive)
		self.assertFalse(Archive.exists())
		self.assertFalse((self.root/"state/handoffs").exists())
		self.assertFalse((self.root/"state/materials.json").exists())
		self.assertNotIn(".research-state",self.git("ls-files","--others","--exclude-standard"))
		Pack = self.base/"published.zip"
		self.assertEqual(self.flow("pack",Output=Pack)["status"],"saved")
		with ZipFile(Pack) as Z:
			self.assertNotIn(Private.encode(),Z.read("manifest.json"))
		Plan = self.flow("receive",Root=self.dest,Source=Pack)
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Pack,Confirm=Plan["token"])["status"],"applied")
		self.assertEqual(reading.reader_rows(self.dest),[])

	def test_changed_reading_manifest_must_include_its_source(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.git("add","research")
		self.git("commit","-qm","paper")
		Base = self.git("rev-parse","HEAD")
		Path = self.folder/"claim.json"
		Item = dict(path="notes/attempt.md",title="attempt",group="笔记",usage="why")
		Path.write_text(json.dumps(dict(json.loads(Path.read_bytes()),materials=[Item])),encoding="utf8")
		Report = research_check.check(self.root,Base)
		self.assertFalse(Report["ok"])
		self.assertIn("notes/attempt.md",str(Report["checks"]))
		self.git("add","research")
		self.git("commit","-qm","related note without source")
		Source = self.root/Item["path"]
		Source.parent.mkdir()
		Source.write_text("test")
		with self.assertRaisesRegex(ValueError,"attempt.md"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		self.git("add","notes")
		self.git("commit","-qm","share the original too")
		review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		self.assertTrue(research_check.check(self.root,Base)["ok"])

	def test_joint_plan_uses_only_the_reviewed_siblings_and_shared_premise(self):
		import research_notes as notes
		Intro = self.root/notes.PAPER
		Intro.parent.mkdir()
		Intro.write_bytes(b"# Survey\n## Bound\nStart.\n")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state")
		self.git("commit","-qm","survey")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Top = self.folder
		Index = {"Root":json.loads((Top/"claim.json").read_bytes())}
		for Key in ("Left","Right","Other"):
			Folder = Top.parent/Key
			Folder.mkdir()
			Item = dict(Index["Root"],id=Key,title=Key,needs=[] if Key=="Other" else ["Root"])
			Item.pop("binding")
			Item["files"] = [dict(F,path=F["path"].replace("/Root/","/"+Key+"/")) for F in Item["files"]]
			for N in ("proof.md","verification.md"):
				shutil.copyfile(Top/N,Folder/N)
			records.bind(Item,Index)
			(Folder/"claim.json").write_bytes(json.dumps(Item).encode())
		Intro.write_bytes(b"# Survey\n## Bound\n[A](#claim-Left) and [B](#claim-Right).\n")
		Plan = dict(schema=flow.SCHEMA,operation="plan",base="HEAD")
		self.assertFalse(flow.execute(self.root,Plan)["joint"])
		notes.apply(self.root,dict(sync="*"))
		Ready = flow.execute(self.root,Plan)
		[Batch] = Ready["joint"]
		self.assertEqual(Ready["ready"],2)  # Other remains independent.
		self.assertEqual(Batch["roots"],["Left","Right"])
		self.assertEqual(Batch["claims"],["Left","Right","Root"])
		self.assertTrue(all(G["includedIn"]==Batch["roots"] for G in Ready["groups"] if G["state"]=="survey"))
		Preview = flow.execute(self.root,dict(Plan,claims=Batch["roots"]))["selection"]
		self.assertEqual(Preview["details"]["claims"],Batch["claims"])
		Stage = flow.execute(self.root,dict(Plan,operation="stage",claims=Batch["roots"],branch="test/both"))
		self.assertEqual(Stage["status"],"preview",Stage)
		self.assertEqual(Stage["claims"],Batch["claims"])
		# An optional shared chapter may also travel with both, without blocking either alone.
		Intro.write_bytes(b"# Survey\n## Bound\nStart.\n")
		Split = self.root/"research/survey/pair.md"
		Split.parent.mkdir()
		Split.write_bytes(b"## Pair\n[A](#claim-Left) and [B](#claim-Right).\n")
		notes.apply(self.root,dict(sync="*"))
		Optional = flow.execute(self.root,Plan)
		self.assertEqual(Optional["joint"][0]["roots"],Batch["roots"])
		self.assertTrue(all(G["state"]=="candidate" for G in Optional["groups"]))
		(Split.parent/"other.md").write_bytes(b"## Unrelated\n[Other](#claim-Other)\n")
		(Split.parent/"other.sync.json").write_bytes(b'{"text":"old"}')
		Partial = flow.execute(self.root,Plan)
		self.assertEqual(Partial["joint"][0]["roots"],Batch["roots"])
		self.assertEqual(next(G for G in Partial["groups"] if G["id"]=="Other")["state"],"survey")
		(Top.parent/"Right/proof.md").write_bytes(b"different")
		self.assertFalse(flow.execute(self.root,Plan)["joint"])

	def test_a_ready_corollary_covers_standalone_work_and_offers_its_premise_sources(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_bytes(b"# Survey\n## Together\nOld text.\n")
		notes.apply(self.root,dict(sync="*"))
		self.git("add","docs","state")
		self.git("commit","-qm","before")
		self.assertEqual(self.manuscript("编译通过",True).returncode,0)
		self.folder = self.folder.parent/"Use"
		self.folder.mkdir()
		Proof = self.folder/"proof.md"
		Proof.write_bytes(b"Consequence")
		Note = self.folder/"verification.md"
		Note.write_bytes(b"Verification status: self\nScope: this proof\nLean build: none\n")
		Row = dict(id="Use",title="Use",kind="result",text="Consequence",needs=["Root"],
			files=[dict(role="proof",path=Proof.relative_to(self.root).as_posix())])
		(self.folder/"claim.json").write_bytes(json.dumps(Row).encode())
		subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),
			"result",str(self.root),"--bind","Use"],check=True,capture_output=True)
		Page.write_bytes(b"# Survey\n## Together\n[See](#claim-Use).\n")
		notes.apply(self.root,dict(sync="*"))
		def call(Op,**Fields):
			return flow.execute(self.root,dict(schema=flow.SCHEMA,operation=Op,claims=["Use"],**Fields))
		Plan = call("plan",base="HEAD")
		self.assertEqual(Plan["ready"],1)
		self.assertEqual(next(G for G in Plan["groups"] if G["id"]=="Root")["includedIn"],["Use"])
		[Asset] = call("assets")["items"]
		self.assertEqual(Asset["verification"]["sources"],0)
		self.assertEqual(Asset["premiseSources"],1)
		self.assertEqual(call("sources")["paths"],["Proof.lean"])

	def test_preflight_includes_pinned_split_and_central_chapters_missing_locally(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_bytes(b"# Survey\nFirst.\n")
		Target = self.folder.parent/"Goal/claim.json"
		Target.parent.mkdir()
		Target.write_bytes(json.dumps(dict(id="Goal",title="Question",text="Positive?",kind="question",files=[])).encode())
		def commit():
			notes.apply(self.root,dict(sync="*"))
			self.git("add","state","docs","research")
			self.git("commit","-qm","survey")
			return self.git("rev-parse","HEAD")
		Old = commit()
		Page.write_bytes(b"# Survey\nFirst.\n## Added\n[Q](#claim-Goal)\n")
		New = self.root/"research/survey/new.md"
		New.parent.mkdir()
		New.write_bytes(b"## Split\n[Q](#claim-Goal)\n")
		(New.parent/"other.md").write_bytes(b"## Other\nNot affected.\n")
		Base = commit()
		self.git("switch","-q","--detach",Old)
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Target = self.folder/"claim.json"
		Row = dict(json.loads(Target.read_bytes()),kind="counterexample",links=[dict(type="refutes",id="Goal")])
		del Row["binding"]
		records.bind(Row,{})
		Target.write_bytes(json.dumps(Row).encode())
		Plan = self.flow("plan",Fields=dict(base=Base))
		self.assertEqual(Plan["ready"],0)
		self.assertEqual([i["title"] for i in Plan["groups"][0]["survey"] if i["upstream"]],["Added","Split"])
		Stage = dict(base=Base,branch="test/pinned")
		self.assertIn("主线",self.flow("stage",Fields=Stage)["error"])
		self.git("restore","--source="+Base,"--worktree","--","docs","research/survey","state")
		notes.apply(self.root,dict(sync=["Added","Split"]))
		self.assertEqual(self.flow("plan",Fields=dict(base=Base))["ready"],1)
		self.assertEqual(self.flow("stage",Fields=Stage)["status"],"preview")

	def setup_topic(self,TitleOnly):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Title = "Heading [topic](#topic-T)"
		if(TitleOnly):
			Page.write_bytes(("# Survey\nFirst\n## "+Title+"\n[Q](#claim-Goal)\n").encode())
		else:
			Page.write_bytes(b"# Survey\nIntro\n")
			Split = self.root/"research/survey/topic.md"
			Split.parent.mkdir()
			Split.write_bytes(b"## See\n[topic](#topic-T)\n")
		(self.root/"source.md").write_text("evidence")
		for Key in ("Other","Goal"):
			File = self.folder.parent/Key/"claim.json"
			File.parent.mkdir()
			File.write_bytes(json.dumps(dict(id=Key,kind="question",title=Key,text="why?",files=[])).encode())
		def commit(Keys):
			notes.apply(self.root,dict(topics={"T":dict(title="Topic",path="source.md",claims=Keys)},sync="*"))
			self.git("add","docs","research","state","source.md")
			self.git("commit","-qm","update topics")
			return self.git("rev-parse","HEAD")
		Old = commit(["Other"])
		if(not TitleOnly):
			Page.write_bytes(b"# Survey\nIntro\n## Heading [Q](#claim-Goal)\nNo link in body\n")
		Base = commit(["Other","Goal"])
		self.git("switch","-q","--detach",Old)
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Item = self.folder/"claim.json"
		Ref = dict(json.loads(Item.read_bytes()),kind="counterexample",links=[dict(type="refutes",id="Goal")])
		del Ref["binding"]
		records.bind(Ref,{})
		Item.write_bytes(json.dumps(Ref).encode())
		if(TitleOnly):
			Page.write_bytes(("# Survey\nFirst\n## "+Title+"\nRevised.\n").encode())
			notes.apply(self.root,dict(sync=[Title]))
		return Base

	def test_chapter_heading_is_not_collected_as_a_topic_link(self):
		Base = self.setup_topic(True)
		self.assertEqual(self.flow("plan",Fields=dict(base=Base))["ready"],1)
		Preview = self.flow("stage",Fields=dict(base=Base,branch="test/title"))
		self.assertEqual(Preview["status"],"preview",Preview)

	def test_new_topic_members_change_an_unchanged_upstream_chapter(self):
		Base = self.setup_topic(False)
		Plan = self.flow("plan",Fields=dict(base=Base))
		self.assertEqual(Plan["ready"],0)
		[Page] = Plan["groups"][0]["survey"]
		self.assertEqual((Page["title"],Page["action"]),("See","review"))
		self.assertIn("T",Page["reason"])

	def test_covered_batches_must_include_the_complete_paper_scope(self):
		Paper = dict(id="P",state="survey",claims=["P","Part"])
		Use = dict(id="Use",state="candidate",claims=["P","Use"],roots=["Use"])
		release.mark_included([Paper,Use],[])
		self.assertNotIn("includedIn",Paper)
		Use["claims"].append("Part")
		release.mark_included([Paper,Use],[])
		self.assertEqual(Paper["includedIn"],["Use"])

	def test_two_refutations_share_a_watched_target_and_pin_its_statement(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_bytes(b"# Survey\n## Target\n[Q](#claim-Goal) [Guide](../manual.md)\n")
		Manual = self.root/"manual.md"
		Manual.write_bytes(b"Original guide\n")
		Goal = dict(id="Goal",title="Question",text="Positive?",kind="question",files=[])
		Target = self.folder.parent/"Goal/claim.json"
		Target.parent.mkdir()
		Target.write_bytes(json.dumps(Goal).encode())
		notes.apply(self.root,dict(sync="*"))
		self.git("add","state","research","docs","manual.md")
		self.git("commit","-qm","base")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Draft = json.loads((self.folder/"claim.json").read_bytes())
		del Draft["binding"]
		for Key in ("Root","Second"):
			Folder = self.folder.parent/Key
			if(Key!="Root"):
				shutil.copytree(self.folder,Folder)
			Claim = dict(Draft,id=Key,kind="counterexample",links=[dict(type="refutes",id="Goal")])
			Claim["files"] = [dict(F,path=F["path"].replace("/Root/","/"+Key+"/")) for F in Draft["files"]]
			records.bind(Claim,{})
			(Folder/"claim.json").write_bytes(json.dumps(Claim).encode())
		notes.apply(self.root,dict(sync="*"))
		Plan = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Plan["ready"],1)
		self.assertEqual(Plan["joint"][0]["roots"],["Root","Second"])
		self.assertEqual([G["state"] for G in Plan["groups"]],["survey","survey"])
		Stage = dict(schema=flow.SCHEMA,operation="stage",base="HEAD",branch="test/two",claims=["Root","Second"])
		self.assertEqual(flow.execute(self.root,Stage)["status"],"preview")
		Manual.write_bytes(b"Changed guide\n")
		Blocked = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Blocked["ready"],0)
		self.assertIn("manual.md",Blocked["jointIssues"][0]["reason"])
		self.assertIn("manual.md",flow.execute(self.root,Stage)["error"])
		Article = self.folder/"claim.json"
		Metadata = json.loads(Article.read_bytes())
		Metadata["materials"] = [dict(path="manual.md",title="Guide",group="笔记",usage="context")]
		Article.write_bytes(records.state.json_bytes(Metadata))
		Reading = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Reading["ready"],0)
		self.assertIn("manual.md",Reading["jointIssues"][0]["reason"])
		Manual.write_bytes(b"Original guide\n")
		Target.write_bytes(json.dumps(dict(Goal,text="Nonnegative?")).encode())
		self.assertIn("反例针对的陈述",flow.execute(self.root,Stage)["error"])

	def test_joint_selection_resolves_parts_via_unique_owners(self):
		Groups = [dict(id=K,state="survey",claims=[K,K+"Part"],parts=[K+"Part"],
			survey=[dict(action="review",missing=[Other+"Part"])]) for K,Other in [("A","B"),("B","A")]]
		self.assertEqual(list(release.selections(Groups)),[(["A","B"],("A","APart","B","BPart"))])

	def test_refutation_preview_matches_the_section_not_the_whole_page(self):
		import research_notes as notes
		Goal = dict(id="Goal",title="Bound",kind="question",text="?",files=[])
		for Project in (self.root,self.dest):
			P = Project/"research/results/Goal/claim.json"
			P.parent.mkdir()
			P.write_text(json.dumps(Goal),encoding="utf8")
		Intro = self.dest/notes.PAPER
		Intro.parent.mkdir()
		Older = dict(Goal,id="Older")
		Parent = self.dest/"research/results/Older/claim.json"
		Parent.parent.mkdir()
		Parent.write_bytes(json.dumps(Older).encode())
		# A direct link plus the earlier question corrected by the target.
		Last = "Older"
		for Key in ("First","Later","Recent","Goal"):
			P = self.dest/"research/results"/Key/"claim.json"
			P.parent.mkdir(exist_ok=True)
			P.write_bytes(json.dumps(dict(Goal,id=Key,links=[dict(type="corrects",id=Last)])).encode())
			Last = Key
		Reader = self.dest/"research/results/Reader/claim.json"
		Reader.parent.mkdir()
		Reader.write_bytes(json.dumps(dict(Goal,id="Reader",needs=["Goal"])).encode())
		Intro.write_bytes(b"# Survey\n## Related\n[Goal](#claim-Goal)\n## Earlier\n[Old](#claim-Older)\n## Other\nSeparate.\n")
		self.assertEqual(self.manuscript("无源码",Link=True).returncode,0)
		Pathname = self.folder/"claim.json"
		Claim = dict(json.loads(Pathname.read_bytes()),kind="counterexample",links=[dict(type="refutes",id="Goal")])
		del Claim["binding"]
		records.bind(Claim,{})
		Pathname.write_text(json.dumps(Claim),encoding="utf8")
		File = self.base/"counter.zip"
		self.flow("pack",Output=File)
		View = self.flow("receive",Root=self.dest,Source=File)
		self.assertEqual(View["sections"],["Related","Earlier"])
		notes.apply(self.dest,dict(sync="*"))
		View = self.flow("receive",Root=self.dest,Source=File)
		self.assertEqual(View["sections"],["Related","Earlier"])
		self.assertIn("Reader",View["downstream"])
		self.assertEqual(View["records"][0]["refutes"],["Goal"])
		self.assertEqual(View["records"][0]["previous"],[])
		self.assertEqual(View["questions"],["Goal"])
		self.assertTrue(View["missingReferences"][0]["target"].endswith("Scratch.lean"))
		self.flow("receive",Root=self.dest,Source=File,Confirm=View["token"])
		self.assertEqual(notes.summary(self.dest)["revisit"],["Related","Earlier"])
		self.assertEqual(self.flow("receive",Root=self.dest,Source=File)["sections"],[])
		Book = self.dest/notes.INDEX
		Data = json.loads(Book.read_bytes())
		Data["baseline"]["Earlier"] = {"text":"old"}
		Book.write_bytes(json.dumps(Data).encode())
		notes.apply(self.dest,dict(sync=["Related"]))
		self.assertEqual(notes.summary(self.dest)["revisit"],["Earlier"])

	def test_survey_stage_preserves_upstream_sections_and_rejects_competing_text(self):
		import research_notes as notes
		Intro = self.root/notes.PAPER
		Split = self.root/"research/survey/bounds.md"
		Intro.parent.mkdir()
		Split.parent.mkdir()
		Intro.write_text("# Survey\n\n## Results\n\nOld.\n\n## Other\n\nInitial.\n",encoding="utf8")
		Split.write_text("## Bounds\n\nEarlier bound.\n",encoding="utf8")
		def commit(Label):
			notes.apply(self.root,dict(sync="*"))
			self.git("add","docs","research","state")
			self.git("commit","-qm",Label)
			return self.git("rev-parse","HEAD")
		Base = commit("base")
		Intro.write_text(Intro.read_text(encoding="utf8").replace("Initial.","Other team."),encoding="utf8")
		Main = commit("upstream edit to an unrelated section")
		Split.write_text("## Bounds\n\nOther proof.\n",encoding="utf8")
		Conflict = commit("upstream edit to the selected chapter")
		self.git("switch","-q","--detach",Base)
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Intro.write_text(Intro.read_text(encoding="utf8").replace("Old.","[New](#claim-Root)").replace("Initial.","Do not copy."),encoding="utf8")
		Split.write_text("## Bounds\n\nSee [this](#claim-Root).\n",encoding="utf8")
		Branch = dict(base=Main,branch="test/chapters")
		Todo = self.flow("plan",Fields=dict(base=Main))
		self.assertEqual(Todo["ready"],0,Todo)
		self.assertEqual({P["title"] for P in Todo["groups"][0]["survey"]},{"Bounds","Results"})
		notes.apply(self.root,dict(sync="*"))
		# A reading link is not a proof binding and must not freeze the chapter.
		import math_harness
		math_harness.link(self.root,[dict(path="research/survey/bounds.md",claims=["Root"],group="笔记",title="bounds",usage="context")])
		Ready = self.flow("plan",Fields=dict(base=Main))
		self.assertEqual(Ready["ready"],1,Ready)
		import tempfile
		from unittest.mock import patch
		Alias = Path(str(self.base).swapcase())
		with patch.object(tempfile,"tempdir",str(Alias if Alias.exists() else self.base)):
			Preview = self.flow("stage",Fields=Branch)
		self.assertEqual(Preview["status"],"preview",Preview)
		Out = self.base/"staged"
		Accepted = self.flow("stage",Fields=Branch,Confirm=Preview["token"],Output=Out)
		self.assertEqual(Accepted["status"],"staged",Accepted)
		self.assertEqual((Out/Split.relative_to(self.root)).read_bytes(),Split.read_bytes())
		Final = (Out/notes.PAPER).read_text(encoding="utf8")
		self.assertIn("Other team.",Final)
		self.assertIn("#claim-Root",Final)
		self.assertNotIn("Do not copy.",Final)
		self.assertFalse(notes.summary(Out)["revisit"])
		Blocked = self.flow("plan",Fields=dict(base=Conflict))
		self.assertEqual(Blocked["ready"],0)
		Change = next(P for P in Blocked["groups"][0]["survey"] if P["title"]=="Bounds")
		self.assertEqual(Change["action"],"conflict")
		self.assertIn("Other proof.",Change["comparison"]["main"])
		self.assertIn("Earlier bound.",Change["comparison"]["ancestor"])
		self.assertIn("#claim-Root",Change["comparison"]["author"])
		self.assertEqual(self.flow("stage",Fields=dict(Branch,base=Conflict))["status"],"blocked")
		self.assertIn("Do not copy.",Intro.read_text(encoding="utf8"))

	def test_private_sources_remain_out_of_the_shared_index(self):
		import research_notes
		Name = "research/work/local/note.md"
		Location = self.root/Name
		Location.parent.mkdir(parents=True)
		Location.write_text("private")
		Entry = dict(title="source",status="lead",impact="test",claims=["Root"],path=Name)
		Spec = dict(id="Root",kind="question",text="Q",title="question",files=[dict(role="note",path="notes.md")])
		File = self.folder/"claim.json"
		File.write_text(json.dumps(Spec))
		with self.assertRaisesRegex(ValueError,"本机材料"):
			research_notes.apply(self.root,dict(sources=dict(test=Entry)))
		self.assertFalse((self.root/research_notes.INDEX).exists())
		Spec.update(research=dict(sources=dict(test=Entry)),materials=[dict(path=Name,group="笔记",title="test",usage="local")])
		File.write_text(json.dumps(Spec))
		Run = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",
			str(self.root),"--bind","Root"],capture_output=True)
		self.assertNotEqual(Run.returncode,0)
		self.assertIn("本机材料",Run.stderr.decode())
		self.assertNotIn("binding",json.loads(File.read_bytes()))

	def test_legacy_reading_and_withdrawal_checks(self):
		import reading_materials as reading
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Path = self.root/"state/materials.json"
		Path.parent.mkdir()
		File = self.root/"notes.md"
		File.write_text("note")
		Row = dict(path="notes.md",group="笔记",title="key",usage="why",claims=["Root"])
		Path.write_text(json.dumps(reading.manifest([Row])))
		self.git("add","research","state","notes.md")
		self.git("commit","-qm","base")
		Base = self.git("rev-parse","HEAD")
		self.git("rm","notes.md")
		self.git("commit","-qm","remove file only")
		with self.assertRaisesRegex(ValueError,"notes.md"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		File.write_text("note")
		Row["claims"] = ["Ghost"]
		Path.write_text(json.dumps(reading.manifest([Row])))
		self.git("add","notes.md","state")
		self.git("commit","-qm","missing target")
		with self.assertRaisesRegex(ValueError,"Ghost"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		Path.write_text(json.dumps(reading.manifest([])))
		Claim = self.folder/"claim.json"
		Claim.write_text(json.dumps(dict(json.loads(Claim.read_bytes()),kind="withdrawn")))
		Report = research_check.check(self.root)
		self.assertTrue(Report["ok"],Report["checks"])

	def test_question_with_a_new_proof_is_not_an_empty_delta(self):
		File = self.folder/"claim.json"
		Row = dict(id="Root",kind="question",text="Q",title="question",files=[])
		File.write_text(json.dumps(Row))
		self.git("add","research")
		self.git("commit","-qm","question")
		Row["files"] = [dict(path="research/results/Root/proof.md",role="proof",locator="L1")]
		(self.folder/"proof.md").write_text("proof")
		File.write_text(json.dumps(Row))
		Report = self.flow("plan",Fields=dict(base="HEAD"))
		self.assertEqual(Report["changed"],1)
		self.assertEqual(Report["groups"][0]["state"],"blocked")
		self.assertFalse(research_check.check(self.root,"HEAD")["ok"])
		self.git("add","research")
		self.git("commit","-qm","legacy draft")
		self.assertEqual(self.flow("plan",Fields=dict(base="HEAD"))["changed"],0)
		(self.folder/"proof.md").write_text("revised proof")
		self.assertEqual(self.flow("plan",Fields=dict(base="HEAD"))["changed"],1)

	def test_central_survey_keeps_new_heading_and_rejects_unreviewed_topic(self):
		import research_notes as notes
		self.git("rm","research/modules.json")
		(self.root/".gitattributes").write_bytes(b"docs/living-survey.md text eol=crlf\nguide.md text eol=crlf\n")
		Intro = self.root/notes.PAPER
		Intro.parent.mkdir()
		Intro.write_bytes(b"# Survey\r\n## A\r\nEarlier.\r\n")
		File = self.root/"state/claims.json"
		File.parent.mkdir()
		Question = dict(id="Q",title="Q",kind="question",text="?",files=[])
		def rows(*Items):
			File.write_bytes(records.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[Question,*Items])))
		rows()
		Topic = self.root/"guide.md"
		Topic.write_bytes(b"Version one.\r\n")
		notes.apply(self.root,dict(topics={"T":dict(title="topic",path="guide.md",claims=["Q"])},sync="*"))
		def commit(Title):
			self.git("add",".gitattributes","docs","state","guide.md")
			self.git("commit","-qm",Title)
			return self.git("rev-parse","HEAD")
		Base = commit("base")
		Intro.write_bytes(Intro.read_bytes()+b"## B\r\nKeep this.\r\n")
		notes.apply(self.root,dict(sync=["B"]))
		Other = commit("new heading")
		Topic.write_bytes(b"Version two.")
		Changed = commit("independent change to T")
		self.git("switch","--detach",Base)
		(self.root/"proof.md").write_bytes(b"proof")
		(self.root/"verification.md").write_bytes(b"Verification status: self\nScope: root\nLean build: none\n")
		rows(dict(id="Root",kind="result",title="bounds",text="x",files=[dict(role="proof",path="proof.md",locator="L1")]))
		subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SOURCE/"cli/mathdesk.py"),"result",str(self.root),
			"--bind","Root"],capture_output=True,check=True)
		Intro.write_bytes(b"# Survey\r\n## A\r\n[Topic](#topic-T) and [New](#claim-Root)")
		notes.apply(self.root,dict(sync=["A"]))
		Branch = dict(base=Other,branch="test/central")
		Preview = self.flow("stage",Fields=Branch)
		self.assertEqual(Preview["status"],"preview",Preview)
		Out = self.base/"with-upstream"
		Result = self.flow("stage",Fields=Branch,Confirm=Preview["token"],Output=Out)
		self.assertEqual(Result["status"],"staged",Result)
		self.assertIn(b"(#claim-Root)\r\n## B\r\nKeep this.",(Out/notes.PAPER).read_bytes())
		self.assertFalse(notes.summary(Out)["revisit"])
		self.assertEqual(self.flow("plan",Fields=dict(base=Changed))["ready"],0)
		Blocked = self.flow("stage",Fields=dict(Branch,base=Changed))
		self.assertEqual(Blocked["status"],"blocked",Blocked)
		self.assertIn("依据",Blocked["error"])

	def test_unchanged_legacy_observation_survives_isolated_checkout(self):
		import research_notes as notes
		Page = self.root/notes.PAPER
		Page.parent.mkdir()
		Page.write_bytes(b"# Survey\n## Context\n[Earlier](#claim-Early)\n")
		Original = self.root/"early.md"
		Original.write_bytes(b"earlier")
		State = self.root/"state"
		State.mkdir()
		Entry = dict(id="Early",title="old",kind="question",text="old",files=[dict(role="note",path="early.md")])
		(State/"claims.json").write_bytes(records.state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[Entry])))
		notes.apply(self.root,dict(sync="*"))
		# Earlier central indexes used the original checkout's size and mtime.
		Index = self.root/notes.INDEX
		Old = json.loads(Index.read_bytes())
		Legacy = [Original.stat().st_size,str(Original.stat().st_mtime_ns)]
		Old["observed"]["claim-Early"]["value"]["files"]["early.md"] = Legacy
		Index.write_bytes(records.state.json_bytes(Old))
		self.git("add","state","docs","early.md")
		self.git("commit","-qm","legacy observation")
		# A fresh checkout with the original file but a different mtime.
		import os
		os.utime(Original,(1000000000,1000000000))
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Chapter = self.root/"research/survey/new.md"
		Chapter.parent.mkdir()
		Chapter.write_bytes(b"## New\n[New](#claim-Root)\n")
		notes.apply(self.root,dict(sync=["New"]))
		Preview = self.flow("stage",Fields=dict(base="HEAD",branch="test/legacy"))
		self.assertEqual(Preview["status"],"preview",Preview)
		self.assertTrue(Preview["checks"]["ok"])
		self.assertEqual(json.loads(Index.read_bytes())["observed"]["claim-Early"]["value"]["files"]["early.md"],Legacy)

	def test_old_map_without_ledger_accepts_named_reading_links(self):
		import reading_materials as reading
		Base = self.git("rev-parse","HEAD")
		(self.root/"research_map.md").write_text('```mermaid\nA["Target"]\n```\n')
		(self.root/"notes.md").write_text("notes")
		Path = self.root/"state/materials.json"
		Path.parent.mkdir()
		Path.write_bytes(records.state.json_bytes(reading.manifest([dict(path="notes.md",title="study",usage="test",claims=["A"],group="笔记")])))
		self.git("add","state","research_map.md","notes.md")
		self.git("commit","-qm","reading link")
		review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		self.assertTrue(research_check.check(self.root,Base)["ok"])

	def test_unstarted_survey_does_not_break_plan(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		(self.root/"docs").mkdir()
		(self.root/"docs/living-survey.md").touch()
		self.assertEqual(self.flow("plan",Fields=dict(base="HEAD"))["ready"],1)

	def test_note_only_to_pr(self):
		Bound = self.manuscript("无源码")
		self.assertEqual(Bound.returncode,0,Bound.stderr)
		State = records.evidence(self.root,records.catalog(self.root),"Root")["Root"]
		self.assertEqual(State["code"],"reported")
		self.assertEqual(State["verification"]["build"],"none")
		self.assertEqual(State["tier"],"unreviewed")
		Reuse = merged_results.reuse(self.root,"Root")
		self.assertFalse(Reuse["blockers"])
		self.assertIn("作者登记",Reuse["status"])
		Report = research_check.check(self.root,"HEAD")
		self.assertTrue(Report["ok"],Report["checks"])
		Meta = self.flow("stage",Fields=dict(base="HEAD",branch="test/report"))
		self.assertEqual(Meta["status"],"preview",Meta)
		self.assertIn("核验说明",Meta["body"])
		self.assertIn("verification.md"," ".join(Meta["paths"]))
		self.assertEqual(self.flow("assets")["items"][0]["mode"],"reported")
		Packet,_ = review.prepare(self.root,["Root"])
		self.assertEqual(Packet["inputs"]["research/results/Root/verification.md"]["role"],"note")

	def test_registration_is_checked_on_the_candidate_not_local_files(self):
		Base = self.git("rev-parse","HEAD")
		self.assertEqual(self.manuscript(None).returncode,0)
		self.git("add","research")
		self.git("commit","-qm","missing note")
		Bad = self.git("rev-parse","HEAD")
		self.assertEqual(self.manuscript("编译失败",True).returncode,0)
		with self.assertRaisesRegex(ValueError,"核验说明"):
			review_snapshot.check_registration(self.root,{},Base,Bad)
		self.git("add","research")
		self.git("commit","-qm","record failed build")
		Head = self.git("rev-parse","HEAD")
		(self.folder/"verification.md").unlink()
		review_snapshot.check_registration(self.root,{},Base,Head)
		(self.folder/"Proof.olean").write_bytes(b"compiled")
		self.git("add","-f","research/results/Root/Proof.olean")
		self.git("commit","-qm","local only")
		with self.assertRaisesRegex(ValueError,"编译产物"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))

	def test_pinned_registration_preserves_old_versions(self):
		from unittest.mock import patch
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.git("add","research")
		self.git("commit","-qm","first registration")
		Base = self.git("rev-parse","HEAD")
		self.assertEqual(self.manuscript("编译通过",True).returncode,0)
		self.git("add","research")
		self.git("commit","-qm","overwrite registered proof")
		with self.assertRaisesRegex(ValueError,"另立版本"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		(self.folder/"claim.json").unlink()
		self.git("add","research")
		self.git("commit","-qm","remove")
		with self.assertRaisesRegex(ValueError,"原命题被移除"):
			review_snapshot.check_registration(self.root,{},Base,self.git("rev-parse","HEAD"))
		self.git("switch","--detach",Base)
		with patch.object(proof_delivery.review_handoff,"returns",side_effect=AssertionError("must not read local returns")):
			review_snapshot.check_registration(self.root,{},self.git("rev-parse","HEAD^"),Base)

	def test_private_claim_never_travels_in_a_manifest(self):
		self.assertEqual(self.manuscript("无源码").returncode,0)
		research_check.delivery.protect(self.root,["research/results/Root/claim.json"])
		Result = self.flow("pack",Output=self.base/"private.zip")
		self.assertEqual(Result["status"],"blocked")
		self.assertIn("claim.json",Result["error"])
		with self.assertRaisesRegex(ValueError,"claim.json"):
			review.prepare(self.root,["Root"])

	def test_data_file_bytes_and_withdrawal_in_pinned_history(self):
		Item = self.folder/"diagram.png"
		Item.write_bytes(b"\x89PNG\r\n\x1a\n\0")
		Base = self.git("rev-parse","HEAD")
		self.assertEqual(self.manuscript("无源码",Extra=[dict(role="data",path="research/results/Root/diagram.png")]).returncode,0)
		self.git("add","research")
		self.git("commit","-qm","with data")
		Head = self.git("rev-parse","HEAD")
		review_snapshot.check_registration(self.root,{},Base,Head)
		Claim = self.folder/"claim.json"
		Row = json.loads(Claim.read_bytes())
		Claim.write_text(json.dumps(dict(Row,kind="withdrawn")),encoding="utf8")
		self.git("add","research")
		self.git("commit","-qm","retire")
		review_snapshot.check_registration(self.root,{},Head,self.git("rev-parse","HEAD"))
		Item.unlink()
		self.git("add","research")
		self.git("commit","-qm","erase an attachment")
		with self.assertRaisesRegex(ValueError,"保留原件"):
			review_snapshot.check_registration(self.root,{},Head,self.git("rev-parse","HEAD"))
		self.assertFalse(research_check.check(self.root,Head)["ok"])

	def test_note_does_not_prevent_optional_lean_review(self):
		from types import SimpleNamespace
		self.assertEqual(self.manuscript("未编译",True,Targets=True).returncode,0)
		Out = self.base/"optional"
		Plan = proof_delivery.run(self.root,SimpleNamespace(base=None,claim="Root",prepare=Out,input=None))
		self.assertEqual(Plan["items"][0]["state"],"recorded")
		self.assertTrue(Plan["items"][0]["canPrepare"])
		self.assertEqual(Plan["submission"]["facts"],["Root"])
		self.assertIn("research/results/Root/verification.md",Plan["submission"]["files"])
		self.assertEqual(Plan["submission"]["batches"],0)

	def test_link_is_not_authority_to_send_or_receive_scratch_sources(self):
		self.assertEqual(self.manuscript("无源码",Link=True).returncode,0)
		Pack = self.base/"paper.zip"
		self.assertEqual(self.flow("pack",Output=Pack)["status"],"saved")
		with ZipFile(Pack) as Z:
			Manifest = json.loads(Z.read("manifest.json"))
			Blobs = {N:Z.read("files/"+N) for N in Manifest["files"]}
		Name = "research/results/Root/Scratch.lean"
		self.assertNotIn(Name,Blobs)
		Blobs[Name] = b"-- extra"
		with self.assertRaisesRegex(ValueError,"无关文件"):
			exchange.check_inventory(Manifest,Blobs)
		for Name in ("notes/annotations/verification.md","cache/Proof.olean.server","build/Proof.ir","proof/Example.ir.sig"):
			with self.assertRaisesRegex(ValueError,"本机"):
				review.attachment(Name)

	def test_unchanged_registered_source_is_available_in_a_shared_workspace(self):
		self.git("remote","add","origin","https://github.com/team/project.git")
		self.assertEqual(self.manuscript("无源码").returncode,0)
		Plan = self.flow("borrow",Root=self.dest,Source=self.root)
		Added = self.flow("borrow",Root=self.dest,Source=self.root,Confirm=Plan["token"])
		self.assertEqual(Added["status"],"applied")
		(self.base/"workspace.json").write_text(json.dumps(dict(projects=[str(self.root),str(self.dest)])),encoding="utf8")
		View = assets.Library(self.dest,Cache=self.base)
		self.assertEqual(View.raw["Root"]["borrowed"]["repository"],"team/project")
		self.assertIn("Root",View.shareable)
		self.assertFalse(View.holds)
		(self.folder/"proof.md").write_text("changed",encoding="utf8")
		self.assertIn("Root",assets.Library(self.dest,Cache=self.base).holds)

	def test_sources_only_and_opt_in_review(self):
		self.assertEqual(self.manuscript("未编译",True).returncode,0)
		Pack = self.base/"paper.zip"
		(self.folder/"Proof.olean").write_bytes(b"local only")
		Status = self.flow("pack",Output=Pack)
		self.assertEqual(Status["status"],"saved",Status)
		with ZipFile(Pack) as Bundle:
			self.assertEqual({Path(P).name for P in Bundle.namelist()},{"manifest.json","verification.md","proof.md","Proof.lean"})
		Plan = self.flow("receive",Root=self.dest,Source=Pack)
		self.assertEqual(Plan["status"],"preview",Plan)
		self.assertEqual(Plan["records"][0]["verification"]["build"],"unbuilt")
		Done = self.flow("receive",Root=self.dest,Source=Pack,Confirm=Plan["token"])
		self.assertEqual(Done["status"],"applied",Done)
		Sources = self.flow("sources",Root=self.dest,Output=self.base/"code")
		self.assertEqual(Sources["paths"],["Proof.lean"])
		self.assertEqual(Sources["reported"],["Proof.lean"])
		self.assertFalse((self.base/"code/Proof.olean").exists())
		self.git("add","research")
		self.assertEqual(research_check.check(self.root,"HEAD")["checks"]["public"]["state"],"fail")

	def test_missing_or_ambiguous_record(self):
		self.assertEqual(self.manuscript(None).returncode,0)
		Data = research_check.check(self.root,"HEAD")
		self.assertFalse(Data["ok"])
		self.assertIn("核验说明",Data["checks"]["review"]["issues"][0]["reason"])
		with self.assertRaises(ValueError):
			verification_note.read([{"role":"note","locator":"核验说明","path":"a.md"}],lambda F:b"Verification status: TODO")

	def test_new_submission_can_cite_unchanged_legacy_premise_without_regrading(self):
		Pathname = "research/results/Old/proof.md"
		Location = self.root/Pathname
		Location.parent.mkdir()
		Location.write_text("A historical proof.",encoding="utf8")
		Old = dict(id="Old",title="既有命题",text="x²≥0",kind="lemma",needs=[],files=[
			dict(role="proof",path=Pathname,locator="L1",sha256=records.state.file_hash(Location))])
		records.bind(Old,{})
		(Location.parent/"claim.json").write_text(json.dumps(Old),encoding="utf8")
		self.git("add","research")
		self.git("commit","-qm","earlier analytic result")
		self.assertEqual(self.manuscript("无源码",Needs=["Old"]).returncode,0)
		Meta = self.flow("stage",Fields=dict(base="HEAD",branch="test/use"))
		self.assertEqual(Meta["status"],"preview",Meta)
		self.assertEqual(Meta["selection"]["required"],["Old"],Meta)
		self.assertTrue(Meta["checks"]["ok"])
		self.assertNotIn(Pathname,Meta["paths"])
		self.assertFalse(assets.Library(self.root,"HEAD").shareable.intersection({"Old"}))
		Location.write_text("changed",encoding="utf8")
		self.assertEqual(self.flow("stage",Fields=dict(base="HEAD",branch="test/use"))["status"],"blocked")

	def test_local_only_is_respected_on_discovery_export_and_review(self):
		Public = research_check.delivery
		File = self.folder/"verification.md"
		File.write_text("private",encoding="utf8")
		Public.protect(self.root,[File.relative_to(self.root).as_posix()])
		self.assertEqual(self.manuscript("无源码").returncode,0)
		self.assertNotIn("verification",records.evidence(self.root,records.catalog(self.root),"Root")["Root"])
		Public.protect(self.root,["research/results/Root/proof.md"])
		with self.assertRaisesRegex(ValueError,"本机"):
			review.prepare(self.root,["Root"])

	def test_ordinary_build_file_does_not_select_a_seal_directory(self):
		(self.folder/"LEAN.json").write_text("{}",encoding="utf8")
		(self.folder/"README.md").write_text("private notes",encoding="utf8")
		self.assertEqual(self.manuscript("无源码",Extra=[dict(role="build",path="research/results/Root/LEAN.json")]).returncode,0)
		Pack = self.base/"packet.zip"
		self.assertEqual(self.flow("pack",Output=Pack)["status"],"saved")
		with ZipFile(Pack) as Bundle:
			self.assertFalse(any(N.endswith("README.md") for N in Bundle.namelist()))
		self.assertEqual(self.flow("receive",Root=self.dest,Source=Pack)["status"],"preview")

	def test_wrong_source_role_is_not_a_no_source_submission(self):
		(self.folder/"Draft.lean").write_text("-- draft",encoding="utf8")
		Bound = self.manuscript("无源码",Extra=[dict(role="source",path="research/results/Root/Draft.lean")])
		self.assertNotEqual(Bound.returncode,0)
		self.assertIn("lean 角色",Bound.stderr.decode("utf8"))

	def test_build_does_not_grant_a_seal(self):
		self.assertEqual(self.manuscript("编译通过",True).returncode,0)
		Row = records.checked_rows(self.root,records.catalog(self.root),"Root")[0]
		self.assertFalse(proof_delivery.sealed(Row))
		self.assertTrue(verification_note.recorded(Row))
		(self.folder/"Proof.lean").write_text("-- later change\n",encoding="utf8")
		Check = records.evidence(self.root,records.catalog(self.root),"Root")["Root"]
		self.assertEqual(Check["code"],"stale")
		self.assertTrue(any("Proof.lean" in S for S in Check["issues"]))
		self.assertNotIn("verification",self.flow("assets")["items"][0])
		self.assertEqual(self.flow("pack",Output=self.base/"copy.zip")["status"],"blocked")


if __name__=="__main__":
	unittest.main()
