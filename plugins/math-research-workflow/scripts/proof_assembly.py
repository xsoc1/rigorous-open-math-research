"""Assemble fixed claims from current reviewed inputs. Preparing never runs Lean."""
import json
import re
import subprocess
import sys

import reading_materials as reading
import research_state as state
import result_record as results
import research_routes as routes


def check(Pass, Why):
	if(not Pass):
		raise ValueError(Why)


def contract(Record, Plan):
	"""The destination and its type come from the problem owner, not the available proofs."""
	check(Record["kind"] in ("open","question") and not any(Record.get(K) for K in
		("route","proposed_route","formal","aliasOf","needs")),"请把组装目标放在独立的问题上")
	check(isinstance(Plan,dict),"组装目标需要一个对象")
	Fields = {"result","declaration","expected_type","statement"}
	check(Fields<=Plan.keys() and all(isinstance(Plan[K],str) and 0<len(Plan[K].strip())<=32000 for K in Fields),
		"先写明结论、声明名和完整目标类型")
	check(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,59}",Plan["result"]) and Record["id"]!=Plan["result"],"请为新成果单独命名")
	check(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9']*(?:\.[A-Za-z_][A-Za-z_0-9']*)*",Plan["declaration"]),
		"请指定完整 Lean 声明名")
	if("all" in Plan):
		Ids = Plan["all"]
		check(Plan.keys()==Fields|{"all"} and isinstance(Ids,list) and 2<=len(Ids)<=255 and
			all(isinstance(I,str) and I for I in Ids) and len(set(Ids))==len(Ids),"合取需要不同的分项")
	else:
		Answers = Plan.get("answers",{})
		check(Plan.keys()<=Fields|{"via","answers","packed"} and isinstance(Plan.get("via"),str) and Plan["via"]
			and isinstance(Answers,dict) and all(isinstance(I,str) and I for I in Answers.values()) and
			type(Plan.get("packed",False))==bool,"请选择一条归约并显式指定所用结论")
	return Plan


def inspect(Goal, Index, Affected):
	"""One chosen route per goal. Do not guess a proof of a differently worded condition."""
	Bad = set(Affected)
	Objections = list(routes.objections(Index.values(),Bad))
	Stops = {K for C in Objections if C["verified"] for K in C["targets"]}
	Signals = {K for C in Objections if not C["verified"] for K in C["targets"]}
	Nodes,Active,Used,Inputs,Notes = {},set(),{},[],[]
	Open,Relative = {},set()
	def block(Key, Reason):
		Open.setdefault(Key,Reason)
	def row(Key):
		R = Index.get(Key)
		if(not R or R["kind"]=="withdrawn" or R.get("aliasOf")):
			block(Key,"原件缺失或已撤回")
		elif(Key in Bad or Key in Stops):
			block(Key,"引用有争议或存在经核对的反例")
		elif(Key in Signals):
			block(Key,"反例指向此项，适用范围待独审")
		elif(Key in Active):
			block(Key,"目标或前提循环")
		else:
			Used[Key] = R
			return R
	def leaf(Key):
		R = row(Key)
		if(not R):
			return
		if(R["kind"] in ("question","open")):
			block(Key,"尚缺本条件的证明" if R["kind"]=="question" else "想法不能代替证明")
			return
		for K in R.get("closure",[Key]):
			N = row(K)
			if(not N or not routes.reviewed(N) or not N["check"].get("piece")):
				block(K,"需要同版整项核验及两份独审")
				return
			Relative.update(N["check"]["piece"]["axioms"])
		if(Key not in Nodes):
			Spec = R["check"]["piece"]
			Nodes[Key] = dict(module=Spec["module"],declaration=R["formal"]["declaration"])
			Inputs.append(Key)
	def goal(Key):
		R = row(Key)
		if(not R or Key in Nodes):
			return
		Plan = R.get("assembly")
		if(not Plan):
			leaf(Key)
			return
		if(len(Active)>=48):
			block(Key,"请先单独交付一部分结论")
			return
		Active.add(Key)
		if("all" in Plan):
			Ids = Plan["all"]
			Step = dict(op="and",inputs=Ids)
			for K in Ids:
				goal(K)
		else:
			Via = Plan["via"]
			Rule = row(Via)
			Rel = (Rule or {}).get("route",{})
			if(not Rule or Rel.get("goal")!=Key or Rule["kind"]=="open" or not Rule["check"].get("routeReviewed")):
				block(Via,"缺少针对本目标的已独审条件定理")
				Active.remove(Key)
				return
			leaf(Via)
			Answers = Plan.get("answers",{})
			if(Answers.keys()-set(Rel["conditions"])):
				block(Via,"存在未要求的条件")
			Ids = []
			for K in Rel["conditions"]:
				Answer = Answers.get(K,K)
				Ids.append(Answer)
				if(Answer!=K):
					A,B = row(K),row(Answer)
					if(not A or not B or A["text"]!=B["text"]):
						block(K,"提供的结论与条件原文不同，请先证明转换")
						continue
				goal(Answer)
			Step = dict(op="packed" if Plan.get("packed") else "apply",rule=Via,inputs=Ids)
		Active.remove(Key)
		Nodes[Key] = dict(Step,expected_type=Plan["expected_type"])
		Notes.append(Key)
	R = Index[Goal]
	Request = R["assembly"]
	goal(Goal)
	if(any(N.get("declaration")==Request["declaration"] for N in Nodes.values())):
		block(Goal,"不能用目标自身作为前提")
	Identity = {K:dict(title=N["title"],text=N["text"],version=N.get("binding"),plan=N.get("assembly"),
		route=N.get("route")) for K,N in Used.items()}
	Key = state.digest(state.json_bytes(Identity))
	Status = "ready"
	if(Request["result"] in Index):
		Paper = row(Request["result"])
		if(Paper and Paper["kind"]=="result" and not Paper.get("issues") and Paper.get("binding")
			and Paper["text"]==Request["statement"] and Paper["needs"]==Inputs):
			Piece = Paper.get("check",{}).get("piece",{})
			if(not Paper.get("formal")):
				Status = "draft"
			elif(routes.reviewed(Paper) and Piece.get("expected_type")==Request["expected_type"]
				and Paper["formal"]["declaration"]==Request["declaration"]):
				Status = "sealed"
		if(Status=="ready"):
			block(Request["result"],"已有同名条目，请核对版本或另立成果")
	Info = dict(goal=Goal,result=Request["result"],version=Key,inputs=Inputs,relative=sorted(Relative),
		missing=[dict(id=K,reason=Why) for K,Why in Open.items()],state="blocked" if Open else Status)
	return Info,dict(goal=Goal,declaration=Request["declaration"],nodes=Nodes),Notes


