"""Build a reader's appendix for the CLI and MathDesk from the same verified snapshot."""
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit

import lean_step
import research_notes
import verification_note
from research_kernel import reviewed_scope

LEVELS = {"unreviewed":"未外部复核","natural":"已自然语言复核","lean":"已 Lean 复核"}
STANDARD = {"propext":"命题外延性","Classical.choice":"经典选择公理","Quot.sound":"商类型的相容性"}
DELIVERABLE = verification_note.DELIVERABLE
LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def link(Url):
	try:
		P = urlsplit(Url)
		if(P.scheme in ("http","https") and P.hostname and P.username is None and not re.search(r'[\s"<>\\]',Url)):
			return Url
	except ValueError:
		pass
	return ""


def reference(Title, Locator, Pathname, Source="", Url="", Detail=""):
	return dict(title=Title,locator=Locator,path=Pathname,source=Source,url=link(Url),detail=Detail)


def citations(File, Text):
	"""A link in a manuscript is not evidence that a reviewer checked the paper."""
	Pathname = File["path"]
	Loc = File.get("locator","")
	Sections = list(re.finditer(r"(?m)^##\s+([\w.-]+)\s*·",Text))
	Keys = {S[1] for S in Sections if S[1] in re.findall(r"[\w.-]+",Loc)}
	def selected(Index):
		if(not Keys):
			return True
		return next((S[1] in Keys for S in reversed(Sections) if S.start()<=Index),False)
	for M in LINK.finditer(Text):
		if(selected(M.start()) and link(M[2])):
			yield reference(M[1].replace("*",""),"L"+str(Text.count("\n",0,M.start())+1),Pathname,"原稿引文",M[2])
	if(Pathname.endswith(".tex")):
		# A shared paper can have a much larger bibliography than the selected proof.
		Span = re.fullmatch(r"L(\d+)[-–]L?(\d+)",Loc.strip())
		Excerpt = "\n".join(Text.splitlines()[int(Span[1])-1:int(Span[2])]) if Span else Text
		Cited = {K.strip() for M in re.finditer(r"\\(?:cite[tp]?|autocite|parencite)\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}",Excerpt)
			for K in M[1].split(",")}
		for M in re.finditer(r"\\bibitem(?:\[[^]]*\])?\{([^}]+)\}(.+?)(?=\\bibitem|\\end\{thebibliography\})",Text,re.S):
			if((Span or Cited) and M[1] not in Cited):
				continue
			Entry = " ".join(M[2].split())
			if(r"\path{" in Entry or "项目文档" in Entry):
				continue
			Url = re.search(r"\\(?:url|href)\{(https?://[^}]+)\}",Entry)
			Title = re.sub(r"\\(?:url|href)\{https?://[^}]+\}","",Entry)
			Title = re.sub(r"\\(?:emph|textit|textbf)\{([^{}]*)\}",r"\1",Title).strip()
			if(Title):
				yield reference(Title,"文献表 "+M[1]+" · L"+str(Text.count("\n",0,M.start())+1),Pathname,"原稿文献表",Url[1] if Url else "")


def independent(Row, Reviewer):
	def identity(Value):
		return Value.strip().casefold().removeprefix("external:").strip()
	Name = identity(Reviewer)
	return bool(Name and not Name.startswith("external:") and Name not in {"self","author","作者","本人","自审","自查","self-review"}
		and not any(Name==identity(A) for A in Row.get("author_ids",[])))


def cited_sources(Index, Key):
	"""Project existing primary-source records; the reader can cite just the key."""
	return {K:dict(title=S["title"]+" · "+S["version"],locator=S["locator"],url=S.get("url",""),
		usage=S.get("impact",""),path=S.get("path","")) for K,S in Index.items()
		if Key in S.get("depends",[]) and S.get("status")=="used"
		and all(S.get(F) for F in ("title","version","locator")) and (link(S.get("url","")) or S.get("path"))}


def assessment_id(Opinion, Authors, Parents):
	"""Bind a coordinator's exported finding to its actual review pair, not a reusable badge."""
	import research_state
	Data = {K:V for K,V in Opinion.items() if K!="assessment"}
	return research_state.digest(research_state.json_bytes(dict(authors=Authors,parents=Parents,opinion=Data)))


