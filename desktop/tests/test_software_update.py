"""Software release metadata and the Windows portable replacement transaction."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

DESK = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(DESK/"core"))
import desktop_release as releases


class Installer(unittest.TestCase):
	def setUp(self):
		self.Tag = "mathdesk-v0.10.0"
		self.Asset = dict(id=42,url=releases.API+"/assets/42",name="MathDesk.exe",state="uploaded",
			size=80,digest="sha256:"+"a"*64,browser_download_url=releases.PAGE+"/download/"+self.Tag+"/MathDesk.exe")
		self.Release = dict(id=12,url=releases.API+"/12",html_url=releases.PAGE+"/tag/"+self.Tag,
			tag_name=self.Tag,draft=False,prerelease=False,published_at="2026-12-19T00:00:00Z",assets=[self.Asset])

	def test_only_an_identified_github_asset_can_be_installed(self):
		Pin = releases.stable([self.Release])["pin"]
		self.assertEqual(Pin,dict(version="0.10.0",release=12,asset=42,published=self.Release["published_at"],
			size=80,digest=self.Asset["digest"]))
		for Changes in (dict(id=None),dict(url="https://example.org/12"),dict(html_url=releases.PAGE+"/tag/other")):
			self.assertIsNone(releases.stable([dict(self.Release,**Changes)])["pin"])
		for Changes in (dict(id=43),dict(digest=None),dict(digest="sha256:"+"a"*63),dict(digest="md5:"+"a"*32)):
			Manual = releases.stable([dict(self.Release,assets=[dict(self.Asset,**Changes)])])
			self.assertIsNone(Manual["pin"])
			self.assertEqual(Manual["download"],self.Asset["browser_download_url"])

	def test_ambiguous_or_wrong_build_is_not_offered(self):
		for Changes in (dict(assets=[self.Asset,self.Asset]),dict(draft=None),dict(prerelease=True),dict(published_at=None),
			dict(tag_name=self.Tag+"-rc1"),dict(assets=[dict(self.Asset,size=True)]),
			dict(assets=[dict(self.Asset,browser_download_url=self.Asset["browser_download_url"]+"?fake")])):
			with self.assertRaises(ValueError):
				releases.stable([dict(self.Release,**Changes)])
		self.assertIsNone(releases.Direct().redirect_request(None,None,302,None,None,"https://example.org"))

	@unittest.skipUnless(sys.platform=="win32","requires Windows and .NET Framework 4.8")
	def test_windows_version_digest_lock_and_rollback(self):
		Compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
		with tempfile.TemporaryDirectory() as Root:
			Binary = Path(Root)/"UpdaterTests.exe"
			subprocess.run([Compiler,"/nologo","/platform:x64","/codepage:65001","/main:UpdaterTests","/out:"+str(Binary),
				"/r:System.Windows.Forms.dll","/r:System.IO.Compression.dll",DESK/"Updater.cs",DESK/"tests/UpdaterTests.cs"],
				cwd=Root,check=True)
			subprocess.run([Binary,Root],cwd=Root,check=True,timeout=30)
