"""Local scheduling only. A handoff never grants review, runs a model or sends files."""
import json
import os
from pathlib import Path
import re

from reading_materials import local
import research_state as state

PHASES = {
	"blind":"交给非作者盲读类型与定义", "blind_sent":"等待类型盲读回执",
	"compare":"核对盲读回执，准备复查所选声明", "paper":"请另一位非作者复查所选声明",
	"paper_sent":"等待声明复查回执", "seal":"复查两份回执并封装",
	"bind":"将正式封装绑定到新版本", "revise":"先按退修意见修订原稿",
	"supply":"先补齐独审所缺材料",
	"receipt":"独审已返回但回执未通过，先核对原始答复和接收要求",
}
FOLDER = ".research-state/lean-handoff"


def capability(Tools=None):
	"""Only advertised tools count. A coordinator must still attest real isolation and return."""
	Inventory = Tools if Tools is not None else os.environ.get("MATHDESK_HOST_TOOLS","")
	Names = set(re.split(r"[\s,]+",Inventory))
	if({"multi_agent_v1__spawn_agent","multi_agent_v1__wait_agent"}<=Names):
		return dict(route="native",adapter="multi_agent_v1__spawn_agent",fork_context=False)
	if("collaboration.spawn_agent" in Names):
		return dict(route="native",adapter="collaboration.spawn_agent",fork_turns="none")
	if(Names.intersection({"mathdesk.external/v1","subagent","subagent_codex"})):
		return dict(route="witness",adapter="mathdesk.external/v1",
			next="须能见证全新只读会话及真实回传，否则交协调者；不可使用继承上下文的会话。")
	return dict(route="coordinator",next="未确认独立会话能力，保留本机交接，等待协调者。")


def request(Goal):
	return dict(schema="mathdesk/review-request-v1",claim=Goal["claim"],run=Goal["run"],
		targets=Goal["targets"],target_list_sha256=Goal["target_list_sha256"],count=Goal["count"],
		proof=Goal.get("proof"),proof_sha256=Goal.get("proof_sha256"),batch="development-result.json",
		phase="author",next="在原项目用 delivery 核对当前登记、前提和批次。未派审。")


def enqueue(Directory, Goal, Tools):
	"""One immutable receipt per completed batch. The existing progress log owns the queue."""
	Name = Directory/"review-request.json"
	state.preserve_blob(Name,state.json_bytes(request(Goal)))
	return dict(request=str(Name),**capability(Tools))


def token(Root, Key):
	return local(Root,FOLDER+"/"+Key+".json")


def pointer(Root, Row):
	"""A pointer may suggest the next step, never certify an assertion."""
	Pathname = token(Root, Row["id"])
	Raw = state.read_optional(Pathname)
	if(Raw):
		Tip = json.loads(Raw)
		if(Tip.get("version")==Row.get("binding",{}).get("content") and Tip.get("version")
			and Tip.get("claim")==Row["id"] and Tip.get("phase") in PHASES):
			state.require_hash(Tip["packet"])
			return Tip


def hints(Root, Rows):
	"""Only consult handoffs inside this project. Do not follow paths supplied by a checkout."""
	Home = local(Root,FOLDER)
	if(not Home.is_dir()):
		return {}
	Index = {R["id"]:R for R in Rows}
	Out = {}
	for File in sorted(Home.glob("*.json")):
		Row = Index.get(File.stem)
		if(Row and (Tip:=pointer(Root,Row))):
			Out[File.stem] = Tip
	return Out


