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
		Files = queue.blobs(self.config,Remote,Limits=Limits) if Remote else {}
		if(Local):
			Bodies = self.batch(self.root,list(dict.fromkeys(Local.values())),Limits)
			Files.update({Key:Bodies[Oid] for Key,Oid in Local.items()})
		ensure(sum(map(len,Files.values()))<=Limits[1],"原件总量超限，请分批核对")
		return Files

	@staticmethod
	def batch(Root, Oids, Limits):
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
			ensure(len(Body)==Size and b"\0" not in Body,"无法预览二进制或不完整的原件")
			Body.decode("utf8")
			Out[Oid] = Body
			Pos += Size+1
		return Out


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
		return []
	Book = {}
	Index,Before,Data = queue.index(Config,dict(head=Head,base=Old),Trees,Book,Reader=Reader)
	Paths = integration.changed(Trees[Old],Trees[Head])
	Lean = queue.lean_changes(Config,Index,Head,Paths,Reader,Root=Root)
	Rows = delta.compare(Before,Index,Paths,delta.source_changes(Book[Old],Book[Head],Paths),Lean=Lean)
	Selected = [C["id"] for C in Rows if C["changed"] and C["id"] in Index
		and Index[C["id"]]["kind"] in review.review_evidence.DELIVERABLE]
	Results = checks(Reader,Head,Index,Data,Selected,Tasks) if Selected else []
	for C in Rows:
		Key = C["id"]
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


def checks(Reader, Head, Index, Data, Selected, Tasks=None):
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
			Pinned = review.results.pinned_files(Index,[Key],Files.get)
			Extra.update(N for N in Pinned if N not in Files and review.attachment(N) in Reader.trees[Head])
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
		if(Head in Reader.here and integration.git(Reader.root,"rev-parse","HEAD").strip()==Head):
			import review_handoff
			Notes = review_handoff.returns(Reader.root,Rows,review.registered_workspace(Reader.root))
			Tips = review_handoff.hints(Reader.root,Rows)
		Report = proof_delivery.plan(Folder,Rows,Selected,Catalog=list(Index.values()),Notes=Notes,Tips=Tips)
		Steps = {I["id"]:I for I in Report["items"]}
		if(Tasks is not None):
			for Key in Tasks:
				ensure(Key in Steps and Steps[Key]["state"]=="prepare","仅选择可准备独审的本版稿件")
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
