"""Local Git history. No network, implicit staging, shell strings or history rewrites."""
import difflib
import os
from pathlib import Path
import re
import shutil
import subprocess

import library
import research_state


def git_bytes(Root, *Args, Input=None):
	Exe = shutil.which("git.exe") or shutil.which("git")
	if(not Exe):
		raise ValueError("未找到 Git. 请安装 Git 后再使用版本功能.")
	Env = {K:V for K,V in os.environ.items() if not K.upper().startswith("GIT_")}
	Env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
	if(not (Root / ".git").exists()):
		raise ValueError("此目录不是 Git 仓库根目录")
	Proc = subprocess.run([Exe, "--literal-pathspecs", "-c", "core.fsmonitor=false", "-c","core.quotePath=false",
		"-c", "core.longpaths=true", "-c", "color.ui=false", *Args], cwd=Root, env=Env,
		input=Input, capture_output=True, timeout=45, **research_state.hidden_child_options())
	if(Proc.returncode):
		raise ValueError(Proc.stderr.decode("utf-8","replace")[:700] or "Git 操作未完成")
	return Proc.stdout


def git(Root, *Args):
	return git_bytes(Root,*Args).decode("utf-8", "replace")


def project_file(Root, Name):
	if(Name in (".gitignore",".gitattributes",".github/pull_request_template.md")):
		return library.harness.local(Root,Name)
	return library.checked(Root,Name)


def history(Root):
	Status = git(Root, "status", "--porcelain=v1", "--branch", "-z", "--no-renames",
		"--untracked-files=all", "--ignore-submodules=all").split("\0")
	Branch = Status.pop(0).removeprefix("## ")
	Rows = []
	try:
		Commits = git(Root, "log", "-n", "25", "--format=%H%x09%as%x09%s", "--no-show-signature", "--")
	except ValueError as Error:
		if("does not have any commits" not in str(Error) and "No commits yet" not in Branch):
			raise
		Commits = ""
	for Line in Commits.splitlines():
		Hash, Day, Title = Line.split("\t", 2)
		Rows.append(dict(id=Hash, date=Day, title=Title))
	Changes = []
	Skipped = 0
	for Line in Status:
		if(not Line):
			continue
		Name = Line[3:]
		try:
			project_file(Root, Name)
		except ValueError:
			Skipped += 1
			continue
		Changes.append(dict(path=Name, flag=Line[:2]))
	return dict(branch=Branch, commits=Rows, changes=Changes, skipped=Skipped)


def difference(Root, Name, Rev):
	Item = project_file(Root, Name)
	if(Rev and not re.fullmatch("[a-f0-9]{40,64}", Rev)):
		raise ValueError("无效版本")
	Before = ""
	if(Rev and git(Root,"ls-tree","--name-only", Rev, "--", Name)):
		Obj = Rev + ":" + Name
		if(int(git(Root,"cat-file","-s",Obj)) > 8_000_000):
			raise ValueError("该版本超过对照大小上限")
		Before = git(Root,"cat-file","blob", Obj)
	if(Item.is_file() and Item.stat().st_size>8_000_000):
		raise ValueError("工作区版本超过对照大小上限")
	After = Item.read_text(encoding="utf-8-sig") if Name.startswith(".") and Item.is_file() else library.read(Root,Name) if Item.is_file() else ""
	Diff = "\n".join(difflib.unified_diff(Before.splitlines(),After.splitlines(),
		fromfile=Rev[:9]+"/"+Name, tofile="工作区/"+Name, lineterm=""))
	return dict(text=Diff[:120000], partial=len(Diff)>120000)


def save(Root, Names, Message, Base):
	if(not isinstance(Names,list) or not Names or not Message.strip() or len(Message)>240):
		raise ValueError("选择变动文件并填写本地版本说明")
	Info = history(Root)
	if((Info["commits"][0]["id"] if Info["commits"] else "") != Base):
		raise ValueError("当前版本已变更, 请先重新对照")
	Allowed = {Entry["path"] for Entry in Info["changes"]}
	if(not all(Name in Allowed for Name in Names)):
		raise ValueError("选择项已变化, 请刷新")
	if(git(Root,"diff","--cached","--name-only","--no-ext-diff","--no-textconv","--")):
		raise ValueError("已有暂存内容, 请先在 Git 中处理. 面板不会覆盖暂存区.")
	for Flag in ("MERGE_HEAD","CHERRY_PICK_HEAD","REVERT_HEAD","rebase-apply","rebase-merge"):
		if((Root / git(Root,"rev-parse","--git-path",Flag).strip()).exists()):
			raise ValueError("有正在进行的 Git 操作, 请先处理")
	# Honor local Git policy and hooks. Only an explicit user click invokes these.
	git(Root,"add","--",*Names)
	try:
		git(Root,"commit","--only","-m",Message.strip(),"--",*Names)
	except Exception as Error:
		raise ValueError("提交未完成, 请检查暂存区: "+str(Error)) from Error
	return git(Root,"rev-parse","HEAD").strip()


def proposal_origin(Root, Key):
	"""Look up the first committed proposal on demand; never attribute uncommitted work to HEAD."""
	import json
	import project_modules as modules
	import github_board
	from reading_materials import local
	if(not (Root/".git").exists() or not re.fullmatch(r"[\w.-]{1,72}",Key)):
		return {}
	Module = modules.RESULTS+Key+"/claim.json"
	Name = Module if local(Root,Module).is_file() else "state/claims.json"
	try:
		History = git(Root,"--no-replace-objects","log","--no-show-signature","--no-ext-diff",
			"--no-textconv","--reverse","--format=%H%x00%an%x00%aI%x00%s","-G",'"proposed_route"', "--",Name)
		for Line in History.splitlines()[:80]:
			Rev,Author,Date,Subject = Line.split("\0",3)
			if(not re.fullmatch("[a-f0-9]{40,64}",Rev)):
				continue
			Obj = Rev+":"+Name
			if(not git(Root,"ls-tree","--name-only",Rev,"--",Name) or int(git(Root,"cat-file","-s",Obj))>1_000_000):
				continue
			Data = json.loads(git_bytes(Root,"cat-file","blob",Obj))
			Rows = [Data] if Name==Module else Data["claims"]
			if(not any(R["id"]==Key and R.get("proposed_route") for R in Rows)):
				continue
			Info = dict(commit=Rev,author=Author[:120],at=Date)
			Repo = github_board.suggestion(Root)
			if(Repo):
				Match = re.search(r"^(?:Merge pull request #([1-9][0-9]*) from )|\(#([1-9][0-9]*)\)$",Subject)
				Info["url"] = "https://github.com/"+Repo+("/pull/"+(Match[1] or Match[2]) if Match else "/commit/"+Rev)
			return Info
	except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired):
		return {}
	return {}
