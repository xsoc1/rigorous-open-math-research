"""Editorial routes point at statements. They never add premises or close goals."""
from graphlib import CycleError, TopologicalSorter
import re

import research_state as state


from research_kernel import (context_edges, context_targets, edges, endpoint_version, page_references,
	references, reduction_key)


def question_files(Row):
	"""A question can have a reading page without having a proof binding."""
	if(Row.get("kind") not in ("question","open")):
		return []
	Notes = [F for F in Row.get("files",[]) if F["role"]=="note"]
	return [F for F in Notes if F["path"].split("/")[-1]=="question.md"] or Notes


def page_text(File, Raw):
	"""For a shared manuscript, Lx points to its section; Lx-Ly is an exact range."""
	if(not File["path"].lower().endswith((".md",".txt",".tex",".markdown",".texpart"))):
		return None
	try:
		Text = Raw.decode("utf-8-sig").replace("\r\n","\n")
	except UnicodeDecodeError:
		return None
	Place = File.get("locator","")
	if(not Place and File["path"]=="state/overview.md"):
		import manuscript_checks
		_,Sections = manuscript_checks.overview(Text)
		if("goal" in Sections):
			return Sections["goal"]
	Span = re.fullmatch(r"L([1-9]\d*)(?:[-–]L?([1-9]\d*))?",Place)
	if(Span):
		Lines = Text.splitlines(keepends=True)
		Start = int(Span[1])-1
		End = int(Span[2]) if Span[2] else len(Lines)
		if(not 0<=Start<End<=len(Lines)):
			raise ValueError("题面行号超出原文："+File["path"]+" · "+Place)
		if(not Span[2] and File["path"].lower().endswith((".md",".markdown"))):
			Heading = re.match(r"^ {0,3}(#{1,6})\s",Lines[Start])
			Depth = len(Heading[1]) if Heading else 6
			Next = re.compile(r"^ {0,3}#{1,"+str(Depth)+r"}\s")
			End = next((N for N in range(Start+1,End) if Next.match(Lines[N])),End)
		Text = "".join(Lines[Start:End])
	if(not Text.strip()):
		raise ValueError("题面为空："+File["path"])
	return Text


def page_version(Root, Row, *, Blobs=None):
	"""Bind the local question bytes, never export the reading page itself."""
	from reading_materials import local
	Parts = []
	for F in question_files(Row):
		Name = F["path"]
		if(Blobs is not None):
			Raw = Blobs[Name]
		else:
			Pathname = local(Root,Name)
			if(not Pathname.is_file() or not 0<Pathname.stat().st_size<=8_000_000):
				raise ValueError("题面缺失或超过 8 MB："+Name)
			Raw = Pathname.read_bytes()
		Body = page_text(F,Raw)
		Digest = state.digest(Raw) if Body is None or F.get("sha256") else None
		if(F.get("sha256") and Digest!=F["sha256"]):
			raise ValueError("已绑定的题面原件有变化："+Name)
		Parts.append([Name,F.get("locator",""),Body if Body is not None else dict(binary=Digest)])
	# A reading link can point to a question without a formal proof binding.
	# Changing just its registered statement must also invalidate the page pin.
	return state.digest(state.json_bytes([endpoint_version(Row),Parts])) if Parts else None


def page_versions(Root, Row, Index):
	return {K:V for K in page_references(Row) if (V:=page_version(Root,Index[K]))}


def link_targets(Row):
	"""Live editorial targets not already covered by a route or question page."""
	for Kind,Key in edges(Row,"revision"):
		yield Kind,Key
	for Kind,Key in edges(Row,"question"):
		if(Key not in Row.get("route_pages",{}) and Key not in Row.get("route_context",{})):
			yield Kind,Key


def link_versions(Root, Row, Index):
	Pins = {}
	for Kind,Key in link_targets(Row):
		if(Key not in Index):
			raise ValueError(Row["id"]+" · 缺少所指陈述："+Key)
		Target = Index[Key]
		Pin = dict(version=endpoint_version(Target,Index))
		if(Page:=page_version(Root,Target)):
			Pin["page"] = Page
		Pins[Kind+":"+Key] = Pin
	return Pins


def pin_links(Root, Row, Index):
	"""Only registration can vouch for the version the author actually saw."""
	if(Values:=link_versions(Root,Row,Index)):
		Row["relation_versions"] = Values


