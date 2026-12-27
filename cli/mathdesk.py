#!/usr/bin/env python3
"""Run MathDesk without the desktop, a background service, or installed agent skills."""
import os
import runpy
from pathlib import Path
import sys

# Only the trusted distribution determines code paths. Projects supply data.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core"))
import desk_runtime as runtime
sys.path.insert(0,str(runtime.WORKFLOW))

# These tools keep their own argument parsers, transcripts and exit statuses.
TOOLS = {
	"merged": (runtime.WORKFLOW/"merged_results.py", "inspect a result in the current checkout before reusing it"),
	"result": (runtime.WORKFLOW/"result_record.py", "bind a new record or inspect a claim and its evidence"),
	"develop": (runtime.LEAN/"lean_develop.py", "develop Lean proofs and inspect exact targets"),
	"evidence": (runtime.LEAN/"lean_evidence.py", "recheck a trusted local verifier manifest (not an incoming file)"),
	"submission": (runtime.LEAN/"lean_submission.py", "prepare, review and seal verified submissions"),
	"reviewer": (runtime.MANAGE/"research_review.py", "dispatch or receive an independent review"),
	"assets": (runtime.MANAGE/"research_assets.py", "work with the shared research library"),
	"blueprint": (runtime.PLUGINS/"manage-math-research-program/runtime/blueprintctl.py", "use the Blueprint gateway"),
}


def tool(Name):
	Entry = TOOLS[Name][0].resolve(strict=True)
	sys.path.insert(0,str(Entry.parent))
	sys.argv = [str(Entry),*sys.argv[2:]]
	if(Name=="develop"):
		import lean_develop
		sys.exit(lean_develop.main())
	if(Name=="submission"):
		import lean_submission
		sys.exit(lean_submission.main(runtime.MANAGE))
	if(Name=="reviewer"):
		import research_review, review_handoff
		sys.exit(research_review.main(review_handoff.notify))
	runpy.run_path(str(Entry),run_name="__main__")


def command():
	import math_harness as workflow
	Parser,Commands = workflow.parser("mathdesk")
	Version = runtime.distribution()["version"]
	Parser.description = "MathDesk "+Version+" · Start with: mathdesk brief --project . --compact"
	Parser.add_argument("--version",action="version",version="MathDesk "+Version)
	Info = Commands.add_parser("info",help="show this distribution and its agent entry")
	Info.add_argument("--host-tools",help="visible delegation and completion tool names, comma-separated")
	Guide = Commands.add_parser("guide",help="read just one part of the built-in guidance")
	Guide.add_argument("topic",nargs="?",default="agent",choices=["agent",*runtime.GUIDES,"writing"])
	Guide.add_argument("--project",type=Path,help="respect the registered project's local writing preference")
	for Name,Help in (("snapshot","inspect the same claims, routes and statuses as the desktop"),
			("catalogue","list the complete document catalogue with claim links")):
		View = Commands.add_parser(Name,help=Help)
		View.add_argument("--project",type=Path,required=True)
		if(Name=="snapshot"):
			View.add_argument("--full",action="store_true",help="also enumerate project materials")
			View.add_argument("--survey",action="store_true")
			View.add_argument("--reviews",action="store_true")
	for Name,(_,Description) in TOOLS.items():
		Commands.add_parser(Name,help=Description)
	Args = Parser.parse_args()
	if(Args.action=="info"):
		import review_handoff
		return dict(runtime.distribution(),agent=str(runtime.AGENT),root=str(runtime.ROOT),
			review_host=review_handoff.capability(Args.host_tools))
	if(Args.action=="guide"):
		return runtime.guide(Args.topic,workflow.project(Args.project) if Args.project else None)
	if(Args.action in ("snapshot","catalogue")):
		return runtime.inspect_project(Args.action,workflow.project(Args.project),Args)
	return workflow.execute_scoped(Args)


if __name__=="__main__":
	# Child tools should not inherit a project-local Python search path.
	for Name in ("PYTHONPATH","PYTHONHOME"):
		os.environ.pop(Name,None)
	if(sys.argv[1:2]==["--cli"]):
		del sys.argv[1]
	if(len(sys.argv)>1 and sys.argv[1] in TOOLS):
		try:
			if(sys.argv[1] in ("submission","evidence","develop")):
				import argparse
				Options = argparse.ArgumentParser(add_help=False,allow_abbrev=False)
				Options.add_argument("--environment")
				Options.add_argument("--workspace",type=Path)
				Args,Rest = Options.parse_known_args(sys.argv[2:])
				if(Args.environment):
					# Keep the reviewer's module binding independent of the reader.
					import lean_profiles, subprocess
					Rest = lean_profiles.bind_command(sys.argv[1],Args,Rest)
					if(Args.workspace):
						Rest[:0] = ["--workspace",str(Args.workspace)]
					sys.exit(subprocess.run([sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),sys.argv[1],*Rest]).returncode)
				sys.argv[2:] = Rest
				# Bind every imported workflow module to the verifier's actual source.
				sys.path.insert(0,str(runtime.LEAN))
				import lean_runtime, storage_access
				with storage_access.lease(Args.workspace):
					tool(sys.argv[1])
			else:
				tool(sys.argv[1])
		except (ValueError,OSError,ImportError) as Error:
			sys.exit(str(Error))
	else:
		import math_harness
		math_harness.main(command)
