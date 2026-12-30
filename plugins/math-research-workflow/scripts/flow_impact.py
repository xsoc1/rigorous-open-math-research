"""Evidence reuse hints. Only the existing verifier and fresh receipts can grant a grade."""

from collections import defaultdict

import agent_review as review
import claim_changes
import proof_delivery
import research_state as state
import review_evidence
import result_record as records
from flow_assets import descendants, proof_key, same_version, seal_file, sources_for, version
from reading_materials import local


def confirm_external(Packet, Files):
	"""The root may be strict while another declaration in this paper is conditional."""
	Used = {A for F in Packet["roots"].values() for A in F["external_axioms"]}
	Confirmed = {F["sha256"] for F in Files if F["role"]=="axioms" and F["state"]=="same"}
	review.ensure(Used==Packet["citations"].keys(),"声明与引文范围不符")
	for A in Used:
		Cite = Packet["citations"][A]
		review.ensure(Cite.get("confirmation_sha256") in Confirmed and Cite["declaration"]==A and
			Cite["citation"].strip() and Cite["locator"].strip(),"缺少整篇中所用公理的确认原件："+A)


def proof_scope(Root, Row, *, Absent=()):
	"""Derive the scope from the same proof sheet that backs the reader's appendix."""
	def load(File):
		Raw = review.read(local(Root,File["path"]))
		review.ensure(state.digest(Raw)==File["sha256"],"核对期间原件已变化："+File["path"])
		return review.parse(Raw)
	P = load(seal_file(Row))
	review.ensure(P.get("trust") in ("COORDINATOR_ATTESTED_TOOL_TRANSCRIPT","COORDINATOR_ATTESTED_EXTERNAL_SESSION")
		and independent(P,Row.get("author_ids")),"请核对独立审阅人的身份与见证："+Row["id"])
	Reports = {}
	for Role in ("readback","review"):
		Doc = load(records.report_file(Row["files"],Role,P[Role]))
		review.ensure(Doc["packet_sha256"]==P[Role] and Doc["verdict"]=="APPROVED","独审报告与所选核验包不符")
		Votes = Doc["claim_results"]
		review.ensure(not Doc["findings"] and all(V["reason"].strip() for V in Votes)
			and len({V["id"] for V in Votes})==len(Votes) and Doc["checked_paths"]
			and len(set(Doc["checked_paths"]))==len(Doc["checked_paths"]),"审阅报告不完整或尚有异议")
		Reports[Role] = Doc
	records.check_proof_index(P,Reports["review"])
	confirm_external(P,Row["files"])
	Sheet = review_evidence.proof_sheet(Row,P,Reports,WithKeys=True,Absent=Absent)
	Anchored = defaultdict(set)
	for Entry in Sheet:
		Anchored[Entry["root"]].add((Entry["digest"],Entry["locator"]))
	Votes = {V["id"] for V in Reports["review"]["claim_results"] if V["verdict"]=="APPROVED"}
	Found = set()
	for Id,F in P["roots"].items():
		Expect = {(D,F["proof_locators"].get(N)) for N,D in F["proof_files"].items()}
		if(Expect and Expect==Anchored[Id] and set(F["proof_locators"])==set(F["proof_files"])
			and (not F.get("premises") or "premises:"+Id in Votes)):
			Found.add(Id)
	return P,Found,Reports["review"].get("editorial",[])


def matches_target(Fact, Target):
	return all(Target.get(N)==Fact.get(N) for N in ("declaration","expected_type")) and (
		records.source_name(Target["file"])==records.source_name(Fact["file"]))


def require_scope(Root, Rows):
	"""Do not allow a subclaim, an extra target or an unreviewed appendix to stand for a paper."""
	Reports = [R for R in Rows if not proof_delivery.recorded(R)]
	proof_delivery.require_lists(Root,Reports)
	for R in Reports:
		review.ensure(proof_delivery.sealed(R) and R["check"].get("piece"),R["id"]+" · 缺少本版独审或精确声明")
		require_coverage(Root,R)


