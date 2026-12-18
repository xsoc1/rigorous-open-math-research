"""Generate a standalone offline reading copy; never start a server or touch a project."""
import json
from pathlib import Path

import math_harness as harness


def snapshot(Root):
	# Bind the preview and the change indicator to the same bytes even during an edit.
	Captured = {}
	Data = harness.brief(Root, 20, Captured)
	Documents = {}
	Paths = dict.fromkeys([*Data["pages"], *Data["drafts"], *(P for Row in Data["entries"] for P in Row["files"])])
	for Name in list(Paths)[:24]:
		try:
			Page = harness.read_page(Root, Name, Limit=12000, Captured=Captured.get(Name))
			Documents[Name] = dict(text=Page["text"], truncated=Page["next_offset"] is not None)
		except (OSError, ValueError):
			Data["warnings"].append("Preview unavailable: " + Name)
	return dict(Data, documents=Documents, omitted=len(Paths) - len(Documents))


def export(Roots, Output):
	if(Output.suffix.lower() != ".html" or Output.is_symlink() or Output.exists()):
		raise ValueError("choose a new .html file")
	if(any(Output.resolve().is_relative_to(Root) for Root in Roots)):
		raise ValueError("choose a snapshot outside the source projects")
	Template = (harness.HERE.parent / "assets" / "observatory.html").read_text(encoding="utf-8")
	Data = dict(at=harness.state.utc_now(), projects=[snapshot(P) for P in Roots],
		hints=harness.start_project.hints("zh"))
	Encoded = json.dumps(Data, ensure_ascii=False).replace("<", "\\u003c")
	with Output.open("x", encoding="utf-8", newline="\n") as File:
		File.write(Template.replace("<!--SNAPSHOT-->", Encoded))
	return harness.result(path=str(Output.resolve()), projects=len(Roots), at=Data["at"])