def outline(Root, Rows, Affected):
	Plans = [R["id"] for R in Rows if R.get("assembly") and R["kind"]!="withdrawn"]
	if(not Plans):
		return []
	Index = {R["id"]:R for R in Rows}
	Output = []
	for K in Plans:
		Info,_,_ = inspect(K,Index,Affected)
		if(Info["state"]=="ready" and reading.local(Root,location(Info)+"/request.json").is_file()):
			Info["state"] = "prepared"
		Output.append(Info)
	return Output


def location(Info):
	return ".research-state/assembly/"+Info["version"]


def inspect_project(Root, Key):
	import research_notes
	Data = results.catalog(Root)
	Rows = results.records(Data)
	Index = {R["id"]:R for R in Rows}
	check(Key in Index,"未知目标: "+Key)
	Affected = research_notes.outline(Root,research_notes.load(Root)[1],Index)["affected"]
	if(not Index[Key].get("assembly")):
		Alternatives = routes.brief(Root,Data,Key,Affected) or {}
		return dict(goal=Key,state="blocked",reason="尚未固定 Lean 目标类型",
			alternatives=Alternatives.get("alternatives",[])),{},None,None
	# Only read the selected branch, its proof closure, and relevant objections.
	Pending,Seen = [Key],set()
	while(Pending):
		K = Pending.pop()
		if(K in Seen or K not in Index):
			continue
		Seen.add(K)
		R = Index[K]
		Pending.extend(R["needs"])
		if("assembly" in R):
			A = R["assembly"]
			if(K==Key):
				Pending.append(A["result"])
			Pending.extend(A.get("all",[]))
			Pending.extend(A.get("answers",{}).values())
			if("via" in A):
				Pending.append(A["via"])
		if("route" in R):
			Pending.extend(routes.targets(R["route"]))
	Seen.update(R["id"] for R in Rows if any(C["id"] in Seen for C in R.get("challenges",[])))
	Checked = {R["id"]:R for R in results.checked_rows(Root,Data,sorted(Seen))}
	Info,Tree,Order = inspect(Key,Checked,Affected)
	return Info,Checked,Tree,Order


def manuscript(Info, Index, Tree, Order):
	Goal = Index[Info["goal"]]
	Spec = Goal["assembly"]
	Lines = ["# "+Goal["title"],"", "**命题。** "+Spec["statement"],"", "## 证明", ""]
	for K in Order:
		Step = Tree["nodes"][K]
		Names = ["["+Index[I]["title"]+"](#claim-"+I+")" for I in Step["inputs"]]
		if(Step["op"]=="and"):
			Conclusion = "结论。" if K==Goal["id"] else "下列中间结论："+Index[K]["assembly"]["statement"]
			Lines.append("由"+"、".join(Names)+"，各分项在各自的假设下成立。按上述顺序取合取即得"+Conclusion)
		else:
			N = Step["rule"]
			Lines.append("由"+"、".join(Names)+"，满足["+Index[N]["title"]+"](#claim-"+N+")的条件。应用该条件定理，得到"+
				("所求结论。" if K==Goal["id"] else "下列中间结论："+Index[K]["assembly"]["statement"]))
		Lines.append("")
	return "\n".join(Lines)


