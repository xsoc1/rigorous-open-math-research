"""Portable result packages. File transport never conveys an active session or a verdict."""
from copy import deepcopy
from pathlib import Path, PurePosixPath
import io
import json
import re
import manuscript_checks
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, BadZipFile

import agent_review as review
import project_modules as modules
import flow_catalogue
import flow_survey
import research_state as state
import result_record as records
import review_evidence
import verification_note
import proof_delivery
import reading_materials as reading
import research_notes as notes
import research_routes as routes
from research_kernel import archived_link, edges, same_registration as reviewed_same
from reading_materials import local
from agent_review import ensure
from flow_assets import parts, version, seal_file, proof_key, same_version, sources_for
from flow_impact import coverage, require_scope
from flow_materials import local_references, material_path, MAX_FILES, MAX_FILE, MAX_TOTAL, Collection

FORMAT = "mathdesk/result-bundle-v1"
CLAIMS = flow_catalogue.CLAIMS


def fingerprint(Value):
	return state.digest(state.json_bytes(Value))


def token(Manifest, Blobs):
	"""Pin both the actual inputs and the chosen destinations before any mutation."""
	return fingerprint(dict(manifest=Manifest,contents={K:state.digest(V) for K,V in Blobs.items()}))


def refuted(Entries):
	return {K for R in Entries.values() for Kind,K in edges(R,"revision") if Kind=="refutes"}


def context_pin(Row, Refuted):
	return routes.endpoint_version(Row) if Row["id"] in Refuted else records.signature(Row)


class RouteDifference(ValueError):
	def __init__(self, Row, Key, Role, Incoming, Current, *, Page=False):
		Why = "题面原文与来件版本不同，请核对后重新预览" if Page else "与本地陈述不同，请先核对两版原文"
		super().__init__(f"{Row['id']} · 路线{Role} {Key} "+Why)
		self.comparison = dict(id=Key,role=Role,incoming=Incoming,current=Current)
		if(Page):
			self.comparison["page"] = True


def compare_statement(View, Row, Key, Role, Text):
	"""The excerpt explains a conflict. Only the original version and premise checks authorize intake."""
	ensure(isinstance(Text,str) and Text.strip(),"缺少路线陈述："+Key)
	if(Key in View.raw and View.raw[Key]["text"]!=Text):
		raise RouteDifference(Row,Key,Role,Text,View.raw[Key]["text"])


def route_summary(Entries, Index):
	Roles = {}
	Pinned = set()
	Unverified = set()
	for Row in Entries.values():
		Pinned.update(Row.get("route_pages",{}))
		if(Row.get("route_local")):
			Unverified.update(Row["route_pages"])
		for Anchor,Pin in Row.get("relation_versions",{}).items():
			if("page" in Pin):
				Pinned.add(Anchor.split(":",1)[1])
		for Key,Role in routes.context_targets(Row).items():
			if(Role!="所属问题" or Key in Row.get("route_pages",{})):
				Roles.setdefault(Key,set()).add(Role)
	Items = []
	for K in sorted(Roles):
		Item = dict(id=K,title=Index[K]["title"],text=Index[K]["text"],roles=sorted(Roles[K]))
		if(routes.question_files(Index[K])):
			Item["pageStatus"] = "pinned" if K in Pinned and K not in Unverified else "registration"
		Items.append(Item)
	return Items


def page_difference(View, Row, K, Role, Local, Expected):
	"""If HEAD has the exact sender version, show both pages without shipping private notes."""
	from research_check import original_pages
	Files = routes.question_files(Local)
	Original = {}
	if((View.root/".git").exists()):
		try:
			Blobs = original_pages(View.root,[F["path"] for F in Files],"HEAD")
			if(routes.page_version(View.root,Local,Blobs=Blobs)==Expected):
				Original = Blobs
		except (KeyError,OSError,ValueError):
			# The sender's version need not exist in this checkout.
			Original = {}
	def excerpt(Version):
		Pages = []
		for F in Files:
			Name = F["path"]
			if(not reading.reader_file(Name) or not reading.readable(Name)):
				Pages.append("请核对非文本题面原件。")
				continue
			Raw = Version[Name] if Version else review.read(reading.reader_path(View.root,Name),MAX_FILE)
			Pages.append(routes.page_text(F,Raw) or "请核对原件编码。")
		return "\n\n".join(Pages)[:32000]
	Error = RouteDifference(Row,K,Role,excerpt(Original) if Original else Local["text"],excerpt(None),Page=True)
	Error.comparison["original"] = bool(Original)
	return Error


def compare_pages(View, Row):
	"""Use only the recipient's registered paths, never a filename supplied in a package."""
	Pins = {K.split(":",1)[1]:V["page"] for K,V in Row.get("relation_versions",{}).items() if "page" in V}
	Pins.update(Row.get("route_pages",{}))
	for K,Role in routes.context_targets(Row).items():
		Local = View.raw.get(K)
		if(not Local or not routes.question_files(Local)):
			continue
		if(K not in View.intake_pages):
			View.intake_pages[K] = routes.page_version(View.root,Local)
		if(K in Pins and Pins[K]!=View.intake_pages[K]):
			raise page_difference(View,Row,K,Role,Local,Pins[K])
	if("route_pages" not in Row):
		Pages = {K:View.intake_pages[K] for K in routes.page_references(Row) if K in View.intake_pages}
		if(Pages):
			# A legacy package did not attest to these bytes. Pin only the recipient's baseline.
			Row.update(route_pages=Pages,route_local=True)


