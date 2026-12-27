"""Read GitHub by object ID. Never fetch into, stage, or switch a user's worktree."""
import difflib
import re
import time

from agent_review import ensure, parse
import claim_changes as delta
import github_board as board
import merged_results as results
import pr_review
import project_modules as modules
import reading_materials as materials
import research_notes as notes
import review_queue
import versions


def git(Root, *Args):
	return versions.git(Root,"--no-replace-objects",*Args)


def pins(Config, Number):
	ensure(type(Number)==int and 0<=Number<10**10,"无效的 PR 编号")
	Fields = "defaultBranchRef{target{oid}}"
	if(Number):
		Fields += " pullRequest(number:"+str(Number)+"){mergedAt baseRefName commits{totalCount} mergeCommit{oid parents(first:2){nodes{oid}}}}"
	Data = board.verify(Config,Fields)
	ensure(Data["defaultBranchRef"],"仓库尚无默认分支")
	Pin = dict(remote=Data["defaultBranchRef"]["target"]["oid"],number=Number,merged="",before="")
	if(Number):
		PR = Data["pullRequest"]
		ensure(PR and PR["mergedAt"] and PR["mergeCommit"] and PR["baseRefName"]==Config["base"],"只对照已合入默认分支的 PR")
		Commit = PR["mergeCommit"]
		Parents = Commit["parents"]["nodes"]
		ensure(Parents and (len(Parents)>1 or PR["commits"]["totalCount"]==1),
			"多提交压缩或变基的起点需由 Agent 核实，请先对照当前主线")
		Pin.update(merged=Commit["oid"],before=Parents[0]["oid"])
	return Pin


def tree(Root, Config, Rev):
	ensure(re.fullmatch("[a-f0-9]{40}",Rev),"提交编号不正确")
	if(Root is not None and (Root/".git").exists()):
		try:
			Body = git(Root,"ls-tree","-rz",Rev)
		except ValueError:
			pass
		else:
			Out = {}
			for Line in Body.split("\0"):
				if(Line):
					Header,Name = Line.split("\t",1)
					Mode,_,Oid = Header.split()
					Out[Name] = (Mode,Oid)
			return Out,True
	ensure(Config,"本地版本不可读取")
	Data = pr_review.api("repos/"+Config["repo"]+"/git/trees/"+Rev+"?recursive=1")
	ensure(not Data["truncated"],"GitHub 返回的目录不完整，请交由 Agent 核对完整副本")
	return {I["path"]:(I["mode"],I["sha"]) for I in Data["tree"] if I["type"]!="tree"},False


def working(Root):
	if(not (Root/".git").exists()):
		return {}
	Raw = git(Root,"status","--porcelain=v1","-z","--no-renames","--untracked-files=all","--ignore-submodules=none")
	return {L[3:].rstrip("/"):L[:2] for L in Raw.split("\0") if L}


def changed(Left, Right):
	return {N for N in Left.keys()|Right.keys() if Left.get(N)!=Right.get(N)}


