"""Classify selected local storage without opening executables or following receipt paths."""
from collections import Counter, defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

import research_state as state
from reading_materials import local
from storage_files import (absolute, allocation, directory, document, inventory, linked, ordinary, protected_path,
	require, RUN, small, stamp, store_root, TOKEN, write_record)
import storage_vault as vault

BATCH = "development-result.json"
INPUTS = "batch-inputs.json"
ERRORS = (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,sqlite3.Error)
JOB = r"[0-9a-f]{32}\.(?:job\.json|stdout\.log|stderr\.log)"
EXTRAS = re.compile(r"(?:(?:environment/)?"+JOB+r"|(?:headers/DiscoverImports\.lean|review-request\.json|verify\.log|development-result\.json|batch-inputs\.json))")
RECHECK = re.compile(r"rechecks/[0-9a-f]{32}/(?:ResolveImports\.lean|logs/"+JOB+r")")
ROOT_FILES = re.compile(r"(?:logs/"+JOB+r"|DiscoverImports\.lean|LeanVerifyProbe\.lean|InspectRoot\.lean|declaration\.json|input-snapshot\.json|run-manifest\.json|lib/[^:]+(?:\.olean(?:\.server|\.private)?|\.ir(?:\.sig)?))")


def generation(Home):
	File = local(Home,"policy.json")
	if(File.is_file()):
		Policy = document(File)
		Tag = Policy.get("generation")
		if(Policy.get("archiveRegistered") is True and isinstance(Tag,str) and RUN.fullmatch(Tag)):
			return Tag


def track(Workspace, Project, Folder, Goal, *, Managed=False, Generation=None):
	"""Only the trusted caller of the real verifier may grant a new output location."""
	Home = store_root(Workspace,Create=True)
	absolute(Folder)
	require(RUN.fullmatch(Folder.name) and Folder.name==Goal["run"],"核验批次不匹配")
	write_record(Home,"runs/"+Folder.name+".json",dict(path=str(Folder),run=Folder.name,
		project=str(Project),claim=Goal["claim"],status=Goal["status"],managed=Managed,generation=Generation if Managed else None,at=state.utc_now()))


def tracked(Home):
	Rows = {}
	Watch = local(Home,"runs")
	if(Watch.exists()):
		for File in Watch.glob("*.json"):
			Row = document(local(Watch,File.name))
			require(RUN.fullmatch(File.stem) and Row["run"]==File.stem and Path(Row["path"]).name==File.stem,
				"本机核验位置记录不完整，请核对 "+File.name)
			Rows[File.stem] = Row
	return Rows


def registry(Workspace):
	Name = local(Workspace,"workspace.json")
	if(not Name.exists()):
		return []
	Items = document(Name)["projects"]
	require(isinstance(Items,list),"工作区项目索引格式无效")
	return [Path(P) for P in Items]


def projects(Workspace, Project, Records):
	Roots = set(registry(Workspace))
	if(Project):
		Roots.add(Project)
	Roots.update(Path(R["project"]) for R in Records.values())
	return Roots


def check_cache(Home):
	Pathname = local(Home.parent,"library.sqlite3")
	ordinary(Pathname)
	require(not any(os.path.lexists(str(Pathname)+S) for S in ("-journal","-wal","-shm")),"检索索引正在使用")
	with closing(sqlite3.connect(Pathname.as_uri()+"?mode=ro&immutable=1",uri=True)) as Db:
		Rows = Db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall()
		require(len(Rows)==2 and Rows[0]==("index","sqlite_autoindex_materials_1",None)
			and Rows[1][:2]==("table","materials") and
			"".join(Rows[1][2].lower().split())=="createtablematerials(roottext,pathtext,stamptext,bodytext,primarykey(root,path))",
			"不是可重建的 MathDesk 全文索引")