def pack(Group, *, WithSurvey=False):
	ensure(not Group.publish,"发布差异不能代替跨机原件")
	Chapters = flow_survey.offer(Group) if WithSurvey else {}
	for Name in Group.paths:
		ensure(Name in Chapters or not flow_survey.reserved(Name),"综述或同步记录不能作为普通附件发送："+Name)
	ensure(len(Group.paths)==len({P.casefold() for P in Group.paths}),"文件名大小写冲突")
	Refuted = refuted(Group.records)
	Manifest = dict(schema=FORMAT,repository=Group.repository,commit=Group.commit,roots=Group.keys,
		records=Group.records.copy(),pins={K:version(Group.records[K]) for K in Group.records},
		context={K:context_pin(Group.view.raw[K],Refuted) for K in Group.context},
		files={N:state.digest(Raw) for N,Raw in Group.paths.items()})
	if(Chapters):
		Manifest["chapters"] = Chapters
		Group.chapters = {Page:Meta["title"] for Page,Meta in Chapters.items()}
		check_inventory(Manifest,Group.paths)
	# Include only the statement, never a private proof or a local path. The
	# recipient removes this transport field before cataloguing the version.
	for Key,Row in Group.records.items():
		if(Pins:=Row.get("route_context")):
			Manifest["records"][Key] = dict(Row,route_context={
				K:dict(P,text=Group.view.raw[K]["text"]) if K not in Group.records else P for K,P in Pins.items()})
	Raw = state.json_bytes(Manifest)
	ensure(len(Raw)<=6_000_000,"登记清单过大，请分批")
	Stream = io.BytesIO()
	with ZipFile(Stream,"w",ZIP_DEFLATED) as Z:
		Z.writestr(ZipInfo("manifest.json"),Raw,ZIP_DEFLATED)
		for Name in sorted(Group.paths):
			Z.writestr(ZipInfo("files/"+Name),Group.paths[Name],ZIP_DEFLATED)
	return Stream.getvalue(),Manifest


def unpack(Raw):
	ensure(0<len(Raw)<=MAX_TOTAL+8_000_000,"核验包过大")
	try:
		with ZipFile(io.BytesIO(Raw)) as Z:
			Entries = Z.infolist()
			ensure(1<len(Entries)<=MAX_FILES+1 and sum(e.file_size for e in Entries)<=MAX_TOTAL+6_000_000,"核验包超限")
			for Entry in Entries:
				ensure(Entry.compress_type in (0,ZIP_DEFLATED) and not Entry.is_dir() and Entry.orig_filename==Entry.filename and
					0<Entry.file_size<=MAX_FILE and (Entry.external_attr>>16)&0o170000 in (0,0o100000)
					and not Entry.flag_bits&1,"含有特殊或超限条目")
				review.safe_name(Entry.filename)
			ensure(len({E.filename.casefold() for E in Entries})==len(Entries),"核验包包含重名文件")
			P = review.parse(Z.read("manifest.json"))
			ensure(set(P)-{"chapters"}=={"schema","repository","commit","roots","records","pins","context","files"} and P["schema"]==FORMAT,
				"不是可接收的成果包，普通审阅包请在审阅与讨论中打开")
			ensure(isinstance(P["roots"],list) and P["roots"] and isinstance(P["records"],dict)
				and set(P["roots"])<=P["records"].keys() and P["pins"].keys()==P["records"].keys(),"成果索引不完整")
			from flow_materials import REPO
			ensure((P["repository"]=="" or REPO.fullmatch(P["repository"]) and not set(P["repository"].split("/"))&{".",".."})
				and (P["commit"]=="" or re.fullmatch(r"[0-9a-f]{40,64}",P["commit"])),"来件来源格式错误")
			ensure({E.filename for E in Entries}=={"manifest.json",*("files/"+n for n in P["files"])},"文件清单与封装不符")
			Blobs = {}
			for Name,Digest in P["files"].items():
				material_path(Name)
				Body = Z.read("files/"+Name)
				ensure(state.digest(Body)==Digest,"原件已变化: "+Name)
				Blobs[Name] = Body
			return P,Blobs
	except (BadZipFile,KeyError,RuntimeError,NotImplementedError) as Error:
		raise ValueError("无法读取完整成果包: "+str(Error)[:120]) from Error


def dependencies(View, Additions, Inherited=()):
	Index = dict(View.raw,**Additions)
	Used,Todo = set(),list(Additions)
	while(Todo):
		Key = Todo.pop()
		if(Key in Used):
			continue
		ensure(Key in Index,"找不到前提："+Key)
		if(Key not in Additions):
			Reason = View.reason(Key,Inherited=Key in Inherited)
			ensure(not Reason,Key+" · "+Reason)
		Used.add(Key)
		Todo.extend(records.evidence_needs(Index[Key]))
	return Used


def same_registration(Existing, Incoming, Sender, Index):
	"""Borrowing moves external links into provenance. Match that representation only at its source."""
	if(Existing.get("links")!=Incoming.get("links")
		or any(H.get("sameProof") for R in (Existing,Incoming) for H in R.get("history_links",[]))):
		from flow_materials import history_form
		Existing,Incoming = history_form(Existing,Index),history_form(Incoming,Index)
		if(Existing.get("history_links")!=Incoming.get("history_links")):
			return False
	if(not Existing.get("borrowed") or not Incoming.get("route_context")):
		return reviewed_same(Existing,Incoming)
	Record = sources_for(Existing).get(Sender)
	Issue = routes.borrowed_issue(Existing,Index)
	if(Issue):
		ensure(Record,Issue)
		# Complete missing evidence from the original, never override a known conflict.
		ensure(not routes.borrowed_issue(dict(Existing,route_context=Incoming["route_context"]),Index),Issue)
	if(reviewed_same(Existing,Incoming)):
		return True
	if(not Record):
		return False
	History = {(I["type"],I["id"]):I["version"] for I in Record.get("context",[])}
	Keep = []
	for Link in Incoming.get("links",[]):
		Key = Link["id"]
		if(Key in Index and History.get((Link["type"],Key))==records.signature(Index[Key])):
			continue
		Keep.append(Link)
	return reviewed_same(Existing,dict(Incoming,links=Keep))