def remember(Project, Plan, Key, Packet, Phase, Previous=None, Reviewer=None, Issue=None):
	"""Advance a local cursor only for the version actually being reviewed."""
	if("catalog" not in Plan):
		return
	import agent_review as review
	Root = Project if Plan["catalog"]=="." else local(Project,Plan["catalog"])
	Rows = review.claims(Root)["claims"]
	Row = next((R for R in Rows if R["id"]==Key),None)
	if(not Row or not Row.get("binding")):
		return
	Version = Row["binding"]["content"]
	state.require_hash(Version)
	state.require_hash(Packet)
	Tip = dict(claim=Key,version=Version,packet=Packet,phase=Phase)
	if(Reviewer):
		Tip["reviewer"] = Reviewer
	if(Phase=="receipt" and Issue=="quantifier_scope"):
		Tip["issue"] = Issue
	with state.writer_lock(local(Root,FOLDER+"/lock")):
		Old = pointer(Root,Row)
		if(Previous and Old!=Previous):
			return
		if(Old and Old["packet"]==Packet and Old["phase"] not in ("revise","supply","receipt")
			and list(PHASES).index(Old["phase"])>=list(PHASES).index(Phase)):
			return Old
		if(Phase in ("blind","paper")):
			# Only the explicit workspace can resolve this private reverse pointer.
			Link = local(Project,".research-state/review-links/"+Packet+".json")
			state.atomic_write(Link,state.json_bytes(dict(catalog=Plan["catalog"],claim=Key,version=Version)))
		state.atomic_write(token(Root,Key),state.json_bytes(Tip))
	return Tip


def feedback(Root, Row, Target, Receipt, Note):
	"""Keep a delayed comparison in the library, not in a newer packet's work queue."""
	Key = Row["id"]
	Item = local(Root,".research-state/lean-return/"+Key+".json")
	Version = Row.get("binding",{}).get("content")
	with state.writer_lock(local(Root,FOLDER+"/lock")):
		Current = pointer(Root,Row)
		if(Current and Current["packet"]!=Receipt["packet_sha256"]):
			return False
		Proofs = sorted(Target["proof_files"].values())
		with state.writer_lock(local(Root,".research-state/lean-return.lock")):
			Raw = state.read_optional(Item)
			if(Note):
				state.atomic_write(Item,state.json_bytes(dict(note=Note,version=Version,
					statement=Target["statement"],proofs=Proofs)),Raw)
			elif(Raw):
				Old = json.loads(Raw)
				if(Old.get("version",Version)==Version and Old["statement"]==Target["statement"] and Old["proofs"]==Proofs):
					Item.unlink()
	return True


def reviewer_event(Project, Action, Result, PacketPath):
	"""Exercises no approval logic. Called after the coordinator's real dispatch or receipt."""
	Project = Path(Project).resolve()
	Packet = Path(PacketPath).parent.name if Action=="dispatch" else Result["packet_sha256"]
	state.require_hash(Packet)
	Raw = state.read_optional(local(Project,".research-state/review-links/"+Packet+".json"))
	if(not Raw):
		return
	Link = json.loads(Raw)
	Root = Project if Link["catalog"]=="." else local(Project,Link["catalog"])
	Key = Link["claim"]
	Now = pointer(Root,dict(id=Key,binding=dict(content=Link["version"])))
	if(not Now or Now["packet"]!=Packet):
		return
	if(Action=="dispatch"):
		if(Now["phase"] not in ("blind","paper","receipt")):
			return
		# Older hosts provide only the packet path. The first dispatch already has a phase.
		Phase = Now["phase"]
		if(Phase=="receipt"):
			Phase = "blind" if Result["kind"]=="formal-readback" else "paper"
		Phase += "_sent"
	elif(Action=="invalid"):
		if(Now["phase"] not in ("blind_sent","paper_sent") or not Now.get("reviewer") or Now["reviewer"]!=Result["reviewer_id"]):
			return
		Phase = "receipt"
	elif(Result["verdict"]=="APPROVED"):
		Phase = "compare" if Result["kind"]=="formal-readback" else "seal"
	else:
		Phase = "supply" if Result["verdict"]=="INCOMPLETE" else "revise"
	remember(Project,Link,Key,Packet,Phase,Now,
		Reviewer=Result.get("reviewer_id") if Action=="dispatch" else None,Issue=Result.get("issue"))


def notify(Project, Action, Result, PacketPath=None):
	# Routing is advisory. Never lose an actual receipt if a local queue is locked.
	try:
		reviewer_event(Project,Action,Result,PacketPath)
	except (OSError,ValueError,KeyError,TypeError,AttributeError) as Error:
		Result["handoff_warning"] = str(Error)


