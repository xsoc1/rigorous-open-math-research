"""Compare the connected upstream, then fast-forward only an explicitly confirmed clean default branch."""
import os
import re
from pathlib import Path

import github_board as board
import integration
import pr_review
from agent_review import ensure, state


def local_state(Root, Config):
	Branch = board.branch(Root)
	ensure(Branch["head"] and Branch["name"]==Config["base"],"请先在本地切换到默认分支 "+Config["base"]+"，工作分支不会被修改")
	Origin = integration.git(Root,"remote","get-url","origin").strip()
	ensure(Origin.startswith(("https://github.com/","git@github.com:")) and
		board.repo_name(Origin).casefold()==Config["repo"].casefold(),"origin 与所连仓库不一致，请先核对")
	GitDir = Path(integration.git(Root,"rev-parse","--absolute-git-dir").strip())
	ensure(not any((GitDir/N).exists() for N in ("MERGE_HEAD","CHERRY_PICK_HEAD","REVERT_HEAD","rebase-apply",
		"rebase-merge","sequencer","BISECT_START","index.lock")),"本地 Git 操作尚未完成，请先处理")
	ensure(not integration.working(Root),"有本地改动或未跟踪文件，请先保存或移开，再更新")
	return Branch["head"]


def inspect(Root, Config):
	Target = integration.pins(Config,0)["remote"]
	Local = board.branch(Root)
	Head = Local["head"]
	Plan = dict(config=Config,head=Head,remote=Target,branch=Local["name"],allowed=False)
	if(not Head):
		return dict(Plan,message="此文件夹没有本地 Git 提交，仅可对照文件")
	if(Head==Target):
		return dict(Plan,message="本地提交已是上游最新版本")
	try:
		local_state(Root,Config)
	except ValueError as Error:
		return dict(Plan,message=str(Error))
	try:
		Ahead,Behind = map(int,integration.git(Root,"rev-list","--left-right","--count",Head+"..."+Target).split())
	except ValueError:
		# No fetch on preview. A commit not yet present locally can still be compared upstream.
		Delta = pr_review.api("repos/"+Config["repo"]+"/compare/"+Head+"..."+Target+"?per_page=1")
		Ahead,Behind = Delta["behind_by"],Delta["ahead_by"]
	if(Ahead or not Behind):
		return dict(Plan,message="本地与上游已有分歧，请先对照差异" if Behind else "本地有尚未推送的提交")
	return dict(Plan,message="上游新增 "+str(Behind)+" 次提交",allowed=True,behind=Behind)


def apply(Root, Config, Confirmed, Store):
	ensure(Confirmed.get("allowed") is True and Confirmed.get("config")==Config,"请重新检查上游版本")
	Branch = board.validate_ref(Config["base"])
	Target = Confirmed["remote"]
	ensure(re.fullmatch("[0-9a-f]{40}",Target),"无效的上游版本")
	with state.writer_lock(Store/"write.lock"):
		def current():
			ensure(local_state(Root,Config)==Confirmed["head"] and
				integration.pins(Config,0)["remote"]==Target,"本地或上游已变化，请重新检查更新")
		current()
		Options = ("-c","core.hooksPath="+os.devnull,"-c","submodule.recurse=false","-c","credential.interactive=false")
		Ref = "refs/heads/"+Branch
		Tracking = "refs/remotes/origin/"+Branch
		integration.git(Root,*Options,"fetch","--no-tags","--no-auto-maintenance","--no-recurse-submodules",
			"--no-write-fetch-head","--refmap=","origin",Ref+":"+Tracking)
		ensure(integration.git(Root,"rev-parse",Tracking).strip()==Target,"拉取期间上游有新提交，请重新检查")
		current()
		integration.git(Root,*Options,"merge","--ff-only","--no-autostash","--no-overwrite-ignore",Target)
		After = board.branch(Root)
		ensure(After==dict(name=Branch,head=Target),"请在版本历史中核对更新结果")
		return After
