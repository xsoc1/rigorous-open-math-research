"""An idea is a contribution even when it proves nothing. Keep credit out of proof inputs."""
import re

import project_modules as modules
import research_state as state
from reading_materials import local, require_text

STATES = {"adopted":"已采纳","parked":"已搁置","replaced":"已取代","proposed":"已提出"}
LINK = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/(?:issues|pull)/[1-9]\d*(?:#[\w-]+)?",re.ASCII)


def origin(Data):
	if(not isinstance(Data,dict) or Data.keys()-{"by","at","url","decisions"}):
		raise ValueError("请只登记署名、时间、讨论来源和处理记录")
	for K in ("by","at","url"):
		if(K in Data):
			require_text(Data[K],K,480 if K=="url" else 120)
	if("url" in Data and not LINK.fullmatch(Data["url"])):
		raise ValueError("请给出 GitHub 议题或 PR 的原始链接")
	return Data


def decision(Index, Key, Data):
	if(not isinstance(Data,dict) or Data.keys()-{"state","reason","replacement","by","at","version"}
		or Data.get("state") not in STATES):
		raise ValueError("未知路线处理方式")
	require_text(Data.get("reason"),"处理理由",1000)
	if("by" in Data):
		require_text(Data["by"],"记录人",120)
	if(Data["state"]=="replaced"):
		Other = Index.get(Data.get("replacement"))
		if(not Other or Other["id"]==Key or Other.get("route",{}).get("goal")!=Index[Key]["route"]["goal"]):
			raise ValueError("请指定同一目标下的另一条路线")
	elif("replacement" in Data):
		raise ValueError("只有取代时需要另一条路线")


def annotate(Rows):
	Index = {R["id"]:R for R in Rows}
	for R in Rows:
		if(R["kind"]!="open" or "route" not in R):
			continue
		Meta = origin(R.get("contribution",{}))
		History = Meta.get("decisions",[])
		if(not isinstance(History,list)):
			raise ValueError("路线处理记录必须是列表")
		for D in History:
			decision(Index,R["id"],D)
			state.require_hash(D.get("version"))
			require_text(D.get("at"),"处理时间",64)
		# A decision concerns this statement and its exact conditions, not just their names.
		Id = state.digest(state.json_bytes([R["text"],R["route"],R["reduction"]]))
		Last = History[-1] if History else None
		Stale = bool(Last and Last["version"]!=Id)
		Status = Last["state"] if Last and not Stale else "proposed"
		R["proposal"] = dict(version=Id,state=Status,caption=STATES[Status],stale=Stale,uses=[],
			revision=state.digest(state.json_bytes([Id,Meta])),**Meta)
	for R in Rows:
		for L in R.get("links",[]):
			P = Index[L["id"]].get("proposal")
			if(P and L["type"]=="source" and L.get("version")):
				state.require_hash(L["version"])
				P["uses"].append(dict(id=R["id"],historical=L["version"]!=P["version"]))


def create(Root, Key, Update, Legacy, Files, Data, OldBytes):
	"""One document per new node in a modular project; a single atomic edit on older sites."""
	import result_record as results
	Spec = Update["proposal"]
	if(not isinstance(Spec,dict) or Spec.keys()-{"title","idea","by","url","questions"}
		or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,59}",Key)):
		raise ValueError("请用一个新的稳定编号提交路线")
	Meta = origin({K:Spec[K] for K in ("by","url") if K in Spec})
	Rule = Update["route"]
	Questions = Spec.get("questions",[])
	if(not isinstance(Questions,list) or not isinstance(Rule,dict)):
		raise ValueError("请给出路线和所需条件")
	New = []
	for Q in Questions:
		if(not isinstance(Q,dict) or set(Q)!={"id","title","text"} or Q["id"] not in Rule.get("conditions",[])
			or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,71}",Q["id"])):
			raise ValueError("新问题须是本路线所需的条件")
		New.append(dict(id=Q["id"],title=require_text(Q["title"],"条件",140),
			text=require_text(Q["text"],"陈述",12000),kind="question",files=[],needs=[]))
	New.append(dict(id=Key,title=require_text(Spec.get("title"),"路线题名",140),kind="open",
		text=require_text(Spec.get("idea"),"核心思路",12000),files=[],needs=[],proposed_route=Rule,contribution=Meta))
	Existing = {R["id"].casefold():R for R in Data["claims"]}
	Pending = {}
	for R in New:
		Old = Existing.get(R["id"].casefold())
		if(Old):
			Prior = dict(Old)
			if("contribution" in Prior):
				Prior["contribution"] = {K:V for K,V in Prior["contribution"].items() if K not in ("at","decisions")}
			if(Prior!=R):
				raise ValueError("已有同编号的不同条目: "+R["id"])
			continue
		if(R["id"].casefold() in Pending):
			raise ValueError("重复的编号")
		Pending[R["id"].casefold()] = R
	if(not Pending):
		Row = next(R for R in results.records(Data) if R["id"]==Key)
		return dict(mapped=Key,map_changed=False,revision=Row["proposal"]["revision"])
	Meta["at"] = state.utc_now()
	Test = results.records(dict(Data,claims=Data["claims"]+list(Pending.values())))
	Row = next(R for R in Test if R["id"]==Key)
	if(not Row.get("proposal")):
		raise ValueError("不能指向已撤回的目标")
	if(Files):
		for R in Pending.values():
			Name = modules.RESULTS+R["id"]+"/claim.json"
			if(not modules.CLAIM.fullmatch(Name)):
				raise ValueError("无效的模块名")
			state.atomic_write(local(Root,Name),state.json_bytes(R),None)
	else:
		Name = "state/claims.json"
		Target = local(Root,Name)
		Legacy["claims"].extend(Pending.values())
		Raw = state.json_bytes(Legacy)
		if(len(Raw)>1_000_000):
			raise ValueError("清单过大，请用独立成果目录")
		state.atomic_write(Target,Raw,OldBytes)
	return dict(mapped=Key,map_changed=True,revision=Row["proposal"]["revision"])


def update(Row, Raw, Index, Update):
	if("decision" in Update):
		Info = Row.get("proposal")
		if(not Info):
			raise ValueError("只能记录拟议路线的采纳决定")
		D = Update["decision"]
		decision(Index,Row["id"],D)
		if("at" in D or "version" in D):
			raise ValueError("处理时间和版本由工作流记录")
		if(D["state"]=="replaced"):
			Seen = {Row["id"]}
			After = D["replacement"]
			while After:
				if(After in Seen):
					raise ValueError("不能互相取代，请保留一条现行路线")
				Seen.add(After)
				Next = Index[After].get("proposal",{})
				After = Next["decisions"][-1]["replacement"] if Next.get("state")=="replaced" else None
		History = Raw.setdefault("contribution",{}).setdefault("decisions",[])
		Event = dict(D,version=Info["version"])
		if(History and Event=={K:V for K,V in History[-1].items() if K!="at"}):
			return False
		if(Update.get("revision")!=Info["revision"]):
			raise ValueError("路线内容或处理记录已变，请重新读取")
		History.append(dict(Event,at=state.utc_now()))
		return True
	if("credit" in Update):
		Key = Update["credit"]
		Source = Index.get(Key,{}).get("proposal")
		if(not Source or Row["kind"] not in ("method","result","lemma","counterexample") or Key in Row["needs"]):
			raise ValueError("请选择另一条拟议路线作为思路来源")
		if("revision" in Update and Update["revision"]!=Source["revision"]):
			raise ValueError("思路来源已变，请刷新后核对")
		Prior = [L for L in Raw.get("links",[]) if L["type"]=="source" and L["id"]==Key]
		if(Prior):
			if(not Prior[0].get("version")):
				Prior[0]["version"] = Source["version"]
				return True
			if(Prior[0]["version"]!=Source["version"]):
				raise ValueError("所用的路线已经换版，请复查引用")
			return False
		Raw.setdefault("links",[]).append(dict(type="source",id=Key,version=Source["version"]))
		return True
	import proof_assembly
	Plan = proof_assembly.contract(Raw,Update["assembly"])
	if("assembly" in Raw and Raw["assembly"]!=Plan):
		raise ValueError("组装目标已固定；改变目标请另立版本")
	if("assembly" in Raw):
		return False
	Raw["assembly"] = Plan
	return True
