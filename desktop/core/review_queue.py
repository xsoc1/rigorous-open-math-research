"""One opt-in handoff per PR. A remote revision is data, never a checkout."""
from pathlib import Path
import base64
import re
import tempfile

import agent_review as review
from agent_review import ensure, state
import research_notes
import project_modules as modules
import github_board as board

# A review reads the same complete originals as a local export. Diffs and
# catalogue browsing retain smaller limits; never truncate a receipt to fit.
PREVIEW = (2_000_000,8_000_000)
EVIDENCE = (review.INPUT_LIMIT,review.LIMIT)


def pull(Config, Item):
	ensure(Item["__typename"]=="PullRequest" and Item["state"]=="OPEN","不是开放的 PR")
	Item = board.live_item(Item)
	ensure(all(re.fullmatch("[a-f0-9]{40}",Item[K]) for K in ("headRefOid","baseRefOid")),"提交标识无效")
	return dict(repo=Config["repo"],repository=Config["repository"],visibility=Config["visibility"],
		head=Item["headRefOid"],base=Item["baseRefOid"],number=Item["number"],count=Item["changedFiles"],
		author=(Item["author"] or {}).get("login",""),draft=Item["isDraft"])


def media(Name):
	return Name.lower().endswith((".png",".jpg",".jpeg",".pdf"))


def original_blob(Config, Blob, *, Binary=False):
	"""Read exactly the immutable blob identified by the verified GraphQL response."""
	Oid = Blob.get("oid")
	ensure(isinstance(Oid,str) and re.fullmatch("[0-9a-f]{40}",Oid),"无法确认原件版本")
	Data = board.gh.api("repos/"+Config["repo"]+"/git/blobs/"+Oid)
	ensure(Data.get("sha")==Oid and Data.get("size")==Blob["byteSize"] and
		Data.get("encoding")=="base64" and isinstance(Data.get("content"),str),"GitHub 返回的原件版本或长度不符")
	try:
		Body = base64.b64decode(Data["content"].replace("\n","").replace("\r",""),validate=True)
		if(not Binary):
			Body.decode("utf8")
	except ValueError:
		raise ValueError("GitHub 原件不是完整的 UTF-8 文本") from None
	ensure(Binary or b"\x00" not in Body,"不能把二进制文件作为审阅文本")
	return Body


def blobs(Config, Queries, *, Limits=PREVIEW, Media=False):
	"""Bound each batch. Keep data attachments as bytes, never parse them as text."""
	PerFile,Bundle = Limits
	Message = "送审原件超过大小限制，请分批送审" if Limits==EVIDENCE else "远端只读预览超出文本限额"
	ensure(len(Queries)<=480,"远端材料过多，请缩小范围或在本地送审")
	if(len(Queries)>48):
		All,Total = {},0
		for I in range(0,len(Queries),48):
			Part = blobs(Config,Queries[I:I+48],Limits=Limits,Media=Media)
			Total += sum(map(len,Part.values()))
			ensure(Total<=Bundle,Message)
			All.update(Part)
		return All
	if(not Queries):
		return {}
	Args = {"p"+str(I):Rev+":"+review.safe_name(Name) for I,(Rev,Name) in enumerate(Queries)}
	Fields = " ".join(K+":object(expression:$"+K+"){...on Blob{oid isBinary isTruncated byteSize text}}" for K in Args)
	Data = board.verify(Config,Fields,Args,"".join(",$"+K+":String!" for K in Args))
	Files = {}
	Size = 0
	for Q,K in zip(Queries,Args):
		Blob = Data[K]
		if(Blob is None):
			continue
		Length = Blob["byteSize"]
		Binary = Media and media(Q[1])
		ensure(Binary or not Blob["isBinary"] and (Blob["isTruncated"] or isinstance(Blob.get("text"),str)),
			"无法读取远端文本: "+Q[1])
		Size += Length
		ensure(0<=Length<=PerFile and Size<=Bundle,Message)
		Body = original_blob(Config,Blob,Binary=Binary) if Binary or Blob["isTruncated"] else Blob["text"].encode()
		ensure(len(Body)==Length,"远端文本长度不符: "+Q[1])
		Files[Q] = Body
	return Files


