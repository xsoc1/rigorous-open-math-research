"""Writing preferences belong to the local Desk workspace, not to a research repository."""
import json
import re
import uuid

import research_state as state
from start_project import REFERENCES

VERSION = "0.3.0-candidate.14"
REVISION = "39c77c891290b097ff5e1e65e73dca70d01c665d"
LIMIT = 131072


def content(Text):
	Text = Text.lstrip("\ufeff").replace("\r\n","\n")
	if(not Text.strip() or "\0" in Text or len(Text.encode("utf8"))>LIMIT):
		raise ValueError("请选择非空的 UTF-8 文本，最大 128 KB。")
	return Text


def options(Folder, Data):
	Choices = {"builtin":dict(name="内置 · math-writing",version=VERSION,revision=REVISION,
		file=str(REFERENCES/"writing-language.md"))}
	for Key in ("official","personal"):
		if(Key not in Data):
			continue
		Entry = Data[Key]
		if(not re.fullmatch("[0-9a-f]{32}",Entry["id"])):
			raise ValueError("语言标准记录无效。")
		File = state.inside(Folder,Entry["id"]+"/language.md")
		Available = File.is_file() and (Key!="official" or (File.parent/"research-standards.md").is_file())
		Choices[Key] = dict(name=Entry["name"],file=str(File),available=Available)
		if(Key=="official"):
			Choices[Key].update(version=Entry["version"],revision=Entry["revision"])
	return dict(selected=Data.get("selected","builtin"),choices=Choices)


def preview(Cache):
	Folder = state.inside(Cache,"writing")
	Raw = state.read_optional(Folder/"selection.json")
	return options(Folder,json.loads(Raw) if Raw else {})


def for_project(Root):
	# Only a registered project may see local choices. Others get the built-in text.
	if(Root is not None):
		import agent_review
		Cache = agent_review.registered_workspace(Root)
		if(Cache is not None):
			return active(Cache)
	return dict(source="builtin",file=str(REFERENCES/"writing-language.md"))


def active(Cache):
	View = preview(Cache)
	Key = View["selected"]
	Item = View["choices"][Key]
	if(not Item.get("available",True)):
		raise ValueError("所选语言标准的副本缺失，请在插件中重新选择。")
	return dict(source=Key,file=Item["file"])


def save(Cache, Key, Text=None, Name="", Release=None, Guide=None):
	Folder = state.inside(Cache,"writing")
	File = Folder/"selection.json"
	with state.writer_lock(Folder/"selection.lock"):
		Old = state.read_optional(File)
		Data = json.loads(Old) if Old else {}
		if(Text is not None):
			Id = uuid.uuid4().hex
			Snapshot = Folder/Id
			Entry = dict(id=Id,name=Name)
			if(Key=="official"):
				Entry.update(version=Release["version"],revision=Release["revision"])
				state.preserve_blob(Snapshot/"research-standards.md",content(Guide).encode("utf8"))
			state.preserve_blob(Snapshot/"language.md",content(Text).encode("utf8"))
			Data[Key] = Entry
		else:
			Choice = options(Folder,Data)["choices"].get(Key)
			if(not Choice or not Choice.get("available",True)):
				raise ValueError("所选语言标准不可用。")
		if(not (Release and Data.get("selected")=="personal")):
			Data["selected"] = Key
		state.atomic_write(File,state.json_bytes(Data),Old)
	return options(Folder,Data)
