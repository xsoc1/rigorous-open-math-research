"""One optional reading list. Only the agent writing a batch invokes this module."""
import json
import re

import lean_step
import reading_materials as reading
from reading_materials import local, require_text
import research_state as state
import result_record

NAME = "state/review-batch.json"
SCHEMA = "mathdesk/review-batch-v1"
LIMIT = 8_000_000
SCOPE = {"id","claim","title","section","source","original"}
LINKS = {"audit":("复核","审核记录","核对原稿的条件、推导和保留理由."),
	"paper":("手稿","修订稿","修订证明稿. 核验范围以新版登记为准."),
	"report":("复核","覆盖说明","逐项说明覆盖范围、缺口或归档依据.")}


def load(Root):
	Target = local(Root,NAME)
	if(Target.exists() and Target.stat().st_size>LIMIT):
		raise ValueError("oversized "+NAME)
	Old = state.read_optional(Target)
	if(Old is None):
		return Target,None,None
	Data = json.loads(Old)
	if(not isinstance(Data,dict) or Data.get("schema")!=SCHEMA or not isinstance(Data.get("items"),list)):
		raise ValueError("invalid "+NAME)
	Keys = [require_text(I["id"],"id",128) for I in Data["items"]]
	if(len(Keys)!=len(set(Keys)) or (Data.get("active") and Data["active"] not in Keys)):
		raise ValueError("ambiguous batch or active id")
	return Target,Old,Data


def prerequisite_rows(Index, Claim):
	"""Direct mathematical inputs only. The host chooses the authorized scope."""
	return [Index[Key] for Key in Index.get(Claim,{}).get("needs",[]) if Key in Index]


def summary(Data):
	Items = Data["items"]
	Pending = [I for I in Items if not I.get("decision")]
	Current = next((I for I in Pending if I["id"]==Data.get("active")),next(iter(Pending),None))
	Blocked = [I["id"] for I in Items if I.get("decision")=="blocked"]
	return dict(return_to=Data.get("return_to",[]),total=len(Items),pending=len(Pending),audited=sum(bool(I.get("audit")) for I in Items),
		rewritten=sum(bool(I.get("paper")) for I in Items),blocked=len(Blocked),revisit=Blocked[:3],
		archived=sum(I.get("decision")=="archive" for I in Items),
		author_covered=sum(I.get("decision")=="covered" for I in Items),
		current={K:V for K,V in Current.items() if K in SCOPE or K in LINKS or K=="registered"} if Current else None)


def document(Root, Name):
	reading.check_file(Root,Name)
	if(not re.search(r"(?i)\.(?:md(?: [a-z0-9_-]{1,32})?|markdown|txt|tex|texpart|typ|rst)$",Name)
		or local(Root,Name).stat().st_size>LIMIT):
		raise ValueError("expected readable research text: "+Name)


def claims(Root):
	Rows = reading.manifest_rows(Root,"state/claims.json",1_000_000,"mathdesk/claims-v1","claims")
	Index = {R["id"]:R for R in Rows}
	if(len(Index)!=len(Rows)):
		raise ValueError("ambiguous claim id")
	return Index


def start(Root, Request):
	if(set(Request)-{"title","items"} or not isinstance(Request["items"],list) or not Request["items"]):
		raise ValueError("start with title and a nonempty items array")
	if(local(Root,"state/lean-queue.json").exists()):
		raise ValueError("existing host queue: use its review tools, do not shadow it")
	Index = claims(Root)
	Seen = set()
	for Item in Request["items"]:
		if(not isinstance(Item,dict) or set(Item)-SCOPE):
			raise ValueError("start with scope only, not review outcomes")
		Key = require_text(Item["id"],"id",128)
		if(Key in Seen):
			raise ValueError("duplicate review id: "+Key)
		Seen.add(Key)
		for Field in ("section","title"):
			if(Field in Item):
				require_text(Item[Field],Field,180)
		if("claim" in Item):
			Row = Index[Item["claim"]]
			Names = [F["path"] for Role in ("proof","note") for F in Row["files"] if F["role"]==Role]
			if(not Names or Item.get("source",Names[0]) not in Names or Row.get("aliasOf")):
				raise ValueError("claim needs its own proof or note: "+Key)
			if("source" not in Item):
				document(Root,Names[0])
		elif("source" not in Item):
			raise ValueError("supply a claim or source for "+Key)
		for Field in ("source","original"):
			if(Field in Item):
				document(Root,Item[Field])
	return dict(schema=SCHEMA,title=require_text(Request.get("title","手稿审阅"),"title",140),
		items=Request["items"],active=Request["items"][0]["id"])


def registration(Root, Item, Index):
	Key = Item["registered"]
	Row = Index[Key]
	if(Key==Item.get("claim") or Row.get("aliasOf") or Row["kind"] not in ("lemma","result","counterexample","method")
		or not Row.get("binding") or result_record.drift(Row,Index)):
		raise ValueError("bind the new result version first")
	Paper = Item["paper"]
	Proof = next((F for F in Row["files"] if F["role"]=="proof" and F["path"]==Paper),None)
	if(not Proof or not Proof.get("sha256") or state.file_hash(local(Root,Paper))!=Proof["sha256"]):
		raise ValueError("registered proof does not match this revision")
	if(Item.get("decision")=="covered"):
		if(Row.get("formal")):
			# Use the same transitive source and prerequisite checks as the reader.
			Data = dict(schema="mathdesk/claims-v1",claims=list(Index.values()))
			Checked = result_record.checked_rows(Root,Data,Key)
			Code = next(R["check"]["code"] for R in Checked if R["id"]==Key)
			if(Code=="partial"):
				raise ValueError("partial coverage; record the remaining gap")
			if(Code not in ("strict","external")):
				raise ValueError("registered material has changed")
			return
		Progress = lean_step.progress(Root)[2]
		Check = Progress["checked"].get(Key,{})
		if(not isinstance(Check,dict) or Check.get("status")!="checked_targets" or Check.get("proof")!=Paper
			or Check.get("proof_sha256")!=Proof["sha256"] or Check.get("claim")!=Key
			or (Progress.get("current") or {}).get("claim")==Key or Key in Progress.get("suspended",{})
			or ("inputs" in Check and not lean_step.fresh(Root,Check))):
			raise ValueError("check this version with lean --claim "+Key+" --proof "+Paper+" or record blocked")


