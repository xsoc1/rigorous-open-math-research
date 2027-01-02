#!/usr/bin/env python3
"""Build the headless MathDesk payload. The Windows application embeds this exact tree."""
from pathlib import Path
import argparse
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from release_version import versions


def package(Output, Digest=None):
	Version = versions(ROOT)
	# Never follow the build directory, an installed profile or a research workspace.
	Tracked = subprocess.check_output(["git","ls-files","-z","--","mathdesk.json",".agents/plugins/marketplace.json",
		"agent","core","cli","plugins","mathdesk","mathdesk.cmd","LICENSE","LICENSE-LEGACY-MIT"],cwd=ROOT)
	Files = {Name:ROOT/Name for Name in Tracked.decode("utf8").split("\0") if Name}
	for Required in ("mathdesk.json","cli/mathdesk.py","mathdesk","mathdesk.cmd","cli/README.md",
		"core/project_view.py","core/desk_runtime.py","agent/mathdesk/skills/mathdesk/SKILL.md",
		"plugins/math-research-workflow/scripts/math_harness.py","plugins/lean-verify/scripts/lean_submission.py",
		"plugins/math-research-workflow/scripts/research_kernel.py",
		"plugins/math-research-workflow/scripts/delivery_flow.py","plugins/math-research-workflow/scripts/flow_catalogue.py",
		"plugins/manage-math-research-program/runtime/blueprintctl.py"):
		if(Required not in Files):
			raise ValueError("missing tracked distribution input: "+Required)
	Files["README.md"] = Files.pop("cli/README.md")
	if(Digest):
		sys.path.insert(0,str(ROOT/"plugins/math-research-workflow/scripts"))
		import public_digest
		public_digest.read(Digest)
		Files["core/stories.js"] = Digest
	Output.parent.mkdir(parents=True,exist_ok=True)
	with ZipFile(Output,"x",compression=ZIP_DEFLATED) as Archive:
		for Name,Source in sorted(Files.items()):
			if(Source.is_symlink() or not Source.is_file()):
				raise ValueError("not a regular file: "+Name)
			Member = ZipInfo(Name)
			Member.create_system = 3
			Member.external_attr = (0o100755 if Name=="mathdesk" else 0o100644)<<16
			Archive.writestr(Member,Source.read_bytes(),compress_type=ZIP_DEFLATED)
	print("MathDesk",Version,"CLI:",Output)


if __name__=="__main__":
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--out",required=True,type=Path)
	Parser.add_argument("--digest-file",type=Path,help="validated public stories.js for offline use")
	Args = Parser.parse_args()
	package(Args.out,Args.digest_file)
