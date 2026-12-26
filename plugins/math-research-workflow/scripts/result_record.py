"""Versioned reading records. A binding detects drift; it never issues a review."""
import argparse
import json
from pathlib import Path
import re

import research_state as state
import project_modules as modules

LINKS = {"question":("所属问题","相关工作"),"related":("相关结果","相关结果"),
	"generalizes":("推广自","推广到"),"corrects":("修订","后续修订"),
	"refutes":("反例针对","反例"),"part":("局部依据","用于其中一步"),
	"specializes":("特例所属","特例"),"source":("来源","引用此来源")}
LABELS = dict(strict="严格核验",external="依赖外部假设",partial="部分核验",
	pending="待复核",none="未形式化",stale="需重核",withdrawn="已撤回")
TECHNICAL = {"build","lean","axioms","review","readback"}
REVIEW_SOURCES = {"review/definitions.txt":"盲读定义","review/references.md":"对照原文"}


def first_calls(Bodies, Goal, Known):
	"""Cross local lemmas, stopping at each first separately registered result."""
	Found = {}
	Seen,Todo = set(),[Goal]
	while(Todo):
		Name = Todo.pop()
		if(Name in Seen):
			continue
		Seen.add(Name)
		for Child in Bodies.get(Name,()):
			if(Child in Known):
				Found.setdefault(Child,set()).add(Name)
			else:
				Todo.append(Child)
	return Found


def target_name(Name):
	return bool(re.fullmatch(r"(?:[^/]+[-_.])?targets?(?:[-_.][^/]+)?\.json",Name.rsplit("/",1)[-1],re.I))


def target_lists(Row):
	return [F["path"] for F in Row["files"] if F["role"]=="build" and target_name(F["path"])]


def unlisted_targets(Rows, Tree):
	"""Check only siblings of a registered target list. A bound note is explicitly out of scope."""
	Parents = {N.rpartition("/")[0] for R in Rows for N in target_lists(R)}
	Known = {F["path"] for R in Rows for F in R["files"] if F["role"] in ("build","note") and F.get("sha256")}
	return {N for N in Tree if N.rpartition("/")[0] in Parents and N not in Known and target_name(N)}


def evidence_needs(Row):
	"""Deliver the evidence for siblings without claiming their calls in the main theorem."""
	return [*Row.get("needs",[]),*Row.get("paper_needs",{})]


def paper_needs(Packet, Key):
	if(Packet.get("review_index")!=3 or Key!=Packet["catalog_goal"]):
		return {}
	Main = Packet["roots"][Key]["premises"]
	Extra = {}
	for Fact in Packet["roots"].values():
		for Parent,Link in Fact["premises"].items():
			if(Parent not in Main):
				check(Extra.setdefault(Parent,Link["version"])==Link["version"])
	return Extra


def attach_paper_needs(Row, Packet):
	Extra = paper_needs(Packet,Row["formal"]["root"])
	if(Extra):
		check(Row.setdefault("paper_needs",Extra)==Extra)
	else:
		check("paper_needs" not in Row)