def index(Config, Pr, Trees=None, Sources=None, *, CandidateOnly=False, Reader=None, Entries=None):
	Name = "state/claims.json"
	Head,Base = Pr["head"],Pr["base"]
	Revisions = (Head,) if CandidateOnly else (Head,Base)
	if(Trees is None):
		Files = blobs(Config,[(Rev,N) for Rev in Revisions for N in (Name,research_notes.INDEX,modules.MARKER)])
	else:
		# One batch for both catalogs; unchanged blobs only cross the network once.
		First,Refs = {},{}
		for Rev in Revisions:
			for N in [Name,research_notes.INDEX,*modules.tracked(Trees[Rev])]:
				if(N in Trees[Rev]):
					Mode,Oid = Trees[Rev][N]
					ensure(Mode in ("100644","100755"),"索引必须是普通文件")
					Refs[Rev,N] = First.setdefault(Oid,(Rev,N))
		Originals = Reader.read(list(First.values())) if Reader else blobs(Config,list(First.values()))
		ensure(Originals.keys()==set(First.values()),"远端命题清单不完整")
		Files = {Key:Originals[R] for Key,R in Refs.items()}
	ensure(any(N in (Name,modules.MARKER) for Rev,N in Files),"此 PR 没有命题清单，仍可阅读变更和讨论")
	def read(Rev, Previous):
		Data = review.parse(Files[Rev,Name]) if (Rev,Name) in Files else dict(schema="mathdesk/claims-v1",claims=[])
		Parts = {}
		if((Rev,modules.MARKER) in Files):
			from integration import tree
			Tree = Trees[Rev] if Trees is not None else tree(None,Config,Rev)[0]
			if(Entries is not None):
				Entries.update(Tree)
			Paths = modules.tracked(Tree)
			ensure(modules.MARKER in Paths,"缺少模块配置")
			if(Trees is None):
				Files.update(blobs(Config,[(Rev,N) for N in Paths if (Rev,N) not in Files]))
			ensure(all((Rev,N) in Files for N in Paths),"远端命题清单不完整")
			Parts = {N:Files[Rev,N] for N in Paths}
			Data = review.results.catalog(None,Data,Parts)
		if(Sources is not None):
			Book = review.parse(Files[Rev,research_notes.INDEX]) if (Rev,research_notes.INDEX) in Files else {G:{} for G in modules.GROUPS}
			modules.registry(Book,modules.unpack(Parts))
			Sources[Rev] = Book["sources"]
		try:
			return {I["id"]:I for I in review.results.records(Data)}
		except ValueError as Error:
			import claim_changes
			Other = []
			for Group,K,Reason in claim_changes.broken_catalog(Previous,Data):
				Side = Base if Group=="impact" else Rev
				Locations = {N for (Revision,N) in Files if Revision==Side}
				Owner = modules.claim_path(K,Locations,Files.get((Side,Name)))
				Other.append(Owner+" · "+Reason)
			if(Other):
				raise ValueError("；".join([str(Error),*Other])) from Error
			raise
	Before = {} if CandidateOnly else read(Base,{})
	return read(Head,Before),Before,Files


def lean_changes(Config, Index, Head, Paths, Reader=None, *, Root=None):
	import claim_changes as delta
	def read(Names):
		Queries = [(Head,N) for N in Names if not Reader or N in Reader.trees[Head]]
		Loaded = Reader.read(Queries,Limits=EVIDENCE) if Reader else blobs(Config,Queries,Limits=EVIDENCE)
		return {N:Raw for (_,N),Raw in Loaded.items()}
	return delta.lean_changes(Index,Paths,read,Root=Root)


