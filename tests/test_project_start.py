"""Exercise local starts, protection, navigation, and the sectioned map CLI."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "plugins/math-research-workflow/scripts"
MANAGE = ROOT / "plugins/manage-math-research-program/skills/manage-math-research-program/scripts"
sys.path.insert(0, str(WORKFLOW))
import research_state


def run_tool(Script, *Arguments, Pass=True, Env=None):
	Result = subprocess.run([sys.executable, "-X", "utf8", str(Script), *map(str, Arguments)],
		capture_output=True, encoding="utf-8", env=Env)
	if((Result.returncode == 0) != Pass or "Traceback" in Result.stderr):
		raise AssertionError((Result.returncode, Result.stdout, Result.stderr))
	return Result


class ProjectTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Space = Path(Temp.name).resolve()
		self.Project = self.Space / "谱 gap"

	def start(self, Lang="zh", **Options):
		return run_tool(WORKFLOW / "start_project.py", "--project", self.Project,
			"--lang", Lang, "--title", "Graph spectra", "--question", "Is λ₂ > 0 uniform?", **Options)

	def git(self, *Args):
		return subprocess.check_output(["git", "-C", str(self.Project), *Args], encoding="utf-8").strip()

	def test_new_repo_and_navigation(self):
		Other = self.Space / "other"
		Result = self.start(Env=dict(os.environ, GIT_DIR=str(Other), GIT_WORK_TREE=str(self.Space)))
		self.assertFalse(Other.exists())
		self.assertEqual(json.loads(Result.stdout)["survey_status"], "NOT_STARTED")
		self.assertFalse((self.Project / "state/materials.json").exists())
		self.assertEqual(Path(self.git("rev-parse", "--show-toplevel")).resolve(), self.Project)
		self.assertEqual(self.git("branch", "--show-current"), "main")
		self.assertEqual(self.git("remote"), "")
		self.assertEqual(self.git("ls-files"), "")
		self.assertEqual(self.git("for-each-ref"), "")
		Page = self.Project / "state/RESUME.md"
		self.assertEqual(research_state.progress_path(self.Project), Page)
		self.assertEqual(research_state.inspect_project(self.Project)["jobs"], [])
		Pages = {"README.md", "research_map.md", "state/RESUME.md", "AGENTS.md", "literature/survey.md"}
		Pages.update(("research_hints.md","CONTRIBUTING.md",".github/pull_request_template.md"))
		Reached = set()
		for Name in Pages:
			File = self.Project / Name
			Body = File.read_text(encoding="utf-8")
			for Ref in re.findall(r"\]\(([^)]+)\)", Body):
				if(Name == "research_hints.md" and Ref.startswith("https://")):
					continue
				PathPart, _, Anchor = Ref.partition("#")
				Target = (File.parent / PathPart).resolve()
				Reached.add(Target.relative_to(self.Project).as_posix())
				self.assertTrue(Target.is_file(), Ref)
				if(Anchor):
					self.assertIn("## " + Anchor.upper(), Target.read_text(encoding="utf-8"))
		self.assertEqual(Reached, Pages - {"AGENTS.md"})
		self.assertIn("λ₂", (self.Project / "research_map.md").read_text(encoding="utf-8"))
		self.assertIn("λ₂", (self.Project / "README.md").read_text(encoding="utf-8"))

	def test_mathematical_opening(self):
		run_tool(WORKFLOW/"start_project.py","--project",self.Project,"--lang","en",
			"--title","Gap","--question","Is $c>0$ uniform?","--background","Positivity is pointwise.")
		self.assertEqual((self.Project/"state/overview.md").read_text(encoding="utf-8"),
			"## Research goal\n\nIs $c>0$ uniform?\n\n## Background\n\nPositivity is pointwise.\n")

	def test_offline_pr_templates_for_new_and_existing_repositories(self):
		for Lang in ("en","zh"):
			self.Project = self.Space / Lang
			self.start(Lang)
			Templates = json.loads(run_tool(WORKFLOW/"math_harness.py","pr","--lang",Lang).stdout)["templates"]
			self.assertEqual(set(Templates),{"CONTRIBUTING.md",".github/pull_request_template.md"})
			for Name,Body in Templates.items():
				self.assertEqual((self.Project/Name).read_text(encoding="utf8"),Body)
			self.assertIn("](CONTRIBUTING.md)",(self.Project/"AGENTS.md").read_text(encoding="utf8"))
			self.assertTrue((self.Project/".github/ISSUE_TEMPLATE/research-proposal.md").is_file())
			self.assertFalse((self.Project/".github/workflows/mathdesk.yml").exists())
			self.assertFalse((self.Project/".github/mathdesk").exists())
			self.assertEqual(self.git("check-ignore","notes/annotations/mine.md"),"notes/annotations/mine.md")
			self.assertEqual(self.git("check-ignore","state/lean-progress.json"),"state/lean-progress.json")
			(self.Project/"CONTRIBUTING.md").write_text("existing")
			self.start(Lang,Pass=False)
			self.assertEqual((self.Project/"CONTRIBUTING.md").read_text(),"existing")

	def test_pr_preview_reads_history_not_just_the_diff(self):
		self.start()
		self.git("config","user.name","Project fixture")
		self.git("config","user.email","test@example.invalid")
		self.git("add","--","README.md",".gitignore","CONTRIBUTING.md",".github/pull_request_template.md")
		self.git("commit","-qm","baseline")
		self.git("branch","-m","trunk")
		self.git("update-ref","refs/remotes/public/trunk","HEAD")
		def preview(Pass=True):
			Data = run_tool(WORKFLOW/"math_harness.py","pr","--project",self.Project,
				"--base","trunk","--remote","public",Pass=Pass)
			return json.loads(Data.stdout)
		self.assertIn("topic branch",preview(False)["error"])
		self.git("switch","-qc","codex/estimate")
		self.assertEqual(preview(False)["pr"]["hold"],["no_changes"])
		self.git("add","--","state/overview.md")
		self.git("commit","-qm","question")
		self.git("add","--","research_map.md")
		Before = self.git("status","--porcelain")
		Report = preview()
		self.assertTrue(Report["local_only"])
		self.assertEqual(Report["pr"]["changes"]["paths"],["state/overview.md"])
		self.assertEqual(Report["pr"]["head"],self.git("rev-parse","HEAD"))
		self.assertEqual(Report["pr"]["hold"],[])
		self.assertGreater(Report["pr"]["uncommitted"],0)
		self.assertEqual(self.git("status","--porcelain"),Before)
		self.assertEqual(self.git("remote"),"")
		Private = "research/work/local/原稿.txt"
		(self.Project/Private).parent.mkdir(parents=True)
		(self.Project/Private).write_text("fixture")
		self.git("add","-f","--",Private)
		self.git("commit","-qm","intermediate")
		self.git("rm","-q","--",Private)
		self.git("commit","-qm","removed before review")
		Check = preview(False)["pr"]
		self.assertNotIn(Private,Check["changes"]["paths"])
		self.assertEqual(Check["private_history"]["paths"],[Private])
		self.assertEqual(Check["hold"],["check_private_history"])
		self.git("switch","--detach","-q")
		self.assertIn("topic branch",preview(False)["error"])

	def test_empty_directory_reentry_and_nested_guard(self):
		self.Project.mkdir()
		self.start("en")
		Page = self.Project / "README.md"
		Page.write_text("human edit")
		self.start(Pass=False)
		self.assertEqual(Page.read_text(), "human edit")
		self.Project /= "new"
		self.start(Pass=False)
		self.assertFalse(self.Project.exists())

	def test_no_git_or_worktree_over_existing_files(self):
		self.Project.mkdir()
		Note = self.Project / ".draft"
		Note.write_text("mine")
		self.start(Pass=False)
		run_tool(MANAGE / "init_project.py", self.Project, "--name", "legacy", Pass=False)
		self.assertEqual(list(self.Project.iterdir()), [Note])
		self.assertEqual(Note.read_text(), "mine")

	def test_scoped_survey_separates_gap_from_exact_match(self):
		Reading = "A part 2: fixed f.\n\nB: abstract only."
		Finding = "Only a partial estimate."
		def create(Project, *Extra, Pass=True):
			return run_tool(WORKFLOW / "start_project.py", "--project", Project,
				"--title", "积分", "--lang", "zh", "--question", "能否一致收敛?",
				"--survey", Reading, "--finding", Finding, "--next", "Inspect quantifiers.", *Extra, Pass=Pass)
		create(self.Project, Pass=False)
		create(self.Project, "--answered", "--gap", "ambiguous", Pass=False)
		self.assertFalse(self.Project.exists())
		Result = create(self.Project, "--gap", "No shared bound.")
		self.assertEqual(json.loads(Result.stdout)["survey_status"], "RECORDED")
		[Ref] = json.loads((self.Project/"state/materials.json").read_bytes())["items"]
		self.assertEqual((Ref["claims"],Ref["path"],Ref["group"]),(["Q1"],"literature/survey.md","文献"))
		def read(Name):
			return (self.Project / Name).read_text(encoding="utf-8")
		self.assertIn(Reading, read("literature/survey.md"))
		self.assertNotIn(Reading, read("README.md"))
		self.assertNotIn("Inspect quantifiers.",read("README.md"))
		self.assertIn("docs/living-survey.md",read("README.md"))
		self.assertIn("docs/survey-github.md",read("README.md"))
		self.assertIn(Finding,read("docs/survey-github.md"))
		self.assertFalse((self.Project/"state/research.json").exists())
		self.assertIn("research_map.md#g1", read("README.md"))
		self.assertIn("Only a partial estimate.", read("README.md"))
		self.assertIn("No shared bound.", read("research_map.md"))
		self.assertIn("Inspect quantifiers.", read("state/RESUME.md"))
		self.assertNotIn("尚未核对文献", "".join(P.read_text(encoding="utf-8") for P in self.Project.rglob("*.md")))
		self.Project = self.Space / "answered"
		Reading = "A part 3: a negative answer for the full class."
		Finding = "The source answers no."
		create(self.Project, "--answered")
		self.assertNotIn("G1", read("research_map.md"))
		self.assertIn(Finding, read("research_map.md"))
		self.assertNotIn("research_map.md#g1", read("README.md"))

	def test_worktree_pointer_and_bad_question(self):
		(self.Space / ".git").write_text("gitdir: elsewhere")
		self.start(Pass=False)
		self.assertFalse(self.Project.exists())
		run_tool(WORKFLOW / "start_project.py", "--project", self.Space, "--title", "t",
			"--question", "  ", "--lang", "en", Pass=False)

	def test_route_rows_are_inside_table_and_human_notes_survive(self):
		def update(*Args):
			run_tool(MANAGE / "update_research_map.py", "--project", self.Project, *Args)
		Map = self.Project / "research_map.md"
		update("--route", "A|human|open|[source](proof.md)")
		with Map.open("a", encoding="utf-8") as Output:
			Output.write("\nLast updated: preserved human note\n")
		update("--route", "B|agent|conditional|gap", "--finding", "bound", "--human", "idea")
		Content = Map.read_text(encoding="utf-8")
		Rows = [Line for Line in Content.splitlines() if Line.startswith("|")]
		self.assertEqual([Line.split("|")[1].strip() for Line in Rows], ["Route / method", "---", "A", "B"])
		self.assertIn("\n".join(Rows), Content)
		self.assertIn("Last updated: preserved human note", Content)
		self.assertIn("- bound", Content)
		self.assertIn("- idea", Content)
		update()
		After = Map.read_text(encoding="utf-8")
		self.assertEqual(Content.splitlines()[3:], After.splitlines()[3:])


if(__name__ == "__main__"):
	unittest.main()