def natural(Row, File, Body, Proofs, Out, Sources):
	"""Accept mapped independent findings, never infer a pass just from a review role."""
	Name, Loc = File["path"], File["locator"]
	if(re.match(r"^[a-f0-9]{64}-",Path(Name).parent.name) or re.search("历史|退修|撤回|非最终",Loc)):
		return set()
	Matched = set()
	Current = (Row.get("binding") or {}).get("version")==2
	if(Name.endswith(".md")):
		# Existing per-manuscript reports identify the reviewer and link the exact proof.
		Reviewer = re.search(r"独立审阅者[:：]\s*([^\n]+)",Body)
		if(not Reviewer or not independent(Row,Reviewer[1]) or "解析审阅" not in Body):
			return Matched
		for M in re.finditer(r"^## ([\w.-]+) · 通过[ \t]*\n+\[[^\]\n]+\]\(([^)\n]+)\)\s*(.*?)(?=^## |\Z)",Body,re.M|re.S):
			if(M[1] not in re.findall(r"[\w.-]+",Loc)):
				continue
			Proof = posixpath.normpath(posixpath.join(posixpath.dirname(Name),unquote(M[2])))
			if(Proof in Proofs and M[3].strip()):
				Matched.add(Proof)
				Out["reviews"].append(reference("独立审阅意见",M[1],Name,Detail=M[3].strip()))
		Limit = re.search(r"^## 审阅限制\s+(.+?)(?=^## |\Z)",Body,re.M|re.S)
		if(Matched and Limit):
			Out["limits"].append(Limit[1].strip())
		if(Current and Matched):
			Out["limits"].append("旧审稿意见没有本版陈述及原件摘要, 仅供追溯.")
			return set()
		return Matched
	if(not Name.endswith(".json")):
		return Matched
	Report = json.loads(Body)
	if(Report.get("verdict")!="APPROVED"):
		return Matched
	if(Report.get("schema")=="mathdesk/natural-review-v1"):
		if((Current and not Row.get("author_ids")) or not independent(Row,Report["reviewer"]) or Report["claim"]!=Row["id"] or Report["statement"]!=Row["text"]
			or Report["proofs"]!=Proofs or not Report["reason"].strip() or Report["coverage"] not in ("partial","full")):
			raise ValueError("复核人、陈述、原件或覆盖范围不匹配")
		if(Current or "inputs" in Report):
			Inputs = [{K:F.get(K,"") for K in ("role","path","locator","sha256")} for F in verification_note.originals(Row["files"])]
			if(Inputs!=Report["inputs"]):
				raise ValueError("原文定位已变")
		Refs = []
		if(not isinstance(Report["citations"],list)):
			raise ValueError("缺少复核引文清单")
		if(Current and Report["coverage"]=="full" and (Report.get("references",{})!=Sources or
			not Sources.keys()<={C for C in Report["citations"] if isinstance(C,str)})):
			raise ValueError("复核遗漏了实际使用的来源或引用版本已变")
		for C in Report["citations"]:
			if(isinstance(C,str)):
				if(not C or C not in Sources or Sources[C]!=Report["references"][C]):
					raise ValueError("复核所用原文登记已变化")
				C = Sources[C]
				if(not C["url"] and not any(F["role"]=="source" and F["path"]==C["path"] for F in Row["files"])):
					raise ValueError("缺复核所用原件")
			Url = C.get("url","")
			if(not C["title"].strip() or not C["locator"].strip() or (Url and not link(Url))
				or not isinstance(C.get("usage",""),str)):
				raise ValueError("外引缺原文位置")
			Refs.append(reference(C["title"],C["locator"],Name,"复核所引",Url,C.get("usage","")))
		Out["sources"].extend(Refs)
		Title = "自然语言复核" if Report["coverage"]=="full" else "局部复核"
		Out["reviews"].append(reference(Title+" · "+Report["reviewer"],Loc,Name,Detail=Report["reason"]))
		if("assessment" in Report or any(verification_note.identifies(F) for F in Row["files"])):
			Witness = Report.get("attestation") or {}
			Parents = Row.get("binding",{}).get("parents",{}) | Row.get("paper_needs",{})
			if(not isinstance(Witness,dict) or Witness.get("attested") is not True
				or Witness.get("reviewer")!=Report["reviewer"] or not str(Witness.get("reference","")).strip()
				or not all(re.fullmatch("[a-f0-9]{64}",str(Witness.get(K,""))) for K in ("packet_sha256","report_sha256"))
				or Report.get("assessment")!=assessment_id(Report,Row.get("author_ids",[]),Parents)):
				Out["limits"].append("随稿意见与独立会话见证未能对应，保留为作者提供的材料。")
				return Matched
		return set(Proofs) if Report["coverage"]=="full" else Matched
	# Frozen analytic review packets: check report, selected verdicts and reviewed files together.
	if("schema" in Report or Report.get("coverage","full")!="full" or not Loc
		or not re.fullmatch("[a-f0-9]{64}",Report.get("packet_sha256",""))):
		return Matched
	if("reviewer" in Report and not independent(Row,Report["reviewer"])):
		return Matched
	Paths = set(Proofs).intersection(Report["checked_paths"])
	Items = Report["claim_results"]
	Keys = set(re.findall(r"[\w.-]+-\d+",Loc)) or {Row["id"]+"-1"}
	Accepted = {I["id"]:I["reason"] for I in Items if I["verdict"]=="APPROVED" and I["reason"].strip()}
	if(not Paths or not Keys<=Accepted.keys() or len(Accepted)!=len(Items)):
		return Matched
	for K in sorted(Keys):
		Out["reviews"].append(reference("解析复核意见",K,Name,Detail=Accepted[K]))
	Out["limits"].extend(L for L in Report.get("limitations",[]) if isinstance(L,str))
	if(Current):
		Out["limits"].append("旧审稿包未绑定本版完整陈述, 仅供追溯.")
		return set()
	# Approval of a replacement paragraph does not approve the unrevised remainder.
	return {P for P in Paths if not any(F["path"]==P and "替换范围" in F["locator"] for F in Row["files"])}