def update(Root, Data, Request):
	if(set(Request)-{"id","decision","registered","reopen","prerequisite",*LINKS} or len(Request)<2):
		raise ValueError("send one id and the new document paths or decision")
	Item = next((I for I in Data["items"] if I["id"]==Request["id"]),None)
	if(not Item):
		raise ValueError("unknown manuscript")
	if("prerequisite" in Request):
		Key = require_text(Request["prerequisite"],"prerequisite",128)
		Stack = Data.get("return_to",[])
		if(len(Request)!=2 or Item.get("decision") or Key==Item["id"] or Key in Stack):
			raise ValueError("expected an acyclic in-batch dependency")
		if(Stack and Stack[-1]==Item["id"] and Data["active"]==Key):
			return []
		Other = next((I for I in Data["items"] if I["id"]==Key),None)
		if(Data.get("active")!=Item["id"] or not Other or Other.get("decision") not in (None,"blocked")):
			raise ValueError("visit a pending or blocked prerequisite of the active paper")
		if(Other.get("decision")):
			Data.setdefault("previous",[]).append(Other.copy())
			for Field in ("decision","report","registered"):
				Other.pop(Field,None)
		Data.setdefault("return_to",[]).append(Item["id"])
		Data["active"] = Key
		return []
	if("reopen" in Request):
		if(len(Request)==2 and Request["reopen"] is True and Data.get("active")==Item["id"] and not Item.get("decision")):
			return []
		Current = summary(Data)["current"]
		if(len(Request)!=2 or Request["reopen"] is not True or Item.get("decision")!="blocked"
			or Data.get("return_to") or (Current and Current.get("audit"))):
			raise ValueError("reopen a blocked item between manuscripts, not during an active review")
		Data["active"] = Item["id"]
		Data.setdefault("previous",[]).append(Item.copy())
		for Field in ("decision","report","registered"):
			Item.pop(Field,None)
		return []
	for Key,Value in Request.items():
		require_text(Value,Key)
	if(all(Item.get(K)==V for K,V in Request.items())):
		return []
	if(Item.get("decision") or (Data.get("active") or summary(Data)["current"]["id"])!=Item["id"]):
		raise ValueError("not the current item; read brief before continuing")
	Index = claims(Root)
	Base = Index[Item["claim"]] if "claim" in Item else {}
	Sources = {Item.get("source"),Item.get("original"),*(F["path"] for F in Base.get("files",[]))}
	if("paper" in Request and Request["paper"]!=Item.get("paper")):
		Item.pop("registered",None)
	Item.update(Request)
	Decision = Item.get("decision")
	if(not Item.get("audit") or ("decision" in Item and Decision not in ("covered","blocked","archive"))):
		raise ValueError("record an audit first; choose covered, blocked or archive")
	Names = [Item[K] for K in LINKS if K in Item]
	if(len(set(Names))!=len(Names) or Sources.intersection(Names)):
		raise ValueError("keep the original, audit, revision and report separate")
	for Name in Names:
		document(Root,Name)
	if(bool(Decision)!=bool(Item.get("report")) or (Decision=="archive" and "paper" in Item)):
		raise ValueError("pair each decision with a report; never discard a retained paper")
	if(Decision=="covered" and not Item.get("registered")):
		raise ValueError("covered requires the registered revision and its checked targets")
	if("registered" in Item):
		if(not Item.get("paper")):
			raise ValueError("supply the paper path before its registration")
		registration(Root,Item,Index)
	if(Decision):
		Data["active"] = (Data["return_to"].pop() if Data.get("return_to") else
			next((I["id"] for I in Data["items"] if not I.get("decision")),None))
	Target = Base or Index.get(Item.get("registered"))
	if(not Target):
		return []
	return [dict(path=Item[K],claims=[Target["id"]],group=Group,title=Target["title"][:160]+" · "+Label,usage=Usage)
		for K,(Group,Label,Usage) in LINKS.items() if K in Item]


def apply(Root, Request):
	if(not isinstance(Request,dict)):
		raise ValueError("expected review JSON")
	with state.writer_lock(local(Root,".research-state/claims.lock")):
		Target,Old,Data = load(Root)
		Links = []
		if("items" in Request):
			if(Data is not None):
				Scope = [{K:V for K,V in I.items() if K in SCOPE} for I in Data["items"]]
				if(Request["items"]!=Scope or Request.get("title","手稿审阅")!=Data.get("title")
					or set(Request)-{"title","items"}):
					raise ValueError("different review batch exists; preserve it and reconcile scope")
				return summary(Data)
			Data = start(Root,Request)
		elif(Data is None):
			raise ValueError("initialize the authorized review batch first")
		else:
			Links = update(Root,Data,Request)
		Body = state.json_bytes(Data)
		if(len(Body)>LIMIT):
			raise ValueError("batch exceeds MathDesk limit")
		if(Links):
			reading.merge(Root,Links,KeepMetadata=True)
		if(Body!=Old):
			state.atomic_write(Target,Body,Old)
		return summary(Data)