def compare(Config, Pr, Paths, Root=None):
	import claim_changes as delta
	Trees,Sources = None,{}
	Head,Base = Pr["head"],Pr["base"]
	Overlay = Pr.get("merge")
	if(Root is not None):
		# Compare the complete trees, not a truncated list of changed filenames.
		from integration import tree,changed
		if(not Overlay):
			import pr_review
			Route = "repos/"+Config["repo"]+"/compare/"+Base+"..."+Head+"?per_page=1"
			Common = pr_review.api(Route)["merge_base_commit"]["sha"]
			ensure(Common==Base,"目标分支已前进，尚无可核对的合并版本。请更新分支或稍后刷新。")
		if(Overlay and Pr.get("sameTree")):
			Overlay = Head
		Trees = {R:tree(Root,Config,R)[0] for R in {Head,Base,Overlay} if R}
		Paths = changed(Trees[Base],Trees[Overlay or Head])
	H = Overlay or Head
	Index,Old,_ = index(Config,dict(Pr,head=H),Trees,Sources)
	Used = delta.source_changes(Sources[Base],Sources[H],Paths)
	Rows = delta.compare(Old,Index,Paths,Used,Lean=lean_changes(Config,Index,H,Paths,Root=Root))
	if(Overlay and Overlay!=Head):
		Different = changed(Trees[Head],Trees[Overlay])
		# A head-only review must not imply coverage of a newer upstream proof.
		Blocked = {K for K,R in Index.items() if any(F["path"] in Different for F in R["files"])
			or modules.RESULTS+K+"/claim.json" in Different}
		if(Different.intersection(("state/claims.json",modules.MARKER,research_notes.INDEX))):
			Blocked.update(Index)
		Blocked.update(lean_changes(Config,Index,H,Different,Root=Root))
		Blocked = set(research_notes.downstream(Index,Blocked,Evidence=True))
		for R in Rows:
			if(R["id"] in Blocked):
				R.update(eligible=False,updateBranch=True)
	# The comparison already has the full source index; never fetch a citation URL.
	ById = {R["id"]:R for R in Rows if R["eligible"]}
	for Name,Source in Sources[H].items():
		Uses = Source.get("depends",[])
		if(not Uses or Source.get("path")):
			continue
		Links = review.link_only(review.review_evidence.cited_sources({Name:Source},Uses[0]))
		if(Links):
			for K in research_notes.downstream(Index,Uses,Evidence=True):
				if(K in ById):
					ById[K].setdefault("linkOnly",{}).update(Links)
	return Rows


def proof_versions(Packet):
	"""Slice the dependency cone without re-reading shared proofs for each endpoint."""
	Index = {R["id"]:R for R in Packet["claims"]}
	Versions = {}
	for K in Packet["selected"]:
		Seen,Rows,Inputs = set(),[],{}
		def visit(Key):
			if(Key in Seen):
				return
			Seen.add(Key)
			R = dict(Index[Key],context=Key!=K)
			for Parent in review.results.evidence_needs(R):
				visit(Parent)
			R.pop("title",None)
			Rows.append(R)
			for F in R["anchors"]:
				Name = F["path"]
				Inputs.setdefault(Name,dict(Packet["inputs"][Name],role=F["role"],snapshot=review.GROUP[F["role"]]+"/"+Name))
		visit(K)
		Versions[K] = review.identity(dict(Packet,selected=[K],claims=Rows,inputs=Inputs,pr=None))
	return Versions


