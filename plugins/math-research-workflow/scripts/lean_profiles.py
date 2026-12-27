"""Explicit local toolchain registrations. Never install or run a dependency's build."""
from pathlib import Path
import os
import platform
import re
import shutil
import subprocess

import research_state as state
from storage_files import (absolute, directory, document, local, ordinary, require, small,
	store_root, workspace_path, write_record)
from storage_vault import fingerprint


def arguments(Sub):
	Command = Sub.add_parser("environment",help="share a trusted prebuilt Lean environment without copying it")
	Command.add_argument("operation",choices=("list","register","forget"))
	Command.add_argument("--name",help="local profile, independent of the project")
	Command.add_argument("--sdk",type=Path,help="trusted installed SDK folder containing bin/lean and bin/lake")
	Shared = Command.add_mutually_exclusive_group()
	Shared.add_argument("--library",type=Path,help="trusted pinned Git checkout and its prebuilt Lake packages")
	Shared.add_argument("--packages-from",type=Path,help="only the prebuilt packages in a trusted Lake lockfile, not the project's own outputs")
	Command.add_argument("--workspace",type=Path)
	Command.add_argument("--confirm",help="token from the registration/removal preview")


def name_of(Name):
	require(isinstance(Name,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}",Name),
		"环境名称限 48 个字母、数字、下划线和连字符")
	return "environments/"+Name.lower()+".json"


def listing(Home):
	Folder = local(Home,"environments")
	if(not Folder.is_dir()):
		return []
	Items = []
	for File in sorted(Folder.glob("*.json")):
		Data = document(local(Folder,File.name))
		Items.append(dict(name=Data["name"],toolchain=Data["toolchain"],sdk=Data["sdk"],
			library=Data.get("library"),packages=len(Data["paths"]),platform=Data["platform"]))
	return Items