def summary(Folder):
	"""Read the small batch pointer first. Do not trust its output paths as a grant."""
	Doc = document(local(Folder,BATCH))
	Items = Doc["targets"]
	require(isinstance(Items,list) and 0<len(Items)<=2000,"没有可核对的核验目标")
	require(Doc["status"]=="verified" and Doc.get("exact_root_passed") is True and
		Doc["batch"]["current"] is True and not Doc["batch"]["changed"],"未通过、未完成或首轮失败的机验，保留原件")
	require(Path(Doc["batch"]["input_snapshot"])==Folder/INPUTS,"这份记录来自另一位置，不能按当前路径清理")
	require(document(local(Folder,"verify.log"))==Doc,"缺少完整的原始核验日志")
	Facts = {}
	for T in Items:
		Name,Pin = T["id"],T["manifest_sha256"]
		require(isinstance(Name,str) and re.fullmatch(r"[\w][\w.-]{0,127}",Name) and Name not in Facts
			and TOKEN.fullmatch(Pin),"声明编号或版本不完整")
		require(all(T[K] is True for K in ("exact_root_passed","target_list_current","batch_current","manifest_current"))
			and T["evidence_check"]["exact_root_passed"] is True and T["evidence_check"]["manifest_sha256"]==Pin,
			"存在待复核声明："+Name)
		Facts[Name] = Pin
	return Doc,Facts


def inputs(Folder, Doc):
	Raw = small(local(Folder,INPUTS),160_000_000)
	require(state.digest(Raw)==Doc["batch"]["input_snapshot_sha256"],"批次快照已变化")
	Data = json.loads(Raw)
	require(Data["evidence_before"]==Data["evidence_after"] and
		Data["initial"]==Data["before_terminal_rechecks"]==Data["after_terminal_rechecks"],"核验前后的输入不一致")
	return Data


def references(Folder, Index, Fresh):
	"""Cache only discovery hints. A release always rereads all relevant snapshots."""
	File = local(Folder,INPUTS)
	if(not os.path.lexists(File)):
		return []
	Tag = "v2:"+str(stamp(ordinary(File)))
	if(not Fresh and Index is not None):
		Hit = Index.execute("SELECT ids FROM edges WHERE path=? AND stamp=?",(str(File),Tag)).fetchone()
		if(Hit):
			return json.loads(Hit[0])
	Data = document(File,160_000_000)
	# Look at decoded names and values (including paths used as object keys).
	Pattern = re.compile(r"[/\\]([0-9a-f]{32})[/\\]targets[/\\]",re.I)
	def links(Value):
		if(isinstance(Value,str)):
			yield from Pattern.findall(Value)
		elif(isinstance(Value,(list,dict))):
			for Child in Value:
				yield from links(Child)
				if(isinstance(Value,dict)):
					yield from links(Value[Child])
	Ids = sorted({N.lower() for N in links(Data)}-{Folder.name})
	if(not Fresh and Index is not None):
		Index.execute("INSERT OR REPLACE INTO edges VALUES (?,?,?)",(str(File),Tag,json.dumps(Ids)))
	return Ids


def check_targets(Project, Claim, Doc):
	"""A paper can have several batches. Each batch must cover its entire bound list."""
	Pin = Doc["target_list_sha256"]
	require(TOKEN.fullmatch(Pin),"目标清单版本无效")
	# Never open the absolute target path in a run. The registered copy
	# can have moved from the draft to the accepted result's directory.
	Copies = [F for F in Claim["files"] if F["role"]=="build" and F["sha256"]==Pin]
	require(Copies,"未找到本批次在项目中绑定的目标清单")
	Raw = small(local(Project,Copies[0]["path"]),1_000_000)
	require(state.digest(Raw)==Pin,"项目目标清单版本已变化")
	Targets = json.loads(Raw)["targets"]
	require([(T["id"],T["declaration"]) for T in Targets]==
		[(T["id"],T["declaration"]) for T in Doc["targets"]],"原始目标清单与本次批次不完整或不一致")


