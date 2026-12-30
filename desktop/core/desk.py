"""Fixed local operations for MathDesk. Never imports anything from a project."""
from datetime import datetime
import json
import re
from pathlib import Path
import sys
import uuid

# A source checkout separates the desktop adapter from the shared reader.
# Portable builds ship both in core/.
Here = Path(__file__).resolve().parent
if(Here.parent.name=="desktop" and not (Here/"project_view.py").is_file()):
	sys.path[:0] = [str(Here),str(Here.parents[1]/"core")]
	import desk_runtime
	sys.path.insert(0,str(desk_runtime.WORKFLOW))

import claims
import project_view
from project_view import snapshot, catalogue
import project_modules as modules
import library
import math_harness as harness
import start_project
import versions


def reveal(Root,Name):
	# Select the file in its folder. Never run it or invoke its default handler.
	Item = harness.local(Root,Name)
	if(any(P.startswith(".") for P in Name.split("/")) or not library.reader_file(Name) or not Item.is_file()
		or any(library.skip_folder(Root / P) for P in Item.relative_to(Root).parents if P.parts)):
		raise ValueError("请选择当前项目内的普通材料")
	import os, subprocess
	subprocess.Popen([os.path.join(os.environ["WINDIR"],"explorer.exe"),"/select,",str(Item)],
		stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	return {}


def dispatch(Request, Cache):
	if(Request["op"] in ("snapshot","catalogue","search","board-versions","board-reuse")):
		with modules.snapshot():
			return handle(Request,Cache)
	return handle(Request,Cache)


def handle(Request, Cache):
	Op = Request["op"]
	if(Op=="app-update"):
		import desktop_release
		return desktop_release.latest(Request.get("confirm") is True)
	Root = Path(Request["root"])
	if(not Root.is_absolute() or not Root.is_dir()):
		raise ValueError("项目位置不可访问. 请选择本地文件夹.")
	if(Op=="storage"):
		import desk_storage
		return desk_storage.execute(Cache,Root,Request["storage"],
			Source=Path(Request["source"]) if Request.get("source") else None,Confirm=Request.get("confirm"))
	if(Op=="flow"):
		import delivery_flow as flow
		Body = Request["flow"]
		if(Body["operation"] in flow.NETWORK):
			import github_board
			Config = github_board.dispatch(Root,dict(op="board-status"),Cache)["config"]
			if(not Config or Config!=Request.get("config") or Config["repo"]!=Body["repository"]):
				raise ValueError("请核对工作台当前连接的账号和仓库")
		else:
			Config = None
		Reply = flow.execute(Root,Body,Cache=Cache,Confirm=Request.get("confirm"),Connection=Config,
			Source=Path(Request["source"]) if Request.get("source") else None,
			Output=Path(Request["output"]) if Request.get("output") else None)
		if(Reply.get("routeDifference") or Reply.get("appendixDifference")):
			# The native error channel carries text only. Preserve the comparison fields.
			Reply["notice"] = Reply.pop("error")
		return Reply
	if(Op=="route-origin"):
		return versions.proposal_origin(Root,Request["claim"])
	if(Op=="route-update"):
		import research_routes
		return research_routes.connect(Root,Request["map"])
	if(Op=="assembly-prepare"):
		import proof_assembly
		harness.require_text(Request["version"],"version",64)
		return proof_assembly.prepare(Root,Request["claim"],Request["version"])
	if(Op.startswith("board-")):
		import github_board
		return github_board.dispatch(Root,Request,Cache)
	if(Op.startswith("review-")):
		import collab
		return collab.dispatch(Root,Request,Cache)
	if(Op == "init"):
		Title = start_project.one_line(Request["title"])
		Question = start_project.one_line(Request["question"])
		Background = Request.get("background","").strip()
		Root = start_project.initialize(Root,Title,Question,"zh",Background)
	if(Op in ("init","snapshot")):
		return project_view.read(Root,Cache,Summary=Request.get("summary") is True,
			Survey=Request.get("survey") is True,Reviews=Request.get("reviews") is True)
	if(Op=="catalogue"):
		return catalogue(Root)
	if(Op in ("writing-check","writing-select","writing-import","writing-update")):
		import writing
		return writing.dispatch(Cache,Request)
	if(Op=="toolkit"):
		import desk_runtime
		return desk_runtime.toolkit(Cache)
	if(Op=="standards"):
		# One fixed, bundled text shared with the agent; never load project instructions.
		return dict(text=(start_project.REFERENCES/"research-standards.md").read_text(encoding="utf-8"))
	if(Op=="publication"):
		import publication
		return publication.inspect(Root)
	if(Op=="survey-history"):
		import research_notes
		return research_notes.archive(Root,Request["key"])
	if(Op=="source-url"):
		import os
		from urllib.parse import urlsplit
		Url = Request["url"]
		Parts = urlsplit(Url)
		if(not re.fullmatch(r'https?://[^\s"<>\\]+',Url) or not Parts.hostname or Parts.username is not None
			or Parts.password is not None or any(ord(C)<32 for C in Url)):
			raise ValueError("只支持 HTTP(S) 文献地址")
		os.startfile(Url)
		return True
	if(Op=="guide"):
		return start_project.hints("zh")
	if(Op=="read"):
		Name = Request["path"]
		Pathname = library.checked(Root, Name)
		Info = Pathname.stat()
		Body = library.read(Root, Name, Expected=Request.get("proofDigest"))
		if("proofLine" in Request):
			Line = int(Request["proofLine"])
			if(Line<1 or Line>1+Body.count("\n")):
				raise ValueError("证明定位超出原文范围")
			Offset = 0
			for _ in range(Line-1):
				Offset = Body.index("\n",Offset)+1
			return dict(path=Name, text=Body[Offset:Offset+64000], total=len(Body), offset=Offset, stamp=str(Info.st_mtime_ns))
		Offset = int(Request.get("offset",0))
		return dict(path=Name, text=Body[Offset:Offset+64000], total=len(Body), stamp=str(Info.st_mtime_ns))
	if(Op=="reveal"):
		return reveal(Root,Request["path"])
	if(Op=="search"):
		Offset = max(0,int(Request.get("offset",0)))
		Hits = []
		Query = harness.require_text(Request["query"],"关键词",180).strip().casefold()
		if((Root/"state/claims.json").is_file() or modules.enabled(Root)):
			with modules.snapshot() as CacheView:
				Project = snapshot(Root,Summary=True,Recovery=CacheView)
			Hits = [dict(path="@"+R["id"],title=Project["reading"][R["id"]]["title"],
				snippet=R["text"][:128],line=0) for R in Project["claims"]
				if R["kind"]!="handoff" and Query in (R["title"]+" "+R["text"]).casefold()]
		Page = Hits[Offset:Offset+50]
		Results = library.search(Root,Cache,Request["query"],max(0,Offset-len(Hits)),50-len(Page))
		Results["results"] = Page+Results["results"]
		Results["more"] |= len(Hits)>Offset+50
		return Results
	if(Op=="annotate"):
		Name = Request["path"]
		Body = harness.require_text(Request["text"],"批注",8000)
		if(str(library.checked(Root, Name).stat().st_mtime_ns) != Request["stamp"]):
			raise ValueError("原文已经变化. 请保留批注并对照新版, 再决定是否写入.")
		Today = datetime.now().astimezone().isoformat(timespec="seconds")
		Dest = "notes/annotations/"+uuid.uuid4().hex[:12]+".md"
		Item = harness.local(Root, Dest)
		Item.parent.mkdir(exist_ok=True,parents=True)
		with Item.open("x",encoding="utf-8",newline="\n") as Out:
			Out.write(f"# 批注 · {Name}\n\n{Today} · 原文时间戳 {Request['stamp']}\n\n{Body.strip()}\n")
		return Dest
	if(Op=="record"):
		return harness.record(Root, Request["note"])
	if(Op=="register"):
		return claims.register(Root,Request)
	if(Op=="history"):
		return versions.history(Root)
	if(Op=="diff"):
		return versions.difference(Root,Request["path"],Request["revision"])
	if(Op=="commit"):
		return versions.save(Root,Request["paths"],Request["message"],Request["base"])
	if(Op=="export"):
		Current = snapshot(Root,Summary=True)
		Row = next((R for R in Current["claims"] if R["id"]==Request["id"]), None)
		if(not Row or [R for R in Current["claims"] if R["id"] in Row["closure"]] != Request["selection"]):
			raise ValueError("所选条目或依赖已有变化, 先刷新并对照")
		return claims.export(Root, Current, Request["id"], Request["output"])
	raise ValueError("未知操作")


if __name__ == "__main__":
	try:
		Reply = dispatch(json.loads(sys.stdin.buffer.read()),Path(sys.argv[1]))
	except Exception as Error:
		Reply = dict(error=str(Error))
	sys.stdout.buffer.write(json.dumps(Reply,ensure_ascii=False).encode("utf-8"))