def proposal(View, Records, Files, *, Inherited=(), Sender="", Chapters=()):
	"""Additive registry adapter for both layouts. No in-place rewriting of issued identifiers."""
	Writes = {}
	Root = View.root
	Legacy = local(Root,CLAIMS)
	Old = {CLAIMS:state.read_optional(Legacy)}
	Central = review.parse(Old[CLAIMS]) if Old[CLAIMS] is not None else dict(schema="mathdesk/claims-v1",claims=[])
	Modules = modules.files(Root).copy()
	Additions = []
	View.intake_pages = {}
	for Key,Row in Records.items():
		ensure(isinstance(Key,str) and re.fullmatch(r"[\w][\w.-]{0,71}",Key) and Key==Row["id"],"非法命题编号")
		records.require_relations(Row)
		ensure("reading_refs" not in Row,"请从来源项目导出实际阅读材料")
		ensure(Row["kind"] in review_evidence.DELIVERABLE and not Row.get("aliasOf") and
			(Row.get("author_ids") or any(verification_note.identifies(F) for F in Row["files"])),
			"只可接入带核验说明的成果或已有署名的复核记录")
		ensure(not any(K!=Key and K.casefold()==Key.casefold() for K in View.raw),"编号大小写冲突："+Key)
		if(routes.context_targets(Row)):
			compare_pages(View,Row)
		if(Key in View.raw):
			Prior = View.raw[Key].get("borrowed")
			Chain = list(sources_for(View.raw[Key]))
			Incoming = list(sources_for(Row))
			# A local ZIP has no repository field. Require a unique registered
			# source whose own ancestry is exactly the one in the package.
			Matches = [S for S in View.local_sources.get(Key,[]) if S in Chain and Chain[Chain.index(S)+1:]==Incoming]
			Origin = Sender or (Matches[0] if len(Matches)==1 else None)
			if(Prior and Row.get("borrowed")):
				Suffix = Chain[Chain.index(Origin)+1:] if Origin in Chain else []
				ensure(Incoming==Chain or (Origin in Chain and Incoming in (Suffix,[Origin,*Suffix])),
					"同名引入项来自不同项目："+Key)
			ensure(same_registration(View.raw[Key],Row,Origin,View.raw),"现有同名登记与来件不同，请另立修订版："+Key)
			# Matching a reading link must not migrate every existing premise in a
			# legacy project. Only a reduction can require an in-place scope repair.
			Missing = {N:Row[N] for N in ("route_context","route_pages")
				if "route" in Row and N in Row and N not in View.raw[Key]}
			if("route_pages" in Missing and Row.get("route_local")):
				Missing["route_local"] = True
			if(Prior and Missing):
				ensure(Origin in sources_for(View.raw[Key]),"请由原项目补充题面版本："+Key)
			Reason = View.reason(Key,RefreshRoute="route_context" in Missing)
			ensure(not Reason,Key+" · "+Reason)
			if(Missing):
				Name = modules.RESULTS+Key+"/claim.json"
				if(Name in Modules):
					Old[Name] = Modules[Name]
					Original = dict(modules.entry(Name,Old[Name]))
					Original.update(Missing)
					Writes[Name] = Modules[Name] = state.json_bytes(Original)
					ensure(len(Writes[Name])<=1_000_000,"登记过大："+Key)
				else:
					Original = next(R for R in Central["claims"] if R["id"]==Key)
					Original.update(Missing)
					Writes[CLAIMS] = state.json_bytes(Central)
					ensure(len(Writes[CLAIMS])<=1_000_000,"旧清单过大，请先分拆项目")
			continue
		modules.require_new_key(Root,Key,View.raw,Modules,View.modular)
		Additions.append(Key)
	New = {K:Records[K] for K in Additions}
	Used = dependencies(View,Records,Inherited)
	Book = flow_catalogue.prepare(Root,New,Central,Writes,Old,Records=Records,Modular=View.modular,Scope=Used,
		Known=View.raw,BorrowScope=View.borrow_scope)
	if(View.modular):
		for Key,Row in New.items():
			Name = modules.RESULTS+Key+"/claim.json"
			ensure(not local(Root,Name).exists(),"已有未登记文件："+Name)
			Modules[Name] = state.json_bytes(Row)
			ensure(len(Modules[Name])<=1_000_000,"登记过大："+Key)
			Writes[Name] = Modules[Name]
	if(Writes.keys() & Old.keys()):
		Frozen = {F["path"].casefold():K for Source in (View.raw,Records) for K,R in Source.items()
			for F in R.get("files",[]) if F.get("sha256")}
		for Pathname in Writes.keys() & Old.keys():
			if(Pathname.casefold() in Frozen):
				raise ValueError(Pathname+" 已绑定为原件，不能改写："+Frozen[Pathname.casefold()])
	Catalog = records.catalog(None,Central,Modules)
	Rows = records.records(Catalog)
	Index = {R["id"]:R for R in Rows}
	for K in Records:
		Row = Records[K]
		routes.check_pins(Row,Index)
		routes.check_links(Root,Row,Index)
		if("route_pages" in Row):
			ensure(Row["route_pages"]==routes.page_versions(Root,Row,Index),K+" · 路线所引题面不同")
		for Group,Entries in Row.get("research",{}).items():
			for Metadata in Entries.values():
				notes.validate(Root,Group,Metadata,set(Index),CheckFiles=False)
				Name = Metadata.get("path")
				if(Name and Name not in Files):
					reading.check_file(Root,material_path(Name))
		for M in Row.get("materials",[]):
			Name = reading.fields(dict(M,claims=[K]),set(Index))
			if(Name not in Files):
				reading.check_file(Root,material_path(Name))
		sources_for(Row)
		for Owner in parts(Index[K],Index):
			ensure(Owner in Index and proof_key(Index[Owner])==proof_key(Index[K]),"分项与整稿的依据不同："+K)
			if(Owner not in Records):
				ensure(not View.reason(Owner),Owner+" · "+View.reason(Owner))
	for Name,Body in Files.items():
		P = local(Root,material_path(Name))
		if(P.exists()):
			ensure(P.is_file() and review.read(P,MAX_FILE)==Body,"同路径原件内容不同，原件保留："+Name)
		else:
			if(flow_survey.reserved(Name)):
				ensure(Name in Chapters,"新增综述只能按合稿选项接收，同步记录须在本机生成："+Name)
			Writes[Name] = Body
	ensure(len({N.casefold() for N in Writes})==len(Writes),"接收路径冲突")
	with tempfile.TemporaryDirectory() as Tmp:
		Folder = Path(Tmp)
		# Recheck all proof materials in isolation. Never open a checkout-selected script.
		def stage(Name, Digest):
			Name = material_path(Name)
			Dest = local(Folder,Name)
			if(Dest.is_file()):
				return
			Body = Files.get(Name)
			if(Body is None):
				Body = review.read(local(Root,Name),MAX_FILE)
			ensure(state.digest(Body)==Digest,"申报原件版本不同："+Name)
			Dest.parent.mkdir(parents=True,exist_ok=True)
			review.fresh_file(Dest,Body)
		for K in Used:
			for F in Index[K]["files"]:
				stage(F["path"],F["sha256"])
		# A helper module need not be registered as a mathematical premise.
		for Name,Digest in records.pinned_files(Index,Used,lambda N:review.read(local(Folder,N),MAX_FILE)).items():
			stage(Name,Digest)
		IndexFile = local(Folder,notes.INDEX)
		IndexFile.parent.mkdir(parents=True,exist_ok=True)
		review.fresh_file(IndexFile,state.json_bytes(Book))
		Checked = [R for R in records.checked_rows(Folder,Catalog,list(Records)) if R["id"] not in Inherited]
		for R in Checked:
			if(Problems:=R["check"].get("missingData")):
				raise ValueError(verification_note.gap_message(R["id"],Problems[0]))
		for R in Checked:
			ensure(R["id"] not in View.disputed and R["id"] not in View.returns,"先处理该版异议")
			ensure(R.get("binding",{}).get("version")==2,R["id"]+" · 未登记本版原件")
			if(not R.get("formal")):
				ensure(proof_delivery.recorded(R),R["id"]+" · 请核对核验说明和随附原件")
				continue
			ensure(proof_delivery.sealed(R),R["id"]+" · 原独立核验记录与当前材料不符")
			Packet = review.parse(review.read(local(Folder,seal_file(R)["path"])))
			ensure(R["formal"]["root"]==Packet["catalog_goal"] or any(
				Index[K].get("formal",{}).get("root")==Packet["catalog_goal"] for K in parts(Index[R["id"]],Index)),
				"分项缺少同版整稿："+R["id"])
		require_scope(Folder,Checked)
		# Existing, unlisted sibling lists in a receiving checkout are not in the ZIP.
		_,Extras,_,_,_ = proof_delivery.inventory(Root,Checked)
		ensure(not Extras,"接收目录另有未列目标："+", ".join(sorted(Extras)))
	return Writes,Old,Additions