def check_sources(Folder, Snapshot, Root, Sources, Doc):
	"""Only the approved root and its pinned input snapshot establish source identity."""
	Data = document(local(Folder,Snapshot))
	Input = Data["inputs"]
	Contract = Data["contract"]
	require(Contract["input_file_hashes"].get(Doc["target_list"])==Doc["target_list_sha256"]
		and bool(Contract.get("isolation"))==bool(Doc.get("isolated")),"原运行的目标清单或源码隔离方式不符")
	require(Data["run_id"]==Root["run_id"] and Input==Sources and
		Data["contract"]["declaration"]==Root["declaration"],"批次输入与独审的根快照不符")
	Paths = {K.replace("\\","/"):V for K,V in Input.items()}
	Pins = Root.get("source_inputs") or {}
	require(len(Paths)==len(Input) and Data["contract"]["file"].replace("\\","/")==Root["file"].replace("\\","/")
		and Paths[Root["file"].replace("\\","/")]==Root["source_sha256"]
		and all(Paths[K.replace("\\","/")]==V for K,V in Pins.items()),"独审封装指定的源码不一致")


def manifest_index(Folder, Master, Root):
	"""Read the signed v2 envelope, not the (often very large) Lean declaration graph."""
	Raw = small(local(Folder,Master),256_000_000)
	require(state.digest(Raw)==Root["manifest_sha256"],"原始核验清单被更改")
	# The same compact wire format is used by the two-copy and indexed writers.
	First,Last = b',"target":{',b',"evidence":{'
	Start,End = Raw.find(First),Raw.rfind(Last)
	if(0<Raw.find(b',"build":{')<Start<End and Start==Raw.rfind(First) and End==Raw.find(Last)):
		Raw = Raw[:Start]+Raw[End:]
	require(len(Raw)<=16_000_000,"无法确认这版清单的产物边界，保留原件")
	Index = json.loads(Raw)
	require(Index["schema_version"]==2 and Index["run_id"]==Root["run_id"]
		and Index["exact_root_passed"] is True,"清单与独审的核验编号不符")
	return Index


def check_outputs(Folder, Master, Root, Sources, Isolated, Required, Tree):
	Index = manifest_index(Folder,Master,Root)
	Dir = (Folder/Master).parent
	Evidence = Index["evidence"]
	Project = Path(Index["project_root"])
	# Compare origin strings only. Never dereference paths supplied by a manifest.
	require(Path(Evidence["run_directory"])==Dir and Evidence["snapshot_sha256"]==Root["input_snapshot_sha256"]
		and Index["input_hashes"]==Sources,"原核验位置或输入快照不符")
	if(Isolated):
		require(Project==Folder/"source","隔离源码位置不符")
	else:
		require(Project.is_absolute() and not Project.is_relative_to(Folder) and
			not (Project.name=="source" and RUN.fullmatch(Project.parent.name)) and
			not Evidence.get("isolated_run"),"非隔离批次的源根不符")
	def pin(File, Digest):
		Key = File.relative_to(Folder).as_posix()
		require(TOKEN.fullmatch(Digest) and Required.setdefault(Key,Digest)==Digest,"产物登记不一致："+Key)
	pin(Dir/"declaration.json",Evidence["extraction_sha256"])
	for Name,Digest in Evidence["generated_sources"].items():
		pin(Dir/Name,Digest)
	require(Evidence["compiled_artifacts"] and Index["build"]["commands"],"缺少机器产物清单")
	for Name,Digest in Evidence["compiled_artifacts"].items():
		pin(Path(Name),Digest)
	for Run in Index["build"]["commands"]:
		for Stream in ("stdout","stderr"):
			pin(Path(Run[Stream+"_log"]),Run[Stream+"_sha256"])
		Key = Path(Run["job_record"]).relative_to(Folder).as_posix()
		Record = Tree.get(Key,{})
		require(Key.endswith(".job.json") and TOKEN.fullmatch(Record.get("digest",""))
			and Run["status"]=="passed" and Run["exit_code"]==0,"缺少已完成的编译日志："+Key)
		Raw = small(local(Folder,Key))
		Job = json.loads(Raw)
		require(state.digest(Raw)==Record["digest"] and all(Job[K]==Run[K] for K in
			("job_id","command","cwd","job_record","status","exit_code","stdout_sha256","stderr_sha256")),
			"编译作业与运行清单不一致："+Key)