def proof_sheet(Row, Packet, Reports, *, WithKeys=False, Absent=()):
	"""Show the exact statements from this manuscript, not independent grades for other claims."""
	if(Row["formal"]["coverage"]!="full"):
		return []
	from result_record import check_quantifiers, source_files, source_name
	check_quantifiers(Packet["declarations"],Reports)
	Sources = source_files(Packet,Row)
	Proofs = {F["sha256"]:F["path"] for F in Row["files"] if F["role"]=="proof" and F["state"]=="same"}
	Lean = {F["sha256"] for F in Row["files"] if F["role"]=="lean"
		and (F["state"]=="same" or F["path"] in Absent)}
	Votes = {K:{V["id"] for V in R["claim_results"] if V["verdict"]=="APPROVED"} for K,R in Reports.items()}
	Decls = {D["declaration"]:(str(I),D) for I,D in enumerate(Packet["declarations"],1)}
	Rows = []
	for Key, Root in Packet["roots"].items():
		Name = Root.get("declaration")
		if(Name not in Decls or not isinstance(Root.get("statement"),str) or not Root["statement"].strip()
			or "fact:"+Key not in Votes["review"] or "coverage" not in Votes["review"]):
			continue
		I, D = Decls[Name]
		External = Root.get("external_axioms",[])
		Source = Root.get("source_sha256")
		if(I not in Votes["readback"] or D["kind"]!="theorem" or not D.get("actual_type")
			or Root.get("machine_verification_passed") is not True or Root.get("exact_root_passed") is not (not External)
			or any(not D.get(F) or D[F]!=Root.get(F) for F in ("semantic_sha256","environment_sha256"))
			or set(D["axioms"])-STANDARD.keys()!=set(External)
			or any("citation:"+A not in Votes["review"] or A not in Packet.get("citations",{}) for A in External)
			or Source not in Lean or Sources.get(source_name(Root.get("file")))!=Source):
			continue
		for Name, Loc in Root.get("proof_locators",{}).items():
			Digest = Root.get("proof_files",{}).get(Name)
			if(Digest in Proofs and Packet["files"].get(Name)==Digest and isinstance(Loc,str) and Loc.strip()):
				Rows.append(dict(statement=Root["statement"],locator=Loc,path=Proofs[Digest],digest=Digest,
					current=Key==Row["formal"]["root"],external=External,**({"root":Key} if WithKeys else {})))
	return sorted(Rows,key=lambda R:(not R["current"],R["path"],int(M[1]) if (M:=re.match(r"L([1-9]\d{0,8})\b",R["locator"])) else 0))