def check_inventory(P, Blobs):
	"""A valid receipt is not authority to add other unrelated files."""
	Have = P["records"]
	Required = set(P["roots"])
	Required.update(K for K,R in Have.items() if set(parts(R,Have))&set(P["roots"]))
	Pending = list(Required)
	while(Pending):
		Key = Pending.pop()
		ensure(Key in Have,"缺少随附前提："+Key)
		for K in [*records.evidence_needs(Have[Key]),*parts(Have[Key],Have)]:
			if(K not in Required):
				Pending.append(K)
				Required.add(K)
	ensure(Required==Have.keys(),"包中夹带了无关登记")
	Expected = {L["id"] for R in Have.values() for L in R.get("links",[]) if L["id"] not in Have}
	for R in Have.values():
		for Items in R.get("research",{}).values():
			for Name,Item in Items.items():
				if("claims" in Item):
					ensure(R["id"] in Item["claims"],"附录的登记归属不符："+Name)
					Others = set(Item["claims"])-Have.keys()
					ensure(Others<=P["context"].keys(),"附录未固定其他关联命题，请从原项目重新打包："+Name)
					Expected.update(Others)
		for Key,Role in routes.references(R).items():
			if(Key not in Have):
				ensure(Key in P["context"],f"{R['id']} · 旧包未固定路线{Role} {Key}，请在原项目核对后重新打包")
				Expected.add(Key)
	ensure(Expected==P["context"].keys(),"原稿和上下文清单不符")
	Allowed = set()
	Inputs = set()
	for Key,R in P["records"].items():
		ensure(version(R)==P["pins"][Key]==records.signature(R),"登记内容已变化: "+Key)
		for F in R["files"]:
			Name = F["path"]
			ensure(Name in Blobs and state.digest(Blobs[Name])==F["sha256"],"缺少对应原件: "+Name)
			Allowed.add(Name)
			if(R.get("formal") and Name.endswith(".lean")):
				Inputs.add(Name)
		for Item in R.get("materials",[]):
			ensure(Item["path"] in Blobs,"缺少所列的阅读材料")
			Allowed.add(Item["path"])
		for Group in R.get("research",{}).values():
			for Item in Group.values():
				if(Item.get("path")):
					ensure(Item["path"] in Blobs,"缺少登记引用")
					Allowed.add(Item["path"])
		if(not seal_file(R)):
			continue
		Folder = PurePosixPath(seal_file(R)["path"]).parent
		for Name in ("README.md","lean-toolchain","material/review/sources.json"):
			Allowed.add(str(Folder/Name))
	from flow_materials import lean_imports, relative_module
	Queue = list(Inputs)
	while(Queue):
		Name = Queue.pop()
		Allowed.add(Name)
		for Mod in lean_imports(Blobs[Name].decode("utf8")):
			Matches = {N for N in Blobs if ("/"+N).endswith("/"+relative_module(Mod))}
			Queue.extend(Matches-Inputs)
			Inputs.update(Matches)
	Chapters = flow_survey.check_chapters(P,Blobs,Allowed)
	ensure(set(Blobs)-Chapters.keys()<=Allowed,"包中夹带无关文件")


def draft_projection(Row, Key):
	"""Reverse only registration's relocation of the source files, never install a draft."""
	if(Row.get("binding",{}).get("version")!=2 or Row.get("formal",{}).get("root")!=Key
		or Row["formal"].get("coverage")!="full"
		or not re.fullmatch(r"[\w][\w.-]{0,71}",Key) or Key==Row["id"]):
		return None
	Source = modules.RESULTS+Key+"/"
	Edition = modules.RESULTS+Row["id"]+"/"
	Files = []
	for F in Row["files"]:
		Name = F["path"]
		if(F["role"] in ("readback","review") or Name.endswith(("/LEAN.json","/material/brief.json","/material/evidence/brief.json"))):
			break
		if(Name.startswith(Edition)):
			Name = Source+Name[len(Edition):]
		Files.append(dict(F,path=Name))
	if(not any(F["role"]=="proof" for F in Files)):
		return None
	Draft = dict(Row,id=Key,files=Files)
	del Draft["formal"]
	Draft.pop("paper_needs",None)
	return records.signature(Draft)


