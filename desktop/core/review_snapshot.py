"""Read the submitted Git objects, not this machine's working versions."""
from pathlib import Path
import re
import tempfile

import agent_review as review
from agent_review import ensure
import github_board as board
import integration
import project_modules as modules
import review_queue as queue
import versions


class Originals:
	"""Load local objects in a bounded batch if the GitHub commit is already here."""
	def __init__(self, Root, Config, Revs):
		self.root,self.config = Root,Config
		self.trees,self.here = {},set()
		for Rev in set(Revs):
			self.trees[Rev],Here = integration.tree(Root,Config,Rev)
			if(Here):
				self.here.add(Rev)

	def read(self, Queries, *, Limits=queue.PREVIEW):
		Remote,Local = [],{}
		for Rev,Name in Queries:
			ensure(review.safe_name(Name) in self.trees[Rev],"GitHub 缺少送审原件："+Name)
			Mode,Oid = self.trees[Rev][Name]
			ensure(Mode in ("100644","100755"),"只核对普通文件："+Name)
			if(Rev in self.here):
				Local[Rev,Name] = Oid
			else:
				Remote.append((Rev,Name))
		Files = queue.blobs(self.config,Remote,Limits=Limits,Media=True) if Remote else {}
		if(Local):
			Media = {Oid for (_,Name),Oid in Local.items() if queue.media(Name)}
			Bodies = self.batch(self.root,list(dict.fromkeys(Local.values())),Limits,Media=Media)
			Files.update({Key:Bodies[Oid] for Key,Oid in Local.items()})
		ensure(sum(map(len,Files.values()))<=Limits[1],"原件总量超限，请分批核对")
		return Files

	@staticmethod
	def batch(Root, Oids, Limits, *, Media=()):
		ensure(len(Oids)<=480 and all(re.fullmatch("[0-9a-f]{40}",O) for O in Oids),"原件过多或对象编号无效")
		Ids = ("\n".join(Oids)+"\n").encode()
		def run(Mode):
			return versions.git_bytes(Root,"--no-replace-objects","cat-file",Mode,Input=Ids)
		Headers = run("--batch-check").splitlines()
		ensure(len(Headers)==len(Oids),"本地提交缺少原件")
		Sizes = []
		for Oid,Header in zip(Oids,Headers):
			Parts = Header.split()
			ensure(len(Parts)==3 and Parts[:2]==[Oid.encode(),b"blob"],"提交对象不是普通文件")
			Sizes.append(int(Parts[2]))
		ensure(max(Sizes)<=Limits[0] and sum(Sizes)<=Limits[1],"原件超过大小限制，请分批核对")
		Raw = run("--batch")
		Pos,Out = 0,{}
		for Oid,Header,Size in zip(Oids,Headers,Sizes):
			ensure(Raw.startswith(Header+b"\n",Pos),"读取提交对象时版本不一致")
			Pos += len(Header)+1
			Body = Raw[Pos:Pos+Size]
			ensure(len(Body)==Size,"无法读取不完整的原件")
			if(Oid not in Media):
				ensure(b"\0" not in Body,"不能把二进制文件作为预览文本")
				Body.decode("utf8")
			Out[Oid] = Body
			Pos += Size+1
		return Out


def snapshots(Root, Config, Base, Head):
	ensure(all(re.fullmatch("[0-9a-f]{40}",V) for V in (Head,Base)),"提交编号无效")
	if((Root/".git").exists()):
		try:
			Old = integration.git(Root,"merge-base",Base,Head).strip()
		except ValueError:
			Old = ""
	else:
		Old = ""
	if(not Old):
		Old = board.gh.api("repos/"+Config["repo"]+"/compare/"+Base+"..."+Head+"?per_page=1")["merge_base_commit"]["sha"]
	Reader = Originals(Root,Config,[Old,Head])
	Trees = Reader.trees
	if(not any("state/claims.json" in T or modules.MARKER in T for T in Trees.values())):
		return None
	return Reader,Old,integration.changed(Trees[Old],Trees[Head])


