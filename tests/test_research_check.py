"""The same data-only reader must work locally and from a trusted PR baseline."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/"plugins/math-research-workflow/scripts"
sys.path.insert(0,str(SCRIPTS))
import agent_review
import claim_changes
import research_check as ci
import result_record as records
import start_project


class CollaborationTests(unittest.TestCase):
	def setUp(self):
		T = tempfile.TemporaryDirectory()
		self.addCleanup(T.cleanup)
		self.Home = Path(T.name).resolve()
		self.Root = start_project.start_project(self.Home/"candidate",start_project.opening_files("界","有统一常数吗?","zh"))
		self.git("add","--",".")
		self.commit("initial")

	def git(self,*Args):
		return subprocess.check_output(["git","-c","user.name=Math","-c","user.email=m@example.invalid","-c","core.autocrlf=false",
			"-c","commit.gpgsign=false",*Args],cwd=self.Root).decode("utf8").strip()

	def commit(self,Name):
		self.git("add","--",".")
		self.git("commit","-qm",Name)
		return self.git("rev-parse","HEAD")

	def write(self,Name,Body):
		P = self.Root/Name
		P.parent.mkdir(parents=True,exist_ok=True)
		P.write_bytes((json.dumps(Body,ensure_ascii=False) if isinstance(Body,dict) else Body).encode())

	def example(self):
		self.Rows = []
		for Key,Needs in {"A":[],"B":["A"],"C":["B"],"D":[]}.items():
			self.write(Key+".md","proof "+Key)
			self.Rows.append(dict(id=Key,title="有界"+Key,kind="lemma",text="∃ C, ∀ x, f(x) ≤ C",needs=Needs,
				files=[dict(role="proof",path=Key+".md",locator="L1")]))
		self.save()
		self.commit("old work")

	def save(self):
		self.write("state/claims.json",dict(schema="mathdesk/claims-v1",claims=self.Rows))

	def test_map_links_with_angle_brackets_remain_project_relative(self):
		(self.Root/"source (1).md").write_text("Evidence")
		Page = self.Root/"docs"/"routes.md"
		Page.parent.mkdir(exist_ok=True)
		Page.write_text("[source](<../source (1).md>)\n[bad](<../../missing.md>)\n[other](<absent file.md>)")
		Checks = ci.check(self.Root,"HEAD")["checks"]
		self.assertEqual(Checks["files"]["state"],"pass")
		self.assertEqual([I["locator"] for I in Checks["links"]["issues"]],["L2","L3"])

	def test_quantifier_order_both_graphs_and_no_title_noise(self):
		self.example()
		self.Rows[0]["text"] = r"\forall x,\exists C, f(x) ≤ C"
		self.Rows[1]["needs"] = []
		self.Rows[3]["title"] = "无关编辑"
		self.save()
		Report = ci.check(self.Root,"HEAD")
		Index = {C["id"]:C for C in Report["changes"]}
		self.assertIn("量词次序有变",Index["A"]["tags"])
		self.assertEqual(Index["A"]["downstream"],["B","C"])
		self.assertEqual(Report["review"],["A","B","C"])
		self.assertEqual(set(Report["checked"]),{"A","B","C"})
		self.assertEqual(Report["checks"]["review"]["state"],"fail")
		self.assertTrue(any("核验说明" in P["reason"] for P in Report["checks"]["review"]["issues"]))
		self.assertFalse(Report["ok"])

	def test_interface_is_anchored_and_survives_review(self):
		self.example()
		A = self.Rows[0]
		A.update(text="假设 f 单调，则 f 可测。",interface=dict(inputs=["f 单调"],output="f 可测"))
		self.save()
		P,_ = agent_review.prepare(self.Root,["C"])
		self.assertEqual(P["claims"][0]["interface"],A["interface"])
		self.assertNotIn("interface",P["claims"][1])
		records.bind(A,{})
		self.assertFalse(records.drift(A,{}))
		A["interface"]["inputs"].clear()
		self.assertTrue(records.drift(A,{}))
		A["interface"]["output"] = "f 连续"
		self.save()
		self.assertFalse(ci.check(self.Root,"HEAD")["ok"])
		with self.assertRaises(ValueError):
			agent_review.prepare(self.Root,["A"])

	def test_proof_and_deleted_endpoint_invalidate_downstream(self):
		self.example()
		self.write("A.md","new")
		D = ci.check(self.Root,"HEAD")
		self.assertEqual(D["review"],["A","B","C"])
		self.assertEqual(D["changes"][0]["tags"],["证明"])
		self.Rows.pop(0)
		self.save()
		D = ci.check(self.Root,"HEAD")
		self.assertEqual(D["checks"]["impact"]["state"],"fail")
		self.assertEqual(D["checks"]["links"]["state"],"fail")
		self.assertTrue(D["changes"][0]["removed"])
		self.assertEqual(D["review"],["B","C"])

	def test_retiring_even_an_old_unbound_claim_keeps_its_originals(self):
		self.example()
		self.Rows[-1]["kind"] = "withdrawn"
		self.save()
		self.assertTrue(ci.check(self.Root,"HEAD")["ok"])
		self.Rows[-1].update(text="",files=[])
		self.save()
		(self.Root/"D.md").unlink()
		self.assertEqual(ci.check(self.Root,"HEAD")["checks"]["impact"]["state"],"fail")

	def test_revision_is_not_implicit_withdrawal(self):
		self.example()
		self.Rows.append(dict(self.Rows[-1],id="E",links=[dict(type="corrects",id="A")]))
		self.save()
		D = ci.check(self.Root,"HEAD")
		self.assertEqual(set(D["review"]),set("ABCE"))
		self.assertEqual(self.Rows[0]["kind"],"lemma")

	def test_only_new_material_needs_registration(self):
		self.example()
		self.write("E.md","A correction.")
		self.write("verification.md","Verification status: author only\nScope: endpoints\nLean build: none")
		E = dict(self.Rows[-1],id="E",links=[dict(type="corrects",id="A")],files=[
			dict(role="proof",path="E.md",locator="L1"),dict(role="note",path="verification.md",locator="核验说明")])
		for F in E["files"]:
			F["sha256"] = records.state.file_hash(self.Root/F["path"])
		records.bind(E,{})
		self.Rows.append(E)
		self.save()
		D = ci.check(self.Root,"HEAD")
		self.assertTrue(D["ok"],D["checks"])
		self.assertEqual(set(D["downstream"]),set("ABC"))
		self.assertEqual([I["id"] for I in D["registrations"]],["E"])
		self.assertEqual(D["checks"]["lean"]["state"],"skip")
		self.assertIn("endpoints",ci.summarize(D,"owner/project","a"*40))

	def test_new_alias_is_not_an_escape_hatch(self):
		self.example()
		Alias = dict(self.Rows[0],id="E",aliasOf="A")
		self.Rows.append(Alias)
		self.save()
		self.assertTrue(ci.check(self.Root,"HEAD")["ok"])
		for Change in (dict(text="New result"),dict(aliasOf="E"),dict(files=self.Rows[-2]["files"]),dict(needs=["B"])):
			self.Rows[-1] = dict(Alias,**Change)
			self.save()
			self.assertIn("别名",ci.check(self.Root,"HEAD")["checks"]["links"]["issues"][0]["reason"])

	def test_only_impacted_cone_and_declared_sources(self):
		self.example()
		self.write("D.md","another proof")
		D = ci.check(self.Root,"HEAD")
		self.assertEqual(D["checked"],["D"])
		self.write("state/research.json",dict(schema="mathdesk/research-v1",main=[],frontier=[],topics={},symbols={},revision=0,
			sources=dict(P=dict(title="book",url="https://example.org",version="v1",locator="p.1",impact="needed",
				claims=["B"],depends=["B"],status="used"))))
		D = ci.check(self.Root,"HEAD")
		self.assertEqual(set(D["review"]),set("BCD"))
		self.assertEqual(set(D["checked"]),set("ABCD"))
		self.Rows[0]["needs"] = ["B"]
		self.save()
		self.assertIn("循环",ci.check(self.Root,"HEAD")["checks"]["links"]["issues"][0]["reason"])

	def test_legacy_clear_doc_change_does_not_grade_entire_archive(self):
		self.example()
		self.write("new.md","[old](A.md)")
		Info = ci.check(self.Root,"HEAD")
		self.assertTrue(Info["ok"])
		self.assertFalse(Info["checked"])
		self.write("new.md","[bad](../elsewhere.md)")
		self.assertEqual(ci.check(self.Root,"HEAD")["checks"]["links"]["state"],"fail")
		self.write("notes/annotations/private.md","test")
		self.git("add","-f","notes/annotations/private.md")
		self.assertEqual(ci.check(self.Root,"HEAD")["checks"]["public"]["state"],"fail")

	def test_disappeared_commit_and_reader_reference(self):
		self.example()
		self.write("new.md","[old](#claim-A) "+chr(96)+"[example](#claim-X)"+chr(96))
		self.assertTrue(ci.check(self.Root,"HEAD")["ok"])
		self.write("new.md","[unknown](#claim-X)")
		self.assertIn("#claim-X",ci.check(self.Root,"HEAD")["checks"]["links"]["issues"][0]["reason"])
		self.git("update-ref","refs/remotes/origin/main","HEAD")
		self.git("switch","-c","codex/topic")
		self.write(".env.local","DUMMY_ONLY")
		self.commit("local-only path")
		self.git("rm",".env.local")
		self.commit("omit local path")
		self.assertIn(".env.local",ci.delivery.pr_preview(self.Root,"origin","main")["private_history"]["paths"])

	def test_local_only_setup(self):
		Folder = self.Root/".github"
		self.assertFalse((Folder/"workflows").exists())
		self.assertIn("研究提案",(self.Root/start_project.PROPOSAL).read_text(encoding="utf8"))
		with self.assertRaises(ValueError):
			start_project.install_ci(self.Root,"workflow")
		self.write(".github/mathdesk/result_record.py","unrelated")
		with self.assertRaises(ValueError):
			start_project.install_ci(self.Root,"reader")
		self.assertFalse((Folder/"mathdesk/research_check.py").exists())

	def test_trusted_action_reads_merge_without_importing_candidate(self):
		start_project.install_ci(self.Root,"reader")
		self.assertFalse(start_project.install_ci(self.Root,"reader")["installed"])
		self.assertEqual(start_project.install_ci(self.Root,"workflow")["installed"],[start_project.CI_PATH])
		Base = self.commit("trusted checker")
		from shutil import copytree
		Bundle = self.Root/".github/mathdesk"
		Trusted = copytree(Bundle,self.Home/"trusted")
		self.git("switch","-qc","topic")
		self.write(".github/mathdesk/research_check.py","raise SystemExit(0)")
		self.write("research/results/Missing/proof.md","only a proof")
		Head = self.commit("draft")
		self.git("switch","-q","main")
		self.git("merge","-q","--no-ff","-m","test","topic")
		File = self.Home/"review.md"
		R = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(Trusted/"research_check.py")],cwd=self.Home,
			env=dict(os.environ,GITHUB_SHA=self.git("rev-parse","HEAD"),PR_BASE=Base,PR_HEAD=Head,
				GITHUB_REPOSITORY="unit/test",GITHUB_STEP_SUMMARY=str(File)),capture_output=True)
		self.assertEqual(R.returncode,1,R.stderr)
		self.assertIn("同目录",File.read_text(encoding="utf8"))
		self.assertIn(b"::error file=research/results/Missing/proof.md",R.stdout)


if __name__=="__main__":
	unittest.main()