def audit_files(Folder, Doc, Roots, Tree):
	"""Accept old two-copy and isolated layouts without changing a byte or trusting a badge."""
	Snap = inputs(Folder,Doc)
	After = Snap["evidence_after"]
	Required = {}
	Sources = Snap["initial"]["sources"]
	require(bool(Doc.get("isolated"))==("source" in Tree),"隔离源码目录不符")
	if(Doc.get("isolated")):
		require(Doc["isolated"]["sources"]==Sources,"批次源文件不一致")
	for Pathname,Digest in After.items():
		P = Path(Pathname)
		if(P.is_relative_to(Folder)):
			Name = P.relative_to(Folder).as_posix()
			if(Digest is None):
				require(Name not in Tree,"核验后新增了同名产物："+Name)
			else:
				Required[Name] = Digest
	for T in Doc["targets"]:
		Key,Pin = T["id"],T["manifest_sha256"]
		Root = Roots[Key]
		Run = Root["run_id"]
		require(RUN.fullmatch(Run) and Root["declaration"]==T["declaration"] and
			Root["manifest_sha256"]==Pin,"目标与独审记录不符："+Key)
		Base = "targets/"+Key+"/"
		Master = Base+"lean-verification-runs/"+Run+"/run-manifest.json"
		Required[Master] = Pin
		Latest = Base+"run-manifest.json"
		if(Path(T["manifest"])==Folder/Latest):
			Required[Latest] = Pin
		else:
			require(Path(T["manifest"])==Folder/Master and not (Folder/Latest).exists(),"清单路径或布局不符："+Key)
			Index = document(local(Folder,Base+"run-index.json"))
			require(Index==dict(schema="lean-isolated-run/v1",run_id=Run,manifest_sha256=Pin),"隔离清单入口失效："+Key)
		Snapshot = Base+"lean-verification-runs/"+Run+"/input-snapshot.json"
		Required[Snapshot] = Root["input_snapshot_sha256"]
		require(Tree.get(Master,{}).get("digest")==Pin and Tree.get(Snapshot,{}).get("digest")==Required[Snapshot],
			"根快照不符："+Key)
		check_sources(Folder,Snapshot,Root,Sources,Doc)
		check_outputs(Folder,Master,Root,Sources,bool(Doc.get("isolated")),Required,Tree)
	if(Doc.get("isolated")):
		for Name,Digest in Sources.items():
			Required["source/"+Name.replace("\\","/")] = Digest
	for Name,Digest in Required.items():
		require(Tree.get(Name,{}).get("digest")==Digest,"无法还原核验时的文件："+Name)
	for Pathname,Entry in Tree.items():
		if(Entry.get("folder")):
			continue
		if(Pathname.endswith(".job.json")):
			Job = document(local(Folder,Pathname))
			require(Job.get("status")=="passed" and Job.get("exit_code")==0,"任务未完成或含失败记录："+Pathname)
		if(EXTRAS.fullmatch(Pathname) or Pathname.startswith("source/") and Pathname in Required):
			continue
		Parts = Pathname.split("/")
		if(len(Parts)>=3 and Parts[0]=="targets" and Parts[1] in Roots):
			Rest = "/".join(Parts[2:])
			if(Rest=="contract.json" or Rest in ("run-manifest.json","run-index.json") and Pathname in Required):
				continue
			if(Parts[2]=="lean-verification-runs" and len(Parts)>4):
				if(RECHECK.fullmatch("/".join(Parts[3:]))):
					continue
				if(Parts[3]==Roots[Parts[1]]["run_id"] and ROOT_FILES.fullmatch("/".join(Parts[4:]))):
					continue
		raise ValueError("批次中另有未识别材料，保留原件："+Pathname)