def check_reading(Reader, Old, Head, Data, Index, Paths):
	"""Resolve references in the pinned trees, including deletions without an index edit."""
	from public_delivery import private_path
	import reading_materials as reading
	import research_notes as notes
	Tree = Reader.trees[Head]
	Keys = {K for K,R in Index.items() if R["kind"]!="handoff" and not R.get("aliasOf")}
	Table = "problems/README.md"
	Queries = [(Head,N) for N in (Table,reading.SHARED) if N in Tree]
	Extra = Reader.read(Queries,Limits=queue.EVIDENCE) if Queries else {}
	if(Table in Tree):
		Keys.update(reading.table_keys(Extra[Head,Table].decode("utf-8-sig")))
	elif(not Index and "state/claims.json" not in Tree and "research_map.md" in Tree):
		Map = Head,"research_map.md"
		Keys.update(reading.map_keys(Reader.read([Map],Limits=queue.EVIDENCE)[Map].decode("utf-8-sig")))
	Items = []
	if(reading.SHARED in Tree):
		Book = review.parse(Extra[Head,reading.SHARED])
		ensure(Book.get("schema")==reading.SCHEMA and isinstance(Book.get("items"),list),"材料清单格式有误")
		Items = Book["items"]

	def registry(Rev):
		Parts = modules.unpack({N:Data[Rev,N] for N in modules.tracked(Reader.trees[Rev])})
		Book = review.parse(Data[Rev,notes.INDEX]) if (Rev,notes.INDEX) in Data else {K:{} for K in modules.GROUPS}
		modules.registry(Book,Parts)
		return Parts,Book

	Parts,After = registry(Head)
	Before = registry(Old)[1]
	Touched = {K for K,R in Index.items() if any(F["path"] in Paths for F in R["files"])}
	Names = set(reading.affected(modules.materials(Items,Parts),Keys,Paths,Touched))
	for Group in modules.GROUPS:
		for K,Item in After[Group].items():
			if(Item!=Before[Group].get(K) or Item.get("path") in Paths):
				notes.validate(None,Group,Item,Keys,CheckFiles=False)
				if("path" in Item):
					Names.add(Item["path"])
	for Name in sorted(Names):
		review.safe_name(Name)
		ensure(not private_path(Name),"共享清单引用了本机材料："+Name)
		ensure(Name in Tree and Tree[Name][0] in ("100644","100755"),"提交中没有对应的阅读材料："+Name)


def registration(Before, Index, Paths, Tree, Data, Head):
	import claim_changes as delta
	Issues = {}
	Required,Invalid = delta.submissions(Before,Index,Paths,RelationIssues=Issues)
	Origins = review.results.relation_sources(Index)
	for Key in (Required | Issues.keys()) & Origins.keys():
		Source = Origins[Key]
		Name = modules.claim_path(Source,Tree,Data.get((Head,"state/claims.json")))
		Issues[Key] = Name+" · "+review.results.relation_issue(Index[Source])
	return Required,Invalid,Issues


