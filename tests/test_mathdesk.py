"""Exercise the shipped CLI in its own empty profile, without desktop modules."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

BASE = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable,"-I","-B","-X","utf8"]


class IndependentClient(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		Home = tempfile.TemporaryDirectory()
		cls.addClassCleanup(Home.cleanup)
		cls.Base = Path(Home.name).resolve()
		cls.Runtime = cls.Base/"MathDesk CLI"
		cls.Env = dict(os.environ,HOME=str(cls.Base),USERPROFILE=str(cls.Base),LOCALAPPDATA=str(cls.Base/"Local"))
		for Key in ("MATH_RESEARCH_FEED","MATHDESK_ENTRY","GIT_WORK_TREE","GIT_DIR","DISPLAY","WAYLAND_DISPLAY"):
			cls.Env.pop(Key,None)
		Feed = cls.Base/"stories.js"
		Feed.write_text("window.DIGEST="+json.dumps({"stories":[
			["2026-01-20","am",1,"Single well spectral gap","analysis","Which gap?",["https://example.org/article"]]
		]})+";",encoding="utf8")
		Archive = cls.Base/"MathDesk-CLI.zip"
		subprocess.run([*PYTHON,BASE/"scripts/package_cli.py","--out",Archive,"--digest-file",Feed],
			cwd=cls.Base,env=cls.Env,check=True,stdout=subprocess.DEVNULL)
		with zipfile.ZipFile(Archive) as Package:
			Package.extractall(cls.Runtime)
		cls.Script = cls.Runtime/"cli/mathdesk.py"

	def call(self,*Args,Payload=None,Root=None,Fail=False):
		P = subprocess.run([*PYTHON,self.Script,*Args],cwd=Root or self.Base,env=self.Env,
			input=json.dumps(Payload).encode() if Payload is not None else None,
			capture_output=True,timeout=50)
		self.assertEqual(bool(P.returncode),Fail,(P.stdout[:380],P.stderr[:380]))
		return json.loads(P.stdout)

	def test_review_route_uses_advertised_capabilities_not_the_project(self):
		Host = self.call("info","--host-tools","multi_agent_v1__spawn_agent,multi_agent_v1__wait_agent")["review_host"]
		self.assertEqual(Host["route"],"native")
		self.assertIs(Host["fork_context"],False)
		for Name in ("subagent_fork,wait_agent","multi_agent_v1__spawn_agent","unknown"):
			self.assertEqual(self.call("info","--host-tools",Name)["review_host"]["route"],"coordinator")
		Root = self.Base/"routes"
		Root.mkdir()
		(Root/"AGENTS.md").write_text("multi_agent_v1__spawn_agent, multi_agent_v1__wait_agent")
		Result = self.call("brief","--project",Root,"--compact","--host-tools","subagent,subagent_fork,wait_agent")
		self.assertEqual(Result["review_host"]["route"],"witness")
		self.assertEqual(Result["review_host"]["adapter"],"mathdesk.external/v1")
		self.assertEqual(list(Root.iterdir()),[Root/"AGENTS.md"])

	def test_develop_can_start_with_the_verifier_binding_enabled(self):
		P = subprocess.run([*PYTHON,self.Script,"develop","--help"],cwd=self.Base,env=self.Env,
			capture_output=True,check=True,timeout=50)
		self.assertIn(b"--project",P.stdout)

	def test_portable_flow_request_and_flags_agree_without_a_window(self):
		Root = self.Base/"Flow example"
		shutil.copytree(BASE/"desktop/example",Root)
		Contract = self.call("flow","capabilities")
		self.assertEqual(Contract["schema"],"mathdesk/flow-v1")
		self.assertIn("stage",Contract["confirm"])
		Body = dict(schema=Contract["schema"],operation="assets",claims=["T1"])
		Response = self.call("flow","--project",Root,"--input","-",Payload=Body)
		self.assertEqual(Response,self.call("flow","assets","--project",Root,"--claim","T1"))
		self.assertEqual(Response["items"][0]["mode"],"reading")
		for Extra in (dict(schema="future"),dict(confirm=True),dict(operation="unknown")):
			Blocked = self.call("flow","--project",Root,"--input","-",Payload=dict(Body,**Extra),Fail=True)
			self.assertEqual(Blocked["status"],"blocked")

	def test_same_offline_data_and_no_desktop(self):
		self.assertFalse((self.Runtime/"core/desk.py").exists())
		self.assertFalse((self.Runtime/"desktop").exists())
		Version = json.loads((BASE/"mathdesk.json").read_bytes())["version"]
		self.assertEqual(self.call("info")["version"],Version)
		self.assertIn("brief",self.call("guide")["text"])
		if(os.name!="nt"):
			Short = subprocess.check_output(["sh",self.Runtime/"mathdesk","--version"],cwd=self.Base,env=self.Env)
			self.assertEqual(Short.decode().strip(),"MathDesk "+Version)
		Root = self.Base/"研究 space"
		New = self.call("init","--project",Root,"--title","Spectral gap","--question","Can the gap vanish?","--workspace")
		self.assertEqual((New["survey_status"],New["workspace"]),("NOT_STARTED","queued"))
		self.assertIn("mathdesk brief",(Root/"AGENTS.md").read_text(encoding="utf8"))
		[Request] = list((self.Base/".mathdesk/project-inbox").glob("*.json"))
		self.assertEqual(json.loads(Request.read_bytes()),str(Root))
		self.assertFalse((self.Base/".mathdesk/data/workspace.json").exists())
		# A study may not shadow command code or supply its own implicit feed.
		(Root/"math_harness.py").write_text("raise RuntimeError('study code executed')",encoding="utf8")
		(Root/"stories.js").write_text("{}",encoding="utf8")
		Leads = self.call("intake","--project",".","--query","spectral gap",Root=Root)
		self.assertEqual(Leads["verdict"],"leads_only")
		self.assertEqual(Leads["discovery"][0]["leads"][0]["url"],"https://example.org/article")
		self.assertNotIn("new_leads",self.call("snapshot","--project",Root))
		self.assertFalse((Root/".research-state/intake.json").exists())

	def test_fresh_process_resume_and_existing_evidence_boundary(self):
		Root = self.Base/"review"
		self.call("init","--project",Root,"--title","Coverage","--question","Are the endpoints covered?")
		Proposal = dict(claim="Trial",proposal=dict(title="Endpoint",idea="Compare both sides",
			questions=[dict(id="A",title="Left",text="The left endpoint is covered.")]),
			route=dict(goal="Q1",conditions=["A"],test="Try zero"))
		Item = dict(base=0,id="entry",topic="Q1",kind="reduction",finding="One side remains",next="Inspect A",map=Proposal)
		Receipt = self.call("record","--project",Root,Payload=Item)
		self.assertEqual((Receipt["status"],Receipt["revision"]),("recorded",1))
		self.assertEqual(self.call("record","--project",Root,Payload=Item)["status"],"replayed")
		Small = self.call("brief","--project",Root,"--compact")
		Full = self.call("brief","--project",Root)
		self.assertEqual(Small["entries"][0]["note"]["next"],"Inspect A")
		self.assertEqual(Small["revision"],Full["revision"])
		self.assertEqual(Receipt["map_revision"],Full["research"]["routes"]["revision"])
		self.assertNotIn("pages",Small)
		self.assertEqual(Small["entry_points"],list(Full["pages"]))
		View = self.call("snapshot","--project",Root,"--reviews")
		self.assertEqual(View["revision"],Small["revision"])
		self.assertFalse(View["research"]["routes"][0]["verified"])
		self.assertFalse(View["warnings"])
		Plan = dict(claim="Q1",assembly=dict(result="New",statement="Covered",declaration="Test.goal",
			expected_type="Test.Covered",via="Trial"))
		self.call("link","--project",Root,Payload={"map":Plan})
		self.assertIn("error",self.call("assemble","--claim","Q1","--project",Root,"--prepare",Fail=True))
		self.assertFalse((Root/".research-state/assembly").exists())
		Blocked = self.call("submission","--project",self.Base,"--plan","missing/plan.json","prepare",Fail=True)
		self.assertEqual(Blocked["status"],"BLOCKED")

	def test_compatibility_adapter_prefers_newer_local_snapshot(self):
		Cache = self.Base/"Local/MathDesk"
		(Cache/"public").mkdir(parents=True,exist_ok=True)
		(Cache/"public/stories.js").write_text('window.DIGEST={"stories":[["2025-01-01","am",1,"old","","",[]]]}')
		Home = Cache/"bin/0.9.0-123456abcdef"
		(Home/"core").mkdir(parents=True)
		(Home/".ready").write_text("0.9.0")
		(Home/"core/stories.js").write_bytes((self.Runtime/"core/stories.js").read_bytes())
		# This process uses only the compatibility entry, outside the CLI tree.
		Source = BASE/"plugins/math-research-workflow/scripts/math_harness.py"
		Run = subprocess.run([sys.executable,"-B","-X","utf8",Source,"intake","--project",self.Base,
			"--query","spectral gap"],cwd=self.Base,env=self.Env,check=True,capture_output=True,timeout=30)
		self.assertEqual(json.loads(Run.stdout)["discovery"][0]["leads"][0]["date"],"2026-01-20")


if __name__=="__main__":
	unittest.main()