def current_note(Note, Row):
	"""Never resolve a reviewer-supplied path outside the current claim's verified files."""
	if("limitations" in Note):
		Limits = Note["limitations"]
		Note = dict(Note,limitations=[S for S in Limits if isinstance(S,str)] if isinstance(Limits,list) else [])
	if("reasons" in Note):
		Reasons = Note["reasons"]
		Note = dict(Note,reasons=[dict(claim=C["claim"],reason=C["reason"]) for C in Reasons
			if isinstance(C,dict) and isinstance(C.get("claim"),str) and isinstance(C.get("reason"),str)]
			if isinstance(Reasons,list) else [])
	if(not isinstance(Note.get("findings"),list)):
		return Note
	Paths = {F["path"]:F.get("sha256") for F in Row["files"]
		if F["role"] in ("proof","lean","source","axioms") and F.get("state","same")=="same"}
	Display = []
	for Field in Note["findings"]:
		if(not isinstance(Field,dict) or not all(isinstance(Field.get(K),str) for K in ("label","change","problem"))):
			continue
		Item = {K:Field[K] for K in ("label","change","problem")}
		Location = Field.get("location")
		if(isinstance(Location,dict) and isinstance(Location.get("path"),str) and Location.get("digest")
			and Location["digest"]==Paths.get(Location["path"]) and type(Location.get("line")) is int
			and 0<Location["line"]<=999999999):
			Item["location"] = {K:Location[K] for K in ("path","line","digest")}
		Display.append(Item)
	return dict(Note,findings=Display,count=len(Display))


def returns(Root, Rows, Cache=None):
	"""Match the actual submitted proof, including pre-0.9.1 returns without a version."""
	Out = {}
	Index = {R["id"]:R for R in Rows if not R.get("aliasOf")}
	Home = local(Root,".research-state/lean-return")
	if(Home.is_dir()):
		for File in sorted(Home.glob("*.json"),key=lambda P:P.lstat().st_mtime_ns,reverse=True):
			Row = Index.get(File.stem)
			if(not Row):
				continue
			Last = json.loads(local(Root,".research-state/lean-return/"+File.name).read_bytes())
			Note = Last.get("note")
			if(not Note or Note["claim"]!=Row["id"] or Last["statement"]!=Row["text"]
				or Last.get("version") and Last["version"]!=Row.get("binding",{}).get("content")):
				continue
			Proofs = [F for F in Row["files"] if F["role"]=="proof"]
			Actual = [state.file_hash(local(Root,F["path"])) for F in Proofs]
			if(Actual and all(A and F.get("sha256",A)==A for A,F in zip(Actual,Proofs))
				and sorted(Actual)==Last["proofs"]):
				Out[Row["id"]] = current_note(Note,Row)
	if(Cache):
		import agent_review
		Raw = state.read_optional(agent_review.store(Cache,Root)/"returns.json")
		for Task in reversed(agent_review.parse(Raw).values() if Raw else []):
			for Key in Task["selected"]:
				if(Key in Index and Key not in Out):
					Note = agent_review.current_return(Root,Key,Cache)
					if(Note):
						Out[Key] = Note
	return Out


def successors(Rows):
	Children = {}
	for Row in Rows:
		if(Row.get("aliasOf") or Row["kind"] not in ("result","method","lemma","counterexample")):
			continue
		for Link in Row.get("links",[]):
			if(Link["type"]=="corrects"):
				Children.setdefault(Link["id"],[]).append(Row["id"])
	return Children


def replacements(Rows, Eligible):
	"""Ambiguous corrections, cycles and challenged successors require a decision."""
	Edges = successors(Rows)
	Contested = {L["id"] for R in Rows for L in R.get("links",[]) if L["type"]=="refutes"}
	Choices = {}
	for Key in Edges:
		Current, Seen = Key, set()
		while(Current not in Seen and len(Edges.get(Current,()))==1):
			Seen.add(Current)
			Current = Edges[Current][0]
		if(Current not in Edges and Current not in Contested and Current in Eligible):
			Choices[Key] = Current
	return Choices