def resolve_context(View, Manifest):
	"""A peer may have the same project but not a colleague's private working branch."""
	from flow_materials import source_repo, same_draft
	Peer = Manifest["repository"]
	SameRepo = bool(Peer and Peer.casefold()==source_repo(View.root).casefold())
	Refuted = refuted(Manifest["records"])
	for Row in Manifest["records"].values():
		for Items in Row.get("research",{}).values():
			for Name,Item in Items.items():
				if("claims" in Item):
					Others = set(Item["claims"])-Manifest["records"].keys()
					ensure(Others<=View.raw.keys(),"缺少附录关联的同版命题："+Name)
		for Key,Role in routes.references(Row).items():
			if(Key in Manifest["records"]):
				compare_statement(View,Row,Key,Role,Manifest["records"][Key]["text"])
				continue
			Pin = Row.get("route_context",{}).get(Key,{})
			if("text" in Pin):
				compare_statement(View,Row,Key,Role,Pin.pop("text"))
			ensure(Key in View.raw,f"{Row['id']} · 缺少路线{Role} {Key}，请先同步同版陈述，再接收此包")
			if("route_context" not in Row and (View.raw[Key].get("needs") or View.raw[Key].get("binding",{}).get("parents"))
				and not (Key in Refuted and View.raw[Key].get("binding",{}).get("parents"))):
				raise ValueError(f"{Row['id']} · 旧包未固定路线{Role} {Key} 的前提，请在原项目重新打包")
			ensure(context_pin(View.raw[Key],Refuted)==Manifest["context"].get(Key),
				f"{Row['id']} · 路线{Role} {Key} 与本地版本不同，请对照原陈述和前提后再接收")
	for Key,Sig in Manifest["context"].items():
		if(Key in View.raw):
			if(Key in Refuted):
				ensure(context_pin(View.raw[Key],Refuted)==Sig,
					"反例所指陈述或前提版本不一致，请核对两端原稿并重新打包："+Key)
			else:
				ensure(records.signature(View.raw[Key])==Sig,"缺少相同上下文："+Key)
			ensure(all(F["state"]=="same" for F in View.rows[Key]["files"] if F["role"]=="proof"),
				"本地所引原稿已变化或未绑定，不能自动接入："+Key)
			continue
		for R in Manifest["records"].values():
			for Link in list(R.get("links",[])):
				if(Link["id"]!=Key):
					continue
				ensure(SameRepo and Link["type"]=="corrects" and isinstance(Sig,str)
					and draft_projection(R,Key)==Sig and not local(View.root,modules.RESULTS+Key).exists(),
					"缺少相同上下文："+Key+"。请先同步"+records.LINKS[Link["type"]][0]+"所指的同版原件。")
				R.setdefault("history_links",[]).append(archived_link(R,Link,sameProof=True,version=Sig))
				R["links"].remove(Link)
				routes.retain_links(R)

	# Older bundles with explicit, validated links can also preserve this scope
	# on first intake. Never infer it from an unpinned, same-named local row.
	for Row in Manifest["records"].values():
		if("route" in Row and "route_context" not in Row):
			Row["route_context"] = routes.pins(Row,{**View.raw,**Manifest["records"]})

	# An unchanged copy can travel back to a collaborator who still has the draft.
	for R in Manifest["records"].values():
		for H in list(R.get("history_links",[])):
			if(not SameRepo or H.get("type")!="corrects" or H.get("sameProof") is not True or H["id"] not in View.raw):
				continue
			Key = H["id"]
			Source = View.raw[Key]
			ensure(version(Source)==H.get("version") and same_draft(Source,R)
				and all(F["state"]=="same" for F in View.rows[Key]["files"]),"本地原稿与同版记录不符："+Key)
			ensure((not R.get("formal") or R["formal"]["root"]==Key) and not any(L["type"]=="corrects" for L in R.get("links",[])),
				"同版原稿指向不唯一："+Key)
			R["history_links"].remove(H)
			Link = dict(type="corrects",id=Key)
			if("scope" in H):
				Expected = routes.link_versions(View.root,dict(links=[Link]),View.raw)
				ensure(Expected["corrects:"+Key]==H["scope"],"修订所指的原稿版本不同："+Key)
				R.setdefault("relation_versions",{}).update(Expected)
			R.setdefault("links",[]).insert(0,Link)
		if(not R.get("history_links")):
			R.pop("history_links",None)


def receive(View, Raw, *, WithSurvey=False):
	Manifest,Blobs = unpack(Raw)
	check_inventory(Manifest,Blobs)
	Chapters = Manifest.get("chapters",{})
	if(WithSurvey):
		flow_survey.check_destination(View,Manifest,Blobs)
	else:
		for Page in Chapters:
			del Blobs[Page]
	resolve_context(View,Manifest)
	Writes,Old,Added = proposal(View,Manifest["records"],Blobs,Sender=Manifest["repository"],Chapters=Chapters)
	return Manifest,Writes,Old,Added


def published_part(View, Key, RootId, Title, Parents, As=None):
	"""Expose an already approved fact as an independently citeable part, without forging new evidence."""
	ensure(Key in View.eligible and not View.reason(Key),"请选择有效的整篇核验记录")
	Scope = coverage(View,Key)
	ensure(not any(I["root"]==RootId and I["status"]=="covered" and not I["id"] and
		not I["premisesChecked"] for I in Scope["entries"]),
		"旧版未逐项核对前提。可继续引用整篇；如需拆出此项，请用原件重新送审并封装。")
	ensure(any(I["root"]==RootId for I in Scope["offers"]),"没有该分项的完整同版核验与独审范围，或已登记")
	Parent = View.raw[Key]
	F = seal_file(Parent)
	P = review.parse(review.read(local(View.root,F["path"])))
	ensure(RootId in P["roots"] and RootId!=Parent["formal"]["root"],"请选择整稿内另一条声明")
	Fact = P["roots"][RootId]
	Mapping = dict(zip(Fact["proof_files"].values(),(Fact["proof_locators"][N] for N in Fact["proof_files"])))
	ensure(Mapping and len(Mapping)==len(Fact["proof_files"]),"需要唯一的分项证明位置")
	Inventory = proof_delivery.inventory(View.root,[View.rows[Key]])[0]
	# Keep the list that owns this target and its registered sibling lists. The
	# parent retains the assembly wrapper and unrelated modules.
	Folders = {PurePosixPath(N).parent for N,Ids in Inventory.items() if RootId in Ids}
	Files = []
	for Original in Parent["files"]:
		Item = dict(Original)
		if(Item["role"]=="lean" and Item["sha256"]!=Fact["source_sha256"]):
			continue
		if(Item["path"] in Inventory and PurePosixPath(Item["path"]).parent not in Folders):
			continue
		if(Item["role"]=="proof"):
			if(Item.get("sha256") not in Mapping):
				continue
			Item["locator"] = Mapping[Item["sha256"]]
		if(Item["role"]=="build" and Item["path"]==F["path"]):
			Item["locator"] = "roots."+RootId
		if(Item["role"]=="lean" and Item.get("sha256")==Fact["source_sha256"]):
			Item["locator"] = Fact["declaration"]
		Files.append(Item)
	ensure(isinstance(Title,str) and Title.strip() and len(Title)<240,"为分项填写简短题名")
	ensure(isinstance(Parents,list) and len(set(Parents))==len(Parents),"核实分项的实际直接前提")
	Witnessed = Fact["premises"]
	ensure(set(Witnessed)==set(Parents),"分项只能列出逐项核实的直接前提；同稿其他声明不是调用证据")
	for K in Parents:
		ensure(K in View.eligible and not View.reason(K) and K!=Key and
			version(View.rows[K])==Witnessed[K]["version"],"分项前提须有同版原件："+K)
	Spec = dict(root=RootId,declaration=Fact["declaration"],scope=Fact["statement"],coverage="full",
		assumptions={N:P["citations"][N]["citation"] for N in Fact["external_axioms"]})
	Id = As or RootId
	Row = dict(id=Id,kind="lemma",title=Title.strip(),text=Fact["statement"],needs=Parents,
		author_ids=Parent["author_ids"],formal=Spec,files=Files,links=[dict(type="part",id=Key)])
	records.bind(Row,View.raw,View.root)
	return {Id:Row},{}


