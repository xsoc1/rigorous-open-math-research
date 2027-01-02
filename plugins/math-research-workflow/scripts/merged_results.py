"""Read a merged research tree, or reconcile two additive indexes on stdout. Never writes a checkout."""
import argparse
import json
from pathlib import Path

from agent_review import ensure, parse, read, safe_name
import reading_materials as materials
import research_notes as notes
import result_record as results
import verification_note
import project_modules as modules
from review_evidence import DELIVERABLE, appendix

CLAIMS = "state/claims.json"
READING = "state/materials.json"


def path(Name):
	safe_name(Name)
	ensure(not any(P.casefold() in (".git",".research-state") for P in Name.split("/")),"不可使用私有路径")
	return Name


def document(Root, Name):
	P = materials.local(Root,path(Name))
	Data = parse(read(P)) if P.exists() else None
	if(Name==CLAIMS and modules.enabled(Root)):
		return results.catalog(Root,Data)
	if(Name==READING and modules.enabled(Root)):
		if(Data is not None):
			ensure(Data.get("schema")==materials.SCHEMA,"材料清单格式有误")
		return materials.manifest(modules.extend(Root,Name,Data["items"] if Data else []))
	return Data


def index(Data):
	if(Data is None):
		return {}
	return {R["id"]:R for R in results.records(Data,path)}


def reading(Data, Keys):
	if(Data is None):
		return {}
	ensure(Data.get("schema")==materials.SCHEMA,"材料清单格式有误")
	Out = {}
	for Item in Data["items"]:
		Name = path(materials.fields(Item,Keys))
		ensure(Name not in Out,"重复材料路径: "+Name)
		Out[Name] = Item
	return Out


def combine(Base, Left, Right):
	"""Only add complete records. No last-writer-wins, rebinding or rewriting existing nodes."""
	Roots = (Base,Left,Right)
	ensure(not any(modules.names(R) for R in Roots),"独立成果目录由 Git 合并，不要回写汇总清单")
	Docs = [document(R,CLAIMS) for R in Roots]
	Indexes = [index(D) for D in Docs]
	ensure(Docs[1] and Docs[2],"两边都需要命题清单")
	ensure(all(not D or D.keys()=={"schema","claims"} for D in Docs),"额外清单字段需人工处理")
	Raw = [{R["id"]:R for R in D["claims"]} if D else {} for D in Docs]
	A,B,C = Raw
	for K,V in A.items():
		ensure(B.get(K)==C.get(K)==V,"旧项被修改或撤回, 请另立修订: "+K)
	for K in B.keys() & C.keys():
		ensure(B[K]==C[K],"同编号不同内容: "+K)
	Joined = B | C
	for K,Row in Joined.items():
		ensure(all(P in Joined for P in Row.get("needs",[])),"缺前提: "+K)
		if(K not in A and Row["kind"] in DELIVERABLE):
			ensure(Row.get("binding") and not results.drift(Row,Joined) and
				any(F["role"]=="proof" and F.get("sha256") for F in Row["files"]),"新增项须先绑定证明: "+K)
	# A path shared by distinct claims must still refer to one exact original.
	Files,Reading = {},{}
	Original = {}
	Paths = {}
	for Number,(R,I,D) in enumerate(zip(Roots,Indexes,Docs)):
		Links = reading(document(R,READING),I.keys())
		if(Number==0):
			Original = Links
		else:
			ensure(Original.keys()<=Links.keys() and all(set(V["claims"])<=set(Links[K]["claims"]) for K,V in Original.items()),
				"材料关联被移除, 请核对用途")
		for Name,Item in Links.items():
			Previous = Reading.setdefault(Name,dict(Item))
			ensure(dict(Previous,claims=[])==dict(Item,claims=[]),"材料版本或用途不同: "+Name)
			Previous["claims"] = list(dict.fromkeys(Previous["claims"]+Item["claims"]))
		Names = set(Links)|{F["path"] for V in I.values() for F in V["files"]}
		for Name in Names:
			ensure(Paths.setdefault(Name.casefold(),Name)==Name,"路径大小写冲突: "+Name)
			P = materials.local(R,Name)
			ensure(P.is_file(),"缺少原件: "+Name)
			if(Name in Files):
				ensure(Files[Name].read_bytes()==P.read_bytes(),"原件内容冲突: "+Name)
			Files[Name] = P
		Added = [K for K,V in I.items() if K not in A and V["kind"] in DELIVERABLE]
		if(Added):
			Evidence = results.evidence(R,D,"*")
			for K in Added:
				Info = Evidence.get(K)
				ensure(Info and not Info["issues"] and Info["code"]!="stale","新项原件或依赖失效: "+K)
	return {CLAIMS:dict(Docs[1],claims=list(Joined.values())),READING:materials.manifest(list(Reading.values()))}


def challenged(Rows):
	return {L["id"] for R in Rows.values() for L in R.get("links",[]) if L["type"] in ("corrects","refutes")}


def changes(Before, After, Paths):
	"""Seed by actual proof/source changes, not titles or navigation edits."""
	Seeds = challenged(Before)^challenged(After)
	for K in Before.keys()|After.keys():
		if(K not in Before or K not in After or results.signature(Before[K])!=results.signature(After[K])
			or Before[K].get("aliasOf")!=After[K].get("aliasOf")
			or Before[K].get("binding")!=After[K].get("binding")
			or any(F["path"] in Paths for F in After[K]["files"])):
			Seeds.add(K)
	return Seeds