def candidate(Root, Info, Index, Tree, Order):
	import lean_step
	Tool = lean_step.verifier().with_name("lean_routes.py")
	check(Tool.is_file(),"请安装配套的 lean-verify 插件")
	Proc = subprocess.run([sys.executable,"-B","-X","utf8",str(Tool),"--compose"],
		input=state.json_bytes(Tree),capture_output=True,**state.hidden_child_options())
	if(not Proc.stdout):
		raise ValueError(Proc.stderr.decode("utf8",errors="replace")[:500])
	Result = json.loads(Proc.stdout)
	check(Proc.returncode==0 and Result.get("status")=="candidate",Result.get("reason","无法生成候选"))
	Record = Index[Info["goal"]]
	Plan = Record["assembly"]
	Name = "Join"+Plan["result"]+".lean"
	Targets = dict(targets=[dict(id=Plan["result"],file=Name,declaration=Plan["declaration"],
		expected_type=Plan["expected_type"])])
	Statement = manuscript(Info,Index,Tree,Order)
	Files = {"proof.md":Statement.encode(),"verification/targets.json":state.json_bytes(Targets),
		"verification/"+Name:Result["source"].encode()}
	return Name,Files


def prepare(Root, Key, Version=None):
	Info,Index,Tree,Order = inspect_project(Root,Key)
	check(Info["state"]=="ready","尚不能组装: "+(Info.get("reason") or
		"；".join(K["id"]+" · "+K["reason"] for K in Info["missing"]) or "请查看已登记的成果"))
	check(not Version or Version==Info["version"],"目标、归约或前提已变，请重新核对")
	_,Files = candidate(Root,Info,Index,Tree,Order)
	Dir = location(Info)
	Request = dict(schema="mathdesk/assembly-v1",**Info,files={Name:state.digest(Body) for Name,Body in Files.items()})
	with state.writer_lock(reading.local(Root,".research-state/assembly.lock")):
		for Name,Raw in Files.items():
			state.preserve_blob(reading.local(Root,Dir+"/"+Name),Raw)
		state.preserve_blob(reading.local(Root,Dir+"/request.json"),state.json_bytes(Request))
	return dict(Info,state="prepared",folder=Dir,next="请先审查源代码和目标类型，再在独立 Lean 工作目录核验；尚未证明。")


def verify(Root, Args):
	"""Only the explicit local execution path can enter a compiler. Verify the same bytes again on return."""
	import lean_step
	check(Args.ticket and Args.lean_project,"请先准备并核对本版任务，指定 --ticket 和独立的 --lean-project")
	Info,Index,Tree,Order = inspect_project(Root,Args.claim)
	check(Info["state"]=="ready" and Info["version"]==Args.ticket,"组装任务已失效，请复查目标和前提")
	check(not Info["relative"],"依赖外部公理，须分别核查其声明、原文和查库记录，经相对封装复核，不进入严格自动核验")
	Dir = location(Info)
	File,Files = candidate(Root,Info,Index,Tree,Order)
	Pointer = reading.local(Root,Dir+"/request.json")
	Request = dict(schema="mathdesk/assembly-v1",**Info,files={K:state.digest(V) for K,V in Files.items()})
	def current():
		check(Pointer.read_bytes()==state.json_bytes(Request) and all(reading.local(Root,Dir+"/"+Name).read_bytes()==Body for Name,Body in Files.items()),"组装候选已经变化")
	current()
	Project = reading.local(Root,Args.lean_project)
	check(Project.is_dir(),"请先准备可信的独立 Lean 工程")
	def sources():
		for K in Info["inputs"]:
			Piece = Index[K]["check"]["piece"]
			Pathname = reading.local(Project,Piece["file"])
			check(Pathname.is_file() and state.file_hash(Pathname)==Piece["source"],"须使用已核对的同版原件: "+Piece["file"])
	sources()
	state.preserve_blob(reading.local(Project,File),Files["verification/"+File])
	from argparse import Namespace
	Opts = Namespace(**vars(Args))
	Opts.claim,Opts.proof,Opts.targets = Info["result"],Dir+"/proof.md",Dir+"/verification/targets.json"
	Opts.reason = Opts.until = Opts.suspend = Opts.resume = None
	Outcome = lean_step.run(Root,Opts)
	current()
	sources()
	check(reading.local(Project,File).read_bytes()==Files["verification/"+File],"已检查的组装文件改变")
	check(inspect_project(Root,Args.claim)[0]==Info,"核验过程中前提有变化，请按新版本复查")
	Response = dict(Info,state="incomplete",folder=Dir,lean=Outcome)
	if(Outcome["status"]=="checked_targets"):
		Response["state"] = "checked_targets"
		Response["next"] = "作者核验已完成。请由不同会话盲读、比对，封装后才作为结论使用。"
		if(Args.stage):
			stage(Root,Info,Index,Files,File,Args.stage)
			Response["draft"] = Info["result"]
	return Response