def registration(View, Pathname, Key, As=None):
	"""Adapt the existing seal --desk directory, never a free-standing status flag."""
	Sheet = review.parse(review.read(Pathname))
	Folder = Pathname.parent
	ensure(Pathname.name=="registration.json" and Sheet["id"]==Key and Key in View.raw,"请选本稿的 registration.json")
	Original = View.raw[Key]
	ensure(Original.get("binding") and not Original.get("formal") and Original.get("author_ids"),"需要已绑定、有署名的研究稿")
	Spec = Sheet["formal"]
	Packet = review.parse(review.read(local(Folder,"LEAN.json")))
	ensure(Packet["catalog_goal"]==Spec["root"]==Key and Spec["scope"]==Original["text"] and Spec["coverage"]=="full",
		"封装主结论与所选原稿不符")
	New = As or Key+"Checked"
	ensure(New!=Key and re.fullmatch(r"[\w][\w.-]{0,71}",New),"请选择正式版的新编号")
	Base = modules.RESULTS+New+"/"
	Old = modules.RESULTS+Key+"/"
	Blobs,Files = {},[]
	Row = deepcopy(Original)
	Row.pop("binding")
	Row.update(id=New,files=Files,formal=Spec,links=[dict(type="corrects",id=Key)]+
		[L for L in Original.get("links",[]) if L["type"]!="corrects"])
	for F in Original["files"]:
		ensure(F["role"] not in ("readback","review") and not F["path"].endswith("/LEAN.json"),"旧稿已有不同审阅材料，请核对版本")
		Name = F["path"]
		Raw = review.read(local(View.root,Name))
		ensure(state.digest(Raw)==F["sha256"],"作者原件已变化: "+Name)
		Dest = Base+Name[len(Old):] if Name.startswith(Old) else Name
		if(F["role"]=="proof"):
			Fact = Packet["roots"][Key]
			ensure(Name in Fact["proof_files"] and Name in Fact["proof_locators"],"缺少稿件对应的证明位置："+Name)
			Digest = Fact["proof_files"][Name]
			if(Digest!=F["sha256"]):
				# A coordinator may have corrected the text in a private worktree. Only the
				# independently reviewed, sealed bytes go into the new version.
				ensure(Dest!=Name,"修订证明需要独立目录，不能改写原件："+Name)
				Raw = review.read(local(Folder,"material/"+Name))
				ensure(state.digest(Raw)==Digest==Packet["files"][Name],"封装中的修订正文已变化："+Name)
			F = dict(F,sha256=Digest,locator=Fact["proof_locators"][Name])
		Blobs[material_path(Dest)] = Raw
		Files.append(dict(F,path=Dest))
	Approved = {"build","review","readback"}
	for F in Sheet["files"]:
		Name = review.safe_name(F["path"])
		ensure(F["role"] in Approved and (Name in ("LEAN.json","material/brief.json","material/evidence/brief.json")
			or re.fullmatch(r"[a-f0-9]{64}-[\w.@-]+/report\.json",Name)),"非标准封装入口："+Name)
		Dest = Base+"verification/"+Name
		Raw = review.read(local(Folder,Name))
		Blobs[Dest] = Raw
		Files.append(dict(role=F["role"],path=Dest,locator=F["locator"],sha256=state.digest(Raw)))
	# Carry reviewed helpers that were staged but not attached to the draft as
	# independent entries. Never relocate the originals of another claim.
	if(Packet.get("review_index")==3):
		Owned = records.source_files(Packet,Row)
		for N,Dest,Digest in records.source_locations(Row,Packet,View.rows):
			if(N not in Owned or Dest in Blobs):
				continue
			ensure(Dest.startswith(Base),"辅助模块不在本稿目录："+N)
			Raw = review.read(local(Folder,"material/"+N),MAX_FILE)
			ensure(state.digest(Raw)==Digest,"缺少本版辅助源码："+N)
			Blobs[material_path(Dest)] = Raw
			Files.append(dict(path=Dest,role="lean",locator=N,sha256=Digest))
	Brief = [F for F in Files if F["path"].endswith("/brief.json") and F["role"]=="build"]
	ensure(len(Brief)==1 and Brief[0]["sha256"]==Packet["files"][Brief[0]["path"].split("/material/",1)[1]],"事实清单与送审版本不符")
	for Name,Title,Digest in records.review_sources(Packet):
		if(not any(f["role"]=="source" and f["sha256"]==Digest for f in Files)):
			Raw = review.read(local(Folder,"material/"+Name))
			ensure(state.digest(Raw)==Digest,"引文或定义不匹配")
			Dest = Base+"verification/"+Name
			Files.append(dict(path=Dest,role="source",sha256=Digest,locator=Title))
			Blobs[Dest] = Raw
	for Name in ("review/sources.json","evidence/review/sources.json"):
		if(Name in Packet["files"]):
			Raw = review.read(local(Folder,"material/"+Name))
			ensure(state.digest(Raw)==Packet["files"][Name],"引文索引不匹配")
			Blobs[Base+"verification/material/review/sources.json"] = Raw
	for Name in ("lean-toolchain","README.md"):
		OldPath = local(View.root,Old+"verification/"+Name)
		if(Name=="lean-toolchain" and OldPath.is_file()):
			Blobs[Base+"verification/"+Name] = review.read(OldPath)
	for Group,Entries in list(Row.get("research",{}).items()):
		Relocated = {}
		for K,Meta in Entries.items():
			for Attr in ("claims","depends"):
				if(Attr in Meta):
					Meta[Attr] = [New if V==Key else V for V in Meta[Attr]]
			if(Meta.get("path","").startswith(Old)):
				Meta["path"] = Base+Meta["path"][len(Old):]
			Relocated[New[:38]+"-"+fingerprint([Group,K])[:12]] = Meta
		Row["research"][Group] = Relocated
	Row.pop("materials",None)
	records.attach_paper_needs(Row,Packet)
	records.bind(Row,View.raw,View.root)
	Proof = next(F["path"] for F in Files if F["role"]=="proof")
	import posixpath
	def link(Name):
		return posixpath.relpath(Name,Base+"verification")
	Reports = {F["role"]:link(F["path"]) for F in Files if F["role"] in ("readback","review")}
	Readme = "# "+Row["title"]+"\n\n[正文]("+link(Proof)+") · [核验依据](LEAN.json) · [事实清单]("+link(Brief[0]["path"])+")\n\n"
	Readme += "[独立类型盲读]("+Reports["readback"]+") · [独立声明比对]("+Reports["review"]+")\n"
	Blobs[Base+"verification/README.md"] = Readme.encode()
	return {New:Row},Blobs