def formal(Row, Packet, File, Out, Read):
	Spec = Row.get("formal")
	if(Spec and File["path"].endswith("LEAN.json")):
		Root = Packet["roots"][Spec["root"]]
		Decl = next(D for D in Packet["declarations"] if D["declaration"]==Root["declaration"])
		Names = Decl["axioms"]
		Refs = Packet.get("citations",{})
		Reports = {}
		for Role,Title in (("readback","类型盲读"),("review","独立比对")):
			Record = next(F for F in Row["files"] if F["role"]==Role and Path(F["path"]).parent.name.startswith(Packet[Role]+"-"))
			Reports[Role] = Review = json.loads(Read(Record))
			Limits = Review.get("limitations",[])
			if(not isinstance(Limits,list)):
				raise ValueError("复核范围记录格式不正确")
			Out["limits"].extend(Title+" · "+S for S in Limits if isinstance(S,str) and S.strip())
			Reason = Review["readback"] if Role=="readback" else "\n\n".join(
				I.get("reason","") for I in Review["claim_results"] if I["id"] in {"fact:"+Spec["root"],"premises:"+Spec["root"],"reduction:"+Spec["root"],"challenges:"+Spec["root"],"coverage"} or I["id"] in {"citation:"+N for N in Names})
			Out["reports"].append(reference(Title,Spec["declaration"],Record["path"],Detail=Reason))
		for Key, Flag in (("reduction","routeReviewed"),("challenges","challengesReviewed")):
			if(Key in Row):
				Row["check"][Flag] = (not Row.get("route_issue") and reviewed_scope(Key,Root.get(Key),Row[Key])
					and any(V["id"]==Key+":"+Spec["root"] and V["verdict"]=="APPROVED"
						for V in Reports["review"]["claim_results"]))
		if("quantifiers" in Decl and Row["check"]["code"] in ("strict","external")):
			Marks = Decl["quantifiers"]
			Reason = next(C["reason"] for C in Reports["review"]["claim_results"] if C["id"]=="scope:"+Spec["declaration"])
			Out["quantifiers"] = dict(total=Marks["total"],exists=len(Marks["exists"]),
				premises=len(Marks["premises"]),reason=Reason)
		Sheet = proof_sheet(Row, Packet, Reports)
		if(Sheet):
			Out["coverage"] = Sheet
			if(Row["check"]["code"] in ("strict","external") and any(Item["current"] for Item in Sheet) and Row.get("author_ids") and
				Row.get("binding",{}).get("version")==2 and Spec["coverage"]=="full" and
				all(independent(Row,A) and independent(Row,A.removeprefix("external:")) for A in Packet["reviewers"])):
				FileName = Root["file"].replace("\\","/")
				Row["check"]["piece"] = dict(module=".".join(Path(FileName).with_suffix("").parts),file=FileName,
					source=Root["source_sha256"],axioms=Root["external_axioms"],expected_type=Root["expected_type"])
	elif(not Spec and Packet.get("ok") is True and Packet.get("exit")==0 and Packet.get("name")
		and File.get("locator")==Packet["name"] and any(F["role"]=="lean" and F["locator"]==Packet["name"] for F in Row["files"])):
		if((Row.get("binding") or {}).get("version")==2 and not any(
			F["role"]=="lean" and F["locator"]==Packet["name"] and F["state"]=="same"
			and F["sha256"]==Packet.get("source_sha256") for F in Row["files"])):
			raise ValueError("编译记录缺源码版本")
		Decl = {"declaration":Packet["name"]}
		Names = Packet["axioms"]
		Refs = Packet.get("external",{})
		Out["local"] = True
	else:
		return
	if(not isinstance(Names,list) or not all(isinstance(N,str) for N in Names)):
		raise ValueError("缺公理闭包")
	Out["runs"].append(reference(Decl["declaration"]," · ".join(Names) or "空闭包",File["path"]))
	for N in Names:
		if(N in STANDARD):
			Out["standard"][N] = STANDARD[N]
		elif(N not in Out["axioms"]):
			C = Refs.get(N,{})
			Title = Spec["assumptions"][N] if Spec else C.get("title",N)
			Original = next((F["path"] for F in Row["files"] if F["role"]=="axioms" and
				C.get("confirmation_sha256") and F.get("sha256")==C["confirmation_sha256"]),File["path"])
			Out["axioms"][N] = reference(Title,C.get("locator","缺少原文定位"),Original,
				C.get("citation","") or C.get("source","") or "未附引文依据",C.get("source",""))
			if(not (C.get("citation") or C.get("source")) or not C.get("locator")):
				Out["missing"].append(File["path"]+" · "+N+" 缺少引文或原文位置")