def history(Home):
	Rows = []
	Folder = local(Home,"records")
	if(Folder.exists()):
		for Pathname in Folder.glob("*.json"):
			R = vault.load(Home,Pathname.stem)
			if(R["phase"] not in ("purged","cancelled") and (R["phase"]!="restored" or R["kind"]=="batch")):
				Rows.append(R)
	return sorted(Rows,key=lambda R:R["updated"],reverse=True)


def inspect_project(Root, Workspace, Only, Seals, Holds, Protected):
	"""Eligibility comes from the installed delivery reader, never a directory label."""
	import flow_assets, lean_step, result_record, review_handoff
	absolute(Root)
	Data = lean_step.progress(Root)[2]
	for Current in [Data.get("current"),*Data.get("suspended",{}).values()]:
		if(Current and Current.get("run")):
			Holds[Current["run"]] = "核验进行中或暂缓："+str(Current.get("claim",""))
	for Previous in Data.get("revisions",[]):
		Id = Previous.get("previous",{}).get("run")
		if(Id):
			Holds[Id] = "保留修订前的首次核验记录"
	Tasks = local(Root,".research-state/jobs")
	if(Tasks.is_dir()):
		for File in Tasks.glob("*.json"):
			Job = document(local(Tasks,File.name))
			if(Job.get("state") in ("STARTING","RUNNING","UNKNOWN","SUBMITTED")
				or Job.get("descendants_may_still_run") is True):
				for Run in Only:
					if(Run in json.dumps(Job).casefold()):
						Holds[Run] = "有未完成的研究任务引用该批次"
	if(not (local(Root,"state/claims.json").is_file() or local(Root,"research/modules.json").is_file())):
		return
	Catalog = result_record.catalog(Root)
	View = None
	ByPacket = {}
	for Row in Catalog["claims"]:
		if(not Row.get("formal")):
			continue
		Seal = flow_assets.seal_file(Row)
		if(not Seal):
			continue
		Name = Seal["path"]
		if(Name not in ByPacket):
			Raw = small(local(Root,Name))
			if(Seal.get("sha256")!=state.digest(Raw)):
				continue
			ByPacket[Name] = json.loads(Raw)
		Packet = ByPacket[Name]
		Roots = Packet.get("roots",{})
		for Fact in Roots.values():
			for Parent in Fact.get("premises",{}).values():
				if(Parent.get("origin")=="sealed-build" and Parent.get("run_id")):
					Protected[Parent["run_id"]] = "另一篇已登记证明引用预编译原件："+Row["title"]
		if(Row["formal"]["root"]!=Packet.get("catalog_goal")):
			continue
		Pins = {F.get("manifest_sha256") for F in Roots.values()}
		if(not any(set(Facts.values())<=Pins for Facts in Only.values())):
			continue
		if(View is None):
			View = flow_assets.Library(Root,Cache=Workspace)
		Key = Row["id"]
		if(View.reason(Key) or any(View.reason(K) for K in View.rows[Key]["closure"])):
			continue
		Parts = [View.rows[K] for K in View.pieces[Key] if K in View.eligible]
		Consumers = [View.rows[K]["title"] for K in sorted(View.users[Key])]
		Seals.append((Root,dict(View.rows[Key],_parts=Parts,_users=Consumers),Packet,Seal["sha256"]))
	for Key,G in Data["checked"].items():
		if(G.get("run") not in Only):
			continue
		if(G.get("status")!="checked_targets" or Key in (View.returns if View else {})):
			Holds[G["run"]] = "有未处理的退修或交接："+Key
		Tip = review_handoff.token(Root,Key)
		if(Tip.is_file()):
			Phase = document(Tip).get("phase")
			if(Phase not in ("bind","sealed")):
				Reason = "仍保留退修稿" if Phase=="revise" else "仍有待处理的交接"
				Holds[G["run"]] = f"{Root} · {Key} {Reason}，保护原核验批次"


