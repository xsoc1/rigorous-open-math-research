"""One MathDesk distribution, independent of the selected study and the WebView."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT/"plugins"
AGENT = ROOT/"agent/mathdesk/skills/mathdesk/SKILL.md"
WORKFLOW = PLUGINS/"math-research-workflow/scripts"
MANAGE = PLUGINS/"manage-math-research-program/skills/manage-math-research-program/scripts"
LEAN = PLUGINS/"lean-verify/scripts"
GUIDES = dict(workflow="math-research-workflow",assets="manage-math-research-program",
	lean="lean-verify",methods="rigorous-open-math-research")


def distribution():
	Data = json.loads((ROOT/"mathdesk.json").read_bytes())
	if(Data["schema"]!="mathdesk/distribution-v1"):
		raise ValueError("Unsupported MathDesk distribution")
	return Data


def skill_file(Name):
	return (PLUGINS/Name/"skills"/Name/"SKILL.md").resolve(strict=True)


def toolkit(Cache):
	"""Keep component paths available to older clients, not in the default handoff."""
	import writing_standard
	Data = distribution()
	Skills = [dict(id=N,version=Data["compatibility"][N],file=str(skill_file(N))) for N in GUIDES.values()]
	return dict(version=Data["version"],agent=str(AGENT.resolve(strict=True)),folder=str(PLUGINS),
		cli=str(ROOT/"mathdesk.cmd"),skills=Skills,writing=writing_standard.preview(Cache))


def guide(Topic, Project=None):
	if(Topic=="writing"):
		import writing_standard
		File = Path(writing_standard.for_project(Project)["file"])
	elif(Topic=="agent"):
		File = AGENT
	else:
		File = skill_file(GUIDES[Topic])
	return dict(topic=Topic,file=str(File),text=File.read_text(encoding="utf-8-sig"))


def inspect_project(Action, Root, Args):
	import project_view
	import project_modules
	with project_modules.snapshot():
		if(Action=="catalogue"):
			return project_view.catalogue(Root)
		import agent_review
		return project_view.read(Root,agent_review.registered_workspace(Root),
			Summary=not Args.full,Survey=Args.survey,Reviews=Args.reviews)
