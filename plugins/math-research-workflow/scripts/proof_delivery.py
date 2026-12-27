"""A derived work list, not a second catalogue or a mathematical verdict."""
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import agent_review as review
import review_handoff
from verification_note import recorded, identifies
from agent_review import ensure, parse
from reading_materials import local
from result_record import target_lists, target_name, unlisted_targets, evidence_needs

STEP = {
	"recorded":"已登记核验说明", "sealed":"已有独立核验记录", "files":"核对变动的原件", "targets":"确认补充目标",
	"reuse":"先核对原稿对应声明", "wait":"先核对前提", "author":"登记核验说明",
	"prepare":"附核验说明即可提交", "checked":"在核验说明中登记本机结果"
}


def inventory(Root, Rows):
	# Resolve a shared target file once. Never infer an assertion from a theorem's filename.
	Parents = {N.rpartition("/")[0] for R in Rows for N in target_lists(R)}
	Siblings = set()
	for Name in Parents:
		Dir = local(Root,Name) if Name else Root
		if(Dir.is_dir()):
			for F in Dir.iterdir():
				if(target_name(F.name)):
					Siblings.add(F.relative_to(Root).as_posix())
	Extras = unlisted_targets(Rows,Siblings)
	Files = {N for R in Rows for N in target_lists(R)}
	Found,Invalid,Targets,Conflicts = {},{},{},set()
	for Name in sorted(Files|Extras):
		try:
			Content = parse(review.read(local(Root,Name),1_000_000))
			Listed = Content["targets"]
			ensure(isinstance(Listed,list) and Listed,"empty targets")
			Ids = set()
			for T in Listed:
				ensure(all(isinstance(T[K],str) and T[K].strip() for K in ("id","declaration","expected_type","file")),"invalid target")
				ensure(T["id"] not in Ids,"duplicate target")
				Ids.add(T["id"])
			Found[Name] = Ids
			for T in Listed:
				if(Targets.setdefault(T["id"],T)!=T):
					Conflicts.add(T["id"])
		except (ValueError,KeyError,TypeError,OSError):
			Invalid[Name] = "无法读取目标清单"
	return Found,Extras,Invalid,Targets,Conflicts


def require_lists(Root, Rows):
	Found,Extras,Invalid,_,Conflicts = inventory(Root,Rows)
	if(Invalid or Extras or Conflicts):
		Ids = sorted(set().union(*(Found.get(N,()) for N in Extras))|Conflicts)
		raise ValueError("先核对补充或冲突的目标清单: "+", ".join(sorted(Extras|Invalid.keys())[:4])
			+(" · "+", ".join(Ids[:12]) if Ids else "")+"。核对后登记为 build；不交付的试验请分开保留。")


def sealed(Row):
	E = Row["check"]
	return (E.get("tier")=="lean" and E["code"] in ("strict","external") and not Row["issues"]
		and not E["appendix"]["missing"] and not Row.get("gap"))


def batches(Root, Row, Checked):
	"""Local hints only. Missing or stale checks remain pending, never proof of failure."""
	import lean_step
	Proofs = {F["path"] for F in Row["files"] if F["role"]=="proof"}
	Paths = set(target_lists(Row))
	return [B for B in Checked.values() if isinstance(B,dict) and (
		B.get("proof") in Proofs and B.get("targets") in Paths and lean_step.fresh(Root,B)
		or lean_step.assembly_copy(Root,Row,B))]


# Evidence and the editor's next action are separate. This table is shared by
# the local queue, focused CLI queries, the reader and PR preparation.
STEP.update(review_handoff.PHASES,history="已有核验后继，保留原稿供追溯",migrate="先按实际声明核对迁移",
	checking="核对进行中的核验批次",paused="按暂停记录核对恢复条件",retry="先检查上次未完成的核验")
ORDER = ("files","revise","supply","receipt","bind","seal","compare","paper","blind","checking","retry",
	"targets","checked","prepare","migrate","author","reuse","wait","blind_sent","paper_sent","paused","history","recorded","sealed")


def rank(Item):
	return ORDER.index(Item["state"]),Item["level"],-Item["uses"],Item["id"]


