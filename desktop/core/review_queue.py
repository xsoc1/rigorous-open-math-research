"""One opt-in handoff per PR. A remote revision is data, never a checkout."""
from pathlib import Path
import re
import tempfile

import agent_review as review
from agent_review import ensure, state
import research_notes
import github_board as board


def pull(Config, Item):
	ensure(Item["__typename"]=="PullRequest" and Item["state"]=="OPEN","不是开放的 PR")
	ensure(all(re.fullmatch("[a-f0-9]{40}",Item[K]) for K in ("headRefOid","baseRefOid")),"提交标识无效")
	return dict(repo=Config["repo"],repository=Config["repository"],visibility=Config["visibility"],
		head=Item["headRefOid"],base=Item["baseRefOid"],number=Item["number"],count=Item["changedFiles"],
		author=(Item["author"] or {}).get("login",""),draft=Item["isDraft"])


def blobs(Config, Queries):
	"""Use variables for untrusted paths. Text only, bounded per query and across the task."""
	ensure(len(Queries)<=48,"远端材料过多，请缩小范围或在本地送审")
	if(not Queries):
		return {}
	Args = {"p"+str(I):Rev+":"+review.safe_name(Name) for I,(Rev,Name) in enumerate(Queries)}
	Fields = " ".join(K+":object(expression:$"+K+"){...on Blob{isBinary isTruncated byteSize text}}" for K in Args)
	Data = board.verify(Config,Fields,Args,"".join(",$"+K+":String!" for K in Args))
	Files = {}
	Size = 0
	for Q,K in zip(Queries,Args):
		Blob = Data[K]
		if(Blob is None):
			continue
		ensure(Blob.get("text") is not None and not Blob["isBinary"] and not Blob["isTruncated"],"远端原件无法完整读取: "+Q[1])
		Body = Blob["text"].encode()
		Size += len(Body)
		ensure(len(Body)==Blob["byteSize"] and len(Body)<=2_000_000 and Size<=8_000_000,"远端只读预览超出文本限额")
		Files[Q] = Body
	return Files


def index(Config, Pr):
	Name = "state/claims.json"
	Head,Base = Pr["head"],Pr["base"]
	Files = blobs(Config,[(Head,Name),(Base,Name),(Head,research_notes.INDEX)])
	ensure((Head,Name) in Files,"此 PR 没有命题清单，仍可阅读变更和讨论")
	def read(Rev):
		if((Rev,Name) not in Files):
			return {}
		return {I["id"]:I for I in review.results.records(review.parse(Files[Rev,Name]))}
	return read(Head),read(Base),Files


def compare(Config, Pr, Paths):
	Index,Old,_ = index(Config,Pr)
	Result = []
	for Key,I in Index.items():
		if(I["kind"] not in review.review_evidence.DELIVERABLE or not any(F["role"]=="proof" for F in I["files"])):
			continue
		Prior = Old.get(Key)
		Changed = not Prior or review.results.signature(I)!=review.results.signature(Prior) or any(F["path"] in Paths for F in I["files"])
		Result.append(dict(id=Key,title=I["title"],text=I["text"],needs=I["needs"],changed=Changed,
			before=Prior["text"] if Prior and Prior["text"]!=I["text"] else "",added=not Prior))
	return sorted(Result,key=lambda R:not R["changed"])


