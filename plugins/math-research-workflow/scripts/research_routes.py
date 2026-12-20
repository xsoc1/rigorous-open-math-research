"""Editorial routes point at statements. They never add premises or close goals."""
from graphlib import CycleError, TopologicalSorter


def bind(Rows):
	"""Expand IDs from the same local or PR snapshot; never accept a supplied grade."""
	Index = {R["id"]:R for R in Rows}
	Graph = {}
	for Row in Rows:
		if(Row["kind"]=="counterexample"):
			Targets = sorted({Link["id"] for Link in Row.get("links",[]) if Link["type"]=="refutes"})
			if(Targets):
				Row["challenges"] = [dict(id=K,text=Index[K]["text"]) for K in Targets]
		if("route" not in Row):
			continue
		R = Row["route"]
		Key = Row["id"]
		if(not isinstance(R,dict) or set(R) not in ({"goal","conditions","test"},{"goal","conditions","example"})
			or not isinstance(R["conditions"],list) or not R["conditions"]
			or Row["kind"] not in ("result","lemma","method") or Row.get("aliasOf") or not Row["text"].strip()):
			raise ValueError(Key+" · 路线需要条件命题、目标、非空条件及一个实例或待检验的问题")
		Target = R["goal"]
		Inputs = R["conditions"]
		Refs = [Target,*Inputs]+([R["example"]] if "example" in R else [])
		if(any(not isinstance(K,str) or K not in Index or Index[K].get("aliasOf") or not Index[K]["text"].strip() for K in Refs)
			or len(set(Refs+[Key])) != len(Refs)+1 or set([Target,*Inputs]).intersection(Row["needs"])):
			raise ValueError(Key+" · 路线引用须有明确陈述, 不得重复、自引或把待证条件当作证明前提")
		if(Index[Target]["kind"]=="withdrawn"):
			del Row["route"]
			continue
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


def outline(Rows, Affected=()):
	"""One branch per sufficient condition. A refutation stops only its consumers."""
	Index = {R["id"]:R for R in Rows}
	Disputed = set(Affected)
	Refuted, Questions = {}, {}
	for R in Rows:
		if(R.get("challenges")):
			Active = (reviewed(R) and R["check"]["code"]=="strict" and
				R["check"].get("challengesReviewed") and R["id"] not in Disputed)
			for Challenge in R["challenges"]:
				(Refuted if Active else Questions).setdefault(Challenge["id"],[]).append(R["id"])
	def ready(K):
		return K not in Disputed and reviewed(Index[K])
	Out = []
	for Row in Rows:
		if("route" not in Row):
			continue
		R, Key = Row["route"], Row["id"]
		Ids = [R["goal"],Key,*R["conditions"]]
		Stops = {K:Refuted[K] for K in Ids if K in Refuted}
		Missing = [K for K in R["conditions"] if not ready(K)]
		Checked = ready(Key) and Row["check"].get("routeReviewed") is True
		Witness = R.get("example")
		Sample = bool(Witness and ready(Witness) and Witness not in Refuted)
		Out.append(dict(R,via=Key,verified=Checked,missing=Missing,objections=Stops,
			signals=sorted({Q for K in [*Ids,Witness] for Q in Questions.get(K,[])}),
			sample=Sample,exampleIssues=Refuted.get(Witness,[])))
	return Out


def brief(Root, Catalogue, Focus, Affected):
	"""Bound the handoff to the current question, including relevant objections."""
	import result_record as results
	Rows = results.records(Catalogue)
	Links = [R for R in Rows if "route" in R]
	if(not Links):
		return None
	Goal = Focus or ("Q1" if any(R["route"]["goal"]=="Q1" for R in Links) else Links[0]["route"]["goal"])
	Chosen = [R for R in Links if Goal in (R["id"],R["route"]["goal"],*R["route"]["conditions"],R["route"].get("example"))]
	if(not Chosen):
		return None
	Keys = set()
	for R in Chosen:
		Rule = R["route"]
		Keys.update([R["id"],Rule["goal"],*Rule["conditions"]])
		if("example" in Rule):
			Keys.add(Rule["example"])
	Notes = [R for R in Rows if R["kind"]=="counterexample" and any(
		L["type"]=="refutes" and L["id"] in Keys for L in R.get("links",[]))]
	Checked = results.checked_rows(Root,Catalogue,[*Keys,*(R["id"] for R in Notes)])
	Index = {R["id"]:R for R in Checked}
	Active = {R["id"] for R in Chosen}
	for Row in Checked:
		if(Row["id"] not in Active):
			Row.pop("route",None)
	Options = outline(Checked,Affected)
	Options.sort(key=lambda R:(bool(R["objections"]),not R["verified"],len(R["missing"])))
	for R in Options[:3]:
		R["statement"] = Index[R["via"]]["text"][:360]
		R["gaps"] = [(Index[K]["gap"] or Index[K]["text"])[:240] for K in R["missing"][:3]]
	return dict(focus=Goal,alternatives=Options[:3],other=max(0,len(Options)-3))