class Snapshot:
	def __init__(self, Root, Config, Request):
		self.root,self.config = Root,Config
		self.branch = board.branch(Root)
		Head = self.branch["head"]
		self.pin = Pin = dict(pins(Config,Request.get("number",0)),head=Head,branch=self.branch["name"])
		if(Request["op"]!="board-versions"):
			ensure(Request["pin"]==Pin,"本地或 GitHub 版本已变化，请重新对照")
		self.trees = {"":{}}
		self.here = set()
		for Rev in dict.fromkeys([Head,Pin["remote"],Pin["merged"],Pin["before"]]):
			if(Rev):
				self.trees[Rev],Here = tree(Root,None if Rev==Head else Config,Rev)
				if(Here):
					self.here.add(Rev)
		self.local,self.remote = self.trees[Head],self.trees[Pin["remote"]]
		self.work = working(Root)
		self.commits = changed(self.local,self.remote)
		self.delta = changed(self.trees[Pin["before"]],self.trees[Pin["merged"]])
		self.files = self.commits | self.work.keys() | self.delta
		self.cache = {}
		self.blobs = {}

	def load(self, Revs, Names, *, Evidence=False):
		from review_snapshot import Originals
		# Most PR comparisons share the same blobs on all three revisions.
		# Read each Git object once, in bounded batches, not two processes per file.
		Refs,Here,Remote = {},{},{}
		for Rev in set(Revs)-{""}:
			for Name in Names:
				Entry = self.trees[Rev].get(Name)
				if(not Entry or (Rev,Name) in self.cache):
					continue
				ensure(Entry[0] in ("100644","100755"),"不预览符号链接或子模块")
				results.path(Name)
				Oid = Refs[Rev,Name] = Entry[1]
				if(Oid not in self.blobs):
					(Here if Rev in self.here else Remote)[Oid] = (Rev,Name)
		Ids = list(Here)
		Media = {Oid for Oid,(_,N) in Here.items() if Evidence and review_queue.media(N)}
		Limit = review_queue.EVIDENCE if Evidence else (2_000_000,48_000_000)
		Batch = Limit[1]//Limit[0]
		for Start in range(0,len(Ids),Batch):
			self.blobs.update(Originals.batch(self.root,Ids[Start:Start+Batch],Limit,Media=Media))
		Queries = [K for Oid,K in Remote.items() if Oid not in self.blobs]
		Blobs = review_queue.blobs(self.config,Queries,Limits=review_queue.EVIDENCE if Evidence else review_queue.PREVIEW,Media=Evidence)
		ensure(len(Blobs)==len(Queries),"GitHub 原件读取不全")
		self.blobs.update({Refs[K]:Body for K,Body in Blobs.items()})
		self.cache.update({K:self.blobs[Oid] for K,Oid in Refs.items()})

	def at(self, Rev, Name):
		Raw = self.cache.get((Rev,Name))
		return parse(Raw) if Raw is not None else None

	def compare(self, Request):
		Name = results.path(Request["path"])
		ensure(not any(P.startswith(".") for P in Name.split("/")),"隐藏文件不提供内容预览")
		ensure(Name in self.files,"文件不再位于差异清单，请刷新")
		View = Request["view"]
		P = self.pin
		if(View=="pr"):
			ensure(Name in self.delta,"不属于本次合入")
			A,B = P["before"],P["merged"]
		elif(View=="commits"):
			A,B = P["head"],P["remote"]
		else:
			ensure(View=="work","无效的对照方式")
			A,B = P["remote"],""
		self.load([A,B],[Name])
		Left,Right = self.cache.get((A,Name),b""),self.cache.get((B,Name),b"")
		if(not B):
			Item = materials.local(self.root,Name)
			if(Item.exists()):
				ensure(Item.is_file() and Item.stat().st_size<=2_000_000,"只预览不超过 2 MB 的普通文本")
				Right = Item.read_bytes()
		ensure(not any(b"\0" in V for V in (Left,Right)),"二进制文件请查看原件")
		Lines = difflib.unified_diff(Left.decode("utf-8-sig").splitlines(),Right.decode("utf-8-sig").splitlines(),
			fromfile=A[:9],tofile=B[:9] or "本地工作区",lineterm="")
		Text = "\n".join(Lines)
		return dict(text=Text[:120000] or "无逐行文本差异。请核对换行、文件模式、暂存区及空文件。",partial=len(Text)>120000)


	def source_issues(self, Inputs):
		# A clean or ignored working file does not establish that a remote
		# commit contains it. Check the exact, shared Git objects locally.
		from review_snapshot import Originals
		from research_state import digest
		Invalid,Blobs = set(),{}
		for K,Files in Inputs.items():
			if(Files is None):
				Invalid.add(K)
				continue
			for Name,Expected in Files.items():
				Entry = self.remote.get(Name)
				if(not Entry or Entry[0] not in ("100644","100755") or Entry!=self.local.get(Name)):
					Invalid.add(K)
					continue
				Blobs.setdefault(Entry[1],[]).append((K,Expected))
		Ids = list(Blobs)
		Batch = review_queue.EVIDENCE[1]//review_queue.EVIDENCE[0]
		for Start in range(0,len(Ids),Batch):
			Raw = Originals.batch(self.root,Ids[Start:Start+Batch],review_queue.EVIDENCE)
			for Oid,Body in Raw.items():
				Observed = digest(Body)
				Invalid.update(K for K,D in Blobs[Oid] if D!=Observed)
		return Invalid

	def research(self):
		P = self.pin
		Revs = [P["remote"],P["before"],P["merged"]]
		Names = {R:modules.tracked(self.trees[R]) for R in set(Revs) if R}
		self.load(Revs,{results.CLAIMS,notes.INDEX,*(N for L in Names.values() for N in L)})
		Local = results.index(results.document(self.root,results.CLAIMS))
		LocalNotes = notes.load(self.root)[1]

		def edition(Rev):
			Files = {N:self.cache[Rev,N] for N in Names.get(Rev,[])}
			Data,Book = self.at(Rev,results.CLAIMS),self.at(Rev,notes.INDEX) or {}
			if(Files):
				Data = results.results.catalog(None,Data or dict(schema="mathdesk/claims-v1",claims=[]),Files)
				for G in modules.GROUPS:
					Book.setdefault(G,{})
				modules.registry(Book,modules.unpack(Files))
			return results.index(Data),Book
		(Remote,RemoteNotes),(Before,Old),(Merged,New) = map(edition,Revs)

		def sources(A, B, Diff):
			return delta.source_changes(A.get("sources",{}),B.get("sources",{}),Diff)

		Diff = self.commits|self.work.keys()
		Inputs = delta.lean_inputs(Local,Root=self.root)
		LocalInputs = {K for K,Files in Inputs.items() if Files is None or Diff.intersection(Files)}
		Concern = sources(LocalNotes,RemoteNotes,Diff)
		Concern.update(K for S in LocalNotes["sources"].values() if S.get("status")=="disputed" for K in S.get("depends",[]))
		for K,R in Remote.items():
			if(any(F["path"] not in self.remote or self.remote[F["path"]][0] not in ("100644","100755") for F in R["files"])):
				Concern.add(K)
		Concern.update(self.source_issues(Inputs))
		Focus,Drift,Seeds = None,set(),set()
		if(P["merged"]):
			def inputs(Rev, Index, Changes):
				def originals(Names):
					self.load([Rev],Names,Evidence=True)
					return {N:self.cache.get((Rev,N)) for N in Names}
				return delta.lean_changes(Index,Changes,originals,Root=self.root)
			MergedInputs = inputs(P["merged"],Merged,self.delta)
			Seeds = results.changes(Before,Merged,self.delta)|sources(Old,New,self.delta)|MergedInputs
			Since = changed(self.trees[P["merged"]],self.remote)
			Drift = results.changes(Merged,Remote,Since)|sources(New,RemoteNotes,Since)|inputs(P["remote"],Remote,Since)
			Affected = set().union(*(notes.downstream(Index,Seeds,Evidence=True) for Index in (Before,Merged,Remote)))
			All = Before|Merged|Remote
			Focus = {K:Merged.get(K,All[K]) for K in Affected if K in All}
		Comparison = delta.compare(Before,Merged,self.delta,sources(Old,New,self.delta),Lean=MergedInputs) if P["merged"] else delta.compare(
			Remote,Local,Diff,sources(LocalNotes,RemoteNotes,Diff),Lean=LocalInputs)
		Details = {C["id"]:C for C in Comparison if C["changed"]}
		Rows = results.catalog(Local,Remote,Diff,Focus,Drift,Concern,Lean=LocalInputs)
		# Aliases stay in the index for resolution, not as duplicate deliverables.
		Rows = [R for R in Rows if not (Remote.get(R["id"]) or Local.get(R["id"]) or {}).get("aliasOf")]
		for R in Rows:
			K = R["id"]
			if(K in Details):
				R["change"] = Details[K]
			R["impact"] = ("新增" if K not in Before else "移除" if K not in Merged else "变更") if K in Seeds else "下游" if Focus is not None else ""
		Reader = notes.claims(self.root)
		self.edition_inputs = (LocalNotes,Reader,notes.survey(self.root,LocalNotes,Reader))
		Plan = notes.summary(self.root,*self.edition_inputs)
		Plan["updated"] = sorted(K for K in self.delta if K in (notes.INDEX,notes.PAPER,results.READING,"research_map.md") or modules.SECTION.fullmatch(K))
		return Rows,Plan

	def report(self):
		P = self.pin
		History = None
		if(P["head"] and P["head"]==P["remote"]):
			History = [0,0]
		elif(P["head"] and P["remote"] in self.here):
			History = [int(V) for V in git(self.root,"rev-list","--left-right","--count",P["head"]+"..."+P["remote"]).split()]
		Files = []
		def priority(Name):
			# Open the reader's entry or a proof before config files and machine output.
			return (Name not in self.delta,Name not in self.commits,self.work.get(Name)=="??",
				Name!="README.md",not Name.startswith("proofs/"),not Name.endswith(".md"),Name)
		for N in sorted(self.files,key=priority):
			Files.append(dict(path=N,commit=("" if N not in self.commits else "未比较" if not P["head"] else
				"仅 GitHub" if N not in self.local else "仅本地提交" if N not in self.remote else "两端不同"),
				work=self.work.get(N,""),pr=N in self.delta))
		Error = ""
		try:
			Rows,Plan = self.research()
		except (OSError,ValueError,TypeError,KeyError,AttributeError) as E:
			Rows,Plan,Error = [],{},"研究清单未能完整核对："+str(E)
		return dict(pin=P,history=History,files=Files,rows=Rows,plan=Plan,warning=Error,at=int(time.time()))


def dispatch(Root, Config, Request):
	if(Request["op"]=="board-versions" and Request.get("publication") is True and (Root/".git").exists()):
		# Overlap the two local directory reads with the GitHub head lookup.
		from concurrent.futures import ThreadPoolExecutor
		import publication
		with ThreadPoolExecutor(max_workers=2) as Pool:
			return compare(Root,Config,Request,publication.checks(Root,Pool))
	return compare(Root,Config,Request)


def compare(Root, Config, Request, Checks=None):
	S = Snapshot(Root,Config,Request)
	if(Request["op"]=="board-file"):
		Result = S.compare(Request)
	elif(Request["op"]=="board-reuse"):
		Key = Request["key"]
		Rows,_ = S.research()
		ensure(any(R["id"]==Key and R["checkable"] for R in Rows),"版本、前提或原件未对齐，请刷新对照")
		Result = results.reuse(Root,Key)
		ensure(working(Root)==S.work,"工作区在核对过程中有改动，请刷新")
	else:
		Result = S.report()
		if(Request.get("publication") is True):
			import publication
			Result["publication"] = publication.inspect(Root,S,Checks)
	ensure(board.branch(Root)==S.branch,"工作分支已更改，请刷新")
	return Result
