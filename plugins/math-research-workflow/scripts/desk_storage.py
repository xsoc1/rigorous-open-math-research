"""On-demand workspace storage. Only a still-current preview authorizes a change."""
from contextlib import ExitStack
import os
import errno
from pathlib import Path
import shutil
import uuid
import zipfile
import zlib

import research_state as state
import storage_catalog as catalog
import storage_vault as vault
from reading_materials import local
from storage_files import (absolute, document, ordinary, protected_path, require, RUN, store_root,
	workspace_path, write_record)

SCHEMA = "mathdesk/storage-v1"
ACTIONS = {"tidy","restore","recover","empty","deduplicate"}
FAILURES = catalog.ERRORS+(zipfile.BadZipFile,zlib.error,RuntimeError,EOFError)


def policy(Home):
	return catalog.generation(Home) is not None


def failure_message(Error):
	if(isinstance(Error,(zipfile.BadZipFile,zlib.error,EOFError))):
		return "压缩包损坏或不完整。请在“位置”核对归档路径，用同一批次的完整备份替换后重试。"
	if(isinstance(Error,OSError) and Error.errno==errno.ENOSPC):
		return "磁盘剩余空间不足。腾出空间后，在“归档与恢复”中处理中断。"
	return str(Error)[:450] or "原件或版本信息不完整"


def scan(Workspace, Project, Source=None):
	import lean_profiles
	Report = catalog.inspect(Workspace,Project,Source)
	Home = store_root(Workspace)
	Records = catalog.history(Home)
	for Row in Records:
		Row["copyPath"] = str(vault.stored(Home,Row))
	Report.update(history=Records,automatic=policy(Home),
		workspace=str(Workspace),environments=lean_profiles.listing(Home))
	return Report


def selected(Report, Ids):
	Found = {}
	for Item in Report["items"]:
		Key = Item["id"]
		if(Key in Ids):
			require(Key not in Found,"批次编号重复，请缩小范围")
			require(Item["status"] in ("archive","reclaim"),Item["title"]+" · "+Item["reason"])
			Found[Key] = Item
	require(Found.keys()==set(Ids),"所选批次已变化或不在本次范围内")
	return [Found[K] for K in Ids]


def confirm_plan(Workspace, Project, Source, Action, Ids):
	Home = store_root(Workspace)
	Tasks = []
	if(Action=="tidy"):
		Report = catalog.inspect(Workspace,Project,Source,Fresh=True)
		Tasks = [catalog.prepare(I) for I in selected(Report,Ids)]
	else:
		require(Source is None,"从工作区的恢复记录操作")
		for Key in Ids:
			R = vault.load(Home,Key)
			Eligible = (R["phase"] in vault.PENDING if Action=="recover" else
				R["phase"]=="restored" and R["kind"]=="batch" if Action=="deduplicate" else
				R["phase"]=="quarantined" if Action=="empty" else R["phase"] in ("archived","quarantined"))
			require(Eligible,"记录不处于可操作的状态")
			Original = vault.origin(Home,R)
			if(Action=="deduplicate"):
				vault.redundant(Home,R)
			if(Action=="restore"):
				require(not os.path.lexists(Original),"原路径已占用，不能覆盖："+str(Original))
			if(R["phase"] not in vault.PENDING):
				ordinary(vault.stored(Home,R))
			Tasks.append(dict(R,version=state.digest(state.json_bytes(R))))
	return Tasks


def public(Task):
	return {K:V for K,V in Task.items() if K in ("kind","id","title","claim","targets","count","size","path","stored","project","phase","allocated","section")}


def locks(Stack, Home, Workspace, Project, Tasks):
	# Always use non-blocking writer locks. A storage request never cancels another worker.
	if(any(T["kind"]=="cache" for T in Tasks)):
		Stack.enter_context(state.writer_lock(local(Workspace,"library.lock")))
	if(any(T["kind"]=="batch" for T in Tasks)):
		from storage_access import lease, project_lease
		Stack.enter_context(lease(Workspace,Exclusive=True))
		Projects = catalog.projects(Workspace,Project,catalog.tracked(Home))
		Projects.update(Path(T["project"]) for T in Tasks if T.get("project"))
		Projects.update(Path(P) for T in Tasks for P in T.get("projects",[]))
		for P in sorted(Projects):
			if(not P.is_dir()):
				continue
			absolute(P)
			Stack.enter_context(project_lease(P,Exclusive=True))
			for Name in ("lean-step.lock","claims.lock","lean-return.lock"):
				L = local(P,".research-state/"+Name)
				if(L.is_file()):
					ordinary(L)
					Stack.enter_context(state.file_lock(L))


def apply(Workspace, Project, Source, Tasks, Action):
	Home = store_root(Workspace)
	Results = []
	Errors = []
	Withheld = 0
	Saved = 0
	Devices = {P.stat().st_dev:P for P in [Workspace,*(Path(T["path"]).parent for T in Tasks)]}
	Start = {K:shutil.disk_usage(P).free for K,P in Devices.items()}
	with ExitStack() as Stack:
		locks(Stack,Home,Workspace,Project,Tasks)
		for Task in Tasks:
			def check(Executing=None):
				[Item] = selected(catalog.inspect(Workspace,Project,Source,Fresh=True,Executing=Executing),[Task["id"]])
				require(all(Task.get(K)==Item.get(K) for K in ("path","seal","project","claim","targets","size","projects")),
					"引用或封装版本在整理期间变化，原件保留")
			try:
				Row = vault.apply_one(Home,Task,Action,check)
				Results.append(Row)
				if(Row["phase"]=="archived"):
					Saved += Row["size"]-(0 if Row["reused"] else Row["stored"])
				elif(Row["phase"]=="quarantined"):
					Withheld += Row["size"]
				elif(Row["phase"]=="purged" and Action!="recover"):
					Saved += Row.get("stored",Row["size"])
			except FAILURES as Error:
				Errors.append(dict(title=Task["title"],reason=failure_message(Error)))
				break
	return dict(status="partial" if Errors else "completed",action=Action,results=Results,errors=Errors,
		remaining=len(Tasks)-len(Results),saved=Saved,quarantined=Withheld,
		freeChange=sum(shutil.disk_usage(P).free-Start[K] for K,P in Devices.items()))