def require_coverage(Root, Row, *, Absent=()):
	"""Recheck votes and targets even when a single-source export omits absent siblings."""
	Packet,Approved,_ = proof_scope(Root,Row,Absent=Absent)
	Id = Row["formal"]["root"]
	Whole = Packet["catalog_goal"]==Id
	if(Absent):
		review.ensure(Whole and Packet.get("review_index")==3 and all(
			review_evidence.independent(Row,A) and review_evidence.independent(Row,A.removeprefix("external:"))
			for A in Packet["reviewers"]),"缺少独立的整稿复核")
	Ids = set(Packet["roots"]) if Whole else {Id}
	_,_,_,Targets,_ = proof_delivery.inventory(Root,[Row])
	review.ensure(Ids<=Approved and all(K in Targets and matches_target(Packet["roots"][K],Targets[K]) for K in Ids)
		and Targets.keys()<=Packet["roots"].keys(),"核对原版声明、证明位置与复核记录："+Row["id"])


def coverage(View, Key):
	"""Compare the registered inventory, including auxiliary targets, with approved declarations."""
	Row = View.rows[Key]
	Found,Extras,Invalid,Targets,Conflicts = proof_delivery.inventory(View.root,[Row])
	Registered = set().union(*(Found.get(N,()) for N in records.target_lists(Row)))
	Packet,Approved,Edits = {},set(),[]
	if(proof_key(Row) and Key in View.eligible):
		Packet,Approved,Edits = proof_scope(View.root,Row)
	Roots = Packet.get("roots",{})
	Current = {R["formal"]["root"]:K for K,R in View.rows.items() if R.get("formal") and proof_key(R)==proof_key(Row)
		and not R.get("aliasOf") and K in View.eligible}
	Entries = []
	for Id in sorted(Targets.keys()|Roots.keys()):
		T,F = Targets.get(Id,{}),Roots.get(Id,{})
		Status = "listed" if Id in Registered else "missing"
		if(Id in Conflicts):
			Status = "conflict"
		elif(F):
			Complete = Id in Approved and Id in Registered and matches_target(F,T)
			Status = "covered" if Complete else "check"
		Entries.append(dict(root=Id,declaration=(F or T)["declaration"],statement=F.get("statement",""),
			locators=F.get("proof_locators",{}),assumptions=F.get("external_axioms",[]),status=Status,
			needs=sorted(F.get("premises",{})),premisesChecked=Packet.get("review_index")==3 and "premises" in F,
			id=Current.get(Id),occupied=Id in View.rows))
	Offer = [E for E in Entries if E["status"]=="covered" and E["premisesChecked"] and not E["id"] and not View.reason(Key)
		and Packet.get("catalog_goal")==Row.get("formal",{}).get("root")]
	Blockers = list(Row["issues"])+[N for N in sorted(Extras|Invalid.keys())]
	if(Key in View.returns):
		Blockers.append("当前版本有独立退回记录")
	return dict(id=Key,entries=Entries,offers=Offer,missing=sorted(Targets.keys()-Registered),
		blockers=Blockers,questions=[],editorial=Edits,returnNote=View.returns.get(Key),
		assembly=View.raw[Key].get("assembly"),main=Packet.get("catalog_goal") or Key)


def independent(Packet, Authors):
	def identity(Name):
		return Name.strip().casefold().removeprefix("external:")
	Reviewers = {identity(N) for N in Packet["reviewers"]}
	return bool(Authors and len(Reviewers)==2 and "" not in Reviewers and
		Reviewers.isdisjoint(identity(A) for A in Authors))