def author_check(Root, Goal, Proofs, Out):
	"""Show the author's last matched targets only, not an approval or a whole-proof claim."""
	if(not Goal or not Goal.get("declarations") or not Goal.get("proof_sha256")
		or Proofs.get(Goal.get("proof"))!=Goal["proof_sha256"] or not lean_step.fresh(Root,Goal)):
		return
	Rows = Goal["declarations"]
	if(len(Rows)!=Goal["count"] or not all(isinstance(T["axioms"],list) and
		all(N in STANDARD for N in T["axioms"]) and T["declaration"].strip() for T in Rows)):
		raise ValueError("本机核验的公理不完整")
	Out["local"] = True
	for T in Rows:
		Out["standard"].update({N:STANDARD[N] for N in T["axioms"]})
		Out["runs"].append(reference(T["declaration"]," · ".join(T["axioms"]) or "空闭包","state/lean-progress.json"))
	Out["limits"].append("仅作者核验的目标, 见 "+Goal["run"]+"/verify.log.")


def annotate(Root, Rows, Read):
	Missing = []
	try:
		Index = research_notes.load(Root)[1]["sources"]
	except (ValueError,KeyError,TypeError,AttributeError,OSError):
		Index = {}
		Missing.append(research_notes.INDEX)
	try:
		Checks = lean_step.progress(Root)[2]["checked"]
	except (ValueError,TypeError,AttributeError,OSError):
		Checks = {}
		Missing.append("state/lean-progress.json")
	Disputed = {K for S in Index.values() if S.get("status")=="disputed" for K in S.get("depends",[])}
	for Row in Rows:
		if(Row["kind"] not in DELIVERABLE):
			continue
		Info = Row["check"]
		if(Disputed.intersection(Row["closure"])):
			Info.get("localSources",{}).pop("missingOnly",None)
			Row["issues"].append("证明所用来源有争议, 须重核")
			if(Info["code"]!="withdrawn"):
				Info.update(code="stale",label="需重核",analysis="需重核")
		Code = Info["code"]
		Sources = Info.get("localSources",{})
		Out = Info["appendix"] = dict(reviews=[],limits=[],runs=[],standard={},axioms={},reports=[],sources=[],local=False,missing=Missing.copy())
		Proofs = {F["path"]:F.get("sha256") for F in Row["files"] if F["role"]=="proof" and F["state"]=="same"}
		Reviewed = set()
		Notes = [F for F in Row["files"] if verification_note.identifies(F)]
		if(Notes and all(F["state"]=="same" for F in Notes)):
			try:
				Info["verification"] = verification_note.read(Row["files"],Read)
			except (ValueError,OSError,KeyError,TypeError) as Error:
				Row["issues"].append(Row["id"]+" · "+str(Error))
		for File in Row["files"]:
			Role = File["role"]
			if(File["state"]!="same" or Role not in ("review","build","proof","source","note")):
				continue
			try:
				Raw = Read(File)
				if(Role=="review"):
					Reviewed.update(natural(Row,File,Raw.decode("utf-8-sig").replace("\r\n","\n"),Proofs,Out,cited_sources(Index,Row["id"])))
				elif(Role=="build" and File["path"].endswith(".json") and
					(Code not in ("stale","withdrawn") or Sources.get("recorded"))):
					formal(Row,json.loads(Raw),File,Out,Read)
				elif(Role=="proof" or (Role=="note" and not Proofs and File["path"].endswith(".md"))
					or (Role=="source" and not re.search("退修|历史|库检索|原稿退回",File["locator"]))):
					if(Role=="source" and File["path"].endswith("survey.md") and len(Raw)>12000):
						Out["sources"].append(reference("文献调研原件",File["locator"],File["path"],"来源说明"))
					else:
						for C in citations(File,Raw.decode("utf-8-sig")):
							if(Role!="proof"):
								C["source"] = "外引对照" if "外引" in File["locator"] else "关联材料引文"
							Out["sources"].append(C)
			except (ValueError,KeyError,TypeError,AttributeError,StopIteration,OSError):
				Out["missing"].append(File["path"])
		if(not Row.get("formal") and not Info.get("verification") and not Out["runs"] and Code not in ("withdrawn","stale")):
			try:
				Run = Checks.get(Row["id"])
				AuthorProofs = Proofs
				if(lean_step.assembly_copy(Root,Row,Run)):
					AuthorProofs = {Run["proof"]:Run["proof_sha256"]}
				author_check(Root,Run,AuthorProofs,Out)
			except (KeyError,TypeError,ValueError,OSError,AttributeError):
				Out["missing"].append("state/lean-progress.json")
		for S in Index.values():
			if(Row["id"] in S.get("depends",[]) and S.get("status") in ("used","disputed") and S.get("title")):
				Loc = " · ".join(T for T in (S.get("version"),S.get("locator")) if T)
				Original = S.get("path","")
				Bound = any(F["role"]=="source" and F["path"]==Original and F["state"]=="same" for F in Row["files"])
				Out["sources"].append(reference(S["title"],Loc,Original if Bound else research_notes.INDEX,
					"有争议" if S["status"]=="disputed" else "证明所用",S.get("url",""),S.get("impact","")))
				if(not S.get("version") or not S.get("locator") or not (Bound or link(S.get("url","")))):
					Out["missing"].append(research_notes.INDEX+" · "+S["title"]+" 缺版本、位置或原件")
		Out["sources"] = list({(C["url"] or C["title"],C["source"],C["locator"]):C for C in Out["sources"]}.values())
		Out["limits"] = list(dict.fromkeys(Out["limits"]))
		Full = bool(Proofs and Row.get("binding") and Proofs.keys()==Reviewed and
			all(F["state"]=="same" for F in Row["files"] if F["role"] in ("proof","source","review")))
		Valid = Code not in ("withdrawn","stale")
		Info["natural"] = Valid and Full
		Info["tier"] = "lean" if Code in ("strict","external") else "natural" if Info["natural"] else "unreviewed"
		Info["tierLabel"] = LEVELS[Info["tier"]]
		if(Code=="stale"):
			Info["tierLabel"] = "登记版本不符" if not Row["issues"] else "请核对原件"
		if(verification_note.recorded(Row)):
			Note = Info["verification"]
			Info.update(code="reported",label=Note["compilation"],scope=Note["scope"])
			if(not Info["natural"]):
				Info["tierLabel"] = "作者登记 · "+Note["status"]
		if(Sources.get("problems")):
			Info["tierLabel"] = "源码待恢复" if Sources.get("missingOnly") else "源码需核对"
			Out["missing"].extend(P["path"] for P in Sources["problems"])


