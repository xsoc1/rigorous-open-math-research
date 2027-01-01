"""Versioned reading records. A binding detects drift; it never issues a review."""
import argparse
import json
from pathlib import Path
import re

import research_state as state
import project_modules as modules
import verification_note

LINKS = {"question":("所属问题","相关工作"),"related":("相关结果","相关结果"),
	"generalizes":("推广自","推广到"),"corrects":("修订","后续修订"),
	"refutes":("反例针对","反例"),"part":("局部依据","用于其中一步"),
	"specializes":("特例所属","特例"),"source":("来源","引用此来源")}
LABELS = dict(strict="严格核验",external="依赖外部假设",partial="部分核验",
	pending="待复核",none="未形式化",reported="作者登记",stale="材料或版本不匹配",withdrawn="已撤回")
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


# Claim fields only: a handoff note can legitimately use a top-level refutes.
RELATION_HINTS = {
	"dependencies": 'dependencies → needs，直接前提写作 "needs": ["ID"]',
	"refutes": 'refutes → links，反例写作 "links": [{"type":"refutes","id":"ID"}]'
}


def relation_issue(Row):
	Hints = [Hint for Field,Hint in RELATION_HINTS.items() if Row.get(Field)]
	return Row["id"]+" · 请核对命题字段："+"；".join(Hints) if Hints else ""


def require_relations(Row):
	Issue = relation_issue(Row)
	if(Issue):
		raise ValueError(Issue)


def relation_sources(Index):
	"""Only proof edges propagate an unresolved declaration. Corrections may still point to it."""
	Bad = {K:K for K,R in Index.items() if relation_issue(R)}
	if(not Bad):
		return Bad
	Users = {}
	for K,Row in Index.items():
		for Parent in evidence_needs(Row):
			Users.setdefault(Parent,[]).append(K)
	Queue = sorted(Bad)
	for Key in Queue:
		for Child in Users.get(Key,[]):
			if(Child not in Bad):
				Bad[Child] = Bad[Key]
				Queue.append(Child)
	return Bad


def bind(Row, Index, Root=None):
	require_relations(Row)
	if("binding" in Row):
		raise ValueError("已有版本, 请追加新条目并用 corrects 指向原条目")
	if(not Row.get("text","").strip() or not Row.get("title","").strip()):
		raise ValueError("缺标题或陈述")
	if("interface" in Row):
		from claim_changes import interface
		interface(Row)
	Parents = Row.get("needs",[])
	All = evidence_needs(Row)
	if(len(All)!=len(set(All))):
		raise ValueError(Row["id"]+" · needs：请勿重复登记同一个前提")
	if(any(P not in Index or P==Row["id"] for P in Parents)):
		raise ValueError("无效的直接前提")
	Seen = set()
	Queue = evidence_needs(Row)
	while(Queue):
		P = Queue.pop()
		if(P in Seen):
			continue
		Node = Index.get(P,{})
		require_relations(Node)
		if(Node.get("kind") in ("question","open","withdrawn","note")):
			raise ValueError("待证问题或阅读材料不能作证明前提："+P)
		if(not Node.get("binding") or not Node.get("files") or any(not F.get("sha256") for F in Node["files"])):
			raise ValueError("先绑定证明前提的原件: "+P)
		Seen.add(P)
		Queue.extend(evidence_needs(Node))
	if("route" in Row or any(L["type"]=="question" for L in Row.get("links",[]))):
		import research_routes
		research_routes.freeze(Root,Row,Index)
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
		Parents,Inputs = Fact["premises"],module_inputs(Fact)
		check(isinstance(Parents,dict) and Inputs.get(source_name(Fact["file"]))==Fact["source_sha256"])
		check("fact:"+Key in Votes and ("premises:"+Key in Votes)==bool(Parents))
		for Digest in Inputs.values():
			state.require_hash(Digest)
		for Link in Parents.values():
			Chain = Link["proof_use"]
			check(isinstance(Chain,list) and len(Chain)>1 and Chain[0]==Fact["declaration"]
				and Chain[-1]==Link["declaration"] and Inputs[source_name(Link["source"])]==Link["source_sha256"])


def receipt(Row, Read):
	"""Check an already sealed lean-submission/v1 packet, not a local build log."""
	check(all(F["state"]=="same" for F in Row["files"]))
	return recorded_scope(Row,Read)[0]