def commit_additions(View, Writes, Old, *, Inherited=(), Chapters=None):
	"""Write immutable originals first. Every central ledger participates in the same rollback."""
	Root = View.root
	if(not Writes):
		return
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		for K,Version in View.intake_pages.items():
			ensure(routes.page_version(Root,View.raw[K])==Version,"题面已变化，请重新预览："+K)
		for Name,Before in Old.items():
			ensure(state.read_optional(local(Root,Name))==Before,"项目登记在预览后发生了变化："+Name)
		with modules.snapshot():
			ensure(modules.enabled(Root)==View.modular and modules.unpack(modules.files(Root))==(View.modules,View.question),
				"项目在预览后有新登记，请重新检查")
		Names = sorted(Writes,key=lambda N:(N in Old,N.endswith("/claim.json"),N==CLAIMS,N))
		# Use fresh files for new originals and compare-and-replace for existing ledgers,
		# including an older module that is only acquiring its missing route pins.
		with state.registration((local(Root,N),Writes[N],Old.get(N)) for N in Names):
			with modules.snapshot():
				Data = records.catalog(Root)
				Index = {R["id"]:R for R in records.records(Data)}
				for K,Version in View.intake_pages.items():
					ensure(routes.page_version(Root,Index[K])==Version,"落盘时题面已变化，请重新预览："+K)
				Added = sorted({R["id"] for R in Data["claims"]}-View.raw.keys())
				if(Added):
					Rows = records.checked_rows(Root,Data,Added)
					require_scope(Root,[R for R in Rows if R["id"] not in Inherited])
				if(Chapters):
					flow_survey.accept_chapters(Root,Chapters)


def source_id(Upstream):
	from flow_materials import source_repo
	Repo = source_repo(Upstream.root)
	if(Repo):
		return Repo
	# Local-only provenance has no public machine path. Never infer identity from the title.
	from flow_assets import local_id
	Key = local_id(Upstream.raw.values())
	ensure(Key,"本地资料库需有可辨认的问题登记或原仓地址")
	return Key


def borrow(Upstream, Keys, Destination):
	"""Pin original facts, not a proof of their applicability in a different project."""
	Group = Collection(Upstream,Keys,WithParts=False)
	Repo = source_id(Upstream)
	Supplements = notes.load(Destination.root)[1].get("supplements",{})
	for K,R in Group.records.items():
		for Key,Role in routes.references(R).items():
			compare_statement(Destination,R,Key,Role,Upstream.raw[Key]["text"])
		Keep,History = [],[]
		for L in R.get("links",[]):
			if(L["id"] in Group.records):
				Keep.append(L)
			else:
				ensure(L["type"] in ("question","corrects","related","generalizes","specializes","source","part"),
					"跨项目复用不能丢失必要关系："+L["id"])
				Saved = archived_link(R,L,version=records.signature(Upstream.raw[L["id"]]))
				if(L["type"]=="question" and L["id"] in R.get("route_pages",{})):
					Saved["page"] = R["route_pages"][L["id"]]
				History.append(Saved)
		if("links" in R):
			R["links"] = Keep
		routes.retain_links(R)
		# An archived reading link is not a live reference in the new project.
		if("route_pages" in R):
			R["route_pages"] = {N:V for N,V in R["route_pages"].items() if N in routes.page_references(R)}
			if(not R["route_pages"]):
				R.pop("route_pages")
				R.pop("route_local",None)
		# A topic in the source is never a topic in the recipient by coincidental name.
		Pin = dict(repository=Repo,commit=Group.commit,id=K,version=version(R),parents=R["binding"]["parents"],context=History)
		for Category,Entries in R.get("research",{}).items():
			for Name,Item in Entries.items():
				ensure(set(Item.get("depends",[]))<=Group.records.keys(),"必须一并核对所引用的前提")
				if(len(Item.get("claims",[]))>1):
					# Only this live borrow can extend a previously projected reading
					# list. An incoming ZIP cannot authorize changes to a local scope.
					Token = Category+"."+Name
					Scope = fingerprint([Item,[records.signature(Upstream.raw[N]) for N in Item["claims"]]])
					Pin.setdefault("reading",{})[Token] = Scope
					Known = set()
					for N in Item["claims"]:
						Other = Destination.raw.get(N)
						if(same_version(Other,Upstream.raw[N]) and Repo in sources_for(Other)):
							Prior = sources_for(Other)[Repo]
							Extra = Supplements.get(N,{})
							if(Prior.get("reading",{}).get(Token)==Scope or
								(Extra.get("binding")==Other["binding"] and Extra.get("reading",{}).get(Token)==[Repo,Scope])):
								Known.add(N)
					Destination.borrow_scope[Category,Name] = Known
					Item["claims"] = [N for N in Item["claims"] if N in Group.records or N in Known]
		if("borrowed" in R):
			Pin["upstream"] = R["borrowed"]
		R["borrowed"] = Pin
	return Group