def check_links(Root, Row, Index):
	if("relation_versions" not in Row):
		return  # Historical records did not attest to these versions.
	Saved = Row["relation_versions"]
	Current = link_versions(Root,Row,Index)
	# A new edge may be attached to a legacy entry. Do not invent old attestations.
	for Key,Pin in Saved.items():
		if(Current.get(Key)!=Pin):
			raise ValueError(f'{Row["id"]} · {Key} 所指的陈述、前提或题面与登记版本不同，请核对原件')


def retain_links(Row):
	"""When a link moves into a history record it is no longer a live edge."""
	if("relation_versions" in Row):
		Live = {Kind+":"+Key for Kind,Key in link_targets(Row)}
		Remaining = {K:V for K,V in Row["relation_versions"].items() if K in Live}
		if(Remaining):
			Row["relation_versions"] = Remaining
		else:
			del Row["relation_versions"]


def freeze(Root, Row, Index, *, Register=False):
	"""Add page versions outside the legacy statement pin and proof signature."""
	if("route" in Row):
		check_pins(Row,Index)
		Row["route_context"] = pins(Row,Index)
	if(Root is not None):
		Pages = page_versions(Root,Row,Index)
		if("route_pages" in Row and Row["route_pages"]!=Pages):
			raise ValueError(Row["id"]+" · 路线题面原文已变化，请核对对应问题")
		if(Pages and "route_pages" not in Row):
			Row["route_pages"] = Pages
			if(Row.get("borrowed")):
				Row["route_local"] = True
		if(Register):
			pin_links(Root,Row,Index)
		else:
			check_links(Root,Row,Index)


def page_issue(Root, Row, Index):
	try:
		check_links(Root,Row,Index)
	except (OSError,ValueError) as Error:
		return str(Error)
	if("route_pages" not in Row):
		return ""
	try:
		for K,Role in page_references(Row).items():
			if(K not in Index or Row["route_pages"].get(K)!=page_version(Root,Index[K])):
				return f"{Row['id']} · 路线{Role} {K} 的题面原文已变化，请核对原文和登记陈述"
	except (OSError,ValueError) as Error:
		return f"{Row['id']} · 路线{Role} {K} 的题面无法核对：{Error}"
	return ""


def borrowed_issue(Row, Index):
	"""An older borrower can only attest to the endpoints actually stored by its source."""
	Rule = references(Row)
	if(not Rule or not Row.get("borrowed")):
		return ""
	import result_record as results
	Unpinned = set(Rule) if "route_context" not in Row else set()
	Upstream = Row["borrowed"]
	while Upstream:
		for Link in Upstream.get("context",[]):
			K = Link["id"]
			if(K not in Rule):
				continue
			if(K not in Index or results.signature(Index[K])!=Link["version"]):
				return f"{Row['id']} · 原项目路线{Rule[K]} {K} 已变化，请从原项目同步同版陈述"
			if(not Index[K].get("needs") and not Index[K].get("binding",{}).get("parents")):
				Unpinned.discard(K)
		Upstream = Upstream.get("upstream")
	if(Unpinned):
		return Row["id"]+" · 旧引入记录未固定路线条目或其前提，请从原项目重新打包："+", ".join(sorted(Unpinned))
	return ""


def difference(Key, Local, Base):
	"""Check the route separately from the version of the theorem carrying it."""
	A,B = Local[Key],Base[Key]
	if(not A.get("route") and not B.get("route")):
		return ""
	if(reduction_key(A.get("route"))!=reduction_key(B.get("route"))):
		return Key+" · 请核对两个版本的路线所指条目"
	for K,Role in references(A).items():
		if(K not in Local or K not in Base or endpoint_version(Local[K],Local)!=endpoint_version(Base[K],Base)):
			return f"{Key} · 路线{Role} {K} 的陈述或前提版本不同，请先核对"
	return ""


def pins(Row, Index):
	"""Freeze the exact scope independently of the author's proof and its review status."""
	if(Issue:=borrowed_issue(Row,Index)):
		raise ValueError(Issue)
	Values = {}
	for K,Role in references(Row).items():
		if(K not in Index):
			raise ValueError(f"{Row['id']} · 缺少路线{Role} {K}，请先同步该条目的原陈述")
		Values[K] = dict(role=Role,version=endpoint_version(Index[K],Index))
	return Values