def stage(Root, Info, Index, Files, Name, Author):
	"""Register one new unapproved manuscript without altering a question or previous proof."""
	import project_modules as modules
	Key = Info["result"]
	Goal = Index[Info["goal"]]
	Prefix = modules.RESULTS+Key+"/"
	Row = dict(id=Key,kind="result",title=Goal["title"],text=Goal["assembly"]["statement"],
		author_ids=[reading.require_text(Author,"author",200)],needs=Info["inputs"],
		links=[dict(type="question",id=Goal["id"])],files=[])
	for Pathname,Role,Locator in (("proof.md","proof","证明"),("verification/"+Name,"lean",Goal["assembly"]["declaration"]),
		("verification/targets.json","build","targets")):
		Row["files"].append(dict(path=Prefix+Pathname,role=Role,locator=Locator,sha256=state.digest(Files[Pathname])))
	with state.writer_lock(reading.local(Root,".research-state/claims.lock")):
		check(inspect_project(Root,Goal["id"])[0]==Info,"前提或成果编号已变化")
		Target = reading.local(Root,Prefix+"claim.json" if modules.enabled(Root) else "state/claims.json")
		Old = state.read_optional(Target)
		results.bind(Row,Index,Root)
		if(modules.enabled(Root)):
			check(Old is None and modules.CLAIM.fullmatch(Prefix+"claim.json"),"成果目录已存在或编号无效")
			Body = Row
		else:
			Body = json.loads(Old) if Old else dict(schema="mathdesk/claims-v1",claims=[])
			Body["claims"].append(Row)
		Raw = state.json_bytes(Body)
		check(len(Raw)<=1_000_000,"登记文件过大")
		for K,Bytes in Files.items():
			state.preserve_blob(reading.local(Root,Prefix+K),Bytes)
		state.atomic_write(Target,Raw,Old)


def run(Root, Args):
	if(Args.output):
		check(not Args.prepare,"先准备任务，再分别核验")
		return verify(Root,Args)
	check(not Args.stage and not Args.ticket,"只有核验时才可指定 --stage 或 --ticket")
	if(Args.prepare):
		return prepare(Root,Args.claim)
	return inspect_project(Root,Args.claim)[0]


def affected_targets(Index, Change):
	"""Follow confirmed uses, selected reductions and conjunctions, not annotations."""
	Changed = {Change}
	Changed.update(T["id"] for T in Index.get(Change,{}).get("links",[]) if T["type"] in ("refutes","corrects"))
	while True:
		Next = set()
		for Key,R in Index.items():
			Plan = R.get("assembly",{})
			Deps = [*R.get("needs",[]),*Plan.get("all",[]),*Plan.get("answers",{}).values()]
			if(Plan):
				Deps.append(Plan["result"])
			if("via" in Plan):
				Deps.append(Plan["via"])
			if("route" in R):
				Deps.extend(R["route"]["conditions"])
			if(Key not in Changed and Changed.intersection(Deps)):
				Next.add(Key)
		if(not Next):
			return [K for K in Index if K in Changed and Index[K].get("assembly") and Index[K]["kind"]!="withdrawn"]
		Changed.update(Next)


def hints(Root, Index, Change=None, Generate=False, *, Keys=None):
	if(Keys is None):
		Keys = affected_targets(Index,Change) if Change else [K for K,R in Index.items() if R.get("assembly") and R["kind"]!="withdrawn"]
	Rows = []
	for K in Keys:
		try:
			Info = inspect_project(Root,K)[0]
			if(Info["state"]=="ready"):
				if(Generate):
					Info = prepare(Root,K,Info["version"])
				elif(reading.local(Root,location(Info)+"/request.json").is_file()):
					Info["state"] = "prepared"
			Entry = dict(goal=K,state=Info["state"],version=Info["version"])
			if(Info.get("relative")):
				Entry["relative"] = Info["relative"]
			if(Info["missing"]):
				Entry["first"] = Info["missing"][0]
			if(Info["state"]=="prepared"):
				Entry["folder"] = location(Info)
			Rows.append(Entry)
		except (OSError,KeyError,TypeError,ValueError) as Error:
			Rows.append(dict(goal=K,state="blocked",reason=str(Error)[:300]))
	return Rows