def packet(Config, Pr, Selection, Goal, Previous=None, *, Revision=None, Reader=None):
	# A published mainline proof has no PR. Keep the packet identical to a local review.
	Head = Pr["head"] if Pr else Revision
	Entries = {}
	Index,_,Data = index(Config,Pr or dict(head=Head,base=Head),Reader.trees if Reader else None,CandidateOnly=True,Reader=Reader,Entries=Entries)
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
			Pending.extend(review.results.evidence_needs(R))
			Names.update(F["path"] for F in R["files"] if F["role"] in review.GROUP
				and (F["role"]!="note" or review.verification_note.identifies(F) or R["kind"] not in review.review_evidence.DELIVERABLE))
			Names.update(S["path"] for S in review.review_evidence.cited_sources(Sources,Key).values() if S["path"])
		if(Goal!="research"):
			if(not Entries and any(review.results.target_lists(Index[K]) for K in Seen)):
				from integration import tree
				Entries = Reader.trees[Head] if Reader else tree(None,Config,Head)[0]
			Names.update(review.results.unlisted_targets([Index[K] for K in Seen],Entries))
		for Name in Names:
			review.local(Root,Name)
			ensure(not any(P.startswith(".") for P in Name.split("/")),"隐藏文件不进入审阅包")
		Queries = [(Head,Name) for Name in sorted(Names)]
		Originals = Reader.read(Queries,Limits=EVIDENCE) if Reader else blobs(Config,Queries,Limits=EVIDENCE,Media=True)
		for Name in Names:
			ensure((Head,Name) in Originals,"缺少证明原件: "+Name)
			save(Name,Originals[Head,Name])
		Pinned = review.results.pinned_files(Index,Seen,lambda N:Originals.get((Head,N)))
		for Name in Pinned.keys()&Names:
			ensure(state.digest(Originals[Head,Name])==Pinned[Name],"导入源码与封装不符："+Name)
		Helpers = [(Head,review.attachment(N)) for N in sorted(Pinned.keys()-Names)]
		if(Helpers):
			Left = EVIDENCE[1]-sum(map(len,Originals.values()))
			ensure(Left>0 and len(Names)+len(Helpers)<=500,"材料过多，请分批送审")
			Limits = (EVIDENCE[0],Left)
			Extra = Reader.read(Helpers,Limits=Limits) if Reader else blobs(Config,Helpers,Limits=Limits)
			for Key in Helpers:
				ensure(Key in Extra and state.digest(Extra[Key])==Pinned[Key[1]],"导入源码缺失或已变化："+Key[1])
				save(Key[1],Extra[Key])
		# Compare evidence, not commit counts. Each fingerprint covers its premise cone.
		P,Files = review.prepare(Root,Selection,Goal,Pr)
		Fingerprints = proof_versions(P)
		Changed = [K for K in Selection if Fingerprints[K]!=(Previous or {}).get(K)]
		if(not Changed):
			return None,{},Fingerprints
		if(Changed!=Selection):
			P,Files = review.prepare(Root,Changed,Goal,Pr)
		return P,Files,Fingerprints


def checks(Pr):
	"""A check run is about a revision, not all versions of an issue or pull request."""
	import pr_review
	Base = "repos/"+Pr["repo"]
	Data = pr_review.api(Base+"/commits/"+Pr["head"]+"/check-runs?per_page=100")
	Runs = [C for C in Data["check_runs"] if C["name"]=="Research evidence"
		and (C.get("app") or {}).get("slug")=="github-actions" and C["head_sha"]==Pr["head"]]
	Matched = [C for C in Runs if any(P["number"]==Pr["number"] and P["head"]["sha"]==Pr["head"]
		and P["base"]["sha"]==Pr["base"] for P in C.get("pull_requests",[]))]
	if(not Matched):
		return dict(state="unmatched" if Runs else "missing",annotations=[])
	C = max(Matched,key=lambda R:R["id"])
	Link = C.get("html_url") or ""
	Result = dict(state=C["conclusion"] or C["status"],annotations=[],url=Link if Link.startswith(
		"https://github.com/"+Pr["repo"]+"/actions/runs/") else "")
	Total = C["output"]["annotations_count"]
	if(Total):
		Items = pr_review.api(Base+"/check-runs/"+str(int(C["id"]))+"/annotations?per_page=40")
		for I in Items:
			Name,Message = I["path"],I["message"][:650]
			if(Name==".github" and Message.startswith("Process completed with exit code ")):
				continue
			# Older readers escaped workflow properties in the message as well.
			Message = Message.replace("%3A",":").replace("%2C",",")
			Result["annotations"].append(dict(path=Name,line=I["start_line"],message=Message,level=I["annotation_level"]))
		Result["more"] = max(0,Total-len(Items))
	return Result


def read_json(File):
	return review.parse(File.read_bytes()) if File.is_file() else {}