def managed_readers(Records):
	"""The managed root has exactly one level of run directories, including interrupted starts."""
	Parents = {Path(R["project"]).parent/"MathDesk-evidence" for R in Records.values() if R.get("managed") is True}
	for Parent in Parents:
		if(not os.path.lexists(Parent)):
			continue
		absolute(Parent)
		for Child in Parent.iterdir():
			Info = Child.lstat()
			if(linked(Info)):
				raise ValueError("自管核验位置含链接，无法确认引用："+str(Child))
			if(stat.S_ISDIR(Info.st_mode) and os.path.lexists(Child/INPUTS)):
				yield Child


def candidates(Workspace, Projects, Folders, Records, Readers, *, Fresh=False, Executing=None):
	"""Look for signed target sets and inbound references across the selected and managed roots."""
	Home = store_root(Workspace,Create=True)
	Rows,Docs,Only,Holds,Protected,Seals = {},{},{},{},{},[]
	Warnings = []
	Known = Folders | Readers
	try:
		Known.update(managed_readers(Records))
	except ERRORS as Error:
		Warnings.append("自管目录未能核对："+str(Error))
	for R in Records.values():
		File = Path(R["path"])
		if(File.exists()):
			Known.add(File)
		if(R["status"]!="checked_targets"):
			Holds[R["run"]] = "运行未正常完成，不清理"
	for R in history(Home):
		if(R["phase"] in vault.PENDING and R["id"]!=Executing):
			Holds[R["run"]] = "上次整理中断，请先在归档记录中恢复"
	Index = None
	if(not Fresh):
		File = local(Home,"index.sqlite3")
		if(File.exists()):
			ordinary(File)
		Index = sqlite3.connect(File,timeout=2)
		Index.execute("CREATE TABLE IF NOT EXISTS edges(path TEXT PRIMARY KEY,stamp TEXT,ids TEXT)")
	try:
		for Folder in sorted(Known):
			try:
				absolute(Folder)
				if(Folder.name in Docs):
					Holds[Folder.name] = "发现重复的批次编号，请分别核对原件"
				for Run in references(Folder,Index,Fresh):
					Holds[Run] = "批次 "+Folder.name[:8]+" 仍引用这里的编译产物"
			except ERRORS as Error:
				Warnings.append("无法核对批次引用："+str(Error))
				continue
			if(Folder not in Folders):
				continue
			Row = Rows[Folder] = dict(id=Folder.name,path=str(Folder),kind="batch",status="protected",
				title=Folder.parent.name,targets=[],count=0,claim="",project="",reason="仅有作者记录时保留原件，归档需可恢复的独立证据")
			Record = Records.get(Folder.name)
			if(Record and Path(Record["path"])==Folder):
				Row.update(title=Record["claim"],claim=Record["claim"],project=Record["project"])
				if(Record["status"]=="checking" and not (Folder/BATCH).exists()):
					Row.update(reason="核验批次尚未结束，结果文件尚未生成")
					continue
			try:
				Doc,Facts = summary(Folder)
				Row.update(targets=list(Facts),title=next(iter(Facts)),count=len(Facts))
				Docs[Folder.name],Only[Folder.name] = Doc,Facts
			except ERRORS as Error:
				Row.update(reason=str(Error)[:300])
		if(Index is not None):
			Index.commit()
	finally:
		if(Index is not None):
			Index.close()
	if(Only):
		for P in sorted(Projects):
			try:
				inspect_project(P,Workspace,Only,Seals,Holds,Protected)
			except ERRORS as Error:
				Warnings.append("项目未能核对："+str(P)+" · "+str(Error)[:160])
	for Folder,Row in Rows.items():
		Run = Folder.name
		if(Run not in Only):
			continue
		Facts = Only[Run]
		for Project,Claim,Packet,Pin in Seals:
			Roots = Packet["roots"]
			if(any(K not in Roots or Roots[K]["manifest_sha256"]!=D for K,D in Facts.items())):
				continue
			Index = {F["formal"]["root"]:F["title"] for F in Claim.get("_parts",[])}
			Main = Packet["catalog_goal"]
			Title = Claim["title"] if Main in Facts else next((Index[K] for K in Facts if K in Index),Claim["title"])
			Label = "本批登记声明" if len(Facts)==len(Roots) else "主命题" if Main in Facts else "同稿引理"
			Row.update(title=Title,section=Label,claim=Claim["id"],project=str(Project),seal=Pin,
				uses=Claim["_users"][:20],owner=Claim["title"],usedBy=len(Claim["_users"]),
				proof=next(F["path"] for F in Claim["files"] if F["role"]=="proof"))
			Reason = next((Protected[Roots[K]["run_id"]] for K in Facts if Roots[K]["run_id"] in Protected),None)
			if(Reason):
				Holds[Run] = Reason
			if(protected_path(Folder) or any(Folder.is_relative_to(P) or P.is_relative_to(Folder) for P in Projects)):
				Holds[Run] = "位于研究项目或 Git 工作树内，不移动"
			if(Warnings):
				Holds[Run] = "有项目或批次未能核对，暂不归档"
			if(Run in Holds):
				Row.update(reason=Holds[Run])
				break
			try:
				check_targets(Project,Claim,Docs[Run])
				Tree = inventory(Folder)
				if(Fresh):
					Row["projects"] = sorted(map(str,Projects))
					Row["roots"] = {K:{N:Roots[K][N] for N in ("run_id","manifest_sha256","input_snapshot_sha256","declaration",
						"source_sha256","file","source_inputs") if N in Roots[K]} for K in Facts}
				Row.update(status="archive",reason=Label+" · 封装与独审齐全",files=len(Tree))
			except ERRORS as Error:
				Row.update(reason=str(Error))
			break
		if(Run in Holds):
			Row.update(status="protected",reason=Holds[Run])
	return Rows,Warnings