def check_pins(Row, Index):
	Known = Row.get("route_context")
	if(Known is None):
		return
	Expected = pins(Row,Index)
	if(Known!=Expected):
		Key = next((K for K,V in Expected.items() if not isinstance(Known,dict) or Known.get(K)!=V),None)
		Item = Expected[Key]["role"]+" "+Key if Key else "引用"
		raise ValueError(f"{Row['id']} · 路线{Item}与登记的版本不同，请对照目标、条件和实例并另立修订版")


def bind(Rows, Index=None):
	"""Expand IDs from the same local or PR snapshot; never accept a supplied grade."""
	if(Index is None):
		Index = {R["id"]:R for R in Rows}
	Graph = {}
	for Row in Rows:
		if(Row["kind"]=="counterexample"):
			Targets = sorted({K for Kind,K in edges(Row,"revision") if Kind=="refutes"})
			if(Targets):
				Row["challenges"] = [dict(id=K,text=Index[K]["text"]) for K in Targets]
		if("route" not in Row):
			continue
		R = Row["route"]
		Key = Row["id"]
		if(not isinstance(R,dict) or set(R) not in ({"goal","conditions","test"},{"goal","conditions","example"})
			or not isinstance(R["conditions"],list) or not R["conditions"]
			or Row["kind"] not in ("result","lemma","method","open") or Row.get("aliasOf") or not Row["text"].strip()):
			raise ValueError(Key+" · 路线需要条件命题、目标、非空条件及一个实例或待检验的问题")
		if(Row["kind"]=="open" and (Row.get("formal") or any(F["role"]=="proof" for F in Row["files"]))):
			raise ValueError(Key+" · 拟议路线不能充当证明; 成稿后用独立的条件命题交付")
		Target = R["goal"]
		Inputs = R["conditions"]
		Refs = targets(R)
		if(not all(isinstance(K,str) for K in Refs)):
			raise ValueError(Key+" · 目标、条件和实例请使用条目编号")
		for K,Role in references(Row).items():
			if(K not in Index):
				raise ValueError(f"{Key} · 缺少路线{Role} {K}，请先同步该条目的原陈述")
		if(any(not isinstance(K,str) or K not in Index or Index[K].get("aliasOf") or not Index[K]["text"].strip() for K in Refs)
			or len(set(Refs+[Key])) != len(Refs)+1 or set([Target,*Inputs]).intersection(Row["needs"])):
			raise ValueError(Key+" · 路线引用须有明确陈述, 不得重复、自引或把待证条件当作证明前提")
		if(Index[Target]["kind"]=="withdrawn"):
			del Row["route"]
			continue
		check_pins(Row,Index)
		if("test" in R and (not isinstance(R["test"],str) or not R["test"].strip() or len(R["test"])>1000)):
			raise ValueError(Key+" · 写明要在哪类对象上检验什么条件")
		def statement(K):
			return dict(id=K,text=Index[K]["text"])
		Row["reduction"] = dict(goal=statement(Target),conditions=[statement(K) for K in Inputs])
		if("example" in R):
			Row["reduction"]["example"] = statement(R["example"])
		Graph.setdefault(Target,set()).update([Key,*Inputs])
	if(Graph):
		for Row in Rows:
			if(Row["needs"]):
				Graph.setdefault(Row["id"],set()).update(Row["needs"])
		try:
			TopologicalSorter(Graph).prepare()
		except CycleError as Error:
			raise ValueError("拆题或证明前提形成循环: "+" → ".join(Error.args[1])) from Error


def reviewed(Row):
	Check = Row.get("check",{})
	return (Check.get("tier")=="lean" and Check["code"] in ("strict","external") and not Row.get("issues")
		and not Check.get("appendix",{}).get("missing"))


def objections(Rows, Affected=()):
	Disputed = set(Affected)
	for R in Rows:
		if(R.get("challenges")):
			Active = (not R.get("route_issue") and reviewed(R) and R["check"]["code"]=="strict" and
				bool(R["check"].get("challengesReviewed")) and R["id"] not in Disputed)
			yield dict(id=R["id"],targets=[C["id"] for C in R["challenges"]],verified=Active)