def recorded_scope(Row, Read):
	"""Read what the two reviewers saw. Source availability is checked separately."""
	Spec = Row["formal"]
	Files = Row["files"]
	check(any(F["role"]=="proof" for F in Files) and Row["text"].strip())
	check(all(F.get("sha256") and (F["state"]=="same" or F["role"]=="lean") for F in Files))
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
	if(not Current and "statement" in Root and Spec["coverage"]=="full"):
		check(Root["statement"]==Row["text"])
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
	File = source_name(Root["file"])
	Original = source_files(Packet,Row)[File]
	check(any(F["role"]=="lean" and F["sha256"]==Original and Path(F["path"]).name==Path(File).name for F in Files))
	check(Packet["review"]!=Packet["readback"] and len(set(Packet["reviewers"]))==2)
	if(Current and Row.get("author_ids")):
		from review_evidence import independent
		check(all(independent(Row,Reviewer) for Reviewer in Packet["reviewers"]))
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
	if(Packet.get("review_index")==3):
		# Short statements have no quantifier marks but still require their own vote.
		Blind = {V["id"] for V in Reports["readback"]["claim_results"]}
		check(all(str(N) in Blind for N in range(1,len(Packet["declarations"])+1)))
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
	Code = "partial" if Spec["coverage"]=="partial" else "external" if External else "strict"
	return Code,Packet


def source_name(Name):
	"""Normalize v3 module paths only after checking the original review sheet."""
	check(isinstance(Name,str) and Name.endswith(".lean"))
	Name = Name.replace("\\","/")
	check(all(S not in ("",".","..") and ":" not in S and "\0" not in S for S in Name.split("/")))
	return Name


def source_files(Packet, Row=None):
	Files = portable_inputs({N:D for N,D in Packet["files"].items() if N.endswith(".lean")})
	# Older central catalogues stage a project-relative path while Lean names
	# it relative to the declared source root. Require both exact bindings.
	if(Row is not None and Packet.get("review_index")==3):
		Bound = {F["path"]:F["sha256"] for F in Row["files"] if F["role"]=="lean"}
		# A registration can relocate Old/src/M.lean to New/src/M.lean.
		# The bound receipt (shared by its parts) identifies New, not a basename.
		Goal = Packet["catalog_goal"]
		Prefix = modules.RESULTS+Goal+"/"
		Owners = {F["path"][:-len("verification/LEAN.json")] for F in Row["files"] if F["role"]=="build"
			and F["path"].startswith(modules.RESULTS) and F["path"].endswith("/verification/LEAN.json")}
		check(len(Owners)<=1)
		Owner = next(iter(Owners),Prefix)
		def staged(Pathname):
			if(Pathname.startswith(Owner)):
				return Prefix+Pathname[len(Owner):]
			return Pathname
		for Fact in Packet["roots"].values():
			Name = source_name(Fact["file"])
			if(Name not in Files):
				Matches = [N for N,D in Bound.items() if Files.get(staged(N))==D==Fact["source_sha256"]
					and ("/"+N).endswith("/"+Name)]
				check(len(Matches)<=1)
				if(Matches):
					Files[Name] = Bound[Matches[0]]
	return Files


def module_inputs(Fact):
	return portable_inputs(Fact["source_inputs"])


def portable_inputs(Inputs):
	Files = {source_name(N):D for N,D in Inputs.items()}
	check(len(Files)==len(Inputs) and len({N.casefold() for N in Files})==len(Files))
	return Files


def inherited_sources(Packet, Index, Name, Digest):
	"""Only the bound premise graph may supply a cross-paper helper module."""
	Todo = [(K,L["version"]) for F in Packet["roots"].values() for K,L in F.get("premises",{}).items()]
	Paths,Seen = set(),set()
	while(Todo):
		Key,Version = Todo.pop()
		if((Key,Version) in Seen or Key not in Index):
			continue
		Seen.add((Key,Version))
		Parent = Index[Key]
		if(signature(Parent)!=Version):
			continue
		Paths.update(F["path"] for F in Parent["files"] if F["role"]=="lean"
			and F.get("sha256")==Digest and ("/"+F["path"]).endswith("/"+Name))
		Todo.extend(Parent.get("binding",{}).get("parents",{}).items())
		Todo.extend(Parent.get("paper_needs",{}).items())
	return Paths


def load_source_sheet(F, Read):
	Raw = Read(F["path"])
	check(Raw and state.digest(Raw)==F["sha256"])
	return json.loads(Raw)


