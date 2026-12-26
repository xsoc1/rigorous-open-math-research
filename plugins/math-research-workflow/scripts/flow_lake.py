"""Maintain named Lake targets in the isolated delivery checkout, never in the study."""
import json
from pathlib import PurePosixPath
import re

import research_state as state
from reading_materials import local


def manual(Reason):
	return dict(status="manual",reason=Reason)


def lean_entries(Papers):
	"""Use registered, checked source files. Do not discover targets by walking the worktree."""
	Entries = {}
	Roots = set()
	Versions = set()
	for Row,Packet in Papers:
		for D in Packet["declarations"]:
			Match = re.search(r"\bversion (\d+\.\d+\.\d+(?:[-+][\w.-]+)?)",D.get("lean_version",""))
			Versions.add(Match[1] if Match else "")
		for Fact in Packet["roots"].values():
			Roots.add(Fact["file"])
		for F in Row["files"]:
			if(F["role"]!="lean"):
				continue
			Path = PurePosixPath(F["path"])
			if(Path.parent.name!="verification" or not re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*\.lean",Path.name)
				or not F.get("sha256") or Packet["files"].get(Path.name)!=F["sha256"]):
				return None
			if(Path.stem in Entries and Entries[Path.stem]!=Path):
				return None
			Entries[Path.stem] = Path
	if(not Roots or not Roots<={P.name for P in Entries.values()}):
		return None
	return Entries,Versions


def integrate(Root, Group, Papers, Protected):
	"""Only append flat libraries to an existing compatible declarative package."""
	File = local(Root,"lakefile.toml")
	Toolchain = local(Root,"lean-toolchain")
	if(not File.is_file() or not Toolchain.is_file() or local(Root,"lakefile.lean").exists()):
		return manual("请按各稿复现说明构建。项目根目录没有可直接维护的 Lake TOML 工程。")
	if("lakefile.toml" in Protected):
		return manual("根配置绑定了已有核验材料，请由维护者另行接入。")
	Selection = lean_entries(Papers)
	if(not Selection):
		return manual("有嵌套模块或独立源码目录，请核对各稿的模块路径。")
	Entries,Versions = Selection
	Tool = Toolchain.read_text(encoding="utf-8-sig").strip()
	if(not all(Versions) or len(Versions)!=1 or Tool!="leanprover/lean4:v"+next(iter(Versions))):
		return manual("核验使用的 Lean 版本与根工程不同，请按各稿指定环境复现。")
	try:
		import tomllib
	except ImportError:
		try:
			import tomli as tomllib
		except ImportError:
			return manual("Python 3.10 请安装 tomli 或使用自带运行时的 MathDesk 解析根配置。")
	Old = File.read_bytes()
	try:
		Config = tomllib.loads(Old.decode("utf-8-sig"))
	except (ValueError,RecursionError):
		return manual("无法解析 lakefile.toml，请检查根配置。")
	Libs = Config.get("lean_lib",[])
	Others = ("require","lean_exe","extern_lib","target")
	if(not isinstance(Config.get("name"),str) or Config.get("srcDir",".")!="."
		or not all(isinstance(Config.get(K,[]),list) and all(isinstance(R,dict) and
			isinstance(R.get("name"),str) for R in Config.get(K,[])) for K in (*Others,"lean_lib"))
		or any("roots" in L or "globs" in L or not isinstance(L.get("srcDir","."),str) for L in Libs)):
		return manual("根工程自定义了源码布局或构建目标，请核对模块归属。")
	External = {Name.split(".")[0] for Name in Group.external}
	Packages = {D["name"].casefold() for D in Config.get("require",[])}
	if(any(N not in ("Init","Lean","Std","Lake") and N.casefold() not in Packages for N in External)):
		return manual("根工程没有明确列出全部外部依赖，请按各稿环境复现。")
	Defined = {L["name"]:PurePosixPath(L.get("srcDir","."))/(L["name"]+".lean") for L in Libs}
	Reserved = {C["name"].casefold() for K in Others for C in Config.get(K,[])}
	Reserved.update(("init","std","lean","lake","mathlib",Config["name"].casefold()))
	Known = {N.casefold() for N in Defined}
	if(len(Known)!=len(Libs)):
		return manual("根工程已有重名目标，请核对模块归属。")
	Add = []
	for Name,Path in sorted(Entries.items()):
		Pin = local(Root,(Path.parent/"lean-toolchain").as_posix())
		if(Pin.is_file() and Pin.read_text(encoding="utf-8-sig").strip()!=Tool):
			return manual("稿件与根目录指定了不同的 Lean 工具链，请单独复现。")
		if(Defined.get(Name)==Path):
			continue
		if(Name.casefold() in Known|Reserved):
			return manual("目标 "+Name+" 已有其他来源，请核对名称和源码路径。")
		Known.add(Name.casefold())
		Add.append(dict(name=Name,srcDir=Path.parent.as_posix()))
	for Name,Path in Group.imports.items():
		if(Entries.get(Name,Defined.get(Name))!=PurePosixPath(Path)):
			return manual("请先核对本地依赖 "+Name+" 的构建入口。")
	if(Add):
		End = "\r\n" if b"\r\n" in Old else "\n"
		Extra = "".join(End+"[[lean_lib]]"+End+"name = "+json.dumps(L["name"])+End+
			"srcDir = "+json.dumps(L["srcDir"],ensure_ascii=False)+End for L in Add)
		New = Old+(b"" if Old.endswith(b"\n") else End.encode())+Extra.encode()
		try:
			if(tomllib.loads(New.decode("utf-8-sig"))!=dict(Config,lean_lib=Libs+Add)):
				return manual("请手动合并 Lake 目标，保留既有配置。")
		except (ValueError,RecursionError):
			return manual("根工程的 TOML 表不能追加，请手动合并 Lake 目标。")
		state.atomic_write(File,New,Old)
	Targets = sorted(Entries.keys()-Group.imports.keys()) or sorted(Entries)
	return dict(status="configured",added=[L["name"] for L in Add],targets=Targets,command="lake build "+" ".join(Targets))