def dispatch(Workspace, Project, Body, Source, Confirm, Automatic=None):
	Op = Body["operation"]
	require(isinstance(Op,str) and Op in ACTIONS|{"scan","policy"},"未知的存储操作")
	require(Body.keys()<={"operation","ids","automatic","scope"},"请只选择目录或登记编号")
	require(not protected_path(Workspace) and (Project is None or not Workspace.is_relative_to(Project)),
		"存储区须独立于 Git 仓库和研究项目")
	Home = store_root(Workspace,Create=True)
	if(Op=="scan"):
		require(Confirm is None,"分析不需要确认")
		return scan(Workspace,Project,Source)
	with state.writer_lock(local(Home,"mutation.lock")):
		Context = dict(operation=Op,workspace=str(Workspace),project=str(Project or ""),folder=str(Source or ""))
		if(Automatic is not None):
			require(Op=="tidy" and catalog.generation(Home)==Automatic,"自动归档设置已变化，保留原件")
			Records = catalog.tracked(Home)
			for Key in Body["ids"]:
				Row = Records[Key]
				require(Row.get("generation")==Automatic and Row.get("managed") is True and
					Row["project"]==str(Project) and Path(Row["path"])==Project.parent/"MathDesk-evidence"/Key,
					"不是本次授权的新核验批次")
			Context["generation"] = Automatic
		if(Op=="policy"):
			require(type(Body.get("automatic")) is bool and not Source,"请选择自管批次的归档方式")
			Context.update(automatic=Body["automatic"],before=catalog.generation(Home))
			Tasks = []
		else:
			Ids = Body["ids"]
			require(isinstance(Ids,list) and 0<len(Ids)<=100 and all(isinstance(K,str) for K in Ids)
				and len(set(Ids))==len(Ids),"请选择 1 至 100 个不同的批次")
			Tasks = confirm_plan(Workspace,Project,Source,Op,Ids)
		Token = state.digest(state.json_bytes(dict(Context,tasks=Tasks)))
		if(Confirm is None):
			return dict(status="preview",action=Op,token=Token,items=[public(T) for T in Tasks],
				total=sum(T["size"] for T in Tasks),automatic=Context.get("automatic"))
		require(Token==Confirm,"材料、引用或预览已变化，请重新分析并确认")
		if(Op=="policy"):
			write_record(Home,"policy.json",dict(archiveRegistered=Context["automatic"],generation=uuid.uuid4().hex))
			return dict(status="completed",action=Op,automatic=Context["automatic"],results=[])
		return apply(Workspace,Project,Source,Tasks,Op)


def execute(Workspace, Project, Body, *, Source=None, Confirm=None, Automatic=None):
	try:
		Workspace = absolute(Workspace,Missing=True)
		if(Project):
			Project = absolute(Project)
		if(Source):
			Source = absolute(Source)
		Result = dispatch(Workspace,Project,Body,Source,Confirm,Automatic)
		return dict(schema=SCHEMA,**Result)
	except FAILURES as Error:
		return dict(schema=SCHEMA,status="blocked",error=failure_message(Error))


def after_registration(Workspace, Project, Claims):
	"""An explicit workspace policy applies only to our own new, sealed outputs."""
	Home = store_root(Workspace)
	Generation = catalog.generation(Home)
	if(not Generation):
		return None
	Managed = {K for K,T in catalog.tracked(Home).items() if T.get("managed") is True
		and T.get("generation")==Generation and T["project"]==str(Project)}
	if(not Managed):
		return None
	Report = catalog.inspect(Workspace,Project,Fresh=True)
	Ids = [R["id"] for R in Report["items"] if R["status"]=="archive" and R.get("claim") in Claims
		and R["project"]==str(Project) and R["id"] in Managed and Path(R["path"]).parent==Project.parent/"MathDesk-evidence"]
	if(not Ids):
		return None
	Body = dict(operation="tidy",ids=Ids)
	Preview = execute(Workspace,Project,Body,Automatic=Generation)
	if(Preview["status"]!="preview"):
		return Preview
	return execute(Workspace,Project,Body,Confirm=Preview["token"],Automatic=Generation)


def arguments(Sub):
	Command = Sub.add_parser("storage",help="inspect, archive or restore local verification runs")
	Command.add_argument("operation",choices=sorted(ACTIONS|{"scan","policy"}))
	Command.add_argument("--project",type=Path,help="project containing approved deliveries")
	Command.add_argument("--workspace",type=Path,help="trusted local workspace (defaults to the Desk location)")
	Command.add_argument("--source",type=Path,help="explicit local output folder; never a path from a project file")
	Command.add_argument("--id",dest="ids",action="append",help="selected run or recovery ID, repeatable")
	Command.add_argument("--automatic",choices=("on","off"),help="archive only newly registered managed runs")
	Command.add_argument("--confirm",help="token from a preview of the very same selection")


def cli(Args):
	Body = dict(operation=Args.operation,ids=Args.ids or [])
	if(Args.automatic):
		Body["automatic"] = Args.automatic=="on"
	return execute(workspace_path(Args.workspace),Args.project,Body,Source=Args.source,Confirm=Args.confirm)