def source_locations(Row, Packet, Index, *, Selected=False, Sheet=None, Trail=(), Legacy=None):
	"""Resolve only the paper's own modules and frozen, versioned premise anchors."""
	Key = Row["formal"]["root"]
	Fact = Packet["roots"][Key]
	Whole = Key==Packet["catalog_goal"] and not Selected
	Items = list(Packet["roots"].values()) if Whole else [Fact]
	Inputs,Owners = {},{}
	for Item in Items:
		for Name,Digest in module_inputs(Item).items():
			check(Inputs.setdefault(Name,Digest)==Digest)
	Local = source_files(Packet,Row)
	# A prebuilt module was not recompiled here. Recover its own proof root's
	# source inputs, not the rest of its manuscript. For a local build the
	# consuming run already fixes the input set; only resolve provenance.
	Parents = {K:L for Item in Items for K,L in Item.get("premises",{}).items()}
	for K,Link in Parents.items():
		Prebuilt = Link.get("origin")=="sealed-build"
		if(not Sheet or (not Prebuilt and not Inputs.keys()-Local.keys())):
			continue
		check(K not in Trail)
		Parent = Index[K]
		check(signature(Parent)==Link["version"])
		[Seal] = [F for F in Parent["files"] if F["role"]=="build" and F["path"].endswith("LEAN.json")]
		check(Seal["sha256"]==Link["receipt_sha256"])
		Previous = Sheet(Seal)
		if(Previous.get("review_index")==3):
			Imports = source_locations(Parent,Previous,Index,Selected=True,Sheet=Sheet,Trail=(*Trail,K),Legacy=Legacy)
		elif(Prebuilt and Legacy):
			Imports = Legacy(Parent,Previous,Link)
		else:
			continue
		for Name,Pathname,Digest in Imports:
			if(Prebuilt):
				check(Inputs.setdefault(Name,Digest)==Digest)
			if(Name not in Local and Inputs.get(Name)==Digest):
				Owners.setdefault(Name,set()).add(Pathname)
	check(len({N.casefold() for N in Inputs})==len(Inputs))
	Entry = source_name(Fact["file"])
	Roots = {F["path"][:-len(Entry)] for F in Row["files"]
		if F["role"]=="lean" and F["sha256"]==Inputs[Entry] and ("/"+F["path"]).endswith("/"+Entry)}
	check(len(Roots)==1)
	Base = Roots.pop()
	for Name,Digest in sorted(Inputs.items()):
		Pathname = Base+Name
		if(Name in Local):
			check(Local[Name]==Digest)
		else:
			# A module used by a sibling can be an actual build input without
			# being a direct proof premise of this statement.
			Anchors = Owners.get(Name,set())
			for Item in Packet["roots"].values():
				for K,Link in Item.get("premises",{}).items():
					if(source_name(Link["source"])!=Name):
						continue
					Parent = Index[K]
					check(Link["source_sha256"]==Digest and signature(Parent)==Link["version"])
					Found = {A["path"] for A in Link["anchors"] if A["role"]=="lean"
						and A["sha256"]==Digest and ("/"+A["path"]).endswith("/"+Name)}
					check(len(Found)==1 and any(F["path"] in Found and F["role"]=="lean"
						and F["sha256"]==Digest for F in Parent["files"]))
					Anchors.update(Found)
			if(not Anchors):
				Anchors = inherited_sources(Packet,Index,Name,Digest)
			check(len(Anchors)<=1)
			if(Anchors):
				Pathname = Anchors.pop()
		yield Name,Pathname,Digest


def pinned_files(Index, Keys, Read):
	"""Return the additional originals needed to stage a partial, commit-pinned view."""
	Files = {}
	for Key in Keys:
		Row = Index[Key]
		if(not Row.get("formal")):
			continue
		for F in Row["files"]:
			if(F["role"]!="build" or not F["path"].endswith("LEAN.json")):
				continue
			Packet = load_source_sheet(F,Read)
			if(Packet.get("review_index")==3):
				for _,Name,Digest in source_locations(Row,Packet,Index,Sheet=lambda S:load_source_sheet(S,Read)):
					check(Files.setdefault(Name,Digest)==Digest)
	return Files


def source_chains(Facts, Current, Problems, Bound):
	"""Explain a missing input from unchanged local import headers, never infer a grade."""
	from flow_materials import lean_imports, relative_module
	Queue = list(dict.fromkeys(source_name(F["file"]) for F in Facts))
	Previous = dict.fromkeys(Queue)
	Needed = {P["file"] for P in Problems}
	for Name in Queue:
		if(Name not in Current):
			continue
		try:
			Body = Bound[Current[Name]][1].decode("utf-8-sig")
			Imports = [relative_module(I) for I in lean_imports(Body)]
		except ValueError:
			continue  # An unfamiliar header cannot support a displayed import edge.
		for Child in Imports:
			if(Child not in Previous and (Child in Current or Child in Needed)):
				Previous[Child] = Name
				Queue.append(Child)
	for Problem in Problems:
		Chain = [Problem["file"]]
		while(Parent:=Previous.get(Chain[-1])):
			Chain.append(Parent)
		if(len(Chain)>1):
			Problem["chain"] = Chain[::-1]


