#!/usr/bin/env python3
"""Check the release resource used by the CLI and both desktop launchers."""
from pathlib import Path
import argparse
import json
import re


def versions(Root, Write=False):
	Spec = json.loads((Root/"mathdesk.json").read_bytes())
	Version = Spec["version"]
	if(Spec["schema"]!="mathdesk/distribution-v1" or not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}",Version)):
		raise ValueError("invalid MathDesk version")
	Pins = Spec["compatibility"]
	if(Pins["lean-verify"]!=Pins["math-research-workflow"]):
		raise ValueError("the two legacy compiler adapters require the same cache version")
	Stale = []
	def pin(Name, Pattern, Value, Count=1):
		Pathname = Root/Name
		Body = Pathname.read_text(encoding="utf8")
		Next,Found = re.subn(Pattern,lambda M:M[1]+Value+M[2],Body,flags=re.MULTILINE)
		if(Found!=Count):
			raise ValueError("unexpected version fields: "+Name)
		if(Next!=Body):
			if(Write):
				Pathname.write_text(Next,encoding="utf8",newline="\n")
			else:
				Stale.append(Name)
	Top = r'(^  "version": ")[^"]+(")'
	for Name in ("desktop/package.json","desktop/src-tauri/tauri.conf.json","agent/mathdesk/.codex-plugin/plugin.json"):
		pin(Name,Top,Version)
	pin("desktop/package-lock.json",r'(^  "version": "|^      "name": "mathdesk",\n      "version": ")[^"]+(")',Version,2)
	pin("desktop/Launcher.cs",r'(AssemblyVersion\(")[^"]+("\))',Version+".0")
	for Name in ("Cargo.toml","Cargo.lock"):
		pin("desktop/src-tauri/"+Name,r'(^name = "mathdesk"\nversion = ")[^"]+(")',Version)
	for Name,Value in Pins.items():
		pin("plugins/"+Name+"/.codex-plugin/plugin.json",Top,Value)
	if(Stale):
		raise ValueError("run scripts/release_version.py --write: "+", ".join(Stale))
	return Version


if __name__=="__main__":
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--write",action="store_true",help="apply mathdesk.json to the version resources")
	print("MathDesk",versions(Path(__file__).resolve().parents[1],Parser.parse_args().write))