def signature(Row):
	"""Content, proof anchors and precise formal scope; not titles or reading links."""
	Payload = {K:Row.get(K,"") for K in ("id","kind","text","gap","formal")}
	Payload["needs"] = Row.get("needs",[])
	if(isinstance(Row.get("binding"),dict) and Row["binding"].get("version")==2):
		Payload["binding_version"] = 2
	for Field in ("author_ids","interface","paper_needs"):
		if(Field in Row):
			Payload[Field] = Row[Field]
	Payload["files"] = [[F.get(K,"") for K in ("path","role","locator","sha256")] for F in Row.get("files",[])]
	return state.digest(json.dumps(Payload,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())


def bind(Row, Index):
	if("binding" in Row):
		raise ValueError("已有版本, 请追加新条目并用 corrects 指向原条目")
	if(not Row.get("text","").strip() or not Row.get("title","").strip()):
		raise ValueError("缺标题或陈述")
	if("interface" in Row):
		from claim_changes import interface
		interface(Row)
	Parents = Row.get("needs",[])
	if(any(P not in Index or P==Row["id"] for P in Parents)):
		raise ValueError("无效的直接前提")
	Seen = set()
	Queue = evidence_needs(Row)
	while(Queue):
		P = Queue.pop()
		if(P in Seen):
			continue
		Node = Index.get(P,{})
		if(not Node.get("binding") or not Node.get("files") or any(not F.get("sha256") for F in Node["files"])):
			raise ValueError("先绑定证明前提的原件: "+P)
		Seen.add(P)
		Queue.extend(evidence_needs(Node))
	Row["binding"] = dict(version=2,parents={P:signature(Index[P]) for P in Parents})
	Row["binding"]["content"] = signature(Row)


def drift(Row, Index):
	Seal = Row.get("binding")
	if(Seal is None):
		return bool(Row.get("formal"))
	Parents = Row.get("needs",[])
	if(any(K not in Index or signature(Index[K])!=Pinned for K,Pinned in Row.get("paper_needs",{}).items())):
		return True
	return not (isinstance(Seal,dict) and Seal.get("version") in (1,2) and Seal.get("content")==signature(Row)
		and Seal.get("parents")=={K:signature(Index[K]) for K in Parents if K in Index}
		and all(K in Index for K in Parents))


def check(Test):
	if(not Test):
		raise ValueError("证据与登记范围不符")


def review_sources(Packet):
	"""Only the two public slots in a sealed submission, never paths from a local plan."""
	check(isinstance(Packet,dict))
	Names = Packet.get("review_sources",[])
	check(isinstance(Names,list) and len(Names)<=2)
	Seen = set()
	for Name in Names:
		check(isinstance(Name,str))
		Slot = Name.removeprefix("evidence/")
		check(Slot in REVIEW_SOURCES and Slot not in Seen)
		Seen.add(Slot)
		Digest = Packet["files"][Name]
		state.require_hash(Digest)
		yield Name,REVIEW_SOURCES[Slot],Digest


def attach_review_sources(Root, Row):
	"""Bind the published excerpts next to LEAN.json, or their exact registered copies."""
	from reading_materials import local
	if(not Row.get("formal")):
		return
	Files = Row["files"]
	for Build in [F for F in Files if F["role"]=="build" and Path(F["path"]).name=="LEAN.json"]:
		Packet = json.loads(local(Root,Build["path"]).read_bytes(),object_pairs_hook=modules.unique)
		attach_paper_needs(Row,Packet)
		Folder = Path(Build["path"]).parent
		for Name,Title,Digest in review_sources(Packet):
			if(any(F["role"]=="source" and F["sha256"]==Digest for F in Files)):
				continue
			for Base in (Folder,Folder/"material"):
				Rel = (Base/Name).as_posix()
				Item = local(Root,Rel)
				if(Item.is_file() and 0<Item.stat().st_size<=8_000_000 and state.file_hash(Item)==Digest):
					Files.append(dict(path=Rel,role="source",locator=Title,sha256=Digest))
					break
			else:
				raise ValueError("缺少本版"+Title+". 请把封装中的 material/"+Name+" 与 LEAN.json 一同交付.")


def report_file(Files, Role, Token):
	[Evidence] = [F for F in Files if F["role"]==Role and Path(F["path"]).parent.name.startswith(Token+"-")]
	return Evidence


def check_quantifiers(Declarations, Reports):
	"""One sealed manuscript can cover multiple roots. Check both reports for all marked types."""
	Checks = [C for C in Reports["review"]["claim_results"] if C["id"].startswith("scope:")]
	Marked = {"scope:"+D["declaration"] for D in Declarations if "quantifiers" in D}
	check(len(Checks)==len(Marked) and {C["id"] for C in Checks}==Marked)
	check(all(C["verdict"]=="APPROVED" and isinstance(C.get("reason"),str) and C["reason"].strip() for C in Checks))
	Readings = Reports["readback"]["claim_results"]
	for I,D in enumerate(Declarations,1):
		if("quantifiers" not in D):
			continue
		[Vote] = [V for V in Readings if V["id"]==str(I)]
		Marks = D["quantifiers"]
		check(type(Marks["total"]) is int and 1<=Marks["total"]<=384)
		check(Vote["verdict"]=="APPROVED" and Vote["scope_roles"]=={K:Marks[K] for K in ("exists","premises")})
		Ids = {"Q"+str(J+1) for J in range(Marks["total"])}
		for K in ("exists","premises"):
			check(isinstance(Marks[K],list) and len(Marks[K])==len(set(Marks[K])) and set(Marks[K])<=Ids)


def check_proof_index(Packet, Review):
	"""For indexed receipts match the frozen machine sheet, including each empty set."""
	if("review_index" not in Packet):
		check(not any("source_inputs" in F for F in Packet["roots"].values()))
		return
	check(Packet["review_index"]==3)
	Fields = ("roots","citations","status","review_sources","catalog_goal","review_index")
	Sheet = {K:Packet[K] for K in Fields if K in Packet}
	# lean_submission publishes the canonical coverage snapshot under this content-addressed name.
	Raw = (json.dumps(Sheet,ensure_ascii=False,sort_keys=True,indent="\t",allow_nan=False)+"\n").encode("utf8")
	check(".lean-verify/checks/"+state.digest(Raw)[:24]+".json" in Review["checked_paths"])
	Votes = {C["id"] for C in Review["claim_results"] if C["verdict"]=="APPROVED"}
	for Key,Fact in Packet["roots"].items():
		Parents,Inputs = Fact["premises"],Fact["source_inputs"]
		check(isinstance(Parents,dict) and isinstance(Inputs,dict) and Inputs.get(Fact["file"])==Fact["source_sha256"])
		check("fact:"+Key in Votes and ("premises:"+Key in Votes)==bool(Parents))
		for Digest in Inputs.values():
			state.require_hash(Digest)
		for Link in Parents.values():
			Chain = Link["proof_use"]
			check(isinstance(Chain,list) and len(Chain)>1 and Chain[0]==Fact["declaration"]
				and Chain[-1]==Link["declaration"] and Inputs[Link["source"]]==Link["source_sha256"])


def receipt(Row, Read):
	"""Check an already sealed lean-submission/v1 packet, not a local build log."""
	Spec = Row["formal"]
	Files = Row["files"]
	check(any(F["role"]=="proof" for F in Files) and Row["text"].strip())
	check(all(F["state"]=="same" for F in Files))
	[Build] = [F for F in Files if F["role"]=="build" and F["path"].endswith("LEAN.json")]
	Packet = Read(Build)
	for _,_,Digest in review_sources(Packet):
		check(any(F["role"]=="source" and F["sha256"]==Digest for F in Files))
	Key, Name = Spec["root"], Spec["declaration"]
	Root = Packet["roots"][Key]
	External = Root["external_axioms"]
	if("premises" in Root):
		# Bind the versions reviewed with this proof, not whichever parents are present at registration.
		Expected = Row["binding"]["parents"]
		if(Packet.get("review_index")!=3):
			Expected = {K:V for K,V in Expected.items() if K not in Packet["roots"]}
		check({K:V["version"] for K,V in Root["premises"].items()}==Expected)
		for Item in Root["premises"].values():
			for Field in ("source_sha256","receipt_sha256","olean_sha256"):
				state.require_hash(Item[Field])
			check(Item["origin"] in ("same-build","sealed-build") and Item["declaration"].strip())
	Current = Row["binding"]["version"]==2
	if(Current and Spec["coverage"]=="full"):
		Proofs = Root["proof_files"]
		check(Root["statement"]==Row["text"] and Proofs)
		check(all(Packet["files"][P]==D for P,D in Proofs.items()))
		Locations = Root["proof_locators"]
		check(Proofs.keys()==Locations.keys() and all(L.strip() for L in Locations.values()))
		check(sorted((D,Locations[P]) for P,D in Proofs.items())==
			sorted((F["sha256"],F.get("locator","")) for F in Files if F["role"]=="proof"))
	check(Packet["schema"]=="lean-submission/v1" and Root["declaration"]==Name and Root["expected_type"].strip())
	check(Root["machine_verification_passed"] is True and Root["exact_root_passed"] is (not External))
	Used = {N for R in Packet["roots"].values() for N in R["external_axioms"]}
	check(Used==set(Packet.get("citations",{})))
	check(Packet["status"]==("LEAN_WITH_EXTERNAL_AXIOMS" if Used else "LEAN_STRICT"))
	[Decl] = [D for D in Packet["declarations"] if D["declaration"]==Name]
	check(Decl["kind"]=="theorem" and Decl["actual_type"].strip() and
		set(Decl["axioms"])-{"propext","Classical.choice","Quot.sound"}==set(External))
	for Field in ("semantic_sha256","environment_sha256"):
		state.require_hash(Root[Field])
		check(Root[Field]==Decl[Field])
	File = Root["file"]
	check(any(F["role"]=="lean" and F["sha256"]==Packet["files"][File]
		and Path(F["path"]).name==Path(File).name for F in Files))
	check(Packet["review"]!=Packet["readback"] and len(set(Packet["reviewers"]))==2)
	Reviewers,Reports = set(),{}
	for Role in ("readback","review"):
		Token = Packet[Role]
		state.require_hash(Token)
		Evidence = report_file(Files,Role,Token)
		Reports[Role] = Report = Read(Evidence)
		check(Report["packet_sha256"]==Token and Report["verdict"]=="APPROVED" and Report["claim_results"]
			and all(R["verdict"]=="APPROVED" for R in Report["claim_results"]))
		Reviewers.add(Path(Evidence["path"]).parent.name[65:])
		if(Role=="review"):
			ExpectedIds = {"fact:"+Key,"coverage",*("citation:"+A for A in External)}
			if(Root.get("premises")):
				ExpectedIds.add("premises:"+Key)
			check(ExpectedIds<={R["id"] for R in Report["claim_results"]})
		else:
			check(Report["readback"].strip())
	check_quantifiers(Packet["declarations"],Reports)
	check_proof_index(Packet,Reports["review"])
	check(paper_needs(Packet,Key)==Row.get("paper_needs",{}))
	Expected = {("ext-"+state.digest(A.casefold().encode("utf8")) if A.startswith("external:") else
		"task-"+state.digest(A.encode("utf8")) if A.startswith("/") else A) for A in Packet["reviewers"]}
	check(len(Expected)==2 and Reviewers==Expected)
	check(len({A.casefold().removeprefix("external:") for A in Packet["reviewers"]})==2)
	check(set(Spec.get("assumptions",{}))==set(External))
	for A in External:
		Cite = Packet["citations"][A]
		if(Current):
			check(any(F["role"]=="axioms" and F["sha256"]==Cite["confirmation_sha256"] for F in Files))
		check(Cite["declaration"]==A and Cite["citation"].strip() and Cite["locator"].strip()
			and Spec["assumptions"][A].strip() and any(F["role"]=="axioms" for F in Files))
	check(Spec["coverage"] in ("partial","full") and Spec["scope"].strip())
	return "partial" if Spec["coverage"]=="partial" else "external" if External else "strict"


def assess(Rows, Read):
	Index = {R["id"]:R for R in Rows}
	Bad = set()
	for Row in Rows:
		Files = Row["files"]
		Key = Row["id"]
		Code = "pending" if any(F["role"] in ("lean","build","readback") for F in Files) else "none"
		if(drift(Row,Index) or Row["kind"]=="withdrawn" or
			any(F["state"] in ("changed","empty","unavailable") for F in Files)):
			Bad.add(Key)
		elif(Row.get("formal")):
			try:
				Code = receipt(Row, Read)
			except (OSError,KeyError,ValueError,TypeError,AttributeError):
				Bad.add(Key)
		Row["check"] = dict(code=Code)
	for Row in Rows:
		Info = Row["check"]
		Invalid = Bad.intersection(Row["closure"]) or any(
			I.startswith(("循环依赖:","未找到依赖:")) for I in Row["issues"])
		if(Invalid):
			Info["code"] = "withdrawn" if Row["kind"]=="withdrawn" else "stale"
			Row["issues"].append(Row["id"]+" · 本项或前提的版本、复核依据不再匹配")
		elif(Row.get("formal")):
			Info.update(scope=Row["formal"]["scope"],assumptions=list(Row["formal"].get("assumptions",{}).values()))
		Info["label"] = LABELS[Info["code"]]
		Analytic = any(F["role"]=="review" and F["state"]=="same" and
			not re.match(r"^[0-9a-f]{64}-",Path(F["path"]).parent.name) for F in Row["files"])
		Info["analysis"] = "需重核" if Invalid else "有复审记录" if Analytic else "未独审"
		Row["context"] = []
	for Row in Rows:
		for Link in Row.get("links",[]):
			Other = Index[Link["id"]]
			Direct, Reverse = LINKS[Link["type"]]
			Row["context"].append(dict(label=Direct,id=Other["id"]))
			Other["context"].append(dict(label=Reverse,id=Row["id"]))
	if(any("route" in R for R in Rows)):
		import research_routes
		research_routes.context(Rows)


ROLES = {"proof":"证明", "source":"来源", "lean":"Lean 声明", "build":"编译回执",
	"review":"独立复核", "data":"实验", "note":"原文", "axioms":"外引说明", "readback":"类型盲读"}


def unit(Key, Title, Text="", Kind="note", **Extras):
	return dict(id=Key, title=Title, text=Text, kind=Kind, gap="", next="", needs=[], files=[]) | Extras


def artifact(Name, Role="note", State="unbound", Locator=""):
	return dict(path=Name, role=Role, state=State, locator=Locator)


def links(Refs, Keys, Key):
	if(not isinstance(Refs,list) or any(not isinstance(L,dict) or L.get("id") not in Keys
		or L["id"]==Key or L.get("type") not in LINKS for L in Refs)):
		raise ValueError("上下文关系不正确: "+Key)
	return Refs


def records(Data, CheckPath=None):
	if(Data.get("schema") != "mathdesk/claims-v1" or not isinstance(Data.get("claims"),list)):
		raise ValueError("未知清单格式, 请核对 state/claims.json")
	Out = []
	Keys = set()
	for Record in Data["claims"]:
		Key = Record["id"]
		if(not re.fullmatch(r"[\w.-]{1,72}", Key) or Key in Keys):
			raise ValueError("清单有重复或非法编号: "+str(Key))
		Keys.add(Key)
		Row = unit(Key, Record["title"])
		if(Record.get("purpose")):
			if(isinstance(Record["purpose"],str)):
				Row["purpose"] = Record["purpose"].strip()
		Row.update({K:Record[K] for K in ("text","gap","next","kind","needs") if K in Record})
		if(not all(isinstance(Row[K], str) for K in ("title","text","gap","next","kind"))
			or not isinstance(Row["needs"], list) or not all(isinstance(K, str) for K in Row["needs"])):
			raise ValueError("清单字段不正确: "+Key)
		for F in Record.get("files", []):
			Name = F["path"]
			Role = F["role"]
			Loc = F.get("locator","")
			if(Role not in ROLES or not isinstance(Loc,str)):
				raise ValueError("未知材料类型或位置: "+Key)
			if(CheckPath):
				CheckPath(Name)
			File = artifact(Name, Role, Locator=Loc)
			if("sha256" in F):
				state.require_hash(F["sha256"])
				File["sha256"] = F["sha256"]
			Row["files"].append(File)
		if("author_ids" in Record):
			check(isinstance(Record["author_ids"],list) and all(isinstance(V,str) and V.strip() for V in Record["author_ids"]))
		Row.update({K:Record[K] for K in ("formal","binding","links","aliasOf","author_ids") if K in Record})
		if("paper_needs" in Record):
			Extra = Record["paper_needs"]
			check(Row.get("formal") and isinstance(Extra,dict) and Extra and not set(Extra).intersection(Row["needs"]))
			for Digest in Extra.values():
				state.require_hash(Digest)
			Row["paper_needs"] = Extra
		if(Row["kind"]!="withdrawn" and ("route" in Record or "proposed_route" in Record)):
			# Older readers require route to belong to a theorem. A proposal stays an open note.
			Field = "proposed_route" if Row["kind"]=="open" else "route"
			if(Field not in Record or ("route" in Record and "proposed_route" in Record)):
				raise ValueError(Key+" · open 用 proposed_route, 条件命题用 route, 仅写一处")
			Row["route"] = Record[Field]
		if("contribution" in Record and Row["kind"]!="withdrawn"):
			check(Row["kind"]=="open" and "proposed_route" in Record)
			Row["contribution"] = Record["contribution"]
		if("assembly" in Record and Row["kind"]!="withdrawn"):
			import proof_assembly
			Row["assembly"] = proof_assembly.contract(Record,Record["assembly"])
		if("interface" in Record):
			from claim_changes import interface
			Row["interface"] = interface(Record)
		Out.append(Row)
	for Row in Out:
		links(Row.get("links",[]),Keys,Row["id"])
	if(any("route" in R or R["kind"]=="counterexample" for R in Out)):
		import research_routes
		research_routes.bind(Out)
		if(any(R["kind"]=="open" and "route" in R for R in Out)):
			import route_credit
			route_credit.annotate(Out)
			Suggestions = {N["id"] for N in Out if "proposal" in N}
			for R in Out:
				if(Suggestions.intersection(R["needs"])):
					raise ValueError("路线提案不能作为证明前提，请用 source 登记思路来源")
	return Out


def resolve(Root, Rows, Checked):
	import review_evidence
	Lookup = {R["id"]:R for R in Rows}
	# Retain the checked bytes only for this snapshot, shared by receipt and appendix.
	Bound = {}
	for Row in Rows:
		for F in Row["files"]:
			try:
				Item = Checked(Root, F["path"])
				if(not Item.is_file() or Item.stat().st_size>8_000_000):
					F["state"] = "unavailable"
				elif(not Item.stat().st_size):
					F["state"] = "empty"
				elif("sha256" in F):
					if(F["path"] not in Bound):
						Body = state.read_optional(Item)
						if(Body is None):
							raise ValueError("原件已不存在")
						Bound[F["path"]] = state.digest(Body),Body
					F["state"] = "same" if Bound[F["path"]][0]==F["sha256"] else "changed"
			except (OSError, ValueError):
				F["state"] = "unavailable"
	for Row in Rows:
		Row["issues"] = []
		Row["closure"] = []
		Active = set()
		def visit(Key):
			if(Key in Active):
				Row["issues"].append("循环依赖: "+Key)
				return
			if(Key in Row["closure"]):
				return
			Node = Lookup.get(Key)
			if(not Node):
				Row["issues"].append("未找到依赖: "+Key)
				return
			Row["closure"].append(Key)
			Active.add(Key)
			if(Node["kind"] == "withdrawn"):
				Row["issues"].append(Key+" 已撤回, 暂停引用")
			if(not Node["files"] and (Key!=Row["id"] or not Node.get("proposal") and Node["kind"]!="question")):
				Row["issues"].append(Key+" 未登记原件")
			if(Node["gap"]):
				Row["issues"].append(Key+" · "+Node["gap"])
			for F in Node["files"]:
				State = F["state"]
				if(State in ("empty","changed","unavailable")):
					Row["issues"].append(Key+" · "+F["path"]+{"changed":" 已变化","empty":" 为空","unavailable":" 缺失或不可读"}[State])
			for Parent in evidence_needs(Node):
				visit(Parent)
			Active.remove(Key)
		visit(Row["id"])
	def checked_bytes(File):
		Digest,Body = Bound[File["path"]]
		if(Digest!=File["sha256"]):
			raise ValueError("复核记录已变更")
		return Body
	assess(Rows,lambda F:json.loads(checked_bytes(F)))
	review_evidence.annotate(Root,Rows,checked_bytes)


def checked_rows(Root, Data, Key):
	"""Only check originals in the selected dependency cone. No saved badges."""
	from reading_materials import local
	Rows = records(Data)
	Index = {R["id"]:R for R in Rows}
	if(Key!="*"):
		Queue = Key[:] if isinstance(Key,list) else [Key]
		for K in Queue:
			if(K not in Index):
				raise ValueError("unknown claim: "+K)
		Chosen = set()
		while(Queue):
			K = Queue.pop()
			if(K in Index and K not in Chosen):
				Chosen.add(K)
				Queue.extend(evidence_needs(Index[K]))
		Rows = [R for R in Rows if R["id"] in Chosen]
		for R in Rows:
			R.pop("links",None)  # Reading links are not proof dependencies.
	resolve(Root,Rows,local)
	return Rows


def evidence(Root, Data, Key):
	from review_evidence import DELIVERABLE
	Rows = checked_rows(Root,Data,Key)
	return {R["id"]:dict(R["check"],issues=R["issues"]) for R in Rows
		if (Key==R["id"] or (Key=="*" and R["kind"] in DELIVERABLE and not R.get("aliasOf")))}


def review_input(Root, Row):
	"""Give a fresh reader exact originals, never pre-fill an opinion."""
	from reading_materials import local
	from review_evidence import cited_sources
	import research_notes
	Proofs = {}
	Inputs = []
	for F in Row["files"]:
		if(F["role"] not in ("proof","source")):
			continue
		Item = local(Root,F["path"])
		check(Item.is_file() and 0<Item.stat().st_size<=8_000_000)
		Digest = state.file_hash(Item)
		check(F.get("sha256",Digest)==Digest)
		Inputs.append(dict(role=F["role"],path=F["path"],locator=F.get("locator",""),sha256=Digest))
		if(F["role"]=="proof"):
			Proofs[F["path"]] = Digest
	check(Proofs and Row["text"].strip())
	return dict(schema="mathdesk/natural-review-v1",claim=Row["id"],statement=Row["text"],
		proofs=Proofs,inputs=Inputs,references=cited_sources(research_notes.load(Root)[1]["sources"],Row["id"]))


def catalog(Root, Legacy=None, Files=None):
	"""Join in memory; callers writing a row must keep its original owner."""
	from reading_materials import local
	if(Legacy is None):
		P = local(Root,"state/claims.json")
		if(P.is_file()):
			check(P.stat().st_size<=1_000_000)
			Legacy = json.loads(P.read_bytes(),object_pairs_hook=modules.unique)
		else:
			Legacy = dict(schema="mathdesk/claims-v1",claims=[])
	if(not isinstance(Legacy,dict) or Legacy.get("schema")!="mathdesk/claims-v1" or not isinstance(Legacy.get("claims"),list)):
		raise ValueError("invalid state/claims.json")
	Parts = modules.unpack(modules.files(Root) if Files is None else Files)
	return dict(Legacy,claims=modules.claims(Legacy["claims"],Parts))


def main():
	from reading_materials import local
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("project",type=Path)
	Mode = Parser.add_mutually_exclusive_group(required=True)
	Mode.add_argument("--bind",metavar="NEW_ID")
	Mode.add_argument("--evidence",metavar="ID",help="read current tier and appendix; * for all visible results")
	Mode.add_argument("--review-input",metavar="ID",help="prepare the statement and original anchors for a fresh reader")
	Args = Parser.parse_args()
	Root = Args.project.resolve(strict=True)
	Target = local(Root,"state/claims.json")
	if(Args.bind is None):
		Data = catalog(Root)
		if(Args.review_input is not None):
			Row = {R["id"]:R for R in records(Data)}[Args.review_input]
			Result = review_input(Root,Row)
		else:
			Result = evidence(Root,Data,Args.evidence)
		print(json.dumps(Result,ensure_ascii=False,indent=2))
		return
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		Files = modules.files(Root)
		Name = modules.RESULTS+Args.bind+"/claim.json"
		Modular = Name in Files and bool(modules.CLAIM.fullmatch(Name))
		Old = state.read_optional(Target)
		Legacy = json.loads(Old,object_pairs_hook=modules.unique) if Old else dict(schema="mathdesk/claims-v1",claims=[])
		Data = catalog(Root,Legacy,Files)
		if(Modular):
			Target,Old = local(Root,Name),Files[Name]
		elif(not any(R["id"]==Args.bind for R in Legacy["claims"])):
			raise ValueError("no editable claim: "+Args.bind)
		Index = {R["id"]:R for R in Data["claims"]}
		check(Data["schema"]=="mathdesk/claims-v1" and len(Index)==len(Data["claims"]))
		Row = Index[Args.bind]
		# A draft may carry the reading list once. Never sign it or export it.
		Materials = [] if Modular else Row.pop("materials",[])
		if(Modular):
			import reading_materials
			Draft = json.loads(Old)
			Row["files"] = Draft["files"]
			reading_materials.manifest_rows(Root,"state/materials.json",8_000_000,reading_materials.SCHEMA,"items")
			for Item in Draft.get("materials",[]):
				reading_materials.check_file(Root,Item["path"])
		check(Row["files"] and all(L["type"] in LINKS and L["id"] in Index and L["id"]!=Args.bind for L in Row.get("links",[])))
		for F in Row["files"]:
			Item = local(Root,F["path"])
			check(Item.is_file() and 0<Item.stat().st_size<=8_000_000)
			Value = state.file_hash(Item)
			check(F.setdefault("sha256",Value)==Value)
		attach_review_sources(Root,Row)
		bind(Row,Index)
		Body = state.json_bytes(dict(Draft,**Row) if Modular else Legacy)
		check(len(Body)<=1_000_000)
		if(Materials!=[]):
			records(Data)
			import reading_materials
			reading_materials.merge(Root,Materials,Args.bind)
		Info = evidence(Root,Data,Args.bind)[Args.bind]
		state.atomic_write(Target,Body,Old)
	print("Bound draft: "+Args.bind)
	if(any(R.get("assembly") for R in Index.values())):
		import proof_assembly
		for Status in proof_assembly.hints(Root,Index,Args.bind,Generate=True):
			print("组装: "+json.dumps(Status,ensure_ascii=False))
	if("tier" in Info):
		A = Info["appendix"]
		print(Info["tierLabel"]+" · Lean: "+Info["label"]+" · 独立核验报告 "+str(len(A["reports"]))+" · 文字复核 "+str(len(A["reviews"]))+
			" · 引文 "+str(len(A["sources"]))+" · 额外公理 "+(str(len(A["axioms"])) if A["runs"] else "未取得清单"))
		for Item in A["missing"]+Info["issues"]:
			print("需核对: "+Item)


if __name__=="__main__":
	try:
		main()
	except (OSError,ValueError,KeyError,TypeError) as Error:
		raise SystemExit(str(Error))