def checked_sources(Row, Packet, Registered, FileState, Bound=None, Sheet=None):
	Problems,Current = [],{}
	for Name,Pathname,Digest in source_locations(Row,Packet,Registered,Sheet=Sheet):
		Status = FileState(Pathname,Digest)
		if(Status=="same"):
			Current[Name] = Pathname
		else:
			Problems.append(dict(file=Name,path=Pathname,state=Status))
	if(Problems and Bound is not None):
		Key = Row["formal"]["root"]
		Facts = Packet["roots"].values() if Key==Packet["catalog_goal"] else [Packet["roots"][Key]]
		source_chains(Facts,Current,Problems,Bound)
	return dict(total=len(Current)+len(Problems),problems=Problems)


def assess(Rows, Read, Registered, FileState, Bound):
	Index = {R["id"]:R for R in Rows}
	Bad = set()
	for Row in Rows:
		Files = Row["files"]
		Key = Row["id"]
		Code = "pending" if any(F["role"] in ("lean","build","readback") for F in Files) else "none"
		Info = Row["check"] = dict(code=Code)
		if(any(F["state"] in ("changed","empty","unavailable") for F in Files)):
			Bad.add(Key)
		if(drift(Row,Index) or Row["kind"]=="withdrawn"):
			Bad.add(Key)
		elif(Row.get("formal")):
			try:
				Grade,Packet = recorded_scope(Row,Read)
				if(Packet.get("review_index")==3):
					Inputs = checked_sources(Row,Packet,Registered,FileState,Bound,Read)
					Info["localSources"] = Inputs
					if(Inputs["problems"]):
						Bad.add(Key)
						Inputs["recorded"] = Grade
						Paths = {P["path"] for P in Inputs["problems"]}
						Missing = {Key+" · "+N+" 缺失或不可读" for N in Paths}
						# Only a missing local source may be irrelevant to another, separately
						# approved root. Substitutions, missing proof text and holds are not.
						if(Grade in ("strict","external") and not Row.get("gap")
							and all(P["state"]=="missing" for P in Inputs["problems"])
							and all(F["state"]=="same" or F["path"] in Paths for F in Files)
							and set(Row["issues"])<=Missing):
							Inputs["missingOnly"] = True
						for P in Inputs["problems"]:
							Reason = " 已变化" if P["state"]=="changed" else " 缺失或不可读"
							Issue = Key+" · "+P["path"]+Reason
							if(Issue not in Row["issues"]):
								Row["issues"].append(Issue)
				if(all(F["state"]=="same" for F in Files)):
					Info["code"] = Grade
				else:
					Bad.add(Key)
			except (OSError,KeyError,ValueError,TypeError,AttributeError):
				Bad.add(Key)
	for Row in Rows:
		Info = Row["check"]
		Invalid = Bad.intersection(Row["closure"]) or any(
			I.startswith(("循环依赖:","未找到依赖:")) for I in Row["issues"])
		if(Invalid):
			Info["code"] = "withdrawn" if Row["kind"]=="withdrawn" else "stale"
			if(Bad.intersection(Row["closure"])-{Row["id"]}):
				Info.get("localSources",{}).pop("missingOnly",None)
			if(not Row["issues"]):
				Row["issues"].append(Row["id"]+" · 当前命题、直接前提或报告与登记的版本不同")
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


ROLES = {"proof":"证明", "source":"来源", "lean":"Lean 源码", "build":"编译回执",
	"review":"独立复核", "data":"实验", "note":"原文", "axioms":"外引说明", "readback":"类型盲读"}


def unit(Key, Title, Text="", Kind="note", **Extras):
	return dict(id=Key, title=Title, text=Text, kind=Kind, gap="", next="", needs=[], files=[]) | Extras


def artifact(Name, Role="note", State="unbound", Locator=""):
	return dict(path=Name, role=Role, state=State, locator=Locator)


def links(Refs, Keys, Key):
	if(not isinstance(Refs,list)):
		raise ValueError(Key+" · links 请使用列表")
	for I,Link in enumerate(Refs):
		Where = f"{Key} · links[{I}]"
		if(not isinstance(Link,dict)):
			raise ValueError(Where+" 请使用含 type 和 id 的对象")
		if(not isinstance(Link.get("type"),str) or Link["type"] not in LINKS):
			Hint = "，请将 rel 改为 type" if "rel" in Link else '，例如 {"type":"question","id":"Q1"}，可选 '+", ".join(LINKS)
			raise ValueError(Where+".type 缺失或无效"+Hint)
		if(not isinstance(Link.get("id"),str) or Link["id"] not in Keys or Link["id"]==Key):
			raise ValueError(Where+".id 请指向其他已登记条目")
	return Refs


