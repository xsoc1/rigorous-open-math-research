"""One replaceable, private staging plan per project in a trusted workspace.

Keep only derived text, never an executable checkout, an approval, or copies of
input files. A confirmation selects the exact receipt. Its actual checkout and
CI checks always run independently of this optimization.
"""
from pathlib import Path
import json

import project_modules as modules
import public_delivery as public
import research_notes as notes
import research_state as state
import storage_files
from agent_review import ensure, store
from flow_exchange import fingerprint
from flow_survey import inputs
from reading_materials import local

LIMIT = 8_000_000


def location(Workspace, Root):
	if(not Workspace):
		return None
	Home = storage_files.absolute(Workspace,Missing=True)
	if(Home.is_relative_to(Root)):
		return None
	return local(Home,"delivery-plans/"+store(Home,Root).name+".json")


def identity(Group, Branch, Account):
	"""Compute only over the chosen closure, not unrelated dirty projects."""
	View = Group.view
	Book = View.survey
	Sections = {S["title"]:inputs(View.root,Book.basis[S["title"]])
		for S in Group.survey if S["action"]!="deferred"}
	Files = {N:Group.verified.get(N) or state.digest(B) for N,B in Group.paths.items()}
	Package = Path(__file__).resolve().parent.parent/".codex-plugin/plugin.json"
	Version = json.loads(Package.read_bytes())["version"]
	return fingerprint(dict(tool=Version,root=str(View.root),workspace=str(View.workspace),
		cache=str(View.plan_home),base=View.base,head=Group.commit,
		repository=Group.repository,branch=Branch,account=Account,roots=Group.keys,
		claims=Group.records,files=Files,selection=Group.describe(),sections=Sections))


def restore(Where, Confirm, Identity, Group, Folder):
	if(not Where or not Confirm or not Where.is_file()):
		return
	Record = storage_files.document(Where,LIMIT)
	if(fingerprint(Record)!=Confirm):
		return  # A later preview may have replaced this slot. Rebuild from scratch.
	ensure(Record.get("inputs")==Identity,"本批材料、账号或基线已变化，请重新预览")
	Allowed = {".gitignore","research_map.md","REPRODUCE.md",public.PAGE,"lakefile.toml",
		"state/claims.json","state/materials.json",notes.INDEX,notes.PAPER}
	Allowed.update(modules.RESULTS+K+"/claim.json" for K in Group.selected)
	Allowed.update(Group.chapters)
	Allowed.update(Group.view.survey.sync_path(N) for N in Group.chapters)
	Derived = Record["generated"]
	ensure(Derived.keys()<=Allowed and not Derived.keys() & Group.paths.keys(),"交付计划的文件范围有误")
	ensure(set(Record["claims"])==set(Group.selected),"交付计划所指的稿件已变化，请重新预览")
	for Name,Data in Group.paths.items():
		Dest = local(Folder,Name)
		state.atomic_write(Dest,Data,state.NEW_FILE)
	for Name,Text in Derived.items():
		if(Name==".gitignore"):
			ensure(local(Folder,Name).read_bytes()==Text.encode("utf8"),"公开文件范围与预览不同")
		else:
			state.atomic_write(local(Folder,Name),Text.encode("utf8"))
	return Record["claims"],Record["reading"],[*Group.paths,*Derived]


def seal(Where, Identity, Detail, Group, Folder, Confirm):
	# All selected originals were checked and included in Identity. Verify that
	# staging preserved them byte for byte; only generated files need a copy.
	Generated = {}
	for Name in Detail["paths"]:
		Raw = local(Folder,Name).read_bytes()
		if(Name in Group.paths):
			ensure(Raw==Group.paths[Name],"候选原件与所选版本不同："+Name)
		else:
			Generated[Name] = Raw.decode("utf8")
	Record = dict(inputs=Identity,checks=fingerprint(Detail),claims=Detail["claims"],
		reading=Detail["reading"],generated=Generated)
	Encoded = state.json_bytes(Record)
	Detail["token"] = state.digest(Encoded)
	if(Confirm):
		ensure(Confirm==Detail["token"],"本批材料或基线已变化，重新预览")
	elif(Where and Detail["checks"]["ok"] and len(Encoded)<=LIMIT):
		state.atomic_write(Where,Encoded)
		return True
	return False