def outline(Rows, Affected=()):
	"""One branch per sufficient condition. A refutation stops only its consumers."""
	Index = {R["id"]:R for R in Rows}
	Disputed = set(Affected)
	Refuted, Questions = {}, {}
	for Note in objections(Rows,Disputed):
		for K in Note["targets"]:
			(Refuted if Note["verified"] else Questions).setdefault(K,[]).append(Note["id"])
	def ready(K):
		return K not in Disputed and reviewed(Index[K])
	Out = []
	for Row in Rows:
		if("route" not in Row or Row.get("route_issue")):
			continue
		R, Key = Row["route"], Row["id"]
		Ids = [R["goal"],Key,*R["conditions"]]
		Stops = {K:Refuted[K] for K in Ids if K in Refuted}
		Missing = [K for K in R["conditions"] if not ready(K)]
		Checked = ready(Key) and Row["check"].get("routeReviewed") is True
		Witness = R.get("example")
		Sample = bool(Witness and ready(Witness) and Witness not in Refuted)
		Signals = {K:Questions[K] for K in [*Ids,Witness] if K in Questions}
		Item = dict(R,via=Key,verified=Checked,missing=Missing,objections=Stops,
			signals=sorted({Q for Notes in Signals.values() for Q in Notes}),
			sample=Sample,exampleIssues=Refuted.get(Witness,[]))
		if(Signals):
			Item["signalsByTarget"] = Signals
		if(Row["kind"]=="open"):
			Item["proposed"] = True
			if("proposal" in Row):
				P = Row["proposal"]
				Item["contribution"] = dict(state=P["state"],stale=P["stale"],uses=len(P["uses"]),
					**{K:P[K] for K in ("by","url","at") if K in P})
		Out.append(Item)
	return Out


def relation_keys(Rows, Seen, Corrections):
	"""The text at the far end of a map edge matters even when the ID is unchanged."""
	Names = set()
	for Name in Seen:
		if(not Name.startswith("claim-")):
			continue
		Key = Name[6:]
		R = Rows.get(Key,{})
		Route = R.get("proposed_route",R.get("route"))
		if(Route and R.get("kind")!="withdrawn"):
			Names.update(targets(Route))
		if(R.get("kind")=="counterexample"):
			Names.update(L["id"] for L in R.get("links",[]) if L["type"]=="refutes")
		Names.update(Corrections.get(Key,[]))
	Pending = list(Names)
	while(Pending):
		for Key in Corrections.get(Pending.pop(),[]):
			if(Key not in Names):
				Names.add(Key)
				Pending.append(Key)
	return Names


def relation_inputs(Rows, Seen, Corrections, Affected, *, Watched=None):
	Names = relation_keys(Rows,Seen,Corrections)
	if(not Names):
		return None
	if(Watched is not None):
		Watched.update(Names)
	import research_state as state
	# Moving the same counterexample from A to B changes the edge, even if
	# this chapter already mentions both A and B and neither text changed.
	Inputs = []
	for K in sorted(Names & Rows.keys()):
		Row = Rows[K]
		Inputs.append([K,Row.get("kind"),Row.get("text"),Row.get("binding",{}).get("content"),
			K in Affected,sorted(Corrections.get(K,[]))])
	return state.digest(state.json_bytes(Inputs))


def roots(Links, Frontier=()):
	"""Goals nested as conditions are reached from their parent, not sibling projects."""
	Inputs = {K for R in Links for K in R["conditions"]}
	Goals = list(dict.fromkeys(R["goal"] for R in Links if R["goal"] not in Inputs))
	Keys = set(Goals)
	return list(dict.fromkeys(K for K in ("Q1",*Frontier,*Goals) if K in Keys))


def targets(Rule):
	return [Rule["goal"],*Rule["conditions"]]+([Rule["example"]] if "example" in Rule else [])


def context(Rows):
	"""Backlinks are a reading aid. Do not materialize them in either claim."""
	Index = {R["id"]:R for R in Rows}
	for R in Rows:
		if("route" not in R):
			continue
		Rule = R["route"]
		for K in targets(Rule):
			if(K not in Index):
				continue
			if(K==Rule["goal"]):
				Label,Back = "指向问题","备选路线"
				# An explicit question link already connects this pair. Use its
				# more specific description in the reader, not two identical links.
				if(any(L["type"]=="question" and L["id"]==K for L in R.get("links",[]))):
					continue
			elif(K==Rule.get("example")):
				Label,Back = "适用实例","检验路线"
			else:
				Label,Back = "所需条件","采用此条件"
			R["context"].append(dict(label=Label,id=K))
			Index[K]["context"].append(dict(label=Back,id=R["id"]))