def impact(View, Key=None):
	"""Follow edges on both sides, and notice changed originals even without a manifest edit."""
	Paths = {F["path"] for R in View.rows.values() for F in R["files"]
		if F["state"] in ("changed","unavailable","empty")}
	from research_notes import load
	from research_check import git
	Files = git(View.root,"diff","--no-ext-diff","--no-textconv","--no-renames","--name-only","-z",View.base,"--")
	Paths.update(filter(None,Files.decode("utf8").split("\0")))
	Changed = claim_changes.source_changes(View.registry["sources"],load(View.root)[1]["sources"],Paths)
	Paths.update(P["path"] for R in View.rows.values() for P in R["check"].get("localSources",{}).get("problems",[]))
	Rows = claim_changes.compare(View.before,View.rows,Paths,Changed,
		Lean=claim_changes.lean_changes(View.rows,Paths,Root=View.root))
	Items = []
	for R in Rows:
		K = R["id"]
		if(Key and K!=Key):
			continue
		Tags = R["tags"]
		Left,Right = View.before.get(K),View.rows.get(K)
		if(Left and Right and not Tags and Left["title"]!=Right["title"]):
			Tags = ["题名"]
		if(not Tags and not R["causes"] and not Key):
			continue
		if({"移除","类别","涉及修订或反例"}&set(Tags) or not Right or K in View.returns or K in View.disputed):
			Step = "hold"
		elif(Left and Right and (R["causes"] or {"直接前提","引用","Lean 依据","假设","结论","陈述","形式化范围","版本依据"}&set(Tags))):
			Step = "recheck"
		elif("证明" in Tags):
			Step = "compare"
		elif(Tags and Tags!=["题名"]):
			Step = "inspect"
		else:
			Step = "display"
		Items.append(dict(id=K,title=R["title"],tags=Tags,action=Step,downstream=R["downstream"],
			causes=R["causes"],before=R["before"],after=Right["text"] if R["before"] and Right else ""))
	return dict(base=View.base,items=Items)


def compare_pins(View, Upstream, Repository, *, CheckLocal=True):
	"""Only compare explicit pins. A successor does not overwrite a cited statement."""
	import research_routes as routes
	Out = []
	for K,R in View.raw.items():
		Pin = sources_for(R).get(Repository)
		if(not Pin):
			continue
		New = Upstream.rows.get(K)
		Reason = Upstream.reason(K)
		Successor = Upstream.replaced.get(K)
		Scope = View.route_changes.get(K) or Upstream.route_changes.get(K)
		if(New and not Scope):
			Scope = New.get("route_issue") or routes.difference(K,View.rows,Upstream.rows)
			if(not Scope):
				Here = routes.page_versions(View.root,R,View.raw)
				There = routes.page_versions(Upstream.root,New,Upstream.rows)
				for Link in Pin.get("context",[]):
					if(Link["type"]=="question"):
						Target = Link["id"]
						if(Target not in Upstream.raw or records.signature(Upstream.raw[Target])!=Link["version"]
							or "page" in Link and Link["page"]!=There.get(Target)):
							Scope = K+" · 来源问题已改变："+Target
				if(any(There.get(Q)!=V for Q,V in Here.items())):
					Scope = K+" · 来源与本地的路线题面原文不同，请核对所引范围"
		if(CheckLocal and not Scope):
			Scope = View.rows[K].get("route_issue")
		if(Scope):
			State,Reason = "hold",Scope
		elif(not New or K not in View.shareable or any(N not in Upstream.shareable or
			not same_version(View.rows.get(N),Upstream.rows[N]) for N in New["closure"])):
			State = "hold"
		elif(Successor):
			State = "compare"
		elif(Reason):
			State = "inspect"
		else:
			State = "current"
		Tags = claim_changes.change_tags(View.rows[K],Upstream.rows[Successor] if Successor else New,())
		Out.append(dict(id=K,title=R["title"],status=State,reason=Reason,tags=Tags,successor=Successor,
			pin=Pin["version"],downstream=descendants(View.users,K)))
	return Out