def catalog(Local, Remote, Different, Incoming=None, Drift=(), Concern=(), *, Lean=()):
	Seeds = changes(Local,Remote,Different)|set(Lean)
	Concern = set(Concern)|challenged(Local)|challenged(Remote)
	Dirty = Seeds|Concern|set(Drift)
	Affected = set(notes.downstream(Local,Dirty,Evidence=True))|set(notes.downstream(Remote,Dirty,Evidence=True))
	Rows = []
	for K in dict.fromkeys([*Remote,*Local,*((Incoming or {}).keys())]):
		L,R = Local.get(K),Remote.get(K)
		V = R or L or Incoming[K]
		if(Incoming is not None and K not in Incoming):
			continue
		State = ("合入时已移除" if Incoming and not L and not R else "合入后已变化" if K in Drift else "仅本地" if not R else "仅 GitHub" if not L else
			"版本不同" if K in Seeds else "关联依据待核" if K in Concern else "前提待核" if K in Affected else "两端一致")
		Rows.append(dict(id=K,title=V["title"],text=V["text"],kind=V["kind"],needs=V["needs"],status=State,
			localText=L["text"] if L and L["text"]!=V["text"] else "",
			mergedText=Incoming[K]["text"] if Incoming and Incoming[K]["text"]!=V["text"] else "",
			proofs=[dict(path=F["path"],locator=F["locator"]) for F in V["files"] if F["role"]=="proof"],
			checkable=bool(L and R and K not in Affected and V["kind"] in DELIVERABLE and not V.get("aliasOf"))))
	return Rows


def reuse(Root, Key):
	Data = document(Root,CLAIMS)
	Rows = index(Data)
	ensure(Key in Rows and Rows[Key]["kind"] in DELIVERABLE and not Rows[Key].get("aliasOf"),"请选择实际成果")
	Parents = set()
	Todo = [Key]
	while(Todo):
		K = Todo.pop()
		if(K in Parents or K not in Rows):
			continue
		Parents.add(K)
		Todo.extend(results.evidence_needs(Rows[K]))
	Subset = [dict(R) for K,R in Rows.items() if K in Parents]
	for R in Subset:
		R.pop("links",None)
	results.resolve(Root,Subset,materials.local,Rows.values())
	Reasons = [K+" · 已有更正或反驳，请先核对修订" for K in sorted(challenged(Rows)&Parents)]
	Chain = []
	for R in Subset:
		K,Info = R["id"],R["check"]
		Proofs = [F for F in R["files"] if F["role"]=="proof" and F["locator"].strip() and F["state"]=="same"]
		Chain.append(dict(id=K,title=R["title"],text=R["text"],needs=R["needs"],proofs=Proofs,
			version=R.get("binding",{}).get("content"),level=Info.get("tierLabel","未外部复核"),scope=Info.get("scope",""),
			verification=Info["label"],appendix=appendix(Info)))
		Reasons.extend(R["issues"])
		if(R.get("route_issue")):
			Reasons.append(R["route_issue"])
		if(R.get("aliasOf") or not R.get("binding") or not Proofs or not R["text"].strip()):
			Reasons.append(K+" · 缺独立绑定的陈述或证明定位")
		if(Info.get("tier")=="lean" and R.get("binding",{}).get("version")!=2):
			Reasons.append(K+" · 旧版复核须重新比对整项陈述和证明定位")
		if(not verification_note.recorded(R) and (Info.get("tier")!="lean" or Info["code"] not in ("strict","external"))):
			Reasons.append(K+" · "+Info["label"]+"，不能作为整项 Lean 依据")
		if(Info.get("appendix",{}).get("missing")):
			Reasons.append(K+" · 复核附录不全")
	Links = reading(document(Root,READING),Rows.keys())
	Related = [V for N,V in Links.items() if Key in V["claims"] and materials.local(Root,N).is_file()]
	Status = "仅供研究" if Reasons else "按已核范围引用"
	if(not Reasons and any(verification_note.recorded(R) for R in Subset)):
		Status = "可按作者登记的范围引用"
	if(not Reasons and any(R["check"]["code"]=="external" for R in Subset)):
		Status = "须保留外部假设"
	return dict(id=Key,status=Status,chain=Chain,reading=Related,blockers=list(dict.fromkeys(Reasons)),
		downstream=[P for P in notes.downstream(Rows,[Key]) if P!=Key])


def main():
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--project",type=Path,default=Path.cwd())
	Mode = Parser.add_mutually_exclusive_group()
	Mode.add_argument("--claim")
	Mode.add_argument("--search",default="")
	Mode.add_argument("--combine",nargs=3,type=Path,metavar=("BASE","LEFT","RIGHT"))
	Args = Parser.parse_args()
	Root = Args.project.resolve(strict=True)
	if(Args.combine):
		Result = combine(*(R.resolve(strict=True) for R in Args.combine))
	elif(Args.claim):
		Result = reuse(Root,Args.claim)
	else:
		Rows = index(document(Root,CLAIMS))
		Result = dict(research=notes.summary(Root),matches=[dict(id=K,title=R["title"],text=R["text"],needs=R["needs"])
			for K,R in Rows.items() if not R.get("aliasOf") and Args.search.casefold() in (K+" "+R["title"]+" "+R["text"]).casefold()])
	print(json.dumps(Result,ensure_ascii=False,indent=2))


if(__name__=="__main__"):
	main()
