"""Plan and verify a small, pinned contribution without touching a research checkout."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import os
import re
import subprocess
import tempfile
from urllib.parse import quote

import agent_review as review
import claim_changes as delta
import project_modules as modules
import public_delivery as public
import research_check as checks
import research_notes as notes
import research_state as state
import result_record as records
import review_evidence
import verification_note
import stage_receipt
import proof_delivery
from agent_review import ensure
from reading_materials import local
from flow_assets import Library, paper_axioms, parts, proof_key, seal_file, same_version
from flow_materials import Collection, select
from flow_exchange import proposal, commit_additions


def new_handoffs(View):
	"""Handoffs are append-only working notes, never additional delivery candidates."""
	if(not View.base):
		return {}
	import math_harness
	try:
		New = [P for P in math_harness.ledger(View.root).values()
			if P.relative_to(View.root).as_posix() not in View.tree]
		if(not New):
			return {}
		Last = math_harness.load_entry(New[-1])["note"]
		return dict(count=len(New),topic=Last["topic"],actor=Last.get("actor",""))
	except (OSError,ValueError,KeyError,TypeError,AttributeError):
		return dict(warning="交接记录不完整，请核对工作树中的接续记录。")


def batch(View, Roots, Repo="", Detailed=False):
	Choice = select(View,Roots,Publish=bool(View.base))
	Entry = dict(roots=Choice.roots,state="candidate" if View.base else "portable",
		claims=Choice.included,required=Choice.inherited,details={},
		articles=len({proof_key(View.rows[K]) or K for K in Choice.included}),
		external=[K for K in Choice.closure if paper_axioms(View.rows[K])])
	for Field in ("survey","appendix","advice"):
		if(Items:=getattr(Choice,Field)):
			Entry[Field] = Items
	if(Choice.issues):
		Entry.update(state="references",references=Choice.issues,reason=Choice.issues[0]["reason"])
	if(Choice.blocker):
		Entry.update(state="survey",reason=Choice.blocker)
	elif(Detailed and View.base and not Choice.issues):
		Entry["details"] = Collection(View,Roots,Publish=True,Repository=Repo,Plan=Choice).describe()
	return Entry


def selections(Groups):
	"""Suggest only sets named by a shared section. Co-citation never creates a proof edge."""
	ByKey = {G["id"]:G for G in Groups if "claims" in G}
	Owners = defaultdict(set)
	Required = defaultdict(set)
	Seeds = set()
	Seen = set()
	for K,G in ByKey.items():
		if(G["state"]=="candidate"):
			Seen.add(tuple(G["claims"]))
		for Part in G["parts"]:
			Owners[Part].add(K)
		Required[K].update(R["include"] for R in G.get("references",[]) if "include" in R)
		for Section in G.get("survey",[]):
			Missing = Section.get("missing")
			if(not Missing):
				continue
			if(Section["action"]=="review"):
				Required[K].update(Missing)
			elif(Section["action"]=="deferred"):
				# New, independent chapters are optional. Don't bundle unrelated chapters together.
				Seeds.add(tuple(sorted({K,*Missing})))
		if(Required[K]):
			Seeds.add((K,))
	for Seed in sorted(Seeds):
		Include,Chosen,Pending = set(),set(),set(Seed)
		while(Pending):
			K = Pending.pop()
			if(K in Include):
				continue
			if(K not in ByKey):
				if(len(Owners[K])!=1):
					break
				[K] = Owners[K]
			Chosen.add(K)
			Include.update(ByKey[K]["claims"])
			Pending.update(Required[K]-Include)
		else:
			Names = tuple(sorted(Include))
			if(len(Chosen)<2 or Names in Seen):
				continue
			Seen.add(Names)
			# A selected corollary already includes its lemma and its articles.
			Counts = Counter(N for K in Chosen for N in ByKey[K]["claims"])
			for K in sorted(Chosen):
				if(all(Counts[N]>1 for N in ByKey[K]["claims"])):
					Counts.subtract(ByKey[K]["claims"])
					Chosen.remove(K)
			if(1<len(Chosen)<=256):
				yield sorted(Chosen),Names


def joint_batches(View, Groups):
	Joint,Issues = [],[]
	for Roots,Names in selections(Groups):
		try:
			Entry = batch(View,Roots)
			ensure(tuple(Entry["claims"])==Names,"合稿所需原件有变化，请核对范围")
			if(Entry["state"]=="candidate"):
				Joint.append(Entry)
			else:
				Issues.append(dict(roots=Roots,reason=Entry["reason"]))
		except (ValueError,OSError) as Error:
			Issues.append(dict(roots=Roots,reason=str(Error)))
	return Joint,Issues


def mark_included(Groups, Joint):
	"""A batch covers a paper only if it carries all of its selected parts."""
	Pending = {G["id"]:G for G in Groups if G["state"] in ("survey","references")}
	if(not Pending):
		return
	for Batch in [*Joint,*(G for G in Groups if G["state"]=="candidate")]:
		Names = set(Batch["claims"])
		for Key in Pending.keys() & Names:
			if(Names.issuperset(Pending[Key]["claims"]) and all(
				R.get("include") in Names for R in Pending[Key].get("references",[]))):
				Pending.pop(Key)["includedIn"] = Batch["roots"]


def plan(View, Repo="", Detailed=None):
	"""Read the actual review queue; build only metadata, not a second release ledger."""
	Rows = list(View.rows.values())
	Keys = [R["id"] for R in Rows if R["kind"] in review_evidence.DELIVERABLE and not R.get("aliasOf")]
	Invalid = []
	Paths = None
	for Row in Rows:
		K = Row["id"]
		Previous = View.before.get(K)
		try:
			records.require_relations(Row)
			verification_note.require_kind(Row,Historical=not View.base,Previous=Previous)
		except ValueError as Error:
			if(Previous):
				if(Paths is None):
					Paths = checks.changed_paths(View.root,View.base)
				if(not delta.change_tags(Previous,Row,Paths)):
					continue
			Invalid.append(dict(id=K,title=Row["title"],state="blocked",reason=str(Error)))
	InvalidKeys = {G["id"] for G in Invalid}
	Changed = [K for K in Keys if K not in InvalidKeys and not View.integrated(K)]
	import lean_step
	State = lean_step.progress(View.root)[2]
	Queue = proof_delivery.plan(View.root,Rows,Changed,State["checked"],Notes=View.returns,Busy=lean_step.busy(State))
	Actions = {I["id"]:I for I in Queue["items"]}
	Groups = list(Invalid)
	Covered = set()
	for K in Changed:
		Row = View.rows[K]
		if(any(Parent in Changed for Parent in parts(Row,View.rows))):
			continue
		A = Actions[K]
		Reason = ""
		if(A["state"] in ("sealed","recorded")):
			try:
				Entry = batch(View,[K],Repo,Detailed==K)
				Entry.update(id=K,title=Row["title"],declarations=A["listed"],
					parts=[P for P in View.pieces[K] if P in Entry["claims"]])
				if("verification" in A):
					Entry["verification"] = A["verification"]
				Groups.append(Entry)
				Covered.update(Entry["claims"])
				continue
			except (OSError,ValueError) as Error:
				Reason = str(Error)
		Entry = dict(id=K,title=Row["title"],state="blocked" if Reason else A["state"],reason=Reason or A["action"],
			blocked=A["blocked"],uses=A["uses"],migrations=A.get("migrations",{}),successor=A.get("successor"))
		Entry.update({Field:A[Field] for Field in ("local","listed","missing","conflicts","invalid","return","packet") if Field in A})
		if("return" in Entry):
			Entry["return"] = {K:V for K,V in Entry["return"].items() if K not in ("findings","reasons","limitations")}
		Groups.append(Entry)
	for K in Changed:
		if(K not in Covered and parts(View.rows[K],View.rows) and all(I["id"]!=K for I in Groups)):
			Groups.append(dict(id=K,title=View.rows[K]["title"],state="reuse",reason=Actions[K]["action"],owner=parts(View.rows[K],View.rows)))
	Groups.sort(key=lambda I:(0 if "claims" in I else 2 if I["state"]=="history" else 1,
		len(I.get("claims",[])),I["title"]))
	Joint,Issues = joint_batches(View,Groups) if View.base else ([],[])
	mark_included(Groups,Joint)
	return dict(base=View.base,mode="modules" if View.modular else "ledger",groups=Groups,joint=Joint,jointIssues=Issues,
		handoffs=new_handoffs(View),registered=len(Keys),changed=len(Changed)+len(Invalid),ready=len(Joint)+sum(1 for I in Groups if I["state"]=="candidate"),
		conflicts=Queue["conflicts"],unlisted=Queue["unlisted"],invalid=Queue["invalid"])


def git(Root, *Args, Identity=False, Timeout=90):
	# No checkout-selected hooks, filter program, credential or external diff.
	Env = {K:V for K,V in os.environ.items() if not K.upper().startswith("GIT_")}
	if(not Identity):
		Env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull)
	else:
		for Key in ("GIT_CONFIG_GLOBAL","GIT_CONFIG_NOSYSTEM"):
			if(Key in os.environ):
				Env[Key] = os.environ[Key]
	Env.update(GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1")
	Cmd = ["git","--no-replace-objects","-c","core.longpaths=true","-c","core.autocrlf=false",
		"-c","core.hooksPath="+os.devnull,"-c","core.fsmonitor=false","-c","submodule.recurse=false",
		"-c","credential.interactive=false",*Args]
	P = subprocess.run(Cmd,cwd=Root,env=Env,capture_output=True,timeout=Timeout,**state.hidden_child_options())
	ensure(P.returncode==0,"Git 未完成，请核对分支和工作目录："+(P.stderr or P.stdout).decode("utf8","replace")[:310])
	return P.stdout.decode("utf8","strict").strip()


def checkout(Group, Folder, Branch):
	"""Start from a *base only* fetch. No checkout of the research branch, even transiently."""
	Root = Group.root
	Base = Group.view.base
	ensure(Base,"需明确选择已获取的目标基线")
	ensure(re.fullmatch(r"[\w][\w.-]*(?:/[\w][\w.-]*)+",Branch,re.ASCII),"请使用独立工作分支，例如 codex/result")
	git(Root,"check-ref-format","--branch",Branch)
	ensure(Branch.rsplit("/",1)[-1] not in (".",".."),"无效的工作分支")
	ensure(not any(M[0] not in ("100644","100755") for M in Group.view.tree.values()),"基线含子模块或链接，须由维护者在隔离检出中核对")
	Folder.mkdir()
	git(Folder,"init","--quiet","--template=","--initial-branch="+Branch)
	git(Folder,"fetch","--quiet","--no-tags","--no-recurse-submodules","--no-auto-maintenance",str(Root),Base)
	git(Folder,"checkout","--quiet","--no-track","-b",Branch,Base)
	ensure(git(Folder,"rev-parse","HEAD")==Base and not git(Folder,"status","--porcelain"),"基线检出不一致")
	if(Group.repository):
		git(Folder,"remote","add","origin","https://github.com/"+Group.repository+".git")


START = "<!-- mathdesk:verified-start -->"
END = "<!-- mathdesk:verified-end -->"


def append_index(Root, Page, NewLines, Protected, *, Reported=False):
	"""Maintain only the labelled block. Never replace a human-authored section."""
	ensure(Page not in Protected,"阅读页已绑定为原件，请先人工维护: "+Page)
	Item = local(Root,Page)
	Original = state.read_optional(Item)
	Body = Original.decode("utf-8") if Original else ("# 复核与复现" if Page=="REPRODUCE.md" else "# 研究地图")
	Begin,Stop = (START.replace("verified","reported"),END.replace("verified","reported")) if Reported else (START,END)
	ensure(Body.count(Begin)==Body.count(Stop)<=1,"自动索引标记不完整："+Page)
	if(Begin in Body):
		Before,Rest = Body.split(Begin)
		Current,After = Rest.split(Stop)
	else:
		Before,Current,After = Body.rstrip()+"\n\n","","\n"
	BeforeLinks = set(re.findall(r"\]\(([^)]+)\)",Body))
	Lines = [L for P,L in NewLines if P not in BeforeLinks]
	if(not Lines):
		return
	Current = Current.rstrip() or ("\n## 作者登记的成果\n" if Reported else "\n## 已核对的成果\n")
	Text = Before+Begin+Current+"\n"+"\n".join(Lines)+"\n"+Stop+After
	state.atomic_write(Item,Text.encode("utf8"),Original)


def paper_counts(Root, Index, Before):
	"""Count one evidence packet per whole paper, not one per separately indexed lemma."""
	Packets = {}
	Prior = set()
	for Key,R in Index.items():
		Seal = seal_file(R)
		if(not Seal or not R.get("formal") or R.get("aliasOf") or R["kind"]=="withdrawn"
			or R["formal"]["coverage"]!="full" or parts(R,Index)):
			continue
		Tag = Seal["sha256"]
		if(Tag not in Packets):
			Raw = review.read(local(Root,Seal["path"]))
			ensure(state.digest(Raw)==Tag,"复现表所列原件发生变化："+Seal["path"])
			Packets[Tag] = review.parse(Raw)
		if(Key in Before and proof_key(Before[Key])==Tag):
			Prior.add(Tag)
	def count(Tags):
		Names = {D["declaration"] for Tag in Tags for D in Packets[Tag]["declarations"]}
		return dict(articles=len(Tags),declarations=len(Names),external=any(Packets[T]["citations"] for T in Tags))
	return dict(before=count(Prior),after=count(Packets))


def lean_label(Version):
	Match = re.search(r"\b\d+\.\d+\.\d+(?:[-+][\w.-]+)?",Version)
	return "Lean "+Match[0] if Match else "Lean"


def update_readers(Root, Group):
	"""Derive only checked navigation; the author still owns mathematical interpretation."""
	Manifest = records.catalog(Root)
	Index = {R["id"]:R for R in Manifest["claims"]}
	Protected = {F["path"] for R in Index.values() for F in R.get("files",[])}
	Changed = {}
	Road,Table,Seen,Papers = [],[],set(),[]
	Declared,Entries = [],[]
	for Key in Group.selected:
		R = Index[Key]
		Record = proof_key(R) or Key
		if(parts(R,Index) or Record in Seen):
			continue
		Seen.add(Record)
		Paper = next(F["path"] for F in R["files"] if F["role"]=="proof")
		if(Key in Group.view.reported):
			Note = Group.view.rows[Key]["check"]["verification"]
			Title = re.sub(r"[\[\]\n\r|]"," ",R["title"]).strip()
			Status = re.sub(r"[<>\[\]\n\r|]"," ",Note["status"]).strip()
			Link = quote(Paper,safe="/-_.")
			Report = quote(Note["path"],safe="/-_.")
			Lead = "- ["+Title+"]("+Link+")"
			Entries.append((Report,Lead+" · [核验说明]("+Report+") · "+Status+" · Lean："+Note["compilation"]))
			Declared.append((Link,Lead+" · [核验说明]("+Report+")"))
			continue
		Proof = seal_file(R)["path"]
		Packet = review.parse(review.read(local(Root,Proof)))
		Papers.append((R,Packet))
		Title = re.sub(r"[\[\]\n\r|]"," ",R["title"]).strip()
		Link = quote(Paper,safe="/-_.")
		Folder = Proof.rsplit("/",1)[0]+"/"
		Source = Folder+"README.md"
		Report = quote(Source if local(Root,Source).is_file() else Proof,safe="/-_.")
		Tags = sorted({lean_label(D["lean_version"]) for D in Packet["declarations"] if D.get("lean_version")})
		Policy = "含外引公理" if Packet.get("citations") else "严格核验"
		Table.append((Report,"- ["+Title+"]("+Link+") · [复核原件]("+Report+") · "+str(len(Packet["roots"]))+" 条声明 · "+Policy+
			(" · "+", ".join(Tags) if Tags else "")))
		Links = []
		for K in R.get("needs",[]):
			Pathname = next(F["path"] for F in Index[K]["files"] if F["role"]=="proof")
			Label = re.sub(r"[\[\]\n\r|]"," ",Index[K]["title"]).strip()
			Links.append("["+Label+"]("+quote(Pathname,safe="/-_.")+")")
		Road.append((Link,"- ["+Title+"]("+Link+")"+("，直接使用："+"、".join(Links) if Links else "")))
	if(Table):
		import flow_lake
		Lake = flow_lake.integrate(Root,Group,Papers,Protected)
		Changed["lake"] = Lake
		if(Lake["status"]=="configured"):
			for I,(_,Packet) in enumerate(Papers):
				Names = {Path(F["file"]).stem for F in Packet["roots"].values()}
				Targets = sorted(Names-Group.imports.keys() or Names)
				Report,Line = Table[I]
				Table[I] = Report,Line+" · `lake build "+" ".join(Targets)+"`"
		append_index(Root,"REPRODUCE.md",Table,Protected)
		append_index(Root,"research_map.md",Road,Protected)
		# Recognise the verifiable count sentence without reformatting hand-written tables.
		Page = local(Root,"REPRODUCE.md")
		Body = Page.read_bytes()
		Text = Body.decode()
		Pattern = r"当前 \d+ 篇共有 \d+ 条核验声明(，均未引入额外数学公理)?"
		Counts = paper_counts(Root,Index,Group.view.before)
		Changed["totals"] = Counts
		Stats = Counts["after"]
		Sentence = f"当前 {Stats['articles']} 篇共有 {Stats['declarations']} 条核验声明"
		if(not Stats["external"]):
			Sentence += "，均未引入额外数学公理"
		New = re.sub(Pattern,Sentence,Text,count=1) if re.search(Pattern,Text) else Text.replace(
			START+"\n## 已核对的成果\n",START+"\n## 已核对的成果\n\n"+Sentence+"。\n",1)
		if(New!=Text):
			state.atomic_write(Page,New.encode(),Body)
	if(Entries):
		append_index(Root,"REPRODUCE.md",Entries,Protected,Reported=True)
		append_index(Root,"research_map.md",Declared,Protected,Reported=True)
		Changed["reported"] = len(Entries)
	Changed["articles"] = len(Seen)
	Titles = [I["title"] for I in Group.survey if I["action"]!="deferred"]
	if(Titles):
		# Apply only selected, acknowledged chapters; derive their stamps on target data.
		Changed["revised"] = Group.view.survey.apply(Root,Group.survey)
		Owned,Writes = {},{}
		Prior,Data = notes.load(Root,Owned)
		Before = notes.shared_index(Data,Owned)
		Rows = notes.claims(Root)
		Group.view.survey.portable(Root,Data)
		Inputs = {}
		Book = notes.survey(Root,Data,Rows,Titles,Writes,Basis=Inputs)
		Group.view.survey.check_inputs(Root,Titles,Inputs)
		if(notes.shared_index(Data,Owned)!=Before):
			ensure(notes.INDEX not in Protected,"综述索引已绑定")
			Data["revision"] += 1
			state.atomic_write(local(Root,notes.INDEX),notes.shared_index(Data,Owned),Prior)
			Changed["revised"].append(notes.INDEX)
		for File,(Body,Old) in Writes.items():
			ensure(File not in Protected,"综述同步记录已绑定")
			state.atomic_write(local(Root,File),Body,Old)
		Pending = [s["title"] for s in Book["sections"] if s["issues"]]
		ensure(not Pending,"先对照受影响的综述小节："+"；".join(Pending))
		ensure(public.PAGE not in Protected,"GitHub 阅读版已冻结")
		Out = public.refresh(Root,Book,Rows,Data["topics"],notes.LINK)
		ensure(Out["status"]=="current","阅读版尚需处理："+str(Out.get("reason",Out["status"])))
		Changed["survey"] = Titles
	return Changed

def check_files(Root, Base):
	Report = checks.check(Root,Base)
	Reasons = [dict(category=K,**R) for K,C in Report["checks"].items() for R in C["issues"]]
	return dict(ok=Report["ok"],review=Report["review"],checked=Report["checked"],downstream=Report["downstream"],
		steps={K:V["state"] for K,V in Report["checks"].items()},issues=Reasons)


def assemble(View, Group, Folder):
	"""Build the derived index and reader pages once for this selection."""
	with modules.snapshot():
		Target = Library(Folder)
		for Key in Group.inherited:
			ensure(not Target.reason(Key,Inherited=True) and same_version(View.rows[Key],Target.rows[Key]),"主线前提需复查："+Key)
		Existing = set(Group.inherited)-Target.shareable
		Writes,Old,Added = proposal(Target,Group.records,Group.paths,Inherited=Existing,Chapters=Group.chapters)
		commit_additions(Target,Writes,Old,Inherited=Existing)
	with modules.snapshot():
		Pages = update_readers(Folder,Group)
	Generated = list(Writes)+Pages.get("revised",[])+["research_map.md","REPRODUCE.md",public.PAGE,".gitignore"]
	if(Pages.get("lake",{}).get("added")):
		Generated.append("lakefile.toml")
	Generated += [Name[:-3]+".sync.json" for Name in Group.chapters]
	return Added,Pages,Generated


def check_index(Folder, Files, Originals):
	"""Filters and EOL conversion can change a blob even when git diff is clean."""
	Wanted = set(Files)
	Tree = {}
	for Entry in checks.git(Folder,"ls-files","--stage","-z").split(b"\0"):
		if(Entry):
			Meta,Name = Entry.split(b"\t",1)
			Name = Name.decode()
			if(Name in Wanted):
				Mode,Oid,Stage = Meta.decode().split()
				ensure(Stage=="0","暂存文件仍有冲突："+Name)
				Tree[Name] = (Mode,"blob",Oid)
	ensure(Tree.keys()==Wanted,"暂存文件与候选清单不一致")
	Batch,Size = [],0
	for Name in Files:
		Batch.append(Name)
		Size += local(Folder,Name).stat().st_size
		if(Size>=20_000_000 or Name==Files[-1]):
			for Pathname,Body in checks.read_blobs(Folder,Tree,Batch).items():
				Actual = local(Folder,Pathname).read_bytes()
				# A generated reader page may use a checkout-specific line ending.
				# Byte-bound attachments do not have this freedom.
				Reading = Pathname in (notes.PAPER,public.PAGE,"REPRODUCE.md","research_map.md") or modules.SECTION.fullmatch(Pathname)
				if(Reading and Pathname not in Originals and Actual.replace(b"\r\n",b"\n")==Body):
					continue
				ensure(Actual==Body,"Git 暂存改变了原件字节，请先核对换行和 .gitattributes："+Pathname)
			Batch,Size = [],0


def inspect_candidate(View, Group, Folder, Branch, Added, Pages, Generated):
	"""A plan is never a check result. Inspect the exact checkout on both paths."""
	# Use exact paths, including names with spaces, and check ignored files explicitly.
	Names = sorted({N for N in Generated if local(Folder,N).is_file()})
	# A globally ignored new file must be checked before adding it to an index.
	public.require_shared(Folder,Names)
	for I in range(0,len(Names),60):
		git(Folder,"--literal-pathspecs","add","--",*Names[I:I+60])
	Files = sorted(public.git_paths(Folder,"diff","--cached","--no-renames","--name-only","-z",View.base))
	ensure(Files and set(Files)<=set(Names),"请核对实际变动范围")
	Shared = set(Files)
	if(public.PAGE in Files):
		Shared.add(notes.PAPER)
		Body = local(Folder,public.PAGE).read_text(encoding="utf-8-sig")
		Shared.update(N for _,_,N in checks.document_links(Body,public.PAGE) if isinstance(N,str))
		public.require_shared(Folder,Shared)
	public.require_shared(View.root,Shared)
	check_index(Folder,Files,Group.paths)
	Checks = check_files(Folder,View.base)
	ensure(set(Added)<=set(Checks["review"]),"检查范围没有覆盖全部交付项")
	ensure(not git(Folder,"diff","--name-only") and not git(Folder,"ls-files","--others","--exclude-standard"),"候选仍有未纳入的文件")
	# Whitespace in immutable evidence (including Markdown hard breaks) is part of
	# the reviewed bytes. Reject conflict markers everywhere, lint generated text separately.
	git(Folder,"-c","core.whitespace=-blank-at-eol,-blank-at-eof,-space-before-tab","diff","--cached","--check")
	GeneratedText = [N for N in Files if N not in Group.paths]
	if(GeneratedText):
		git(Folder,"-c","core.whitespace=cr-at-eol","--literal-pathspecs","diff","--cached","--check","--",*GeneratedText)
	Description = Group.describe()
	Titles = [View.rows[K]["title"] for K in Group.keys]
	Title = "；".join(Titles)[:180]
	Body = ["**本次交付**", ""]
	for K in Group.keys:
		R = View.rows[K]
		Body += ["- "+R["title"]+"："+R["text"]]
	Body += ["","**复核范围**", "",f"{len(Added)} 项登记。直接沿用主线前提 {len(Group.inherited)} 项。"]
	for K in Group.selected:
		R = View.rows[K]
		if(K in View.reported):
			Note = R["check"]["verification"]
			Body.append("- "+R["title"]+" · 核验说明（作者登记）："+Note["status"]+" · Lean："+Note["compilation"]+"。"+Note["scope"])
		elif(not parts(R,View.rows)):
			Body.append("- "+R["title"]+" · "+("整稿含外引公理" if paper_axioms(R) else R["check"]["label"]))
	if(Lake:=Pages.get("lake")):
		if(Lake["status"]=="configured"):
			Body += ["","**在根目录复现**","`"+Lake["command"]+"`"]
		else:
			Body += ["","**复现环境**", Lake["reason"]]
	for Change in Group.hints:
		if(Change["type"]=="history"):
			if("url" in Change):
				Body.append("- [历史原件："+Change["id"]+"]("+Change["url"]+")")
			else:
				Body.append("- 原稿存于研究仓库："+Change["commit"]+" · "+Change["path"])
	Body += ["","如需复审，请指定命题和版本。"]
	Stats = []
	for Line in git(Folder,"diff","--cached","--numstat","--no-renames","-z",View.base).split("\0"):
		if(Line):
			Plus,Minus,Name = Line.split("\t",2)
			Stats.append(dict(path=Name,add=Plus,remove=Minus,roles=sorted(Group.reasons.get(Name,()))))
	Preview = dict(diff=Stats,repository=Group.repository,branch=Branch,base=View.base,source=Group.commit,
		title=Title,body="\n".join(Body),paths=Files,claims=Added,checks=Checks,reading=Pages,selection=Description)
	return Preview


def stage(View, Keys, Repository, Branch, Output=None, Confirm=None, Account=None, Owners=None):
	Group = Collection(View,Keys,Publish=True,Repository=Repository,Owners=Owners)
	if(Output):
		Output = Output.resolve()
		ensure(not Output.exists() and Output.parent.is_dir() and not Output.is_relative_to(View.root)
			and not View.root.is_relative_to(Output),"请为交付候选选择项目之外的新目录")
	with tempfile.TemporaryDirectory(dir=Output.parent if Output else None) as Tmp:
		# Windows TEMP may use an 8.3 alias. Resolve the trusted root before
		# checking any case-sensitive, project-relative material paths.
		Folder = Path(Tmp).resolve(strict=True)/"proposed"
		Identity = stage_receipt.identity(Group,Branch,Account)
		Slot = stage_receipt.location(View.plan_home,View.root)
		checkout(Group,Folder,Branch)
		public.protect(Folder)
		Saved = stage_receipt.restore(Slot,Confirm,Identity,Group,Folder)
		Changes = Saved or assemble(View,Group,Folder)
		Detail = inspect_candidate(View,Group,Folder,Branch,*Changes)
		if(Account):
			import flow_github
			if(any(Note["type"] in ("link","history") for Note in Group.hints)):
				Remote = flow_github.gh("repos/"+Account["repository"]+"/git/commits/"+Group.commit)
				ensure(Remote["sha"]==Group.commit,"请先把引用的历史版本推送到同一仓库")
			Detail["account"] = Account
		Stored = stage_receipt.seal(Slot,Identity,Detail,Group,Folder,Confirm)
		Detail["plan"] = "reused" if Saved else "prepared" if Stored else "rebuilt" if Confirm else "stateless"
		if(Account and Confirm):
			Detail["pull"] = flow_github.send_pull(Folder,Account,Detail)
		if(Output):
			ensure(Detail["checks"]["ok"],"交付检查仍有缺件")
			# No absolute paths from the research checkout are written to the candidate.
			ensure(not Output.exists(),"目标目录已存在")
			Folder.rename(Output)
			Detail["directory"] = str(Output)
		return Detail