def connect(Root, Update, Materials=None):
	"""Add one explicit relation to its owner, never rewrite an existing choice."""
	import json
	import project_modules as modules
	import reading_materials as reading
	import research_state as state
	import result_record as results
	import route_credit

	if(not isinstance(Update,dict) or set(Update) not in ({"claim","route"},{"claim","refutes"},
		{"claim","proposal","route"},{"claim","decision","revision"},{"claim","credit","revision"},{"claim","credit"},{"claim","assembly"})
		or not isinstance(Update["claim"],str)):
		raise ValueError("supply one explicit route, proposal, decision, credit, assembly or refutation")
	Key = Update["claim"]
	with state.writer_lock(reading.local(Root,".research-state/claims.lock")):
		Name = "state/claims.json"
		LegacyFile = reading.local(Root,Name)
		if(LegacyFile.is_file() and LegacyFile.stat().st_size>1_000_000):
			raise ValueError("invalid "+Name)
		Old = state.read_optional(LegacyFile)
		Legacy = json.loads(Old,object_pairs_hook=modules.unique) if Old is not None else None
		Files = modules.files(Root)
		Data = results.catalog(Root,Legacy,Files)
		Rows = results.records(Data)
		if("proposal" in Update):
			if(Materials):
				raise ValueError("请在登记新提案后单独关联阅读材料")
			return route_credit.create(Root,Key,Update,Legacy,Files,Data,Old)
		ById = {R["id"]:R for R in Rows}
		Row = ById.get(Key)
		if(not Row or Row.get("aliasOf") or Row["kind"]=="withdrawn" or not Row["text"].strip()):
			raise ValueError("use a current claim with an explicit statement: "+Key)
		Raw = next(R for R in Data["claims"] if R["id"]==Key)
		results.require_relations(Raw)
		Modular = modules.RESULTS+Key+"/claim.json"
		if(Modular in Files):
			Name,Old = Modular,Files[Modular]
		elif(Key=="Q1" and modules.MARKER in Files and not any(R["id"]==Key for R in (Legacy or {}).get("claims",[]))
			and "assembly" in Update):
			Name,Old = modules.MARKER,Files[modules.MARKER]
		elif(not Legacy or not any(R["id"]==Key for R in Legacy["claims"])):
			raise ValueError("put the relation on the reduction or counterexample, not the project question")
		if(Name in Files):
			# A failed edit must not change a module cached by its original bytes.
			from copy import deepcopy
			Position = Data["claims"].index(Raw)
			Data["claims"][Position] = Raw = deepcopy(Raw)
		if(any(K in Update for K in ("decision","credit","assembly"))):
			Changed = route_credit.update(Row,Raw,ById,Update)
		elif("route" in Update):
			Field = "proposed_route" if Row["kind"]=="open" else "route"
			if(Field in Raw and reduction_key(Raw[Field])!=reduction_key(Update["route"])):
				raise ValueError("existing route differs; review the change in "+Name)
			Changed = Field not in Raw
			if(Changed):
				Raw[Field] = Update["route"]
		else:
			Ids = Update["refutes"]
			if(Row["kind"]!="counterexample" or not isinstance(Ids,list) or not Ids or
				not all(isinstance(K,str) and K in ById and ById[K]["text"].strip() and not ById[K].get("aliasOf") for K in Ids)
				or len(set(Ids))!=len(Ids)):
				raise ValueError("refutes requires a counterexample and distinct, stated targets")
			Prior = {L["id"] for L in Raw.get("links",[]) if L["type"]=="refutes"}
			if(Prior and Prior!=set(Ids)):
				raise ValueError("existing targets differ; review the change in "+Name)
			Changed = not Prior
			if(Changed):
				if(Issue:=page_issue(Root,Raw,ById)):
					raise ValueError(Issue)
				Added = [dict(type="refutes",id=K) for K in Ids]
				Raw["links"] = Raw.get("links",[])+Added
				Raw.setdefault("relation_versions",{}).update(link_versions(Root,dict(links=Added),ById))
		# Check the combined graph before writing either the relationship or the reading links.
		Checked = results.records(Data)
		if("route" in Update):
			if(not any(R["id"]==Key and "route" in R for R in Checked)):
				raise ValueError("cannot attach a route to a withdrawn goal")
			if(Changed and Field=="route"):
				freeze(Root,Raw,ById)
		Target = reading.local(Root,Name)
		Report = dict(mapped=Key,map_changed=Changed)
		if(Materials):
			Report["links_added"] = reading.merge(Root,Materials)
		if(Changed):
			if(Name==modules.MARKER):
				Draft = json.loads(Old)
				Draft["question"] = Raw
			elif(Name==Modular):
				# Reading links may have just updated materials in this same module.
				Draft = json.loads(Old)
				if(Report.get("links_added")):
					Old = state.read_optional(Target)
					Current = json.loads(Old,object_pairs_hook=modules.unique)
					if(dict(Current,materials=[])!=dict(Draft,materials=[])):
						raise ValueError("module changed during save: "+Name)
					Draft = Current
				Draft.update(Raw)
			else:
				Draft = Legacy
			# Keep the original key order: a single edge should not reorder an entire project.
			Body = (json.dumps(Draft,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
			if(len(Body)>1_000_000):
				raise ValueError("oversized catalogue: "+Name)
			state.atomic_write(Target,Body,Old)
		if("decision" in Update):
			Report["revision"] = next(R["proposal"]["revision"] for R in Checked if R["id"]==Key)
		if("assembly" in Update):
			import proof_assembly
			Report["assemblies"] = proof_assembly.hints(Root,{R["id"]:R for R in Checked},Key,Generate=True)
		return Report


def brief(Root, Catalogue, Focus, Affected, Frontier=()):
	"""Focus on one question; a counterexample also finds its targeted routes."""
	import result_record as results
	Rows = results.records(Catalogue)
	ById = {R["id"]:R for R in Rows}
	Links = [R for R in Rows if "route" in R]
	Goals = roots([R["route"] for R in Links],Frontier)
	Goal = Focus or (Goals[0] if Goals else None)
	Challenged = [C["id"] for C in ById.get(Goal,{}).get("challenges",[])]
	Scope = {Goal,*Challenged}
	Chosen = [R for R in Links if Scope.intersection([R["id"],*targets(R["route"])])]
	Keys = {K for R in Chosen for K in [R["id"],*targets(R["route"])]}
	Notes = [R["id"] for R in Rows if any(C["id"]==Goal or C["id"] in Keys for C in R.get("challenges",[]))]
	# A standalone pair is discoverable from either end, even without a route.
	if(not Chosen and not Notes and not Challenged):
		return None
	if(Challenged):
		Keys.add(Goal)
	Checked = results.checked_rows(Root,Catalogue,[*Keys,*Notes])
	Index = {R["id"]:R for R in Checked}
	Active = {R["id"] for R in Chosen}
	for Row in Checked:
		if(Row["id"] not in Active):
			Row.pop("route",None)
	Options = outline(Checked,Affected)
	Options.sort(key=lambda R:(R["via"]!=Goal and R["goal"] not in Scope,
		bool(R["objections"]),not R["verified"],len(R["missing"])))
	for R in Options[:3]:
		R["statement"] = Index[R["via"]]["text"][:360]
		R["gaps"] = [(Index[K]["gap"] or Index[K]["text"])[:240] for K in R["missing"][:3]]
	Answer = dict(focus=Goal,alternatives=Options[:3],other=max(0,len(Options)-3))
	if(P:=ById.get(Goal,{}).get("proposal")):
		Answer["revision"] = P["revision"]
		Answer["uses"] = P["uses"][:5]
		if(P.get("decisions")):
			Answer["decision"] = P["decisions"][-1]
	if(Challenged):
		Answer["refutes"] = Challenged
	Pairs = [P for P in objections(Checked,Affected) if P["id"]==Goal or Goal in P["targets"]]
	if(Pairs):
		Answer["counterexamples"] = Pairs[:3]
		if(len(Pairs)>3):
			Answer["other_counterexamples"] = len(Pairs)-3
	if(len(Goals)>1):
		Answer["goals"] = [dict(id=K,title=ById[K]["title"][:90]) for K in Goals[:6]]
		Answer["other_goals"] = max(0,len(Goals)-6)
	return Answer