def packet(Config, Pr, Selection, Goal, Previous=None):
	Index,_,Data = index(Config,Pr)
	Head = Pr["head"]
	with tempfile.TemporaryDirectory() as Tmp:
		Root = Path(Tmp)
		def save(Name,Raw):
			Target = review.local(Root,Name)
			Target.parent.mkdir(exist_ok=True,parents=True)
			review.fresh_file(Target,Raw)
		for (Rev,Name),Raw in Data.items():
			if(Rev==Head):
				save(Name,Raw)
		Sources = research_notes.load(Root)[1]["sources"]
		Pending = list(Selection)
		Seen,Names = set(),set()
		while(Pending):
			Key = Pending.pop()
			if(Key in Seen):
				continue
			ensure(Key in Index,"命题已删除或前提缺失: "+Key)
			R = Index[Key]
			Seen.add(Key)
			Pending.extend(R["needs"])
			Names.update(F["path"] for F in R["files"] if F["role"] in review.GROUP
				and (F["role"]!="note" or R["kind"] not in review.review_evidence.DELIVERABLE))
			Names.update(S["path"] for S in review.review_evidence.cited_sources(Sources,Key).values() if S["path"])
		for Name in Names:
			review.local(Root,Name)
			ensure(not any(P.startswith(".") for P in Name.split("/")),"隐藏文件不进入审阅包")
		Originals = blobs(Config,[(Head,Name) for Name in sorted(Names)])
		for Name in Names:
			ensure((Head,Name) in Originals,"缺少证明原件: "+Name)
			save(Name,Originals[Head,Name])
		# Compare evidence, not commit counts. Each fingerprint covers its premise cone.
		Fingerprints = {}
		for Key in Selection:
			Single,_ = review.prepare(Root,[Key],Goal)
			for Row in Single["claims"]:
				Row.pop("title",None)
			Fingerprints[Key] = review.identity(Single)
		Changed = [K for K in Selection if Fingerprints[K]!=(Previous or {}).get(K)]
		if(not Changed):
			return None,{},Fingerprints
		P,Files = review.prepare(Root,Changed,Goal,Pr)
		return P,Files,Fingerprints


def read_json(File):
	return review.parse(File.read_bytes()) if File.is_file() else {}


def status(Place):
	Data = read_json(Place/"active.json")
	if(not Data):
		return None
	Info = dict(Data,queue=str(Place))
	if(Data.get("packet")):
		Key = Data["packet"]
		state.require_hash(Key)
		Job = Place/Key
		Info["path"] = str(Job/"review.zip")
		Out = review.local(Job,"report.json")
		if(Out.is_file()):
			P = read_json(Job/"manifest.json")
			ensure(review.identity(P)==Key,"任务记录不匹配")
			try:
				Info["report"] = review.report_for(P,review.read(Out,review.REPORT_LIMIT))
			except (ValueError,KeyError,TypeError,OSError) as Error:
				Info["problem"] = "回传报告未通过核对: "+str(Error)
	return Info


def update(Place, Config, Item, Spec, Explicit=False):
	Active = Place/"active.json"
	if(Item["state"]!="OPEN" or (Item["isDraft"] and not Explicit)):
		state.atomic_write(Active,state.json_bytes(dict(Spec,paused=True)))
		return
	Pr = pull(Config,Item)
	# Retire the previous pointer before any network work. Old reports remain with old bytes.
	Old = read_json(Active)
	Previous = {} if Explicit else Old.get("evidence",{})
	state.atomic_write(Active,state.json_bytes(dict(Spec,preparing=True,evidence=Previous)))
	P,Files,Evidence = packet(Config,Pr,Spec["selected"],Spec["goal"],Previous)
	if(not P):
		state.atomic_write(Active,state.json_bytes(dict(Spec,pr=Pr,unchanged=True,evidence=Evidence)))
		return
	Key = review.identity(P)
	Job = Place/Key
	state.preserve_blob(Job/"manifest.json",state.json_bytes(P))
	if(not (Job/"review.zip").exists()):
		state.atomic_write(Job/"review.zip",review.archive(P,Files))
	Current = current(Config,Pr["number"])
	ensure(Current==Pr,"组包时已有新提交，请刷新")
	state.atomic_write(Active,state.json_bytes(dict(Spec,pr=Pr,packet=Key,evidence=Evidence,submitted=P["selected"])))


def current(Config, Number):
	F = "item:pullRequest(number:"+str(Number)+"){__typename "+board.COMMON+" "+board.PR+"}"
	Item = board.verify(Config,F)["item"]
	ensure(Item,"未找到 PR")
	return pull(Config,Item)