def category(Folder, Inherited):
	Lower = Folder.name.casefold()
	if(Lower.startswith("lean-") and (Folder/"bin").is_dir() and
		any((Folder/"bin"/N).is_file() for N in ("lean","lean.exe"))):
		return "toolchain"
	if(Lower in (".lake","mathlib",".elan","node_modules") or Lower.endswith("-cache")):
		return "dependency"
	if((Folder/"research/modules.json").is_file() or (Folder/"state/claims.json").is_file()):
		return "project"
	return Inherited


def walk(First, Workspace, Projects, Folders, Readers, Warnings):
	"""Only an explicitly chosen legacy folder gets a recursive inventory."""
	Totals = Counter()
	Seen = set()
	Todo = [(First,"other")]
	Device = First.stat().st_dev
	Skipped = 0
	while(Todo):
		Folder,Kind = Todo.pop()
		if(Folder==Workspace or Folder.name==".git" or Folder.name.startswith(".mathdesk-recover-")):
			Skipped += 1
			continue
		try:
			ordinary(Folder,Folder=True)
			if(os.path.lexists(Folder/INPUTS)):
				Readers.add(Folder)
			if(RUN.fullmatch(Folder.name) and os.path.lexists(Folder/BATCH)):
				Folders.add(Folder)
				continue
			Kind = category(Folder,Kind)
			if(Kind=="project" and ((Folder/"research/modules.json").is_file() or (Folder/"state/claims.json").is_file())):
				Projects.add(Folder)
			with os.scandir(Folder) as Entries:
				for Entry in Entries:
					S = Path(Entry.path).lstat() if os.name=="nt" else Entry.stat(follow_symlinks=False)
					if(linked(S)):
						Skipped += 1
					elif(stat.S_ISDIR(S.st_mode)):
						if(S.st_dev==Device):
							Todo.append((Path(Entry.path),Kind))
						else:
							Skipped += 1
					elif(stat.S_ISREG(S.st_mode)):
						if(S.st_nlink>1):
							Id = S.st_dev,S.st_ino
							if(Id in Seen):
								continue
							Seen.add(Id)
						Totals[Kind] += S.st_size
		except (OSError,ValueError) as Error:
			Warnings.append("无法盘点："+str(Error)[:220])
	return Totals,Skipped


