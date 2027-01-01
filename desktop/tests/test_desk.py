"""All edits occur in isolated repositories, never in the caller's data."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

DESK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DESK / "core"), str(DESK.parent / "plugins/math-research-workflow/scripts")]
import desk


class DeskTests(unittest.TestCase):
	def setUp(self):
		Tmp = tempfile.TemporaryDirectory()
		self.addCleanup(Tmp.cleanup)
		self.Base = Path(Tmp.name).resolve()
		self.Root = self.Base / "新课题 A"
		self.Root.mkdir()

	def run_op(self, Op, **Args):
		return desk.dispatch(dict(root=str(self.Root),op=Op,**Args),self.Base)

	def test_directory_is_complete_but_not_a_source_of_verdicts(self):
		shutil.copytree(DESK/"example",self.Root,dirs_exist_ok=True)
		(self.Root/"独立稿.md").write_text("稿件", encoding="utf8")
		with patch.object(desk.library,"inventory",side_effect=AssertionError("full walk on startup")):
			Quick = self.run_op("snapshot",summary=True,survey=True)
		Full = self.run_op("snapshot",survey=True)
		self.assertEqual(Quick["claims"],Full["claims"])
		self.assertEqual(Quick["survey"],Full["survey"])
		with patch.object(desk.claims.results,"resolve",side_effect=AssertionError("recomputed proofs")):
			Catalogue = self.run_op("catalogue")
		self.assertEqual(Catalogue["files"],Full["files"])
		self.assertIn("独立稿.md",[F["path"] for F in Catalogue["files"]])
		self.assertNotIn("claims",Catalogue)
		(self.Root/"独立稿.md").unlink()
		self.assertNotIn("独立稿.md",[F["path"] for F in self.run_op("catalogue")["files"]])

	def test_indexing_changed_files_matches_literal_chinese_and_ascii(self):
		for I in range(16):
			(self.Root/f"稿{I}.md").write_text("Fourier 谱隙",encoding="utf8")
		(self.Root/"bad.txt").write_bytes(b"\x80")
		P = self.run_op("search",query="谱隙")
		self.assertEqual(len(P["results"]),16)
		self.assertTrue(P["partial"])
		(self.Root/"bad.txt").write_text("other",encoding="utf8")
		(self.Root/"稿1.md").write_text("changed",encoding="utf8")
		(self.Root/"稿2.md").unlink()
		P = self.run_op("search",query="FOURIER")
		self.assertFalse(P["partial"])
		self.assertEqual(len(P["results"]),14)
		self.assertFalse(self.run_op("search",query="%' OR 1=1 --")["results"])

	def test_survey_updates_without_writing_or_promoting(self):
		import research_notes
		shutil.copytree(DESK/"example",self.Root,dirs_exist_ok=True)
		research_notes.apply(self.Root,dict(sync="*"))
		File = self.Root/"state/research.json"
		Before = File.read_bytes()
		Snap = self.run_op("snapshot",summary=True,survey=True)
		self.assertFalse(Snap["warnings"])
		self.assertEqual(Snap["research"]["frontier"],["Q2"])
		self.assertEqual(Snap["research"]["revisit"],[])
		self.assertEqual(Snap["lean"]["debt"][0]["uses"],1)
		Old = Snap["survey"]["history"][0]["key"]
		self.assertEqual(self.run_op("survey-history",key=Old)["sections"],Snap["survey"]["sections"])
		with self.assertRaises(ValueError):
			self.run_op("survey-history",key="../state/claims")
		(self.Root/"proofs/modes.md").write_text("changed")
		New = self.run_op("snapshot",summary=True)
		self.assertEqual(len(New["research"]["revisit"]),2)
		self.assertNotIn("survey",New)
		self.assertEqual(File.read_bytes(),Before)
		self.assertFalse(any(R["check"]["code"]=="strict" for R in New["claims"]))
		A,B = New["research"]["revisit"]
		research_notes.apply(self.Root,dict(sync=[A]))
		self.assertEqual(self.run_op("snapshot",summary=True)["research"]["revisit"],[B])

	def test_only_explicit_http_sources(self):
		with patch("os.startfile",create=True) as Open:
			for Url in ("file:///tmp/input","https://a@b","http://missing\n","https://"):
				with self.assertRaises(ValueError):
					self.run_op("source-url",url=Url)
			Open.assert_not_called()
			self.run_op("source-url",url="https://example.org/paper")
			Open.assert_called_once_with("https://example.org/paper")

	def start(self):
		return self.run_op("init",title="环的谱隙",question="存在一致正下界吗?")

	def test_overview_precedes_selection_and_survives_refresh(self):
		Intro = self.run_op("init",title="图",question="是否有 $c>0$?",background="每个图连通.")["intro"]
		self.assertEqual(Intro,dict(goal="是否有 $c>0$?",background="每个图连通.",path="state/overview.md"))
		self.assertEqual(self.run_op("snapshot",summary=True)["intro"],Intro)
		File = self.Root/"state/overview.md"
		File.write_text("## Research goal\n\nFor all $n$?\n\n## Background\n\n$$x^2$$\n\n## Tasks\n\nprivate",encoding="utf-8")
		Next = self.run_op("snapshot",summary=True)["intro"]
		self.assertEqual((Next["goal"],Next["background"]),("For all $n$?","$$x^2$$"))
		File.unlink()
		self.assertEqual(self.run_op("snapshot")["intro"]["goal"],Intro["goal"])
		(self.Root/"README.md").write_text("# Title\n## 研究目标\n\n新目标\n## 背景资料\n\n跳过",encoding="utf-8")
		self.assertEqual(self.run_op("snapshot")["intro"],dict(path="README.md",goal="新目标"))

	def test_overview_focus_and_computation_purpose(self):
		Page = self.Root/"state/overview.md"
		Page.parent.mkdir()
		Body = "<!-- focus: T -->\n## 研究目标\n目标\n## 数学背景\n背景\n## 研究进展\n试验摘记"
		Page.write_text(Body,encoding="utf-8")
		Doc = self.Root/"count.md"
		Doc.write_text("计数证明",encoding="utf-8")
		Why = "用变号定位根, 不给根编号."
		self.run_op("register",id="T",kind="lemma",title="两端异号",text="存在根",purpose=Why,
			base="",needs=[],files=[dict(role="proof",path="count.md",stamp=str(Doc.stat().st_mtime_ns))])
		Data = self.run_op("snapshot")
		self.assertEqual(Data["intro"]["focus"],"T")
		self.assertEqual(Data["intro"]["background"],"背景")
		Row = Data["claims"][0]
		self.assertEqual(Row["purpose"],Why)
		self.assertEqual(Row["check"]["code"],"none")
		Out = self.Base/"print.zip"
		self.run_op("export",id="T",selection=[Row],output=str(Out))
		with zipfile.ZipFile(Out) as Z:
			self.assertIn(Why,Z.read("README.md").decode())
		Page.write_text(Body.replace("focus: T","focus: missing"),encoding="utf-8")
		self.assertNotIn("focus",self.run_op("snapshot",summary=True)["intro"])

	def test_start_read_and_annotation_conflict(self):
		Snap = self.start()
		self.assertTrue(Snap["git"])
		self.assertIn("一致正下界",next(C["text"] for C in Snap["claims"] if C["id"]=="Q1"))
		with self.assertRaises(ValueError):
			self.start()
		Page = self.run_op("read",path="README.md")
		Note = self.run_op("annotate",path="README.md",stamp=Page["stamp"],text="查原题")
		self.assertIn("查原题",self.run_op("read",path=Note)["text"])
		self.assertEqual(Page,self.run_op("read",path="README.md"))
		(self.Root / "README.md").write_text("edited",encoding="utf-8")
		with self.assertRaises(ValueError):
			self.run_op("annotate",path="README.md",stamp="0",text="过时批注")

	def test_reading_export_keeps_original_manifest_and_materials(self):
		(self.Root/"state").mkdir()
		Source = "# R1 · 线性无关\n证明."
		(self.Root/"proof.md").write_text(Source,encoding="utf-8")
		Rows = [dict(id="R1",title="R1 · 线性无关",gap="仅在有限维",files=[dict(role="proof",path="proof.md")]),
			dict(id="T1",title="基的存在",needs=["R1"],files=[])]
		(self.Root/"state/claims.json").write_text(
			json.dumps(dict(schema="mathdesk/claims-v1",claims=Rows)),encoding="utf-8")
		Snap = self.run_op("snapshot")
		self.assertEqual(Snap["reading"]["R1"]["title"],"线性无关")
		self.assertIn("《线性无关》仅在有限维",Snap["reading"]["T1"]["alerts"])
		Dest = self.run_op("export",id="T1",selection=Snap["claims"],output=str(self.Base/"reading.zip"))
		with zipfile.ZipFile(Dest) as Z:
			Doc = Z.read("README.md").decode()
			self.assertTrue(Doc.startswith("# 基的存在\n"))
			self.assertIn("直接前提: 线性无关",Doc)
			self.assertIn("## 线性无关",Doc)
			self.assertNotIn("## R1",Doc)
			self.assertEqual(json.loads(Z.read("claims.json")),Snap["claims"])
			self.assertEqual(Z.read("materials/proof.md").decode().splitlines(),Source.splitlines())

	def test_prompt_files_stay_out_of_reader_search(self):
		for Name in ["AGENTS.md","research_hints.md","research-hints.zh.md","SKILL.md"]:
			(self.Root/Name).write_text("操作提示专用词",encoding="utf-8")
		self.assertEqual(self.run_op("search",query="操作提示专用词")["results"],[])
		self.assertEqual(self.run_op("read",path="AGENTS.md")["text"],"操作提示专用词")

	def test_legacy_and_search(self):
		File = self.Root / "README.md"
		File.write_text("旧工程\n唯一检索词",encoding="utf-8")
		self.assertFalse(self.run_op("snapshot")["git"])
		self.assertEqual(self.run_op("search",query="唯一检索词")["results"][0]["line"],2)
		File.write_text("另一段",encoding="utf-8")
		self.assertFalse(self.run_op("search",query="唯一检索词")["results"])
		File.unlink()
		self.assertFalse(self.run_op("search",query="另一段")["results"])
		self.assertFalse(list(self.Root.iterdir()))

	def test_registered_evidence_first_without_pruning_the_directory(self):
		(self.Root/"state").mkdir()
		Deep = "research/artifacts/project/lean/Main.lean"
		Names = ["vendor/read.md","build/temp.md",Deep]
		for Name in Names:
			Item = self.Root / Name
			Item.parent.mkdir(parents=True)
			Item.write_text("unique_evidence",encoding="utf-8")
		(self.Root/"vendor/.git").mkdir()
		(self.Root/"early.md").write_text("earlier")
		Row = dict(id="L",title="证据",files=[dict(path=N,role="note") for N in Names])
		(self.Root/"state/claims.json").write_text(
			json.dumps(dict(schema="mathdesk/claims-v1",claims=[Row])),encoding="utf-8")
		Snap = self.run_op("snapshot")
		self.assertEqual([F["path"] for F in Snap["files"]],["state/claims.json",Deep,"early.md"])
		self.assertTrue(Snap["files"][1]["hidden"])
		Matches = self.run_op("search",query="unique_evidence")
		self.assertFalse(Matches["partial"])
		self.assertEqual(Matches["results"],[])  # Listed for audits; excluded from reading search.

	def test_catalog_keeps_all_folders_text_and_attachments(self):
		# Simulate both former ceilings with real directory entries reused through scandir.
		Source = self.Root/"material"
		Source.mkdir()
		for I in range(6):
			(Source/f"{I}.md").write_text("content",encoding="utf-8")
		with os.scandir(Source) as Stream:
			Children = list(Stream)
		from types import SimpleNamespace
		from contextlib import nullcontext
		Folders = [SimpleNamespace(name=str(N),path=str(N),stat=lambda **kw:Source.stat()) for N in range(601)]
		with patch.object(desk.library.os,"scandir",side_effect=lambda p:nullcontext(Folders if p==str(self.Root) else Children)):
			Files,Errors = desk.library.inventory(self.Root)
		self.assertFalse(Errors)
		self.assertEqual(len(Files),3606)
		self.assertIn("600/5.md",Files)
		(self.Root/"paper.pdf").write_bytes(b"%PDF-")
		(self.Root/"AGENTS.md.before.txt").write_text("do not show")
		(self.Root/"material"/"x.txt").write_text("实验报告",encoding="utf-16")
		Snap = self.run_op("snapshot")
		Docs = {F["path"]:F for F in Snap["files"]}
		self.assertTrue(Docs["paper.pdf"]["external"])
		self.assertNotIn("AGENTS.md.before.txt",Docs)
		self.assertEqual(self.run_op("read",path="material/x.txt")["text"],"实验报告")
		with self.assertRaises(ValueError):
			self.run_op("reveal",path="../paper.pdf")
		with patch.object(subprocess,"Popen") as Shell,patch.object(os,"environ",dict(os.environ,WINDIR=str(self.Base))):
			self.run_op("reveal",path="paper.pdf")
			self.assertEqual(Shell.call_args.args[0][1:],["/select,",str(self.Root/"paper.pdf")])

	def test_automatic_reading_during_research(self):
		self.start()
		import math_harness
		import research_state
		Note = dict(id="survey1",base=0,kind="survey",topic="查证",finding="离散情形",next="查极限")
		Item = dict(path="literature/survey.md",title="有限区间",group="文献",usage="只比较端点.")
		Links = self.Root/"state/materials.json"
		Ticket = Note|dict(materials=[Item|dict(claims=["Q1"])])
		Write = research_state.atomic_write
		def interrupt(Pathname,*Args):
			if(Pathname.parent.name=="handoffs"):
				raise OSError("interrupted")
			Write(Pathname,*Args)
		with patch.object(research_state,"atomic_write",side_effect=interrupt),self.assertRaises(OSError):
			math_harness.record(self.Root,Ticket)
		self.assertEqual(math_harness.record(self.Root,Ticket)["revision"],1)
		self.assertEqual(len(json.loads(Links.read_bytes())["items"]),1)
		Snap = self.run_op("snapshot")
		self.assertFalse(Snap["warnings"])
		self.assertEqual(next(F for F in Snap["files"] if F["path"]==Item["path"])["related"]["claims"],["Q1"])
		Claims = self.Root/"state/claims.json"
		(self.Root/"proof.md").write_text("Proof.")
		Row = dict(id="T1",title="界",text="对任意 n, n² ≥ 0.",kind="lemma",needs=[],
			files=[dict(role="proof",path="proof.md",locator="L1")],materials=[dict(path=Item["path"])])
		def save():
			Claims.write_bytes(research_state.json_bytes(dict(schema="mathdesk/claims-v1",
				claims=[dict(id="Q1",kind="question",title="题目",text="界?"),Row])))
		Action = [sys.executable,"-B","-X","utf8",str(DESK.parent/"plugins/math-research-workflow/scripts/result_record.py"),
			str(self.Root),"--bind","T1"]
		Row["materials"].append(Item|dict(path="missing.md"))
		save()
		Old = Claims.read_bytes(),Links.read_bytes()
		self.assertNotEqual(subprocess.run(Action,capture_output=True).returncode,0)
		self.assertEqual(Old,(Claims.read_bytes(),Links.read_bytes()))
		Row["materials"].pop()
		save()
		subprocess.run(Action,check=True,capture_output=True)
		Declared = json.loads(Claims.read_bytes())["claims"][1]
		self.assertNotIn("materials",Declared)
		self.assertIn("binding",Declared)
		Full = self.run_op("snapshot")
		self.assertFalse(Full["warnings"])
		self.assertEqual(next(F for F in Full["files"] if F["path"]==Item["path"])["related"]["claims"],["Q1","T1"])
		Result = next(R for R in Full["claims"] if R["id"]=="T1")
		self.assertEqual(Result["closure"],["T1"])
		self.assertEqual(Result["check"]["code"],"none")
		Pathname = self.run_op("export",id="T1",selection=[Result],output=str(self.Base/"test.zip"))
		with zipfile.ZipFile(Pathname) as Bundle:
			self.assertEqual([P for P in Bundle.namelist() if P.startswith("materials/")],["materials/proof.md"])

	def test_reading_links_are_not_evidence(self):
		Snap = self.start()
		(self.Root/"paper.pdf").write_bytes(b"%PDF-")
		Row = dict(path="paper.pdf",group="文献",claims=["Q1"],title="一份讲义",usage="条件比较")
		Items = [Row,Row,Row|dict(path="../paper.pdf"),Row|dict(path="README.md",group="证明"),
			Row|dict(path="README.md",claims=["absent"]),Row|dict(path="AGENTS.md")]
		(self.Root/"state/materials.json").write_text(json.dumps(dict(schema="mathdesk/materials-v1",items=Items)),encoding="utf-8")
		Full = self.run_op("snapshot")
		self.assertEqual(Snap["claims"],Full["claims"])
		self.assertIn("5 条延伸阅读",Full["warnings"][0])
		self.assertEqual([F["path"] for F in Full["files"] if F.get("related")],["paper.pdf"])
		self.assertEqual(self.run_op("snapshot",summary=True)["claims"],Snap["claims"])

	def test_inventory_reports_the_actual_unreadable_folder(self):
		with patch.object(desk.library.os,"scandir",side_effect=PermissionError("access refused")):
			Snap = self.run_op("snapshot")
		self.assertIn("access refused",Snap["inventoryErrors"][0])
		self.assertIn("access refused",Snap["warnings"][0])

	def test_roles_override_folders_and_shared_papers_keep_all_roles(self):
		for Folder in ["state","notes","reports"]:
			(self.Root/Folder).mkdir()
		(self.Root/"notes/paper.md").write_text("manuscript")
		(self.Root/"reports/check.md").write_text("independent report")
		Items = [dict(id="T",title="T",kind="result",files=[dict(path="notes/paper.md",role="proof"),
			dict(path="reports/check.md",role="review")]),
			dict(id="L",title="L",kind="lemma",files=[dict(path="notes/paper.md",role="source")])]
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=Items)))
		Snap = self.run_op("snapshot")
		Docs = {F["path"]:F for F in Snap["files"]}
		self.assertEqual(Docs["notes/paper.md"]["groups"],["证明","文献"])
		self.assertEqual(Docs["reports/check.md"]["group"],"复核")
		self.assertEqual(self.run_op("search",query="independent report")["results"][0]["path"],"reports/check.md")

	def test_search_full_text_and_page_boundary_with_claims(self):
		(self.Root/"state").mkdir()
		(self.Root/"state/claims.json").write_text(json.dumps(dict(schema="mathdesk/claims-v1",
			claims=[dict(id="T",title="needle",files=[])])))
		for I in range(51):
			(self.Root/f"f{I}.txt").write_text("x"*70000+"\nneedle")
		Page = self.run_op("search",query="needle")
		self.assertTrue(Page["more"])
		self.assertFalse(Page["partial"])
		Second = self.run_op("search",query="needle",offset=50)
		self.assertFalse(Second["more"])
		Hits = Page["results"]+Second["results"]
		self.assertEqual(Hits[0]["path"],"@T")
		self.assertEqual(len(set(H["path"] for H in Hits)),52)
		self.assertTrue(all(H["line"]==2 and H["offset"]==64000 for H in Hits[1:]))

	def test_reader_isolates_a_bad_module_but_never_relaxes_writes(self):
		Folder = self.Root/"research/results"
		for Key in ("Good","New","Child"):
			Item = Folder/Key
			Item.mkdir(parents=True)
			(Item/"proof.md").write_text(Key,encoding="utf8")
			(Item/"claim.json").write_text(json.dumps(dict(id=Key,kind="lemma",title=Key,text="x = x",
				files=[dict(path=f"research/results/{Key}/proof.md",role="proof")],
				needs=["New"] if Key=="Child" else [])))
		(self.Root/"research/modules.json").write_text('{"schema":"mathdesk/modules-v1"}')
		Broken = Folder/"New/claim.json"
		Old = Broken.read_bytes()
		for Raw in (b'{"schema":"mathdesk/claims-v1","claims":[]}',b'{',b'{"id":"New"}',b'{"id":"Other"}'):
			Broken.write_bytes(Raw)
			D = self.run_op("snapshot",summary=True,survey=True)
			self.assertIn("New/claim.json",D["warnings"][0])
			Rows = {r["id"]:r for r in D["claims"]}
			self.assertEqual(set(Rows),{"Good","Child"})
			self.assertEqual(Rows["Child"]["check"]["code"],"stale")
			self.assertIn("@Good",[r["path"] for r in self.run_op("search",query="Good")["results"]])
			with self.assertRaises((ValueError,KeyError)):
				desk.claims.explicit(self.Root)
			self.assertEqual(Broken.read_bytes(),Raw)
		Broken.write_bytes(Old)
		self.assertEqual(len(self.run_op("snapshot")["claims"]),3)

	def test_recovery_keeps_source_holds_and_unrelated_entries_in_a_mixed_project(self):
		self.start()
		Files = []
		for Name,Role,Body in (("proof.md","proof","Proof"),("verification.md","note",
			"Verification status: author\nScope: test\nLean build: none")):
			Item = self.Root/Name
			Item.write_text(Body)
			Files.append(dict(role=Role,path=Name,stamp=str(Item.stat().st_mtime_ns),locator="L1" if Role=="proof" else "全文"))
		self.run_op("register",id="Good",title="title",text="x=x",kind="lemma",needs=[],files=Files,module=True,base="",
			links=[dict(type="question",id="Q1")])
		Broken = self.Root/"research/results/Bad/claim.json"
		Broken.parent.mkdir()
		Broken.write_text("{")
		Central = self.Root/"state/claims.json"
		Central.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[
			dict(id="Older",title="related",kind="note",files=[],links=[dict(id="Bad",type="related")])])))
		self.assertIn("Good",[x["id"] for x in self.run_op("snapshot")["claims"]])
		Ref = dict(status="disputed",claims=["Good"],depends=["Good"],title="book",impact="recheck",url="https://example.org")
		Broken.write_bytes(json.dumps(dict(id="Bad",research=dict(sources={"book":Ref}))).encode())
		Data = self.run_op("snapshot",summary=True)
		Row = next(x for x in Data["claims"] if x["id"]=="Good")
		self.assertEqual(Row["check"]["code"],"stale",Row)
		self.assertIn("争议",str(Row["issues"]))

	def test_duplicate_module_id_is_rejected_before_creating_its_note(self):
		self.start()
		P = self.Root/"research/results/Maße/claim.json"
		P.parent.mkdir(parents=True)
		(self.Root/"research/modules.json").write_bytes(b'{"schema":"mathdesk/modules-v1"}')
		P.write_bytes(json.dumps(dict(id="Maße",kind="question",title="Old",text="Why?",files=[])).encode())
		New = self.Root/"research/results/Masse/proof.md"
		New.parent.mkdir()
		New.write_bytes(b"Proof")
		Proof = dict(role="proof",path="research/results/Masse/proof.md",stamp=str(New.stat().st_mtime_ns))
		with self.assertRaisesRegex(ValueError,"编号已存在"):
			self.run_op("register",module=True,id="Masse",kind="result",title="New",text="Claim",needs=[],files=[Proof],base="",
				write_note=dict(status="self",scope="paper",build="none"))
		self.assertEqual(list(New.parent.iterdir()),[New])

	def test_new_note_uses_the_authors_choice_without_implying_a_review(self):
		self.start()
		Files = []
		for Role,Name in (("proof","proof.md"),("lean","Proof.lean")):
			P = self.Root/Name
			P.write_bytes(b"Example")
			Files.append(dict(role=Role,path=Name,stamp=str(P.stat().st_mtime_ns),locator="L1"))
		Args = dict(id="L",kind="result",title="Bound",text="Conditional bound",needs=[],files=Files,base="")
		Note = dict(status="Author check",scope="Arithmetic only",build="none")
		with self.assertRaisesRegex(ValueError,"已附"):
			self.run_op("register",write_note=Note,**Args)
		File = self.Root/"verification.md"
		self.assertFalse(File.exists())
		Note.update(build="partial",details="Step one only.")
		self.run_op("register",write_note=Note,**Args)
		Row = self.run_op("snapshot")["claims"][0]
		self.assertEqual(Row["check"]["verification"]["build"],"partial")
		self.assertEqual(Row["check"]["tier"],"unreviewed")
		self.assertIn("Step one only.",File.read_text(encoding="utf8"))

	def test_private_checkpoint_does_not_publish_or_overwrite_a_note(self):
		self.start()
		P = self.Root/"proof.md"
		P.write_bytes(b"# Proof\n$x  \n")
		Proof = dict(path="proof.md",role="proof",stamp=str(P.stat().st_mtime_ns),locator="L1")
		Args = dict(id="A",kind="result",title="Claim",text="For all x",needs=[],files=[Proof],base="",
			write_note=dict(status="self",scope="paper",build="none"))
		Preview = self.run_op("register",preview=True,**Args)
		self.assertEqual({i["line"] for i in Preview["advice"]},{2})
		self.assertNotIn("draft",Preview)
		Saved = self.run_op("register",draft=True,**Args)
		self.assertTrue((self.Root/Saved["draft"]).is_file())
		self.assertFalse((self.Root/"verification.md").exists())
		self.assertFalse((self.Root/"state/claims.json").exists())
		Args["text"] = "For positive x"
		self.assertEqual(self.run_op("register",**Args),"A")
		self.assertEqual(json.loads((self.Root/Saved["draft"]).read_bytes())["text"],"For all x")

	def test_previews_in_a_central_project_keep_the_question_and_table_version(self):
		self.start()
		def attach(Name, Role, Body):
			P = self.Root/Name
			P.write_bytes(Body)
			return dict(role=Role,path=Name,stamp=str(P.stat().st_mtime_ns),locator="L1")
		(self.Root/"question.md").write_bytes(b"Every order")
		Records = self.Root/"state/claims.json"
		Records.parent.mkdir(exist_ok=True)
		Records.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[
			dict(id="Q",kind="question",title="Orders",text="All orders",needs=[],
				files=[dict(role="note",path="question.md",locator="L1")])])),encoding="utf8")
		Proof = attach("proof.md","proof",b"# Proof\nSee [table](rows.tsv).\n")
		Args = dict(id="R",kind="result",title="First row",text="Every row",needs=[],files=[Proof],
			base=str((self.Root/"state/claims.json").stat().st_mtime_ns),links=[dict(type="question",id="Q")],
			write_note=dict(status="Self",scope="Rows",build="none"))
		Data = attach("rows.tsv","data",b"1\t2\n")
		Preview = self.run_op("register",preview=True,**Args)
		self.assertEqual(Preview["advice"][0]["target"],"rows.tsv")
		with self.assertRaisesRegex(ValueError,"rows.tsv"):
			self.run_op("register",basis=Preview["basis"],**Args)
		Args["files"].append(Data)
		Clean = self.run_op("register",draft=True,**Args)
		Pathname = self.Root/"question.md"
		Pathname.write_bytes(b"First order")
		with self.assertRaisesRegex(ValueError,"题面"):
			self.run_op("register",basis=Clean["basis"],**Args)
		Args["title"] = "Revised title"
		Automatic = self.run_op("register",preview=True,**Args)
		with self.assertRaisesRegex(ValueError,"题面"):
			self.run_op("register",basis=Automatic["basis"],**Args)
		self.assertFalse((self.Root/"verification.md").exists())
		Pathname.write_bytes(b"Every order")
		Table = self.Root/"rows.tsv"
		Table.write_bytes(b"1\t3\n")
		os.utime(Table,ns=(int(Data["stamp"]),int(Data["stamp"])))
		with self.assertRaisesRegex(ValueError,"rows.tsv"):
			self.run_op("register",basis=Clean["basis"],**Args)
		Automatic = self.run_op("register",preview=True,**Args)
		with self.assertRaisesRegex(ValueError,"rows.tsv"):
			self.run_op("register",basis=Automatic["basis"],**Args)
		Table.write_bytes(b"1\t2\n")
		Data["stamp"] = str(Table.stat().st_mtime_ns)
		self.assertEqual(self.run_op("register",basis=Clean["basis"],**Args),"R")
		self.assertNotIn("draft_basis",(self.Root/"state/claims.json").read_text(encoding="utf8"))

	def test_register_route_without_note_cannot_introduce_a_cycle(self):
		self.start()
		Proof = self.Root/"proof.md"
		Proof.write_bytes(b"# Conditional\n")
		Records = self.Root/"state/claims.json"
		Records.parent.mkdir(exist_ok=True)
		Records.write_text(json.dumps(dict(schema="mathdesk/claims-v1",claims=[
			dict(id=K,title=K,kind="question",text=K) for K in ("Q","C")])),encoding="utf8")
		def add(Key, Goal, Condition):
			self.run_op("register",id=Key,title=Key,kind="result",text="Conditional",needs=[],
				base=str(Records.stat().st_mtime_ns),links=[dict(type="question",id=Goal)],conditions=[Condition],
				test="Try the smallest order.",files=[dict(role="proof",path="proof.md",locator="L1",stamp=str(Proof.stat().st_mtime_ns))])
		add("First","C","Q")
		Before = Records.read_bytes()
		with self.assertRaisesRegex(ValueError,"循环"):
			add("Second","Q","C")
		self.assertEqual(Records.read_bytes(),Before)

	def test_register_note_and_source(self):
		self.start()
		Files = []
		for Role,Name,Body in (("proof","proof.md","Proof"),("lean","Draft.lean","-- Draft"),
			("note","verification.md","核验状态：未独立审阅\n核验范围：仅示例\nLean 编译：未编译")):
			Item = self.Root/Name
			Item.write_text(Body,encoding="utf8")
			Files.append(dict(role=Role,path=Name,stamp=str(Item.stat().st_mtime_ns),locator="L1" if Role=="proof" else ""))
		for Key in ("dependencies","refutes"):
			with self.assertRaisesRegex(ValueError,Key):
				self.run_op("register",id="L",kind="result",title="标题",text="结论",needs=[],files=Files,base="",**{Key:["Q1"]})
			self.assertFalse((self.Root/"state/claims.json").exists())
		self.run_op("register",id="L",kind="result",title="标题",text="结论",needs=[],files=Files,base="")
		Row = self.run_op("snapshot")["claims"][0]
		self.assertEqual(Row["check"]["code"],"reported")
		self.assertEqual(Row["check"]["verification"]["build"],"unbuilt")
		self.assertEqual(Row["files"][-1]["locator"],"核验说明")
		import delivery_flow
		Pack = self.Base/"result.zip"
		Batch = delivery_flow.execute(self.Root,dict(schema=delivery_flow.SCHEMA,operation="pack",claims=["L"]),Output=Pack)
		self.assertEqual(Batch["status"],"saved",Batch)
		with zipfile.ZipFile(Pack) as Z:
			self.assertEqual(set(Z.namelist()),{"manifest.json","files/proof.md","files/Draft.lean","files/verification.md"})

	def test_open_route_is_not_a_verification_note(self):
		self.start()
		Item = self.Root/"verification.md"
		Item.write_text("A route to explore",encoding="utf8")
		self.run_op("register",id="Q",kind="open",title="问题",text="假设能否去掉？",needs=[],base="",
			files=[dict(role="note",path=Item.name,stamp=str(Item.stat().st_mtime_ns))])
		self.assertEqual(self.run_op("snapshot")["claims"][0]["files"][0]["locator"],"")

	def test_bound_graph_and_zip(self):
		self.start()
		File = self.Root/"README.md"
		def add(Key, Needs, Name, Base):
			return self.run_op("register",id=Key,title="标题",kind="result",text="内容",needs=Needs,
				files=[dict(role="proof",path=Name,stamp=str((self.Root/Name).stat().st_mtime_ns))],base=Base)
		def base():
			return str((self.Root/"state/claims.json").stat().st_mtime_ns)
		add("L1",[],"README.md","")
		with self.assertRaises(ValueError):
			add("T1",["L1"],"research_map.md","")
		add("T1",["L1"],"research_map.md",base())
		add("C1",["T1"],"state/RESUME.md",base())
		add("X1",[],"AGENTS.md",base())
		Rows = self.run_op("snapshot")["claims"]
		self.assertEqual(Rows[2]["closure"],["C1","T1","L1"])
		self.assertFalse(Rows[2]["issues"])
		Out = self.Base/"draft.zip"
		self.run_op("export",id="C1",output=str(Out),selection=Rows[:3])
		with zipfile.ZipFile(Out) as Z:
			self.assertEqual(Z.read("materials/README.md"),File.read_bytes())
			self.assertNotIn("materials/AGENTS.md", Z.namelist())
		File.write_text("new revision")
		Dirty = self.run_op("snapshot")["claims"]
		self.assertTrue(Dirty[2]["issues"])
		self.assertFalse(Dirty[3]["issues"])
		with self.assertRaises(ValueError):
			self.run_op("export",id="C1",output=str(self.Base/"new.zip"),selection=Rows[:3])
		File.unlink()
		self.assertEqual(self.run_op("snapshot")["claims"][0]["files"][0]["state"],"unavailable")

	def test_legacy_routes_and_table_are_not_declarations(self):
		(self.Root/"notes").mkdir()
		(self.Root/"notes/a.md ver1").write_text("甲",encoding="utf-8")
		(self.Root/"notes/b.md").write_text("乙",encoding="utf-8")
		(self.Root/"research_map.md").write_text(
			'```mermaid\nS["起点"] --> R2["第二项"] --> R3["第三项"]\n'
			'R2 -. 提议 .-> Q1["原题"]\nR3 --> J["末项"]\n```\n'
			'|节点|证据|界限|\n|---|---|---|\n'
			'|R1–2,3|[甲](notes/a.md%20ver1) [越界](../other.md)|仅局部|\n'
			'|[J](notes/b.md)、[Q1](notes/a.md%20ver1)|同组|草稿|\n',encoding="utf-8")
		Data = self.run_op("snapshot")
		Rows = {C["id"]:C for C in Data["claims"]}
		self.assertEqual(Data["mode"],"legacy")
		self.assertEqual(Rows["J"]["closure"],["J","R3","R2","S"])
		self.assertFalse(Rows["Q1"]["needs"])
		self.assertIn("仅局部",Rows["R3"]["text"])
		self.assertEqual([F["path"] for F in Rows["R2"]["files"]],["notes/a.md ver1","research_map.md"])
		self.assertEqual(Rows["J"]["files"][0]["path"],"notes/b.md")
		self.assertFalse(Rows["J"]["issues"])
		self.assertEqual(self.run_op("read",path="notes/a.md ver1")["text"],"甲")
		with self.assertRaises(ValueError):
			self.run_op("read",path="notes/a.md ver1.exe")

	def test_numbered_problem_table(self):
		Page = self.Root / "problems/README.md"
		Page.parent.mkdir()
		Page.write_text("| 编号 | 入口 | 范围 |\n| --- | --- | --- |\n"
			"| B2 | [后继稿](../proofs/new.md) | [摘要](../README.md) [越界](../../outside.md) |\n",encoding="utf-8")
		Row = self.run_op("snapshot")["claims"][0]
		self.assertEqual(Row["id"],"B2")
		self.assertEqual([F["path"] for F in Row["files"]],["proofs/new.md","README.md","problems/README.md"])
		self.assertFalse(Row["needs"])
		self.assertIn("proofs/new.md",Row["issues"][0])

	def test_withdrawal_cycles_and_missing_review(self):
		shutil.copytree(DESK / "example",self.Root,dirs_exist_ok=True)
		File = self.Root/"state/claims.json"
		Data = json.loads(File.read_text(encoding="utf-8"))
		Data["claims"][1].update(kind="withdrawn",needs=["T1","missing"])
		Data["claims"][1]["files"].append(dict(role="review",path="review.md"))
		File.write_text(json.dumps(Data),encoding="utf-8")
		Rows = self.run_op("snapshot")["claims"]
		Issues = " ".join(Rows[2]["issues"])
		for Mark in ("已撤回","循环","missing","review.md"):
			self.assertIn(Mark,Issues)
		self.assertNotIn("已撤回"," ".join(Rows[3]["issues"]))

	def test_existing_handoff_and_export(self):
		File = self.Root/"paper.md"
		File.write_text("original")
		Note = dict(id="r-1",base=0,kind="handoff",topic="Q",finding="draft",next="check",evidence=["paper.md"])
		self.run_op("record",note=Note)
		self.assertEqual(self.run_op("record",note=Note)["status"],"replayed")
		Rows = self.run_op("snapshot")["claims"]
		self.assertEqual(Rows[0]["files"][0]["state"],"same")
		self.run_op("export",id="交接:r-1",output=str(self.Base/"x.zip"),selection=Rows)
		File.write_text("different")
		self.assertEqual(self.run_op("snapshot")["claims"][0]["files"][0]["state"],"changed")

	def test_root_confinement(self):
		for Name in ["../README.md",".git/config", "x/../../file.md", "x.exe", "C:/a.md", ".private.md", "CON.md"]:
			with self.assertRaises(ValueError):
				self.run_op("read",path=Name)
		with self.assertRaises(ValueError):
			self.run_op("export",id="nothing",output=str(self.Root/"x.zip"),selection=[])
		with self.assertRaises(ValueError):
			self.run_op("exec",cmd="cmd")

	def test_selected_git_versions(self):
		self.start()
		def git(*Args):
			return subprocess.check_output(["git","-C",str(self.Root),*Args],encoding="utf-8")
		git("config","user.name","Fixture")
		git("config","user.email","fixture@example.invalid")
		self.assertEqual(self.run_op("history")["commits"],[])
		Head = self.run_op("commit",paths=["README.md"],message="读者首页",base="")
		self.assertEqual(git("ls-files").splitlines(),["README.md"])
		(self.Root/"README.md").write_text("new note\n")
		self.assertIn("+new note",self.run_op("diff",revision=Head,path="README.md")["text"])
		git("add","AGENTS.md")
		with self.assertRaises(ValueError):
			self.run_op("commit",paths=["README.md"],message="conflict",base=Head)
		self.assertEqual(git("diff","--cached","--name-only").strip(),"AGENTS.md")