def status(Place):
	Data = read_json(Place/"active.json")
	if(not Data):
		return None
	Info = dict(Data,queue=str(Place))
	if(Data.get("preparation")):
		Key = Data["preparation"]
		state.require_hash(Key)
		File = review.local(Place,Key+"/prepare.json")
		ensure(state.digest(review.read(File))==Key,"准备材料已变化，请重新核对")
		Info["sheet"] = str(File)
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
				Info["targets"] = {C["id"]:dict(title=C["title"],
					proof=next((A for A in C["anchors"] if A["role"]=="proof"),None))
					for C in P["claims"] if C["id"] in P["selected"]}
			except (ValueError,KeyError,TypeError,OSError) as Error:
				Info["problem"] = "回传报告未通过核对: "+str(Error)
	return Info


def approval_packets(Job):
	Packets = dict(Job.get("prior",{}))
	if(Job.get("packet")):
		for Key in Job.get("submitted",Job.get("selected",[])):
			Packets[Key] = Job["packet"]
	return Packets


def require_approved(Place, Config, Job):
	"""Unchanged skips re-dispatch only. Bind each selected claim to a checked report."""
	Selected,Pr = Job.get("selected"),Job.get("pr")
	Packets = approval_packets(Job)
	ensure(Selected and all(K in Packets for K in Selected),"缺少对应的审阅报告，请重新委托未通过的命题")
	Checked = {}
	for Token in {Packets[K] for K in Selected}:
		state.require_hash(Token)
		P = read_json(review.local(Place,Token+"/manifest.json"))
		ensure(review.identity(P)==Token and not P.get("frozen") and P["goal"]==Job["goal"] and
			all(P["pr"][F]==Pr[F] for F in ("repo","repository","number","base","author")),"委托与本次 PR 不符")
		File = review.local(Place,Token+"/report.json")
		ensure(File.is_file(),"审阅任务尚未完成，请核对未通过项")
		Report = review.report_for(P,review.read(File,review.REPORT_LIMIT))
		ensure(Report["verdict"]=="APPROVED","审阅任务尚未通过，请先处理待审或退修内容")
		Checked[Token] = proof_versions(P)
	CurrentPacket,_,Current = packet(Config,Pr,Selected,Job["goal"])
	ensure(not any(C.get("disputed") for C in CurrentPacket["claims"]),"所选命题或依赖存在争议来源，请重新核对")
	ensure(all(Checked[Packets[K]].get(K)==Current[K] for K in Selected),"委托原件或证据已变化，请按当前版本重新送审")


def update(Place, Config, Item, Spec, Explicit=False):
	Active = Place/"active.json"
	if(Item["state"]!="OPEN" or (Item["isDraft"] and not Explicit)):
		state.atomic_write(Active,state.json_bytes(dict(Spec,paused=True)))
		return
	Pr = pull(Config,Item)
	# Retire the previous pointer before any network work. Old reports remain with old bytes.
	Old = read_json(Active)
	Previous = {} if Explicit or Old.get("pr",{}).get("base")!=Pr["base"] else Old.get("evidence",{})
	Carried = {K:Id for K,Id in approval_packets(Old).items() if K in Previous}
	Previous = {K:Previous[K] for K in Carried}
	state.atomic_write(Active,state.json_bytes(dict(Spec,preparing=True,pr=Pr,evidence=Previous,prior=Carried)))
	try:
		P,Files,Evidence = packet(Config,Pr,Spec["selected"],Spec["goal"],Previous)
	except (ValueError,OSError,KeyError,TypeError) as Error:
		state.atomic_write(Active,state.json_bytes(dict(Spec,pr=Pr,problem=str(Error),evidence=Previous,prior=Carried)))
		raise
	Submitted = P["selected"] if P else []
	Prior = {K:Id for K,Id in Carried.items() if K not in Submitted and Previous[K]==Evidence.get(K)}
	if(not P):
		ensure(current(Config,Pr["number"])==Pr,"组包时已有新提交，请刷新")
		state.atomic_write(Active,state.json_bytes(dict(Spec,pr=Pr,unchanged=True,evidence=Evidence,prior=Prior)))
		return
	Key = review.identity(P)
	Job = Place/Key
	state.preserve_blob(Job/"manifest.json",state.json_bytes(P))
	if(not (Job/"review.zip").exists()):
		state.atomic_write(Job/"review.zip",review.archive(P,Files))
	Current = current(Config,Pr["number"])
	ensure(Current==Pr,"组包时已有新提交，请刷新")
	state.atomic_write(Active,state.json_bytes(dict(Spec,pr=Pr,packet=Key,evidence=Evidence,submitted=Submitted,prior=Prior)))