def inspect(Workspace, Project, Source=None, *, Fresh=False, Executing=None):
	Home = store_root(Workspace,Create=True)
	Records = tracked(Home)
	Projects = projects(Workspace,Project,Records)
	Rows,Warnings = [],[]
	Skipped = 0
	Readers = set()
	Scan = absolute(Source) if Source is not None else None
	if(Scan):
		require(not Scan.is_relative_to(Home) and Scan!=Workspace,"工作区请用默认盘点，不重复接管")
		Folders = set()
		Totals,Skipped = walk(Scan,Workspace,Projects,Folders,Readers,Warnings)
		Labels = {"toolchain":"Lean 工具链","dependency":"共享依赖与编译缓存","project":"项目文件与研究原件","other":"未识别的文件与附件"}
		for Label,Size in sorted(Totals.items()):
			Known = Label!="other"
			Rows.append(dict(id=Label,kind=Label,title=Labels[Label],path=str(Scan),size=Size,
				status="protected" if Known else "review",reason="不移动原件或共享环境" if Known else "仅统计，不根据名称删除"))
	else:
		Folders = set()
		for R in Records.values():
			Pathname = Path(R["path"])
			if(not Pathname.exists()):
				continue
			Folders.add(Pathname)
		Cache = local(Workspace,"library.sqlite3")
		if(Cache.is_file()):
			Item = dict(id="search",kind="cache",status="reclaim",reason="全文索引可重建，先移入隔离区",
				title="工作区全文索引",size=Cache.stat().st_size,scope=str(Workspace),path=str(Cache),
				claim="",project="",count=0,targets=[])
			try:
				check_cache(Home)
			except ERRORS as Error:
				Item.update(status="protected",reason=str(Error))
			Rows.append(Item)
	Batches,Problems = candidates(Workspace,Projects,Folders,Records,Readers,Fresh=Fresh,Executing=Executing)
	Warnings.extend(Problems)
	for Folder in Folders:
		Item = Batches.get(Folder,dict(id=Folder.name,kind="batch",title=Folder.parent.name,status="review",
			path=str(Folder),reason="无法核对来源，按原位保留"))
		Item["scope"] = str(Scan or Folder.parent)
		try:
			# Real sizes per selected folder. Never count a shared inode as reclaimable.
			Item["size"] = sum(F.get("size",0) for F in inventory(Folder).values())
		except ERRORS as Error:
			Item.update(status="protected",size=0,reason=str(Error)[:220])
		if(Warnings and Item["status"]=="archive"):
			Item.update(status="protected",reason="存在无法核对的引用，请先处理上方提示")
		Rows.append(Item)
	return dict(status="scanned",folder=str(Scan or Workspace),items=sorted(Rows,key=lambda R:(R["status"],R["title"])),
		warnings=Warnings[:12],skipped=Skipped,total=sum(I["size"] for I in Rows))


def prepare(Row):
	Task = {K:Row[K] for K in ("id","title","project","claim","count","targets","scope","path","size","kind")}
	File = Path(Row["path"])
	if(Row["kind"]=="cache"):
		Task["digest"] = vault.fingerprint(File)
		Task["allocated"] = allocation(File)
	else:
		Tree = vault.digest_tree(File)
		audit_files(File,summary(File)[0],Row["roots"],Tree)
		Size = sum(allocation(local(File,N)) for N,E in Tree.items() if not E.get("folder"))
		Task.update(tree=Tree,seal=Row["seal"],allocated=Size,projects=Row["projects"],
			**{K:Row[K] for K in ("proof","section","uses","usedBy","owner")})
	return Task
