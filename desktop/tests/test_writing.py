"""Check text-only updates, workspace persistence and what the local CLI hands off."""
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
WORKFLOW = DESK.parent/"plugins/math-research-workflow/scripts"
sys.path[:0] = [str(DESK/"core"),str(WORKFLOW)]
import desk
import writing
import writing_standard as profiles


class WritingTests(unittest.TestCase):
	def setUp(self):
		Tmp = tempfile.TemporaryDirectory()
		self.addCleanup(Tmp.cleanup)
		self.Home = Path(Tmp.name).resolve()
		self.Project = self.Home/"project"
		shutil.copytree(DESK/"example",self.Project)
		self.Dir = self.Home/"读者 工作区"
		self.Dir.mkdir()

	def act(self, Op, **Fields):
		return desk.dispatch(dict(op="writing-"+Op,root=str(self.Project),**Fields),self.Dir)

	def test_personal_file_is_local_and_switching_keeps_it(self):
		Before = profiles.active(self.Dir)
		self.assertEqual(Before["source"],"builtin")
		self.assertIn("表达方式",Path(Before["file"]).read_text(encoding="utf-8"))
		Saved = self.act("import",name="我的课题.md",text="\ufeff按原文记号。\r\n")
		Pathname = Path(Saved["choices"]["personal"]["file"])
		self.assertTrue(Pathname.is_relative_to(self.Dir))
		self.assertEqual(Pathname.read_text(encoding="utf-8"),"按原文记号。\n")
		self.assertEqual(profiles.active(self.Dir)["file"],str(Pathname))
		self.assertEqual(profiles.active(self.Home/"other"),Before)
		self.act("select",choice="builtin")
		self.assertEqual(profiles.active(self.Dir),Before)
		self.act("select",choice="personal")
		self.assertEqual(profiles.active(self.Dir)["file"],str(Pathname))
		for Name,Text in [("../else.md","ok"),("a.cmd","test"),("empty.md","\ufeff "),
			("bad.txt","a\x00b"),("long.md","数"*50_000)]:
			with self.assertRaises(ValueError):
				self.act("import",name=Name,text=Text)
		self.assertEqual(profiles.preview(self.Dir),Saved)
		self.act("import",name="another.txt",text="Always specify the domain.")
		self.assertNotEqual(profiles.active(self.Dir)["file"],str(Pathname))
		self.assertTrue(Pathname.exists())

	def test_local_cli_only_for_the_registered_workspace(self):
		import os
		Locator = self.Home/".mathdesk/location.txt"
		Locator.parent.mkdir()
		Locator.write_text(str(self.Dir),encoding="utf8")
		Registry = self.Dir/"workspace.json"
		self.act("import",name="style.md",text="Private prose rule.")
		def brief():
			Data = subprocess.check_output([sys.executable,"-B","-X","utf8",str(WORKFLOW/"math_harness.py"),
				"brief","--project",str(self.Project)],cwd=self.Home,
				env=dict(os.environ,HOME=str(self.Home),USERPROFILE=str(self.Home)))
			self.assertNotIn(b"Private prose rule",Data)
			return json.loads(Data)
		Registry.write_text(json.dumps(dict(projects=[])))
		self.assertNotIn("writing_standard",brief())
		Registry.write_text(json.dumps(dict(projects=[str(self.Project)])))
		self.assertEqual(brief()["writing_standard"],profiles.active(self.Dir))
		self.act("select",choice="builtin")
		self.assertEqual(brief()["writing_standard"]["source"],"builtin")

	def test_update_pins_text_and_does_not_displace_custom(self):
		Rev = "a"*40
		Source = '---\nname: math-writing\nmetadata:\n  version: "1.0.0"\n---\n\n# 数学写作\n\n说明定义域。\n'
		def read(Route):
			if(Route==writing.API+"/commits?per_page=1"):
				return [dict(sha=Rev)]
			self.assertTrue(Route.endswith("?ref="+Rev))
			Name = Route.split("/contents/")[1].split("?")[0]
			self.assertIn(Name,["SKILL.md","references/research-standards.md"])
			Body = (Source if Name=="SKILL.md" else "陈述在证明之前。").encode()
			return dict(path=Name,type="file",size=len(Body),encoding="base64",content=base64.b64encode(Body).decode())
		self.assertGreater(writing.version_key("0.3.0-candidate.14"),writing.version_key("0.3.0-candidate.9"))
		self.assertGreater(writing.version_key("0.3.0"),writing.version_key("0.3.0-candidate.14"))
		with patch.object(writing.desktop_release,"public_json",side_effect=read) as Fetch:
			Personal = self.act("import",name="style.md",text="Keep my notation.")
			Fetch.assert_not_called()
			Release = self.act("check")
			self.assertTrue(Release["available"])
			with self.assertRaises(ValueError):
				self.act("update",confirmed=dict(Release,revision="b"*40))
			self.assertEqual(profiles.preview(self.Dir),Personal)
			After = self.act("update",confirmed=Release)
			self.assertEqual(After["selected"],"personal")
			self.assertEqual(After["choices"]["personal"],Personal["choices"]["personal"])
			self.assertFalse(self.act("check")["available"])
			self.act("select",choice="official")
			Guide = Path(profiles.active(self.Dir)["file"])
			self.assertIn("说明定义域。",Guide.read_text(encoding="utf8"))
			self.assertEqual((Guide.parent/"research-standards.md").read_text(encoding="utf8"),"陈述在证明之前。")

	def test_failures_keep_the_previous_selection(self):
		self.act("import",name="file.md",text="Keep.")
		Before = profiles.preview(self.Dir)
		with patch.object(writing.desktop_release,"public_json",return_value=[]):
			with self.assertRaisesRegex(ValueError,"最新提交"):
				self.act("check")
		self.assertEqual(profiles.preview(self.Dir),Before)
		Path(Before["choices"]["personal"]["file"]).unlink()
		with self.assertRaisesRegex(ValueError,"缺失"):
			profiles.active(self.Dir)
		self.assertFalse(profiles.preview(self.Dir)["choices"]["personal"]["available"])
		self.act("select",choice="builtin")
		self.assertEqual(profiles.active(self.Dir)["source"],"builtin")