def check_registration(Root, Config, Base, Head):
	"""Apply the same registration rule even without a repository workflow."""
	import claim_changes as delta
	Snapshot = snapshots(Root,Config,Base,Head)
	if(not Snapshot):
		return
	Reader,Old,Paths = Snapshot
	from public_delivery import private_path
	Private = [N for N in Paths & Reader.trees[Head].keys() if private_path(N)]
	ensure(not Private,"请从 PR 中移出本机材料或编译产物："+", ".join(sorted(Private)[:5]))
	Index,Before,Data = queue.index(Config,dict(head=Head,base=Old),Reader.trees,Reader=Reader)
	Required,Invalid,Issues = registration(Before,Index,Paths,Reader.trees[Head],Data,Head)
	Problems = list(Issues.values())
	Problems.extend(K+" · "+Why for K,Why in delta.history_issues(Before,Index,Required,Paths))
	ensure(not Problems,"；".join(Problems))
	ensure(not Invalid,"别名必须对应同一原稿："+", ".join(sorted(Invalid)[:6]))
	check_reading(Reader,Old,Head,Data,Index,Paths)
	if(modules.MARKER in Reader.trees[Head]):
		for Name in Paths & Reader.trees[Head].keys():
			if(Name.startswith(modules.RESULTS) and Name.endswith("/proof.md") and Name.count("/")==3):
				Row = Index.get(Name.split("/")[2],{})
				ensure(any(F["path"]==Name and F["role"]=="proof" for F in Row.get("files",[])),"未登记证明："+Name)
	Required.update(queue.lean_changes(Config,Index,Head,Paths,Reader,Root=Root))
	if(Required):
		Rows = checks(Reader,Head,Index,Data,sorted(Required),Pinned=True)
		Ready = {R["id"] for R in Rows if not R["issues"] and (R["delivery"] or {}).get("state") in ("recorded","sealed")}
		ensure(Ready==Required,"请核对提交版本的证明原件和核验说明（状态、范围、Lean 编译情况）："+", ".join(sorted(Required-Ready)[:6]))


def status(Root, Config, Request, Tasks=None):
	"""Read the evidence for this PR head even if today's local main is different."""
	import claim_changes as delta
	Number = Request["number"]
	ensure(type(Number)==int and Number>0,"请选择 PR")
	Item = board.verify(Config,"item:pullRequest(number:"+str(Number)+"){__typename state author{login} createdAt url "+board.PINS+"}")["item"]
	ensure(Item,"找不到此 PR")
	Item = board.live_item(Item)
	Head,Base = Item["headRefOid"],Item["baseRefOid"]
	ensure((Head,Base)==(Request["head"],Request["base"]),"PR 已变化，请刷新")
	Snapshot = snapshots(Root,Config,Base,Head)
	if(not Snapshot):
		return []
	Reader,Old,Paths = Snapshot
	Book = {}
	Index,Before,Data = queue.index(Config,dict(head=Head,base=Old),Reader.trees,Book,Reader=Reader)
	Lean = queue.lean_changes(Config,Index,Head,Paths,Reader,Root=Root)
	Rows = delta.compare(Before,Index,Paths,delta.source_changes(Book[Old],Book[Head],Paths),Lean=Lean)
	_,_,Issues = registration(Before,Index,Paths,Reader.trees[Head],Data,Head)
	Selected = [C["id"] for C in Rows if C["changed"] and C["id"] in Index and C["id"] not in Issues
		and Index[C["id"]]["kind"] in review.review_evidence.DELIVERABLE]
	Results = checks(Reader,Head,Index,Data,Selected,Tasks) if Selected else []
	for C in Rows:
		Key = C["id"]
		if(Key in Issues):
			Results.append(dict(id=Key,title=C["title"],issues=[Issues[Key]],
				check=dict(code="pending",tier="unavailable",tierLabel="关系待修正")))
			continue
		if(C["changed"] and (Credit:=Index.get(Key,{}).get("proposal"))):
			Row = Index[Key]
			Results.append(dict(id=Key,title=Row["title"],issues=[],proposal=dict(credit=Credit,text=Row["text"],
				reduction=Row["reduction"],test=Row["route"].get("test"),url=Item.get("url"),
				submitter=(Item.get("author") or {}).get("login"),at=Item.get("createdAt"))))
		if(C["changed"] and Key in Before and Before[Key]["kind"] in review.review_evidence.DELIVERABLE
			and Key not in Selected):
			Label = "已移除" if C["removed"] else "已撤回" if Index[Key]["kind"]=="withdrawn" else "已改为非交付材料"
			Results.append(dict(id=Key,title=C["title"],issues=[],check=dict(code="withdrawn",tier="unavailable",tierLabel=Label)))
	return Results