def plan(Root, Rows, Keys, Checked=None, *, Catalog=None, Notes=None, Tips=None, Busy=None):
	"""Derive only. Corrections never certify a predecessor or change its proof edges."""
	Index = {R["id"]:R for R in Rows}
	Records = Catalog if Catalog is not None else Rows
	if(Notes is None):
		Notes = review_handoff.returns(Root,Rows)
	if(Tips is None):
		Tips = review_handoff.hints(Root,Rows)
	Busy = Busy or {}
	Eligible = {K for K,R in Index.items() if K not in Notes and "check" in R and (sealed(R) or recorded(R))}
	Superseded = review_handoff.replacements(Records,Eligible)
	Scope = [Index[K] for K in dict.fromkeys(Keys) if K in Index and Index[K]["kind"] in review.review_evidence.DELIVERABLE]
	Found,Extras,Invalid,Targets,Conflicts = inventory(Root,[R for R in Scope if not recorded(R)])
	Owners = {R["id"]:[L["id"] for L in R.get("links",[]) if L["type"]=="part"] for R in Scope}
	Graph = {R["id"]:set(evidence_needs(R)) for R in Scope}
	Users = Counter(K for R in Records if R["id"] not in Superseded and R["kind"]!="withdrawn" for K in R.get("needs",[]))
	try:
		Order = list(TopologicalSorter(Graph).static_order())
	except CycleError as E:
		raise ValueError("先核对循环引用: "+" → ".join(E.args[1])) from E
	Depth = {}
	for K in Order:
		Depth[K] = 1+max((Depth[N] for N in Graph.get(K,()) if N in Graph and N not in Eligible),default=0)
	Items,Listed = [],set()
	for Row in Scope:
		Key = Row["id"]
		Paths = set(target_lists(Row))
		Folders = {N.rpartition("/")[0] for N in Paths}
		Unbound = {N for N in Extras if N.rpartition("/")[0] in Folders}
		Ids = set().union(*(Found.get(N,()) for N in Paths))
		Listed.update(Ids)
		Missing = sorted(set().union(*(Found.get(N,()) for N in Unbound)) - Ids)
		Problems = sorted((Paths|Unbound) & Invalid.keys())
		Clash = sorted((Ids|set(Missing)) & Conflicts)
		Needs = [N for N in evidence_needs(Row) if N not in Eligible]
		Parent = Owners[Key]
		Proof = next((F["path"] for F in Row["files"] if F["role"]=="proof"),None)
		Moves = {N:Superseded[N] for N in evidence_needs(Row) if N in Superseded}
		if(Row["issues"] or Row["check"]["code"]=="stale" or Row["check"]["appendix"]["missing"]
			or any(F["state"] not in ("same","unbound") for F in Row["files"])):
			State = "files"
		elif(Key in Eligible):
			State = "recorded" if recorded(Row) and not sealed(Row) else "sealed"
		elif(Key in Superseded):
			State = "migrate" if Users[Key] else "history"
		elif(Key in Notes):
			State = "supply" if Notes[Key]["verdict"]=="INCOMPLETE" else "revise"
		elif(Key in Busy):
			State = Busy[Key]
		elif(Parent):
			State = "reuse"
		elif(Problems or Unbound or Clash):
			State = "targets"
		elif(Moves):
			State = "migrate"
		elif(Needs):
			State = "wait"
		elif(Key not in Ids or not Proof or not Row["text"].strip() or not Row.get("author_ids") or not Row.get("binding") or Row.get("gap")
			or any(F["role"]=="proof" and not F["locator"].strip() for F in Row["files"])
			or not any(F["role"]=="lean" for F in Row["files"])):
			State = "author"
		else:
			State = Tips.get(Key,{}).get("phase","prepare")
		Item = dict(id=Key,title=Row["title"],state=State,action=STEP[State],level=Depth[Key],
			uses=Users[Key],listed=len(Ids),blocked=Needs,parts=Parent)
		if(State=="recorded"):
			Item["verification"] = Row["check"]["verification"]
			Item["canPrepare"] = bool(Row.get("author_ids") and target_lists(Row) and any(F["role"]=="lean" for F in Row["files"]))
		if(Key in Superseded):
			Item["successor"] = Superseded[Key]
		if(Moves):
			Item["migrations"] = Moves
		if(Key in Notes):
			Item["return"] = Notes[Key]
		if(State in review_handoff.PHASES and Key in Tips):
			Item["packet"] = Tips[Key]["packet"]
			if(State=="receipt" and Tips[Key].get("issue")=="quantifier_scope"):
				Item["action"] = "盲读的量词范围未通过核对，请保留原回复，另请独立审阅人重读冻结声明"
		if(Problems or Unbound or Clash):
			Item.update(unbound=sorted(Unbound),missing=Missing,invalid=Problems,conflicts=Clash)
		if(Checked and Key not in Eligible):
			Matches = batches(Root,Row,Checked)
			Stale = any(B.get("isolated") and B.get("targets") in Paths and B.get("proof")==Proof
				and B not in Matches for B in Checked.values())
			Count = len({D["id"] for B in Matches for D in B.get("declarations",[])
				if D["id"] in Ids and Targets[D["id"]]["declaration"]==D.get("declaration")})
			if(Count):
				Item["local"] = Count
				if(Count==len(Ids) and State=="prepare"):
					Item.update(state="checked",action=STEP["checked"])
			if(Stale and Count<len(Ids) and State in ("prepare","receipt","blind","blind_sent","compare","paper","paper_sent","seal","bind")):
				Item.update(state="retry",action="本机核验输入已变化，请重核受影响的目标")
		Items.append(Item)
	Items.sort(key=rank)
	return dict(items=Items,listed=len(Listed),unlisted=sorted(Targets.keys()-Listed),conflicts=sorted(Conflicts),
		invalid=sorted(Invalid),papers=len({F["path"] for R in Scope for F in R["files"] if F["role"]=="proof"}))


