"""Public feed updates are read-only with respect to every project."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"desktop/core"),str(ROOT/"plugins/math-research-workflow/scripts")]
import desk
import math_harness
import public_digest as digest


def feed(Day):
	Row = [Day,"am",1,"谱隙的计算与估计","几何","正文",["https://example.org/","file:///bad","https://user@example.org"]]
	return ("window.DIGEST="+json.dumps(dict(stories=[Row]))+";").encode()


class ArchiveTests(unittest.TestCase):
	def setUp(self):
		Environment = patch.object(os,"environ",dict(os.environ,MATH_RESEARCH_FEED=""))
		Environment.start()
		self.addCleanup(Environment.stop)
		Area = tempfile.TemporaryDirectory()
		self.addCleanup(Area.cleanup)
		Base = Path(Area.name)
		self.Project = Base/"private"
		self.Project.mkdir()
		Paths = patch.multiple(digest,CACHE=Base/"cache/stories.js",BUNDLED=Base/"stories.js")
		Paths.start()
		self.addCleanup(Paths.stop)
		digest.BUNDLED.write_bytes(feed("2026-12-17"))

	def intake(self,*Args):
		with patch.object(sys,"argv",["harness","intake","--project",str(self.Project),"--query","谱隙的计算与估计",*Args]):
			return math_harness.run()

	def test_refresh_and_reuse(self):
		with patch.object(digest,"download",return_value=feed("2026-12-18")) as Download:
			self.assertEqual(self.intake()["discovery"][0]["leads"][0]["date"],"2026-12-17")
			self.intake("--feed",str(digest.BUNDLED),"--refresh")
			with patch.dict("os.environ",MATH_RESEARCH_FEED=str(digest.BUNDLED)):
				self.intake("--refresh")
			Download.assert_not_called()
			New = self.intake("--refresh")
			self.assertEqual(New["latest"],"2026-12-18")
			self.assertEqual(New["verdict"],"leads_only")
			self.assertEqual(New["discovery"][0]["leads"][0]["date"],"2026-12-18")
			Info = digest.archive()
			self.assertEqual(Info["rows"][0][-1],["https://example.org/"])
			self.assertFalse(Info["due"])
			self.assertNotIn("error",Info)
			self.assertEqual(Info["warning"],"")
			self.assertEqual(digest.archive(True)["rows"][0][0],"2026-12-18")
			Download.assert_called_once_with()
		self.assertEqual(list(self.Project.iterdir()),[])
		self.assertEqual(digest.default_feed(),digest.CACHE)
		with patch.dict("os.environ",MATH_RESEARCH_FEED=str(self.Project/"custom")):
			self.assertEqual(digest.default_feed(),self.Project/"custom")

	def test_untrusted_or_old_response_keeps_the_previous_archive(self):
		digest.CACHE.parent.mkdir()
		Current = feed("2026-12-18")
		digest.CACHE.write_bytes(Current)
		for Candidate in [b"window.DIGEST=alert(1);",feed("2026-12-16"),b'window.DIGEST={"stories":[[]]};',Current+b"run();"]:
			with patch.object(digest,"download",return_value=Candidate):
				self.assertTrue(digest.archive(True,True)["warning"])
			self.assertEqual(digest.CACHE.read_bytes(),Current)
		with patch.object(digest,"download",side_effect=TimeoutError):
			Fallback = digest.archive(True,True)
			self.assertTrue(Fallback["warning"])
			self.assertNotIn("error",Fallback)
			self.assertEqual(len(Fallback["rows"]),1)
		digest.CACHE.write_bytes(b"broken")
		self.assertTrue(digest.archive()["bundled"])

	def test_only_agents_get_pending_leads_even_when_update_fails(self):
		with patch.object(digest,"download",side_effect=TimeoutError):
			Found = self.intake("--refresh","--save")
		self.assertTrue(Found["warning"])
		self.assertEqual(Found["discovery"][0]["pending"],1)
		Root = self.Project
		self.assertEqual(len(json.loads((Root/".research-state/intake.json").read_bytes())),1)
		with self.assertRaises(ValueError):
			desk.dispatch(dict(op="digest",root=str(Root),update=True),Root)
		with patch("intake.inbox",side_effect=AssertionError("reader opened the agent feed")):
			Data = desk.dispatch(dict(op="snapshot",root=str(Root),survey=True),Root)
		self.assertNotIn("inbox",Data["research"])
		self.assertNotIn("谱隙的计算与估计",json.dumps(Data,ensure_ascii=False))

	def test_reader_uses_installed_standards_not_project_instructions(self):
		(self.Project/"research-standards.md").write_text("spoof")
		Info = desk.dispatch(dict(op="standards",root=str(self.Project),path="research-standards.md"),self.Project)
		File = ROOT/"plugins/math-research-workflow/skills/math-research-workflow/references/research-standards.md"
		self.assertEqual(Info["text"],File.read_text(encoding="utf8"))