def command(Args, Cwd):
	Env = {K:V for K,V in os.environ.items() if not K.upper().startswith(("GIT_","LEAN_"))}
	Env.update(GIT_NO_LAZY_FETCH="1",GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0")
	R = subprocess.run(Args,cwd=Cwd,env=Env,capture_output=True,timeout=40,**state.hidden_child_options())
	require(R.returncode==0,"无法确认工具或依赖版本："+str(Cwd))
	return R.stdout.decode("utf-8").strip()


def revision(Folder):
	Git = shutil.which("git")
	require(Git and (Folder/".git").exists(),"请选择由 Git 固定的依赖目录")
	Args = [Git,"--no-replace-objects","-c","core.fsmonitor=false","-c","core.longpaths=true"]
	Rev = command(Args+["rev-parse","--verify","HEAD"],Folder)
	require(not command(Args+["status","--porcelain","--untracked-files=no","--ignore-submodules=all"],Folder),
		"依赖有尚未提交的修改："+str(Folder))
	return Rev


def binaries(Sdk):
	Ext = ".exe" if os.name=="nt" else ""
	return [local(Sdk,"bin/"+Name+Ext) for Name in ("lean","lake")]


def describe(Name, Sdk, Library, PackagesOnly=False):
	Sdk = absolute(Sdk)
	Lean,Lake = binaries(Sdk)
	Pins = {F.name:fingerprint(F) for F in (Lean,Lake)}
	Version = command([Lean,"--version"],Sdk)
	Match = re.search(r"version (\d+\.\d+\.\d+(?:-rc\d+)?),",Version)
	require(Match and "Lean version "+Match[1]+")" in command([Lake,"--version"],Sdk),"Lean 与 Lake 版本不一致")
	Pin = "leanprover/lean4:v"+Match[1]
	Data = dict(name=Name,sdk=str(Sdk),toolchain=Pin,version=Version,binaries=Pins,
		platform=platform.system()+"-"+platform.machine(),paths=[],revisions={})
	if(Library):
		Root = absolute(Library)
		Manifest = local(Root,"lake-manifest.json")
		require(small(local(Root,"lean-toolchain"),1024).decode("utf-8-sig").strip()==Pin,"依赖与 SDK 的工具链不同")
		Data.update(library=str(Root),lock=fingerprint(Manifest),packages_only=PackagesOnly)
		Spec = document(Manifest)
		require(Spec.get("packagesDir",".lake/packages")==".lake/packages","仅支持本地固定的 Lake 包目录")
		Paths = []
		if(not PackagesOnly):
			Data["revisions"]["."] = revision(Root)
			Paths.append(Root)
		for Package in Spec["packages"]:
			Id = Package["name"]
			require(Package.get("type")=="git" and re.fullmatch(r"[\w.-]+",Id)
				and Id not in (".","..") and Id not in Data["revisions"],"依赖未固定或名称重复")
			Folder = absolute(local(Root,".lake/packages/"+Id))
			Rev = revision(Folder)
			require(Rev==Package["rev"],"依赖提交与清单不同："+Id)
			Data["revisions"][Id] = Rev
			Paths.append(Folder)
		for F in Paths:
			Build = local(F,".lake/build/lib/lean")
			if(Build.is_dir()):
				Data["paths"].append(str(Build))
		require(Data["paths"] and (PackagesOnly or str(Root/".lake/build/lib/lean") in Data["paths"]),"没有已编译的依赖入口")
	return Data


def cli(Args):
	Home = store_root(workspace_path(Args.workspace),Create=True)
	if(Args.operation=="list"):
		return dict(environments=listing(Home))
	Name = name_of(Args.name)
	File = local(Home,Name)
	if(Args.operation=="register"):
		require(Args.sdk and not os.path.lexists(File),"请指定可信 SDK 和新的环境名称")
		Data = describe(Args.name,Args.sdk,Args.library or Args.packages_from,bool(Args.packages_from))
	else:
		Data = document(File)
	Token = state.digest(state.json_bytes([str(Home),Args.operation,Data]))
	if(not Args.confirm):
		return dict(status="preview",operation=Args.operation,token=Token,environment=Data)
	require(Token==Args.confirm,"环境或选择已变化，请重新预览")
	with state.writer_lock(local(Home,"mutation.lock")):
		if(Args.operation=="register"):
			directory(Home,"environments")
			state.atomic_write(File,state.json_bytes(Data),None)
		else:
			require(document(File)==Data,"环境已变化")
			File.unlink()  # Only the workspace registration. Never the SDK or compiled library.
	return dict(status="completed",operation=Args.operation,name=Data["name"])


def resolve(Home, Project, Args):
	"""Existing explicit tools and search paths keep their original contract."""
	Name = getattr(Args,"environment",None)
	Explicit = (Args.lean,Args.lake)!=("lean","lake") or os.getenv("LEAN_PATH") or os.getenv("LEAN_SRC_PATH")
	if(Name):
		require(not Explicit,"共享环境与指定工具或搜索路径冲突，请只选一种")
	elif(Explicit or not getattr(Args,"managed_output",False)):
		return None
	Tool = local(Project,"lean-toolchain")
	Spec = local(Project,"lake-manifest.json")
	Pin = small(Tool,1024).decode("utf-8-sig").strip() if Tool.is_file() else None
	Lock = fingerprint(Spec) if Spec.is_file() else None
	if(not Name):
		Choices = [R["name"] for R in listing(Home) if R["toolchain"]==Pin and
			document(local(Home,name_of(R["name"]))).get("lock")==Lock]
		if(not Choices):
			return None
		require(len(Choices)==1,"有多个匹配环境，请明确指定 --environment")
		[Name] = Choices
	Profile = document(local(Home,name_of(Name)))
	require(Profile["toolchain"]==Pin and (not Lock or Profile.get("lock")==Lock),
		"本项目的工具链或依赖版本与共享环境不同")
	verify(Profile)
	Sdk = Path(Profile["sdk"])
	require(not (Project/".lake/build/lib/lean").exists() and not (Project/".lake/packages").exists(),
		"共享环境请使用独立源码目录，避免混入项目编译输出")
	Args.lean,Args.lake = map(str,binaries(Sdk))
	Args.direct = True
	return Profile


def verify(Profile):
	Sdk = absolute(Profile["sdk"])
	for F in binaries(Sdk):
		require(fingerprint(F)==Profile["binaries"][F.name],"工具已变化，请重新核对环境")
	require(describe(Profile["name"],Sdk,Profile.get("library"),Profile.get("packages_only",False))==Profile,"共享依赖已变化，不能沿用旧绑定")


def environment(Profile):
	Env = os.environ.copy()
	if(Profile["paths"]):
		Env["LEAN_PATH"] = os.pathsep.join(Profile["paths"])
	Env["PATH"] = str(Path(Profile["sdk"])/"bin")+os.pathsep+Env.get("PATH","")
	return Env


def configure(Root, Args):
	from storage_files import protected_path
	if(Args.managed_output and Args.output):
		raise ValueError("--managed-output 与 --output 只能选择一个")
	if(Args.environment and not (Args.managed_output or Args.output)):
		raise ValueError("使用共享环境时请明确指定核验输出")
	if(Args.workspace or Args.environment or Args.managed_output):
		Workspace = workspace_path(Args.workspace)
		require(not protected_path(Workspace) and not Workspace.is_relative_to(Root),"请选择项目以外的本机工作区")
		Args.workspace = Workspace
		if(Args.managed_output):
			# The submission reader only accepts batches beneath the research
			# project's parent. Register them centrally, never widen that boundary.
			require(Root.parent!=Root.parent.parent and not protected_path(Root.parent),"请为自管输出选择独立的项目上级目录")
			import storage_catalog
			Args.archive_generation = storage_catalog.generation(store_root(Workspace,Create=True))
			Args.output = directory(Root.parent,"MathDesk-evidence")


def note_run(Project, Folder, Goal, Args):
	"""Old callers need no Desk and do not depend on the storage index being writable."""
	import agent_review
	import storage_catalog
	try:
		Workspace = getattr(Args,"workspace",None) or agent_review.registered_workspace(Project)
		if(Workspace):
			storage_catalog.track(Workspace,Project,Folder,Goal,Managed=getattr(Args,"managed_output",False),
				Generation=getattr(Args,"archive_generation",None))
	except storage_catalog.ERRORS as Error:
		return "存储登记未完成，可在存储管理中选择输出目录："+str(Error)[:180]


def bind_command(Action, Args, Rest):
	"""The external agent, never a research file, selects the trusted environment."""
	Home = store_root(workspace_path(Args.workspace))
	Profile = document(local(Home,name_of(Args.environment)))
	verify(Profile)
	require(not os.getenv("LEAN_PATH") and not os.getenv("LEAN_SRC_PATH"),"请勿混用共享环境和其他 Lean 搜索路径")
	os.environ.update(environment(Profile))
	if(Action=="develop"):
		require(not any(S.split("=")[0] in ("--lean","--lake") for S in Rest),"请勿混用两个工具链")
		Lean,Lake = binaries(Path(Profile["sdk"]))
		Rest[:0] = ["--direct","--lean",str(Lean),"--lake",str(Lake)]
	return Rest