def related(Records, Keys):
	"""Include correction targets needed for triage, not the whole library."""
	Index = {R["id"]:R for R in Records}
	Branches = review_handoff.successors(Records)
	Seen, Pending = set(),list(Keys)
	while(Pending):
		Key = Pending.pop()
		if(Key in Seen or Key not in Index):
			continue
		Seen.add(Key)
		Pending.extend(evidence_needs(Index[Key]))
		Pending.extend(Branches.get(Key,()))
	return list(Seen)


def focused(Root, Data, Keys):
	Original = {R["id"]:R for R in Data["claims"]}
	Selected = related(Data["claims"],Keys)
	Rows = review.results.checked_rows(Root,Data,list(dict.fromkeys([*Keys,*Selected])))
	for Row in Rows:
		Row["links"] = Original[Row["id"]].get("links",[])
	return Rows


def worksheet(Root, Row, Answers):
	"""Join only explicit correspondences. A Lean type is not a substitute for an author's assertion."""
	_,Extras,Invalid,Targets,Conflicts = inventory(Root,[Row])
	ensure(not (Extras or Conflicts or Invalid),"先核对目标清单: "+", ".join(sorted(Extras|Conflicts|Invalid.keys())))
	Goal = Row["id"]
	Proofs = {F["path"]:F["locator"] for F in Row["files"] if F["role"]=="proof"}
	ensure(Goal in Targets and Proofs and all(Proofs.values()),"请登记与主结论同名的 Lean 目标并定位证明")
	ensure(isinstance(Answers,dict) and Answers.keys()<=Targets.keys(),"说明含未列出的目标")
	Facts,Locations,Open = [],{},[]
	for Key,T in Targets.items():
		Answer = Answers.get(Key,{})
		ensure(isinstance(Answer,dict) and Answer.keys()<={"statement","proofs","kind","external_axioms"},"无效的声明补充: "+Key)
		Statement = Answer.get("statement") or (Row["text"] if Key==Goal else T.get("statement"))
		Anchors = Answer.get("proofs") or (Proofs if Key==Goal else {})
		if(not Anchors and len(Proofs)==1 and T.get("locator")):
			Anchors = {next(iter(Proofs)):T["locator"]}
		if(Key==Goal):
			ensure(Statement==Row["text"] and Anchors==Proofs,"主陈述与证明必须与登记原件一致")
		ensure(isinstance(Anchors,dict) and Anchors.keys()<=Proofs.keys(),"未登记的证明位置: "+Key)
		if(not isinstance(Statement,str) or not Statement.strip() or not Anchors or
			not all(isinstance(V,str) and V.strip() for V in Anchors.values())):
			Open.append(dict(id=Key,declaration=T["declaration"],required=["statement","proofs"]))
			continue
		Locations[Key] = Anchors
		Fact = dict(id=Key,kind=Answer.get("kind","disproof" if Row["kind"]=="counterexample" and Key==Goal else "proof"),
			statement=Statement,body="@"+next(iter(Anchors)))
		if("external_axioms" in Answer):
			Fact["external_axioms"] = Answer["external_axioms"]
		Facts.append(Fact)
	return dict(goal=Goal,facts=Facts,proofs=Locations,unmapped=Open)