def checks(Reader, Head, Index, Data, Selected, Tasks=None, *, Pinned=False):
	# Include original reports for verification. Never put them in the independent reviewer's packet.
	import proof_delivery
	Seen = proof_delivery.related(Index.values(),Selected)
	Names = set()
	for Key in Seen:
		for F in Index[Key]["files"]:
			Name = review.attachment(F["path"])
			if(Name in Reader.trees[Head]):
				Names.add(Name)
	Names.update(review.results.unlisted_targets([Index[K] for K in Seen if K in Index], Reader.trees[Head]))
	Files = {Name:Raw for (Rev,Name),Raw in Data.items() if Rev==Head}
	Remaining = queue.EVIDENCE[1]-sum(map(len,Files.values()))
	ensure(Remaining>0,"提交原件过大，请分批核对")
	Files.update({K[1]:V for K,V in Reader.read([(Head,N) for N in sorted(Names) if N not in Files],
		Limits=(queue.EVIDENCE[0],Remaining)).items()})
	# A PR can register only a lemma. Fetch the attested project imports from that
	# same tree, not the current checkout or every sibling proof in the paper.
	Extra = set()
	for Key in Seen:
		try:
			PinnedFiles = review.results.pinned_files(Index,[Key],Files.get)
			Extra.update(N for N in PinnedFiles if N not in Files and review.attachment(N) in Reader.trees[Head])
		except (ValueError,KeyError,TypeError,AttributeError):
			# The ordinary row check below will mark this seal stale. Keep
			# independent proofs in the same PR available for examination.
			continue
	if(Extra):
		Remaining = queue.EVIDENCE[1]-sum(map(len,Files.values()))
		ensure(Remaining>0,"提交原件过大，请分批核对")
		Loaded = Reader.read([(Head,N) for N in sorted(Extra)],Limits=(queue.EVIDENCE[0],Remaining))
		Files.update({K[1]:V for K,V in Loaded.items()})
	with tempfile.TemporaryDirectory() as Temp:
		Folder = Path(Temp)
		for Name,Raw in Files.items():
			Target = review.local(Folder,Name)
			Target.parent.mkdir(exist_ok=True,parents=True)
			review.fresh_file(Target,Raw)
		Rows = proof_delivery.focused(Folder,review.claims(Folder),Selected)
		# Evidence always comes from the PR. Only matching local version hints may
		# change the suggested action; do not substitute a working tree for a commit.
		Notes,Tips = {},{}
		if(not Pinned and Head in Reader.here and integration.git(Reader.root,"rev-parse","HEAD").strip()==Head):
			import review_handoff
			Notes = review_handoff.returns(Reader.root,Rows,review.registered_workspace(Reader.root))
			Tips = review_handoff.hints(Reader.root,Rows)
		Report = proof_delivery.plan(Folder,Rows,Selected,Catalog=list(Index.values()),Notes=Notes,Tips=Tips)
		Steps = {I["id"]:I for I in Report["items"]}
		if(Tasks is not None):
			for Key in Tasks:
				ensure(Key in Steps and (Steps[Key]["state"]=="prepare" or Steps[Key].get("canPrepare")),"仅选择可准备独审的本版稿件")
				R = Index[Key]
				Tasks[Key] = dict(title=R["title"],needs=R["needs"],version=review.results.signature(R),
					originals=[F["path"] for F in R["files"]],**proof_delivery.worksheet(Folder,R,{}))
	Result = []
	for R in Rows:
		if(R["id"] not in Selected):
			continue
		Info = R["check"]
		Problems = list(dict.fromkeys(R["issues"]+Info["appendix"]["missing"]))
		if(Problems or Info["code"] in ("stale","withdrawn")):
			Info.update(tier="unavailable",tierLabel="未能核对",natural=False)
		Result.append(dict(id=R["id"],title=R["title"],issues=Problems,check=Info,delivery=Steps.get(R["id"])))
	if(Result):
		Rank = {K:I for I,K in enumerate(Steps)}
		Result.sort(key=lambda R:Rank.get(R["id"],len(Rank)))
		Result[0]["inventory"] = {K:Report[K] for K in ("listed","unlisted","papers","invalid","conflicts")}
	return Result