def parse_record(Record, CheckPath=None):
	Key = Record["id"]
	if(not isinstance(Key,str) or not re.fullmatch(r"[\w.-]{1,72}", Key)):
		raise ValueError("清单有重复或非法编号: "+str(Key))
	Row = unit(Key, Record["title"])
	if(Record.get("purpose")):
		if(isinstance(Record["purpose"],str)):
			Row["purpose"] = Record["purpose"].strip()
	Row.update({K:Record[K] for K in ("text","gap","next","kind","needs") if K in Record})
	# Keep mistaken fields visible to delta checks, without inferring edges or changing signatures.
	Row.update({K:Record[K] for K in RELATION_HINTS if Record.get(K)})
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
	if("route_context" in Record and Row["kind"]!="withdrawn"):
		if("route" not in Row or not isinstance(Record["route_context"],dict)):
			raise ValueError(Key+" · 路线引用与条件登记不完整")
		Row["route_context"] = Record["route_context"]
	if("route_pages" in Record and Row["kind"]!="withdrawn"):
		Pages = Record["route_pages"]
		import research_routes
		if(not isinstance(Pages,dict) or not Pages or not Pages.keys()<=research_routes.page_references(Row).keys()):
			raise ValueError(Key+" · 请核对路线题面所指的问题")
		for Digest in Pages.values():
			state.require_hash(Digest)
		Row["route_pages"] = Pages
	if("route_local" in Record and Row["kind"]!="withdrawn"):
		check(Record["route_local"] is True and "route_pages" in Row)
		Row["route_local"] = True
	if("contribution" in Record and Row["kind"]!="withdrawn"):
		check(Row["kind"]=="open" and "proposed_route" in Record)
		Row["contribution"] = Record["contribution"]
	if("assembly" in Record and Row["kind"]!="withdrawn"):
		import proof_assembly
		Row["assembly"] = proof_assembly.contract(Record,Record["assembly"])
	if("interface" in Record):
		from claim_changes import interface
		Row["interface"] = interface(Record)
	return Row


def records(Data, CheckPath=None):
	if(Data.get("schema") != "mathdesk/claims-v1" or not isinstance(Data.get("claims"),list)):
		raise ValueError("未知清单格式, 请核对 state/claims.json")
	Out = []
	Keys = set()
	for Record in Data["claims"]:
		Row = parse_record(Record,CheckPath)
		if(Row["id"] in Keys):
			raise ValueError("清单有重复编号: "+Row["id"])
		Keys.add(Row["id"])
		Out.append(Row)
	for Row in Out:
		links(Row.get("links",[]),Keys,Row["id"])
	if(any("route" in R or R["kind"]=="counterexample" for R in Out)):
		import research_routes
		research_routes.bind(Out)
		Index = {R["id"]:R for R in Out}
		for Raw in Data["claims"]:
			if(Raw.get("borrowed") and (Issue:=research_routes.borrowed_issue(Raw,Index))):
				Index[Raw["id"]]["route_issue"] = Issue
		if(any(R["kind"]=="open" and "route" in R for R in Out)):
			import route_credit
			route_credit.annotate(Out)
			Suggestions = {N["id"] for N in Out if "proposal" in N}
			for R in Out:
				if(Suggestions.intersection(R["needs"])):
					raise ValueError("路线提案不能作为证明前提，请用 source 登记思路来源")
	return Out


def resolve(Root, Rows, Checked, Catalogue=None):
	import review_evidence
	Lookup = {R["id"]:R for R in Rows}
	# Retain the checked bytes only for this snapshot, shared by receipt and appendix.
	Bound = {}
	Registered = {R["id"]:R for R in Catalogue} if Catalogue is not None else Lookup
	import research_routes
	for Row in Rows:
		if(Issue:=research_routes.page_issue(Root,Row,Registered)):
			Row["route_issue"] = Issue
	def file_state(Name,Digest,Default="unbound"):
		try:
			if(Name not in Bound):
				Item = Checked(Root,Name)
				Size = Item.stat().st_size
				if(not Item.is_file() or Size>8_000_000):
					return "unavailable"
				if(not Size):
					return "empty"
				if(not Digest):
					return Default
				Body = state.read_optional(Item)
				if(not Body):
					return "unavailable"
				Bound[Name] = state.digest(Body),Body
			if(not Digest):
				return Default
			return "same" if Bound[Name][0]==Digest else "changed"
		except FileNotFoundError:
			return "missing" if Default is None else "unavailable"
		except (OSError,ValueError):
			return "unavailable"
	for Row in Rows:
		for F in Row["files"]:
			F["state"] = file_state(F["path"],F.get("sha256"),F["state"])
	def checked_bytes(File):
		Digest,Body = Bound[File["path"]]
		if(Digest!=File["sha256"]):
			raise ValueError("复核记录已变更")
		return Body
	MissingData = {}
	for Row in Rows:
		if(Row["kind"] in verification_note.DELIVERABLE and Row.get("binding")):
			if(Problems:=list(verification_note.data_gaps(Row,Registered,checked_bytes))):
				MissingData[Row["id"]] = Problems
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
			Issue = relation_issue(Node)
			if(Issue):
				Row["issues"].append(Issue)
			Active.add(Key)
			if(Node["kind"] == "withdrawn"):
				Row["issues"].append(Key+" 已撤回, 暂停引用")
			if(not Node["files"] and (Key!=Row["id"] or not Node.get("proposal") and Node["kind"]!="question")):
				Row["issues"].append(Key+" 未登记原件")
			Row["issues"].extend(verification_note.gap_message(Key,P) for P in MissingData.get(Key,()))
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
	assess(Rows,lambda F:json.loads(checked_bytes(F)),Registered,lambda N,D:file_state(N,D,None),Bound)
	for Key,Problems in MissingData.items():
		Lookup[Key]["check"]["missingData"] = Problems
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
	resolve(Root,Rows,local,Index.values())
	return Rows


