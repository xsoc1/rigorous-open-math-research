"""Read-only projection of authored records; only claims.collect decides Lean coverage."""
from collections import Counter
import csv
import io
import json
import re

import library
from reading_materials import local

BATCH = "state/review-batch.json"
QUEUE = "state/lean-queue.json"
PROGRESS = "state/lean-progress.json"
KINDS = ("lemma","result","counterexample","method")


def optional(Root, Name):
	Path = library.checked(Root,Name)
	if(not Path.exists()):
		return {}
	Data = json.loads(library.read(Root,Name))
	if(not isinstance(Data,dict) or not Data):
		raise ValueError(Name+" 格式不正确")
	return Data


def frozen_queue(Root, Queue, Key):
	"""Legacy hosts keep the scope in a reading map, not in the larger Lean queue."""
	Entries = {V["id"]:V for V in Queue["items"]}
	if(len(Entries)!=len(Queue["items"])):
		raise ValueError("旧队列有重复条目")
	Reviews = Queue[Key]
	History = local(Root,"state/history")
	Matches = []
	for Folder in History.iterdir():
		if(Folder.name.startswith(".")):
			continue
		Name = "state/history/"+Folder.name+"/reading-map.tsv"
		if(not library.checked(Root,Name).is_file()):
			continue
		Table = csv.DictReader(io.StringIO(library.read(Root,Name)),delimiter="\t")
		Selected = [R for R in Table if R["kind"]=="manuscript"]
		ById = {R["original_id"]:R for R in Selected}
		if(len(ById)==len(Selected)==int(Key[6:]) and Reviews.keys()<=ById.keys()<=Entries.keys()
			and all(Entries[K]["path"]==R["original"] for K,R in ById.items())):
			Matches.append(ById)
	if(len(Matches)!=1):
		raise ValueError("无法唯一对应审稿队列和阅读版清单")
	Editions = Matches[0]
	Steps = Counter(P["id"] for P in Queue.get("proofs",{}).values())
	Items = []
	for K in Entries:
		if(K not in Editions):
			continue
		R = Editions[K]
		V = Reviews.get(K,{})
		Done = Queue.get("decisions",{}).get(K,{})
		Items.append(dict(id=K,claim=R["current_id"],source=R["reading"],original=R["original"],
			section=R["section"],paper=V.get("paper"),audit=V.get("audit"),report=V.get("report"),
			registered=V.get("registered"),decision=Done.get("decision"),steps=Steps[K]))
	return dict(title="手稿审阅",items=Items,active=Queue.get("active"))


def scope(Root, Rows):
	Batch = optional(Root,BATCH)
	if(Batch):
		if(Batch.get("schema")!="mathdesk/review-batch-v1"):
			raise ValueError("请检查 "+BATCH+" 的版本")
		return Batch,False
	Queue = optional(Root,QUEUE)
	Keys = [K for K in Queue if re.fullmatch(r"review[1-9]\d*",K)]
	if(Keys):
		if(len(Keys)!=1):
			raise ValueError("存在多个旧审稿批次, 请用 "+BATCH+" 指定范围")
		return frozen_queue(Root,Queue,Keys[0]),False
	# A proof may contain many propositions. Count declarations, not files, here.
	Items = [dict(id=R["id"],claim=R["id"]) for R in Rows.values()
		if R["kind"] in KINDS and any(F["role"] in ("proof","note") for F in R["files"])]
	return dict(title="命题审阅",items=Items),True


def document(Row, Roles):
	for Role in Roles:
		for File in Row.get("files",[]):
			if(File["role"]==Role):
				return File["path"]
	return ""


def coverage(Result, Paths, Revised, Decision, Issues):
	Code = Result.get("check",{}).get("code","none")
	Proof = Paths.get("paper" if Revised else "source")
	Bound = any(F["role"]=="proof" and F["path"]==Proof for F in Result.get("files",[]))
	if(Revised and Result and not Bound):
		Issues.append("稿件与登记不符")
		Code = "stale"
	if(Code in ("strict","external") and (not Bound or Decision in ("blocked","archive"))):
		Code = "stale"
	if(Result and Result["kind"] not in KINDS):
		Code = "stale"
	if(Code in ("stale","withdrawn")):
		Issues.append("登记需重核")
	return Code