def previous_inputs(Root, Row, Selected, Plan):
	"""Only reuse the isolated machine inputs of an explicitly selected earlier submission."""
	Work = Root.parent
	ensure(Selected.name=="plan.json" and Selected.resolve().is_relative_to(Work)
		and not Selected.resolve().is_relative_to(Root),"请选择协调者工作区中的原送审计划")
	Stage = local(Work,Plan["stage"])
	ensure(Stage.resolve()==Selected.resolve().parent/"draft" and Plan["brief"]=="brief.json",
		"原计划与送审原件不是同一批")
	Previous = parse(review.read(local(Stage,"brief.json")))
	ensure(Previous["goal"]==Row["id"] and set(Plan["author_ids"])==set(Row["author_ids"]),
		"原计划的主声明或作者已变化")
	Found,Extra,Invalid,Targets,Clashes = inventory(Root,[Row])
	ensure(not (Extra or Invalid or Clashes) and Plan["batches"] and Plan["proofs"].keys()==Targets.keys(),
		"请核对完整的目标清单和原批次")
	Facts = {}
	for Fact in Previous["facts"]:
		Id = Fact["id"]
		ensure(Id in Targets and Id not in Facts,"前后目标不一致")
		Main = Id==Row["id"]
		Statement = Row["text"] if Main else Targets[Id].get("statement",Fact["statement"])
		ensure(Statement==Fact["statement"],"陈述已变化，须重新核对目标："+Id)
		Facts[Id] = dict(statement=Statement,kind=Fact["kind"])
		if(not Main):
			ensure(Targets[Id].get("locator"),"辅助结论的新版定位待补："+Id)
		if("external_axioms" in Fact):
			Facts[Id]["external_axioms"] = Fact["external_axioms"]
	ensure(Facts.keys()==Targets.keys(),"缺少原审核义务")
	Lists = {review.state.file_hash(local(Root,N)):N for N in target_lists(Row)}
	Used = set()
	for Name in Plan["batches"]:
		File = local(Work,Name)
		ensure(File.name=="development-result.json" and not File.is_relative_to(Root),"所选批次不在核验目录")
		Batch = parse(review.read(File))
		Digest = Batch["target_list_sha256"]
		ensure(Digest in Lists and Digest not in Used and Batch["exact_root_passed"] is True and Batch.get("isolated"),
			"目标清单或机器输入不符。请重新核验受影响的声明")
		Used.add(Digest)
		# Never follow a machine path embedded in the old receipt. Resolve the source
		# root from the current bound module and the corresponding relative name.
		Files = Batch["isolated"]["sources"]
		Roots = set()
		for Key in Found[Lists[Digest]]:
			Module = Targets[Key]["file"]
			for F in Row["files"]:
				if(F["role"]=="lean" and F["sha256"]==Files.get(Module) and ("/"+F["path"]).endswith("/"+Module)):
					Roots.add(local(Root,F["path"]).parents[len(Path(Module).parts)-1])
		ensure(len(Roots)==1,"无法确定原核验的源码目录")
		Project = Roots.pop()
		ensure(all(review.state.file_hash(local(Project,Path(N).as_posix()))==D for N,D in Files.items())
			and not any(local(Project,Path(N).as_posix()).exists() for N in Batch["isolated"]["absent"]),
			"定义、导入源码或工具链已变化，请重核")
	ensure(Used==Lists.keys(),"未覆盖全部目标清单")
	return dict(facts=Facts,batches=Plan["batches"],citations=Plan.get("citations",{}))