def appendix(Info):
	if("appendix" not in Info):
		return []
	A = Info["appendix"]
	Lines = ["### 复核依据与公理 · "+Info["tierLabel"]]
	if(Note:=Info.get("verification")):
		Lines.extend(["[核验说明]("+Note["path"]+") · Lean："+Note["compilation"],Note["scope"]])
	if(Inputs:=Info.get("localSources")):
		if(Inputs.get("recorded")):
			from result_record import LABELS
			Lines.append("原版 Lean："+LABELS[Inputs["recorded"]]+"。当前源码不全或版本不符，暂停复用。")
			for P in Inputs["problems"]:
				Lines.append("需恢复："+P["path"]+("（导入："+" → ".join(P["chain"])+"）" if P.get("chain") else ""))
		else:
			Lines.append("已核对本版所需的 "+str(Inputs["total"])+" 份项目源码。")
	if(Info["natural"] and Info["tier"]=="lean"):
		Lines.append("已自然语言复核")
	elif(A["reviews"] and not Info["natural"]):
		Lines.append("复核仅作局部或历史依据。")
	if(A["local"]):
		Lines.append("以下是作者的本机编译记录，未经独立 Lean 复核。")
	if(Q:=A.get("quantifiers")):
		Lines.extend(["#### 量词与条件",f"独立比对 {Q['total']} 处量词范围，其中 {Q['premises']} 处整体作前提。",Q["reason"]])
	if(A.get("coverage")):
		Lines.append("#### 同稿核验对照")
		for Step in A["coverage"]:
			Lines.append("- "+Step["statement"]+" · "+Step["path"]+" "+Step["locator"])
	for R in A["reviews"]+A["reports"]+A["sources"]:
		Lines.append(" · ".join(V for V in [R["source"],R["title"],R["locator"],R["url"],R["path"],R["detail"]] if V))
	Lines.extend(A["limits"])
	if(not A["sources"] and not A["axioms"]):
		Lines.append("未登记外部引文。")
	if(not A["runs"]):
		Lines.append("未取得该版本可核对的 Lean 公理清单。")
	else:
		Lines.extend("声明与公理闭包: "+R["title"]+" · "+R["locator"]+" · "+R["path"] for R in A["runs"])
		Lines.extend(K+": "+V for K,V in A["standard"].items())
		if(not A["axioms"]):
			Lines.append("未使用额外数学公理。")
		for Name,R in A["axioms"].items():
			Lines.append(" · ".join([Name,R["title"],R["source"],R["locator"],R["path"]]))
	Lines.extend("未能读取依据: "+P for P in A["missing"])
	return Lines