def project(Root, Data, Targeted=False):
	Rows = {R["id"]:R for R in Data["claims"]}
	Files = {F["path"]:F for F in Data["files"] if not F.get("hidden") and not F.get("external") and F["size"]}
	Batch, Implicit = scope(Root,Rows)
	Progress = optional(Root,PROGRESS)
	if(Progress and (Progress.get("schema")!="lean-progress/v1" or not isinstance(Progress.get("checked"),dict))):
		raise ValueError("请检查 "+PROGRESS)
	Current = Progress.get("current") or {}
	Seen = set()
	Items = []
	if(not isinstance(Batch["items"],list)):
		raise ValueError("审稿清单必须是数组")
	if(Targeted):
		# Recheck the precise batch inputs, including new/unregistered manuscripts.
		Names = {I.get(K) for I in Batch["items"] for K in ("source","original","audit","paper","report")}
		Names.update(F["path"] for R in Rows.values() for F in R["files"] if F["role"] in ("proof","review","note"))
		Missing = [N for N in Names if isinstance(N,str) and N not in Files and library.reader_file(N)]
		Extra = library.priority(Root,sorted(Missing))
		Docs = [D for D in library.documents(Extra,Data["claims"]) if not D.get("hidden") and not D.get("external") and D["size"]]
		Data["files"].extend(Docs)
		Files.update({D["path"]:D for D in Docs})
		if(not Implicit):
			Stamps = {D["path"]:(D["stamp"],D["size"]) for D in Data["files"]}
			for Name,Info in library.reading_links(Root,Stamps,Data["claims"],Data["warnings"],Partial=True).items():
				if(Name in Files):
					Files[Name]["related"] = Info
	for Item in Batch["items"]:
		K = Item["id"]
		if(not isinstance(K,str) or not K.strip() or K in Seen):
			raise ValueError("审稿条目标识为空或重复")
		Seen.add(K)
		Base = Item.get("claim") or ""
		Row = Rows.get(Base,{})
		Source = Item.get("source") or document(Row,("proof","note"))
		Paper = Item.get("paper")
		Registered = Item.get("registered") or ""
		Decision = Item.get("decision") or ""
		if(Decision not in ("","covered","blocked","archive")):
			raise ValueError("未知审稿结论: "+K)
		# Don't carry a previous seal over to an unregistered manuscript.
		Target = Registered or ("" if Paper else Base)
		Result = Rows.get(Target,{})
		Issues = []
		if((Base and not Row) or (Registered and not Result)):
			Issues.append("命题未登记")
		Paths = {}
		Review = next((F["path"] for F in Row.get("files",[]) if F["role"]=="review"
			and F["state"]=="same" and F["path"] in Files),None)
		for Field,Label,Name in (
			("source","阅读版",Source),("original","原稿",Item.get("original")),
			("audit","审核记录",Item.get("audit") or (Review if Implicit else None)),("paper","修订稿",Paper),
			("report","覆盖说明",Item.get("report"))):
			if(Name and Name in Files and library.reader_file(Name)):
				Paths[Field] = Name
			elif(Name or Field=="source"):
				Issues.append(Label+"不可读")
		if(Paper and Paper in (Source,Item.get("original"))):
			Paths.pop("paper",None)
			Issues.append("修订稿与原稿同路径")
		if(Row and not any(F["path"]==Source and F["role"] in ("proof","note") for F in Row["files"])):
			Issues.append("阅读版与命题不符")
		Code = coverage(Result,Paths,bool(Paper or Registered),Decision,Issues)
		if(Decision and "report" not in Paths):
			Issues.append("缺少覆盖说明")
		if(Decision=="covered" and (not Registered or "paper" not in Paths)):
			Issues.append("缺少修订登记")
		if(Decision=="archive" and Paper):
			Issues.append("已有修订稿, 请核对归档依据")
		Audited = "audit" in Paths or Implicit and Row.get("check",{}).get("analysis")=="有复审记录"
		if((Decision or Paper) and not Audited):
			Issues.append("缺少审核记录")
		Checked = Progress.get("checked",{}).get(Target,{})
		InProgress = bool(Target and Current.get("claim")==Target)
		Title = Item.get("title") or Data["reading"].get(Base,{}).get("title") or Source or K
		Section = Item.get("section","")
		PaperTitle = Files.get(Paths.get("paper"),{}).get("related",{}).get("title") or Result.get("title","")
		if(not isinstance(Title,str) or not isinstance(Section,str)):
			raise ValueError("题名或专题格式不符")
		Items.append(dict(id=K,title=Title,paperTitle=PaperTitle if Paper else "",section=Section,claim=Base if Row else "",
			registered=Registered if Result else "",paths=Paths,active=K==Batch.get("active") or InProgress,
			audited=Audited,decision=Decision,lean=Code,steps=int(Item.get("steps",0)),
			targets=int(Checked.get("count",0)),pending=InProgress,issues=Issues))
	if(Batch.get("active") and Batch["active"] not in Seen):
		raise ValueError("当前项不在审稿范围内")
	Title = Batch.get("title") or "手稿审阅"
	if(not isinstance(Title,str)):
		raise ValueError("批次题名格式不符")
	return dict(title=Title,implicit=Implicit,items=Items)


def read(Root, Data, Targeted=False):
	try:
		return project(Root,Data,Targeted)
	except (OSError,ValueError,TypeError,KeyError,AttributeError,csv.Error,RecursionError,OverflowError) as Error:
		return dict(error="审稿清单暂不可读: "+str(Error))