def evidence(Root, Data, Key):
	from review_evidence import DELIVERABLE
	Rows = checked_rows(Root,Data,Key)
	return {R["id"]:dict(R["check"],issues=R["issues"]) for R in Rows
		if (Key==R["id"] or (Key=="*" and R["kind"] in DELIVERABLE and not R.get("aliasOf")))}


def review_input(Root, Row):
	"""Give a fresh reader exact originals, never pre-fill an opinion."""
	require_relations(Row)
	from reading_materials import local
	from review_evidence import cited_sources
	import research_notes
	Proofs = {}
	Inputs = []
	for F in verification_note.originals(Row["files"]):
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


def template(Root, Key, Question=None, Conditions=(), Needs=()):
	"""Only emit the row. --input chooses the actual ledger, never the author."""
	if(not re.fullmatch(r"[\w][\w.-]{0,71}",Key)):
		raise ValueError("请给出有效的成果编号")
	Folder = (modules.RESULTS if modules.enabled(Root) else "notes/")+Key+"/"
	Links = []
	if(Question is not None or Conditions or Needs):
		Index = {R["id"]:R for R in catalog(Root)["claims"]}
		for Ref in [*Conditions,*Needs]:
			if(Ref==Key or Ref not in Index):
				raise ValueError("请使用项目已有条目："+Ref)
			if(Ref in Needs and Index[Ref].get("kind") not in verification_note.DELIVERABLE):
				raise ValueError("直接前提应为已登记成果："+Ref)
		if(len(set([Question,*Conditions,*Needs]))!=1+len(Conditions)+len(Needs)):
			raise ValueError("所属问题、待证条件与直接前提应分开，不要重复")
	if(Question is not None):
		if(Question==Key or Index.get(Question,{}).get("kind") not in {"question","open"}):
			raise ValueError("--question 请指定该项目已有的问题编号："+Question)
		Links.append(dict(type="question",id=Question))
	Row = dict(id=Key,kind="result",title="",text="",needs=list(Needs),links=Links,files=[
		dict(role="proof",path=Folder+"proof.md",locator="L1"),
		dict(role="note",path=Folder+"verification.md",locator="核验说明")])
	if(Conditions):
		if(not Question):
			raise ValueError("有待证条件时请用 --question 指定路线目标")
		Row["route"] = dict(goal=Question,conditions=list(Conditions),test="")
	return Row


def candidate(Root, Key, Source):
	import sys
	if(Source=="-"):
		Raw = sys.stdin.buffer.read(1_000_001)
	else:
		with Path(Source).open("rb") as Stream:
			Raw = Stream.read(1_000_001)
		Saved = Path(Source).resolve()
		if(Saved.is_relative_to(Root/".research-state/result-drafts") and Saved.name!=state.digest(Raw)+".json"):
			raise ValueError("本地草稿副本已变化，请用原登记表重新预检")
	if(len(Raw)>1_000_000):
		raise ValueError("单条登记超过 1 MB")
	Name = modules.RESULTS+Key+"/claim.json"
	if(not modules.CLAIM.fullmatch(Name)):
		raise ValueError("请给出有效的成果编号")
	if(Raw.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"# ")):
		import result_form
		Raw = state.json_bytes(result_form.parse(Root,Key,Raw.decode("utf-8-sig").lstrip()))
	Row = modules.entry(Name,Raw)
	if(Row.get("kind") not in verification_note.DELIVERABLE|{"theorem"} or
		any(K in Row for K in ("binding","formal","paper_needs","reading_refs","borrowed","aliasOf","route_pages"))):
		raise ValueError("--input 只接收未绑定的新成果；请勿附版本或复核记录")
	if(not all(isinstance(Row.get(K),str) and Row[K].strip() for K in ("title","text"))):
		raise ValueError(Key+" · 请填写题名与完整陈述")
	if(not isinstance(Row.get("files"),list) or not Row["files"]):
		raise ValueError(Key+" · files 请登记证明原件")
	if("materials" in Row and (not modules.enabled(Root) or
		any(not isinstance(M,dict) for M in Row["materials"]))):
		raise ValueError("请先登记成果，再用 link 关联阅读材料")
	if(not modules.enabled(Root) and "research" in Row):
		raise ValueError("当前项目用 research 命令维护共享索引")
	return json.loads(Raw)