def prepare(Root, Row, Out, Options, Prior=None, *, LeanRoots=()):
	"""Write a new private stage in the evidence project. No dispatch, approval or network."""
	Work = Root.parent
	ensure(Work!=Work.parent and Out.is_relative_to(Work) and not Out.is_relative_to(Root)
		and not Out.exists(),"请在独立工作目录下为项目和送审核验各留一个目录，输出必须是新目录")
	ensure(Options.keys()<={"facts","batches","authors","definitions","references","citations"},"未知交付选项")
	Draft = worksheet(Root,Row,Options.get("facts",{}))
	if(Draft["unmapped"]):
		return dict(status="unmapped",**Draft)
	Authors = Options.get("authors",[])
	Batches = Options.get("batches",[])
	ensure(isinstance(Authors,list) and isinstance(Batches,list),"作者和批次必须使用列表")
	ensure(Row.get("author_ids") or Authors,"如需独立复审，请列出作者身份")
	Stage = Out/"draft"
	Spec = dict(stage=Stage.relative_to(Work).as_posix(),brief="brief.json",catalog=Root.name,
		author_ids=list(dict.fromkeys(Row.get("author_ids",[])+Authors)),proofs=Draft["proofs"],batches=Batches)
	Spec["review_index"] = 3
	if(Options.get("citations")):
		Spec["citations"] = Options["citations"]
	for Name in Batches:
		ensure(local(Work,Name).is_file(),"找不到核验批次: "+Name)
	# No verifier reads or executes user-chosen batch files here. Submission revalidates all runs.
	Files = {"brief.json":review.state.json_bytes(dict(goal=Row["id"],lang="zh",facts=Draft["facts"]))}
	def add(Name,Raw):
		ensure(Name not in Files or Files[Name]==Raw,"送审路径冲突: "+Name)
		ensure(len(Files)<500 and sum(map(len,Files.values()))+len(Raw)<=review.LIMIT,"请按独立证明分批准备")
		Files[Name] = Raw
	for F in Row["files"]:
		if(F["role"] not in ("proof","source","lean","axioms") and not identifies(F)):
			continue
		Name = review.attachment(F["path"])
		Raw = review.read(local(Root,Name))
		ensure(review.state.digest(Raw)==F.get("sha256"),"原件已变化，请重新核对: "+Name)
		# The receipt resolves theorem modules relative to the Lean source tree.
		if(F["role"]=="lean"):
			Relative = {Name[len(P)+1:] for P in LeanRoots if P and Name.startswith(P+"/")}
			ensure(len(Relative)<=1,"同一份源码匹配多个源码根，先核对核验目录："+Name)
			Name = Relative.pop() if Relative else Name.split("/verification/",1)[-1]
		if(F["role"]=="source" and Name.endswith(("/review/definitions.txt","/review/references.md"))):
			Name = "review/"+Path(Name).name
		add(Name,Raw)
	import research_notes
	from public_delivery import require_shared, records_for
	Refs = review.review_evidence.cited_sources(research_notes.load(Root)[1]["sources"],Row["id"])
	Share = {F["path"] for F in Row["files"] if F["role"] in ("proof","source","lean","axioms") or identifies(F)}
	require_shared(Root,[*Share,*records_for(Root,[Row["id"]]),*(R["path"] for R in Refs.values() if R["path"])])
	if(Refs):
		add("review/sources.json",review.state.json_bytes(Refs))
		for Ref in Refs.values():
			if(Ref["path"] and Ref["path"] not in Files):
				Name = review.attachment(Ref["path"])
				add(Name,review.read(local(Root,Name)))
	for Key,Name in (("definitions","review/definitions.txt"),("references","review/references.md")):
		if(Key in Options):
			add(Name,review.read(local(Work,Options[Key])))
	# Preserve the actual blind input path across prose-only revisions. The
	# comparison still covers the new staged definition as well as the new text.
	Terms = "review/definitions.txt"
	if(Prior and Terms in Files):
		Origin = Prior.get("definition_origin",Prior["stage"]+"/"+Terms)
		Previous = local(Work,Origin)
		if(Origin.endswith("/draft/"+Terms) and Previous.is_file() and review.read(Previous)==Files[Terms]):
			Spec["definition_origin"] = Origin
	import tempfile
	Out.parent.mkdir(parents=True,exist_ok=True)
	with tempfile.TemporaryDirectory(dir=Out.parent) as Tmp:
		Folder = Path(Tmp)/"submission"
		for Name,Raw in Files.items():
			File = local(Folder/"draft",Name)
			File.parent.mkdir(parents=True,exist_ok=True)
			review.fresh_file(File,Raw)
		review.fresh_file(Folder/"plan.json",review.state.json_bytes(Spec))
		Folder.rename(Out)
	return dict(status="draft",workspace=str(Work),plan=str(Out/"plan.json"),files=sorted(Files),
		facts=[F["id"] for F in Draft["facts"]],batches=len(Batches),
		next="核对清单和定义，交由 lean_submission.py prepare 及 readback 检查。" if Batches else "请提供真实核验批次；这份草案不能送审。")