def refresh(Store, Config, Data):
	Items = {I["number"]:I for I in Data["items"] if I["__typename"]=="PullRequest"}
	Updates = {}
	for Pointer in (Store/"queue").glob("*/active.json"):
		if(not Pointer.parent.name.isdecimal()):
			continue
		N = int(Pointer.parent.name)
		Place = Pointer.parent
		try:
			with state.writer_lock(Place/"queue.lock"):
				Old = read_json(Pointer)
				if(not Old):
					continue
				Item = Items.get(N)
				if(Item is None):
					Item = board.verify(Config,"item:pullRequest(number:"+str(N)+"){__typename "+board.COMMON+" "+board.PR+"}")["item"]
				ensure(Item,"无法同步已委托的 PR")
				Active = Item["state"]=="OPEN" and (not Item["isDraft"] or Old.get("pr",{}).get("draft"))
				if(Old.get("auto") and ((Active and Old.get("pr")!=pull(Config,Item)) or (not Active and not Old.get("paused")))):
					update(Place,Config,Item,{K:Old[K] for K in ("auto","selected","goal")})
				elif(not Old.get("auto") and (not Active or Old.get("pr")!=pull(Config,Item))):
					state.atomic_write(Pointer,b"{}")
				Info = status(Place)
				if(Info):
					Updates[N] = Info
		except (ValueError,OSError,KeyError,TypeError) as Error:
			Updates[N] = dict(problem=str(Error))
	Data["jobs"] = Updates
	return Data


def dispatch(Root, Store, Config, Op, Request):
	Number = Request["number"]
	ensure(type(Number)==int and Number>0,"请选择 PR")
	Place = Store/"queue"/str(Number)
	if(Op=="cancel"):
		with state.writer_lock(Place/"queue.lock"):
			state.atomic_write(Place/"active.json",b"{}")
		return {}
	Pr = current(Config,Number)
	ensure(Pr["head"]==Request["head"] and Pr["base"]==Request["base"],"PR 版本已变，请刷新")
	if(Op=="handoff"):
		Info = status(Place)
		ensure(Info and Info.get("packet")==Request["packet"] and Info.get("pr")==Pr,"委托已变更，请先同步")
		Selection = Info.get("submitted",Info["selected"])
		ensure(board.branch(Root)["head"]==Pr["head"],"本地分支与 PR 不同，请在对应版本的本地项目中核对")
		P,_ = review.prepare(Root,Selection,Info["goal"],Pr)
		ensure(review.identity(P)==Info["packet"],"本地原件与候选稿不一致，请在对应的干净版本中核对")
		Out = review.local(Place/Info["packet"],"report.json")
		Raw = review.read(Out,review.REPORT_LIMIT) if Out.exists() else b""
		if(Raw):
			review.report_for(P,Raw)
		return dict(packet=Info["packet"],pr=Pr,selected=Selection,goal=Info["goal"],raw=Raw.decode("utf8"))
	if(Op=="compare"):
		return compare(Config,Pr,set(Request["paths"]))
	if(Op=="diff"):
		Name = review.safe_name(Request["path"])
		Versions = blobs(Config,[(Pr["head"],Name),(Pr["base"],Name)])
		return {K:Versions.get((Pr[K],Name),b"").decode()[:60000] for K in ("head","base")}
	ensure(Op=="watch","未知协作操作")
	Spec = {K:Request[K] for K in ("auto","selected","goal")}
	ensure(type(Spec["auto"])==bool and not (Pr["draft"] and Spec["auto"]),"草稿只允许单次预检")
	Item = dict(__typename="PullRequest",state="OPEN",headRefOid=Pr["head"],baseRefOid=Pr["base"],number=Number,
		author=dict(login=Pr["author"]),isDraft=Pr["draft"],changedFiles=Pr["count"])
	with state.writer_lock(Place/"queue.lock"):
		update(Place,Config,Item,Spec,True)
		return status(Place)