def proof_changes(View, Old, Row, Writes):
	"""Quote the first differing line only. New files are never patched into old locations."""
	from itertools import zip_longest
	Files = [F for F in View.raw[Old]["files"] if F["role"]=="proof"]
	New = [F for F in Row["files"] if F["role"]=="proof"]
	Changes = []
	for A,B in zip_longest(Files,New):
		if(A and B and A["sha256"]==B["sha256"]):
			continue
		Item = dict(previous=Old,before=A and A["path"],after=B and B["path"])
		if(A and B and Path(A["path"]).suffix.lower() in (".md",".tex",".txt")):
			Before = review.read(local(View.root,A["path"])).decode("utf-8-sig").splitlines()
			Raw = Writes.get(B["path"]) or review.read(local(View.root,B["path"]))
			After = Raw.decode("utf-8-sig").splitlines()
			for N,(Left,Right) in enumerate(zip_longest(Before,After),1):
				if(Left!=Right):
					Item.update(line=N,original=(Left or "")[:500],revised=(Right or "")[:500])
					break
		Changes.append(Item)
	return Changes


def preview(View, Operation, Entries, Writes, Added, Source, *, Supplied=()):
	"""Readable intake impact. The token binds the exact input and the local destination."""
	from flow_assets import descendants
	Summary,Origins,Downstream,Questions = [],set(),set(),set()
	for K,R in Entries.items():
		F = seal_file(R)
		Prior = [L["id"] for L in R.get("links",[]) if L["type"]=="corrects"]
		Refuted = [L["id"] for L in R.get("links",[]) if L["type"]=="refutes"]
		if(K in Added):
			Questions.update(L["id"] for L in R.get("links",[]) if L["type"] in ("question","refutes")
				and View.raw.get(L["id"],{}).get("kind") in ("question","open"))
			Origins.update(Prior)
			Origins.update(Refuted)
			for Target in Refuted:
				Downstream.update(descendants(View.users,Target))
		Attached = any(H.get("type")=="corrects" and H.get("sameProof") is True
			and H["id"] not in View.raw and H.get("version") and draft_projection(R,H["id"])==H["version"]
			for H in R.get("history_links",[]))
		Changes = []
		for Old in Prior:
			Downstream.update(descendants(View.users,Old))
			if(Old in View.raw):
				Changes.extend(proof_changes(View,Old,R,Writes))
		if(not F):
			Note = verification_note.read(R["files"],lambda File: Writes.get(File["path"]) or review.read(local(View.root,File["path"])))
			ensure(Note,K+" · 请补充核验说明")
			Summary.append(dict(id=K,title=R["title"],text=R["text"],version=version(R),previous=Prior,refutes=Refuted,
				edits=Changes,sameDraftProof=Attached,needs=R.get("needs",[]),verification=Note,
				count=0,reports=0,axioms=[],paperAxioms=[]))
			continue
		P = review.parse(Writes.get(F["path"]) or review.read(local(View.root,F["path"])))
		Summary.append(dict(id=K,title=R["title"],text=R["text"],version=version(R),previous=Prior,refutes=Refuted,edits=Changes,sameDraftProof=Attached,
			needs=R.get("needs",[]),formal=R["formal"]["declaration"],count=len(P["roots"]),
			reports=len(P["reviewers"]),axioms=P["roots"][R["formal"]["root"]]["external_axioms"],
			paperAxioms=sorted(P["citations"])))
	Sections = []
	if(Origins and local(View.root,notes.PAPER).is_file()):
		Book = notes.load(View.root)[1]
		Impact = {}
		notes.survey(View.root,Book,notes.claims(View.root),Impact=Impact)
		for Title,(_,Inputs) in Impact.items():
			if(flow_survey.claim_inputs(Inputs) & Origins):
				Sections.append(Title)
	# Reading links may be optional. Surface missing targets without gathering other files.
	Supplied = set(Supplied) | {F["path"] for R in Entries.values() for F in R["files"]}
	Missing,LocalOnly = set(),set()
	for Name,Raw in Writes.items():
		if(Name.lower().endswith(manuscript_checks.MARKDOWN)):
			for _,Target in local_references(Raw.decode("utf-8-sig"),Name):
				if(Target not in Writes):
					if(not local(View.root,Target).exists()):
						Missing.add((Name,Target))
					elif(Target not in Supplied):
						LocalOnly.add((Name,Target))
	Result = dict(source=Source,claims=list(Entries),added=Added,records=Summary,downstream=sorted(Downstream),
		sections=Sections,paths=sorted(Writes),total=sum(len(Raw) for Raw in Writes.values()))
	if(any(R.get("research") for R in Entries.values())):
		Book = notes.load(View.root)[1]
		Changes = {}
		Refs = json.loads(Writes[notes.INDEX]).get("supplements",{}) if notes.INDEX in Writes else {}
		for Owner,Row in Entries.items():
			Before = Book.get("supplements",{}).get(Owner,{}).get("refs",{})
			After = Refs.get(Owner,{}).get("refs",{})
			for Group,Items in Row.get("research",{}).items():
				for Key,Item in Items.items():
					Linked = Owner in Added or (Key in After.get(Group,[]) and Key not in Before.get(Group,[]))
					if(Key in Book[Group] and not Linked):
						continue
					Entry = Changes.setdefault((Group,Key),dict(group=Group,key=Key,entry=Item,
						linkOnly=Key in Book[Group],owners=[]))
					Entry["owners"].append(Owner)
		if(Changes):
			Result["supplements"] = list(Changes.values())
	if(any(routes.references(R) or R.get("route_pages") or R.get("relation_versions") for R in Entries.values())):
		Updated = [K for K,R in Entries.items() if K not in Added and "route" in R and
			any(N in R and N not in View.raw.get(K,{}) for N in ("route_context","route_pages"))]
		if(Updated):
			Result["pinnedRoutes"] = Updated
		Result["routeContext"] = route_summary(Entries,{**View.raw,**Entries})
	if(Questions):
		Result["questions"] = sorted(Questions)
	if(LocalOnly):
		Result["localReferences"] = [dict(path=N,target=T) for N,T in sorted(LocalOnly)]
	if(Missing):
		Result["missingReferences"] = [dict(path=N,target=T) for N,T in sorted(Missing)]
	Result["token"] = token(dict(operation=Operation,destination=str(View.root),summary=Result,records=Entries,pages=View.intake_pages),Writes)
	return Result