def run(Root, Args):
	import lean_step
	Data = review.claims(Root)
	if(Args.base):
		import research_check
		Delta = research_check.check(Root,Args.base)
		ensure(Delta["base"],"无法核对基线: "+Args.base)
		Keys = Delta["review"]
	else:
		Keys = [Args.claim] if Args.claim else [R["id"] for R in Data["claims"]
			if R["kind"] in review.review_evidence.DELIVERABLE and not R.get("aliasOf")]
	Rows = focused(Root,Data,Keys)
	DataState = lean_step.progress(Root)[2]
	Progress = DataState["checked"]
	Notes = review_handoff.returns(Root,Rows,review.registered_workspace(Root))
	Report = plan(Root,Rows,Keys,Progress,Catalog=Data["claims"],Notes=Notes,Busy=lean_step.busy(DataState))
	Report["review_host"] = review_handoff.capability(getattr(Args,"host_tools",None))
	ensure(not Args.input or Args.prepare,"--input 仅供 --prepare 使用")
	if(Args.prepare):
		ensure(Args.claim and len(Report["items"])==1,"一次准备一份稿件，请指定 --claim")
		Item = Report["items"][0]
		Row = next(R for R in Rows if R["id"]==Args.claim)
		Options = parse(review.read(Args.input,1_000_000)) if Args.input else {}
		Prior = isinstance(Options,dict) and {"stage","brief","batches","proofs","catalog","author_ids"}<=Options.keys()
		# Only re-use machine inputs from the selected earlier plan. New review evidence
		# changes the packet, never the decision on the earlier version.
		Upgrade = Prior and Options.get("review_index",0) in (0,1) and Item["state"] in ("supply","revise","receipt")
		ensure(Item["state"] in ("prepare","checked","recorded") or Prior and Item["state"]=="retry" or Upgrade,
			Item["action"]+": "+Args.claim)
		Selected = Options if Prior else None
		if(Prior):
			Options = previous_inputs(Root,Row,Args.input,Options)
			Report["reuse"] = "仅沿用所选机器输入。重验清单后核对盲读，另行比对本版所选声明。"
		elif(isinstance(Options,dict) and Options.get("schema")=="mathdesk/review-request-v1"):
			# Never accept batch locations or a verdict from a handoff. Resolve
			# all current batches through the receiving project's own checks.
			ensure(any(B.get("request") and review_handoff.request(B)==Options for B in batches(Root,Row,Progress)),
				"交接与本机当前核验批次不符，请核对原件")
			Options = {}
		if("batches" not in Options):
			# Only suggest local receipts already recorded outside the candidate tree.
			Refs = []
			for B in batches(Root,Row,Progress):
				Pathname = Path(B.get("batch",""))
				if(Pathname.is_absolute() and Pathname.name=="development-result.json"
					and Pathname.is_relative_to(Root.parent) and not Pathname.is_relative_to(Root)):
					Refs.append(Pathname.relative_to(Root.parent).as_posix())
			Options["batches"] = list(dict.fromkeys(Refs))
		LeanRoots = {B.get("lean_project") for B in batches(Root,Row,Progress) if B.get("batch") and
			Path(B["batch"]).is_relative_to(Root.parent) and Path(B["batch"]).relative_to(Root.parent).as_posix() in Options["batches"]}
		Report["submission"] = prepare(Root,Row,Args.prepare.resolve(),Options,Selected,LeanRoots=LeanRoots)
	if(Args.base):
		Report["base"] = Delta["base"]
		if(not Delta["ok"]):
			Report["issues"] = [I["reason"] for C in Delta["checks"].values() for I in C["issues"]][:3]
	return Report


def requests(Root, Cache):
	"""Local CLI only. A queued preparation is a version to inspect, not a dispatch or permission."""
	Home = Cache/"github"/review.state.digest(str(Root.resolve()).casefold().encode())
	Config = review.state.read_optional(Home/"connection.json")
	if(not Config or not (Account:=parse(Config))):
		return []
	Directory = Home/review.state.digest(review.state.json_bytes(Account))/"queue"
	Out = []
	for File in sorted(Directory.glob("*/active.json")):
		if(not File.parent.name.isdecimal()):
			continue
		Details = parse(review.read(File,200000))
		if(not Details.get("preparation")):
			continue
		Id,Pr = Details["preparation"],Details["pr"]
		review.state.require_hash(Id)
		Pathname = local(File.parent,Id+"/prepare.json")
		Raw = review.read(Pathname)
		ensure(review.state.digest(Raw)==Id and parse(Raw)["pr"]==Pr and Pr["repo"]==Account["repo"],"准备材料已变化")
		Out.append(dict(repo=Pr["repo"],number=Pr["number"],head=Pr["head"],base=Pr["base"],
			claims=Details["selected"],sheet=str(Pathname),next="先核对线上两端版本，在隔离检出准备材料；不自动执行、送审或发布。"))
	return Out
