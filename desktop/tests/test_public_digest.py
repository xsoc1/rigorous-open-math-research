"""Public feed updates are read-only with respect to every project."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"desktop/core"),str(ROOT/"plugins/math-research-workflow/scripts")]
import desk
import public_digest as digest


def feed(Day):
	Row = [Day,"am",1,"谱隙","几何","正文",["https://example.org/","file:///bad","https://user@example.org"]]
	return ("window.DIGEST="+json.dumps(dict(stories=[Row]))+";").encode()


class ArchiveTests(unittest.TestCase):
	def setUp(self):
		Area = tempfile.TemporaryDirectory()
		self.addCleanup(Area.cleanup)
		Base = Path(Area.name)
		self.Project = Base/"private"
		self.Project.mkdir()
		Paths = patch.multiple(digest,CACHE=Base/"cache/stories.js",BUNDLED=Base/"stories.js")
		Paths.start()
		self.addCleanup(Paths.stop)
		digest.BUNDLED.write_bytes(feed("2026-12-17"))

	def test_refresh_and_reuse(self):
		with patch.object(digest,"download",return_value=feed("2026-12-18")) as Download:
			Request = dict(root=str(self.Project),op="digest")
			self.assertTrue(desk.dispatch(Request,self.Project)["bundled"])
			Download.assert_not_called()
			Info = desk.dispatch(dict(Request,update=True),self.Project)
			self.assertEqual(Info["rows"][0][-1],["https://example.org/"])
			self.assertFalse(Info["due"])
			self.assertNotIn("error",Info)  # A top-level string here rejects the entire IPC reply.
			self.assertEqual(Info["warning"],"")
			self.assertEqual(digest.archive(True)["rows"][0][0],"2026-12-18")
			Download.assert_called_once_with()
		self.assertEqual(list(self.Project.iterdir()),[])
		with patch.dict("os.environ",MATH_RESEARCH_FEED=""):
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
			Fallback = desk.dispatch(dict(root=str(self.Project),op="digest",update=True,force=True),self.Project)
			self.assertTrue(Fallback["warning"])
			self.assertNotIn("error",Fallback)
			self.assertEqual(len(Fallback["rows"]),1)
		digest.CACHE.write_bytes(b"broken")
		self.assertTrue(digest.archive()["bundled"])