def current(Config, Number, Preview=False):
	More = " potentialMergeCommit{oid tree{oid} parents(first:2){nodes{oid tree{oid}}}}" if Preview else ""
	F = "item:pullRequest(number:"+str(Number)+"){__typename "+board.COMMON+" "+board.PR+More+"}"
	Item = board.verify(Config,F)["item"]
	ensure(Item,"未找到 PR")
	Pr = pull(Config,Item)
	M = Item.get("potentialMergeCommit")
	if(Preview and M and [P["oid"] for P in M["parents"]["nodes"]]==[Pr["base"],Pr["head"]]):
		Pr["merge"] = M["oid"]
		Pr["sameTree"] = bool(M.get("tree") and M["tree"]==M["parents"]["nodes"][1].get("tree"))
	return Pr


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
				if(Old.get("auto") and ((Active and (Old.get("preparing") or Old.get("pr")!=pull(Config,Item))) or (not Active and not Old.get("paused")))):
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
	Pr = current(Config,Number,True) if Op=="compare" else current(Config,Number)
	ensure(Pr["head"]==Request["head"] and Pr["base"]==Request["base"],"PR 版本已变，请刷新")
	if(Op=="prepare"):
		import review_snapshot
		Selection = Request["selected"]
		ensure(isinstance(Selection,list) and Selection and all(isinstance(K,str) for K in Selection)
			and len(Selection)==len(set(Selection)),"请选择要准备独审的命题")
		Tasks = dict.fromkeys(Selection)
		review_snapshot.status(Root,Config,Request,Tasks)
		ensure(all(Tasks.values()),"已经没有对应的候选材料")
		Raw = state.json_bytes(dict(schema="mathdesk/preparation-v1",pr=Pr,tasks=Tasks))
		ensure(len(Raw)<=review.INPUT_LIMIT,"交接材料较大，请分批准备")
		Key = state.digest(Raw)
		with state.writer_lock(Place/"queue.lock"):
			Active = Place/"active.json"
			Old = read_json(Active)
			ensure(not Old or Old.get("preparation")==Key,"此 PR 已有委托，请先结束原任务")
			ensure(current(Config,Number)==Pr,"准备期间版本有变化，请重新读取")
			state.preserve_blob(Place/Key/"prepare.json",Raw)
			state.atomic_write(Active,state.json_bytes(dict(pr=Pr,selected=Selection,preparation=Key,auto=False)))
			return status(Place)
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
	if(Op=="checks"):
		return checks(Pr)
	if(Op=="compare"):
		return compare(Config,Pr,(),Root)
	if(Op=="diff"):
		Name = review.safe_name(Request["path"])
		Versions = blobs(Config,[(Pr["head"],Name),(Pr["base"],Name)])
		return {K:Versions.get((Pr[K],Name),b"").decode()[:60000] for K in ("head","base")}
	ensure(Op=="watch","未知协作操作")
	Spec = {K:Request[K] for K in ("auto","selected","goal")}
	ensure(type(Spec["auto"])==bool and not (Pr["draft"] and Spec["auto"]),"草稿只允许单次预检")
	Item = dict(__typename="PullRequest",state="OPEN",headRefOid=Pr["head"],baseRefOid=Pr["base"],baseRef=dict(target=dict(oid=Pr["base"])),number=Number,
		author=dict(login=Pr["author"]),isDraft=Pr["draft"],changedFiles=Pr["count"])
	with state.writer_lock(Place/"queue.lock"):
		ensure(not read_json(Place/"active.json").get("preparation"),"请先结束原来的交付准备")
		update(Place,Config,Item,Spec,True)
		return status(Place)
