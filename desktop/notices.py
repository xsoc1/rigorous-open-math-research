"""Collect dependency license notices from the locked Windows build, not project input."""
import json
import os
from pathlib import Path
import sys
import tomllib

BASE = Path(__file__).resolve().parent


def notices(Out, Modules):
	Cargo = Path(os.environ.get("CARGO_HOME",Path.home()/".cargo"))
	Dirs = list((Cargo / "registry/src").glob("*"))
	Packages = []
	for Name, Meta in json.loads((BASE/"package-lock.json").read_text(encoding="utf-8"))["packages"].items():
		if(not Name or Meta.get("dev") or not Name.startswith("node_modules/")):
			continue
		Packages.append((Name.removeprefix("node_modules/")+" "+Meta["version"], Modules.parent/Name))
	Lock = tomllib.loads((BASE/"src-tauri/Cargo.lock").read_text(encoding="utf-8"))
	for P in Lock["package"]:
		Folder = P["name"]+"-"+P["version"]
		for D in Dirs:
			if((D/Folder).is_dir()):
				Packages.append((Folder,D/Folder))
				break
	with Out.open("x",encoding="utf-8",newline="\n") as File:
		File.write("MathDesk · third-party notices\nPython: runtime/LICENSE.txt\nPyYAML: runtime/pyyaml-6.0.3.dist-info/licenses/LICENSE\nMinGit (unmodified): git/LICENSE.txt and git/etc/package-versions.txt\nSource and build files: https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2 and https://github.com/git-for-windows/build-extra\n")
		for Name, Folder in sorted(Packages):
			if(not Folder.is_dir()):
				continue
			File.write("\n\n====== "+Name+" ======\n")
			for Item in sorted(Folder.iterdir()):
				if(Item.is_file() and Item.name.lower().startswith(("license","licence","copying","notice","copyright"))):
					File.write(Item.read_text(encoding="utf-8",errors="replace")+"\n")


if __name__=="__main__":
	notices(Path(sys.argv[1]),Path(sys.argv[2]))