def main():
	from reading_materials import local
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("project",type=Path)
	Mode = Parser.add_mutually_exclusive_group(required=True)
	Mode.add_argument("--template",metavar="ID",help="print one editable result row for this project's layout")
	Parser.add_argument("--question",help="include a question link in a new template")
	Parser.add_argument("--condition",action="append",default=[],help="pending condition ID for this question (repeatable)")
	Parser.add_argument("--need",action="append",default=[],help="direct proof premise ID (repeatable)")
	Parser.add_argument("--markdown",action="store_true",help="print an editable Markdown result form")
	Mode.add_argument("--draft",metavar="ID",help="preflight and keep a private editable revision without binding it")
	Mode.add_argument("--bind",metavar="NEW_ID")
	Parser.add_argument("--input",metavar="FILE",help="with --draft or --bind: JSON, Markdown form, or - for stdin")
	Mode.add_argument("--evidence",metavar="ID",help="read current tier and appendix; * for all visible results")
	Mode.add_argument("--review-input",metavar="ID",help="prepare the statement and original anchors for a fresh reader")
	Args = Parser.parse_args()
	Root = Args.project.resolve(strict=True)
	Target = local(Root,"state/claims.json")
	if(Args.input is not None and Args.bind is None and Args.draft is None):
		Parser.error("--input requires --bind ID or --draft ID")
	if((Args.question is not None or Args.condition or Args.need or Args.markdown) and Args.template is None):
		Parser.error("--question, --need, --condition and --markdown require --template ID")
	if(Args.template is not None):
		Entry = template(Root,Args.template,Args.question,Args.condition,Args.need)
		if(Args.markdown):
			import result_form
			print(result_form.form(Root,Entry),end="")
		else:
			print(json.dumps(Entry,ensure_ascii=False,indent=2))
		return
	if(Args.draft is not None):
		import result_form
		if(not Args.input):
			Parser.error("--draft requires --input")
		with state.writer_lock(local(Root,".research-state/claims.lock")), modules.snapshot():
			print(json.dumps(result_form.checkpoint(Root,candidate(Root,Args.draft,Args.input)),ensure_ascii=False,indent=2))
		return
	if(Args.bind is None):
		Data = catalog(Root)
		if(Args.review_input is not None):
			Index = {R["id"]:R for R in records(Data)}
			Row = Index[Args.review_input]
			if(Origin:=relation_sources(Index).get(Args.review_input)):
				require_relations(Index[Origin])
			verification_note.attach(Root,Row,local,Discover=True)
			Result = review_input(Root,Row)
		else:
			Result = evidence(Root,Data,Args.evidence)
		print(json.dumps(Result,ensure_ascii=False,indent=2))
		return
	Incoming = candidate(Root,Args.bind,Args.input) if Args.input is not None else None
	NoteFields = Incoming.pop("write_note",None) if Incoming is not None else None
	Survey = Incoming.pop("survey_text",None) if Incoming is not None else None
	Basis = Incoming.pop("draft_basis",None) if Incoming is not None else None
	with state.writer_lock(local(Root,".research-state/claims.lock")), modules.snapshot():
		Files = modules.files(Root)
		Name = modules.RESULTS+Args.bind+"/claim.json"
		Modular = Name in Files and bool(modules.CLAIM.fullmatch(Name))
		Old = state.read_optional(Target)
		Legacy = json.loads(Old,object_pairs_hook=modules.unique) if Old else dict(schema="mathdesk/claims-v1",claims=[])
		if(Incoming is not None):
			Modular = bool(Files)
			modules.require_new_key(Root,Args.bind,(R["id"] for R in catalog(Root,Legacy,Files)["claims"]),Files,Modular)
			if(Modular):
				# Stage in the request-local snapshot; no incomplete module can reach disk.
				if(local(Root,Name).exists()):
					raise ValueError("已存在："+Name)
				Files[Name] = state.json_bytes(Incoming)
			else:
				Legacy["claims"].append(Incoming)
		Data = catalog(Root,Legacy,Files)
		if(Modular):
			Target,Old = local(Root,Name),Files[Name] if Incoming is None else None
		elif(not any(R["id"]==Args.bind for R in Legacy["claims"])):
			raise ValueError("no editable claim: "+Args.bind)
		Index = {R["id"]:R for R in Data["claims"]}
		check(Data["schema"]=="mathdesk/claims-v1" and len(Index)==len(Data["claims"]))
		Row = Index[Args.bind]
		if(Incoming is None):
			Basis = Row.pop("draft_basis",None)
		# A draft may carry the reading list once. Never sign it or export it.
		Materials = [] if Modular else Row.pop("materials",[])
		if(Modular):
			import reading_materials
			Draft = json.loads(Files[Name])
			if("research" in Draft):
				import research_notes
				Book = research_notes.load(Root)[1]
				research_notes.require_shared(Root,Draft["research"])
				Keys = reading_materials.targets(Root)
				for Group,Items in Draft["research"].items():
					for K in Items:
						research_notes.validate(Root,Group,Book[Group][K],Keys)
			Draft.pop("draft_basis",None)
			Row["files"] = Draft.get("files",[])
			reading_materials.manifest_rows(Root,"state/materials.json",8_000_000,reading_materials.SCHEMA,"items")
			if(Draft.get("materials")):
				import public_delivery
				Links = Draft.pop("materials")
				for Item in Links:
					reading_materials.check_file(Root,Item["path"])
				Hidden = public_delivery.local_only(Root,[I["path"] for I in Links])
				for Item in Links:
					if(Item["path"] in Hidden):
						Materials.append({K:V for K,V in Item.items() if K!="claims"})
					else:
						Draft.setdefault("materials",[]).append(Item)
		links(Row.get("links",[]),Index,Args.bind)
		if(not Row.get("files")):
			raise ValueError(Args.bind+" · files 请登记原件")
		if(Incoming is not None):
			from reading_materials import reader_file, reader_path
			parse_record(Row,lambda N:reader_path(Root,N))
		with verification_note.author_note(Root,Row,NoteFields):
			verification_note.prepare(Root,Row,local,Discover=True)
			for I,F in enumerate(Row["files"]):
				Item = local(Root,F["path"])
				if(Item==Target):
					raise ValueError(Args.bind+" · 不能将待写入的登记文件用作原件："+F["path"])
				if(Incoming is not None and not F["path"].endswith(".lean") and not reader_file(F["path"])):
					raise ValueError(Args.bind+" · 请用可阅读的成果原件，不要登记指令或机器记录："+F["path"])
				if(not Item.is_file() or not 0<Item.stat().st_size<=8_000_000):
					raise ValueError(f"{Args.bind} · files[{I}].path 缺失、为空或过大：{F['path']}")
				Value = state.file_hash(Item)
				if(F.setdefault("sha256",Value)!=Value):
					raise ValueError("预检后原件已变化，请从当前原稿重新核对："+F["path"])
			attach_review_sources(Root,Row)
			bind(Row,Index,Root)
			if(Row["kind"] in verification_note.DELIVERABLE):
				import result_form
				result_form.check_basis(Root,Row,Index,Basis,Args.input,Survey)
			Body = state.json_bytes(dict(Draft,**Row) if Modular else Legacy)
			check(len(Body)<=1_000_000)
			Info = evidence(Root,Data,Args.bind)[Args.bind]
			if(Info.get("missingData")):
				raise ValueError(verification_note.gap_message(Args.bind,Info["missingData"][0]))
			if(Incoming is not None and Info.get("code")!="reported"):
				Reason = (Info.get("issues") or Info.get("appendix",{}).get("missing") or ["请附核验说明 verification.md"])[0]
				raise ValueError(Args.bind+" · 成果未登记："+Reason)
			Writes = []
			if(Materials):
				import reading_materials
				_,Writes = reading_materials.prepare_merge(Root,Materials,Args.bind)
			with state.registration([*Writes,(Target,Body,Old)]):
				if(Survey is not None):
					import result_form
					result_form.save_chapter(Root,Row,Survey)
	if(Info.get("code")=="reported"):
		Note = Info["verification"]
		print("已登记: "+Args.bind+" · "+Note["status"]+" · Lean: "+Note["compilation"])
		print(Note["path"]+" · "+Note["scope"])
	else:
		print("Bound draft: "+Args.bind+" · 仅保存稿件版本，未完成成果登记")
	if(any(R.get("assembly") for R in Index.values())):
		import proof_assembly
		for Status in proof_assembly.hints(Root,Index,Args.bind,Generate=True):
			print("组装: "+json.dumps(Status,ensure_ascii=False))
	if("tier" in Info and Info.get("code")!="reported"):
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
