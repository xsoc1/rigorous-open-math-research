"""Rebuildable, per-user discovery index. No repo code or symbolic links."""
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

import math_harness as harness
import reading_materials as reading
from reading_materials import SKIP, instruction_file, reader_file

TEXT = harness.TEXT | {".json", ".bib", ".mmd", ".m", ".py", ".markdown", ".jl", ".r", ".texpart", ".xml", ".rst", ".typ", ".toml", ".yaml", ".yml"}
SEEDS = ["README.md", "state/RESUME.md", "RESUME.md", "whiteboard.md", "problems/README.md",
	"research_map.md", "literature/survey.md", "formal/README.md", "docs/PROJECT_UNDERSTANDING.md",
	"state/claims.json", "state/materials.json", "state/overview.md", "AGENTS.md", "research_hints.md"]


def readable(Name):
	# A few research archives retain a version tag after the Markdown extension.
	Suffix = os.path.splitext(Name)[1].lower()
	return Suffix in TEXT or bool(re.fullmatch(r"\.md [a-z0-9_-]{1,32}", Suffix))


def technical(Name):
	return bool(re.search(r"(?i)(?:\.(?:lean|olean|jsonl?|log|toml|lock)$|(?:^|/)(?:lean|lean-proof|formal|reports|research/(?:artifacts|library|work)|state/history)/|(?:^|/)(?:lean-toolchain|AGENTS_SESSION_LOG\.md)$)",Name))


def checked(Root, Name):
	Item = harness.local(Root, Name)
	if(any(Part.startswith(".") for Part in Name.split("/")) or not readable(Name)):
		raise ValueError("只读取项目内的非隐藏文本材料")
	return Item


def read(Root, Name, Limit=8_000_000):
	Item = checked(Root, Name)
	if(not Item.is_file() or Item.stat().st_size > Limit):
		raise ValueError("原件缺失或超过读取上限: " + Name)
	Body = Item.read_bytes()
	return Body.decode("utf-16" if Body.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")


ROLE_GROUPS = {"proof":"证明","source":"文献","review":"复核","data":"实验数据","note":"笔记"}


def category(Name):
	Pathname = Name.lower()
	Part = Pathname.split("/")[0]
	Suffix = os.path.splitext(Pathname)[1]
	if(Name in SEEDS or Part in ("problems","agenda","state","index")):
		return "项目导航"
	if(Pathname.startswith(("docs/history/","research/artifacts/","research/work/","runs/","research/runs/"))):
		return "历史与实验"
	if(Part in ("literature","references","sources","papers","research_cache") or Suffix==".bib"):
		return "文献"
	if(Part in ("reports","audit","reviews","formal") or Pathname.startswith("research/library/reviews/")):
		return "复核"
	if(Suffix in (".csv",".tsv",".mat",".bin",".npy",".npz",".pkl",".xlsx",".xls",".parquet") or Part in ("experiments","data")):
		return "实验数据"
	if(Suffix in (".py",".m",".jl",".r",".ipynb")):
		return "计算"
	if(Part in ("proofs","docs","results","manuscripts") or Suffix in (".tex",".typ")):
		return "手稿"
	if(Part in ("notes","annotations","knowledge") or Pathname.startswith("research/library/")):
		return "笔记"
	return "其他" if readable(Name) else "附件"


# Reading links are a bibliography, never evidence. Resolve only paths already
# present in the reader's inventory, not paths supplied by another project.
def reading_links(Root, Files, Rows, Warnings, Partial=False):
	if("state/materials.json" not in Files):
		return {}
	try:
		Data = json.loads(read(Root,"state/materials.json"))
		if(not isinstance(Data,dict) or Data.get("schema")!=reading.SCHEMA or not isinstance(Data.get("items"),list)):
			raise ValueError("格式不符")
	except (OSError,ValueError) as Error:
		Warnings.append("延伸阅读清单无法读取: "+str(Error))
		return {}
	Keys = {R["id"] for R in Rows if R["kind"]!="handoff"}
	Entries, Issues = {}, []
	for I,Item in enumerate(Data["items"],1):
		try:
			Name = reading.fields(Item,Keys)
			if(Partial and Name not in Files):
				continue
			if(Name not in Files or Name in Entries or not reader_file(Name) or not Files[Name][1]):
				raise ValueError()
			Entries[Name] = {K:Item[K] for K in ("claims","group","title","usage")}
		except (KeyError,ValueError,TypeError):
			Issues.append(str(I))
	if(Issues):
		Warnings.append(f"有 {len(Issues)} 条延伸阅读未接入, 请核对 state/materials.json 的条目: "+", ".join(Issues[:10]))
	return Entries


def documents(Files, Rows, Related=None):
	# One physical file may be a proof for one result and a source for another.
	Groups = {}
	for Row in Rows:
		if(Row["kind"]=="handoff"):
			continue
		for File in Row["files"]:
			if(File["role"] in ROLE_GROUPS):
				Groups.setdefault(File["path"],set()).add(File["role"])
	for Name,(Stamp,Size) in Files.items():
		Roles = Groups.get(Name,())
		Labels = [Label for Role,Label in ROLE_GROUPS.items() if Role in Roles] or [category(Name)]
		Doc = dict(path=Name,stamp=Stamp,size=Size,group=Labels[0])
		if(Related and Name in Related):
			Doc["related"] = Related[Name]
			Label = Related[Name]["group"]
			if(not Roles):
				Labels = [Label]
				Doc["group"] = Label
			elif(Label not in Labels):
				Labels.append(Label)
		if(Name in SEEDS and "项目导航" not in Labels):
			Labels.append("项目导航")
		if(len(Labels)>1):
			Doc["groups"] = Labels
		if(not reader_file(Name)):
			Doc["hidden"] = True
		if(not readable(Name) or Size>8_000_000):
			Doc["external"] = True
		yield Doc


def declared_paths(Root):
	# Only discovery hints. claims.collect reports invalid manifests and checks versions.
	try:
		Data = json.loads(read(Root,"state/claims.json",1_000_000))
		if(Data.get("schema")=="mathdesk/claims-v1"):
			for Row in Data["claims"]:
				for File in Row.get("files",[]):
					if(isinstance(File["path"],str)):
						yield File["path"]
	except (ValueError,KeyError,AttributeError,TypeError,OSError):
		return


def skip_folder(Folder):
	return Folder.name.casefold() in SKIP or (Folder / ".git").exists()


def priority(Root, Names=None):
	Files = {}
	if(Names is None):
		Names = [*SEEDS,*declared_paths(Root)]
	for Name in dict.fromkeys(Names):
		try:
			Item = checked(Root, Name)
			if(any(skip_folder(Root / P) for P in Item.relative_to(Root).parents if P.parts)):
				continue
			Info = Item.stat()
			if(stat.S_ISREG(Info.st_mode)):
				Files[Name] = (str(Info.st_mtime_ns), Info.st_size)
		except (ValueError,OSError):
			continue  # The claim checker reports missing/changed evidence.
	return Files


def inventory(Root):
	Files = priority(Root)
	Errors = []
	Queue = [(str(Root),"")]
	while(Queue):
		Folder,Prefix = Queue.pop()
		try:
			with os.scandir(Folder) as Stream:
				Entries = sorted(Stream,key=lambda E:E.name)
		except OSError as Error:
			Errors.append(f"{Prefix or '.'}: {Error}")
			continue
		if(Prefix and any(E.name.casefold()==".git" for E in Entries)):
			continue
		Dirs = []
		for Entry in Entries:
			if(Entry.name.startswith(".")):
				continue
			Name = Prefix+Entry.name
			try:
				Info = Entry.stat(follow_symlinks=False)
				if(stat.S_ISLNK(Info.st_mode) or getattr(Info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
					continue
				if(stat.S_ISDIR(Info.st_mode)):
					if(Entry.name.casefold() not in SKIP):
						Dirs.append((Entry.path,Name+"/"))
				elif(stat.S_ISREG(Info.st_mode) and reader_file(Name)):
					Files[Name] = (str(Info.st_mtime_ns),Info.st_size)
			except OSError as Error:
				Errors.append(f"{Name}: {Error}")
		Queue.extend(reversed(Dirs))
	return Files, Errors


def reveal(Root,Name):
	# Select the file in its folder. Never run it or invoke its default handler.
	Item = harness.local(Root,Name)
	if(any(P.startswith(".") for P in Name.split("/")) or not reader_file(Name) or not Item.is_file()
		or any(skip_folder(Root / P) for P in Item.relative_to(Root).parents if P.parts)):
		raise ValueError("请选择当前项目内的普通材料")
	import subprocess
	subprocess.Popen([os.path.join(os.environ["WINDIR"],"explorer.exe"),"/select,",str(Item)],
		stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	return {}


def changed_texts(Root, Files, Old):
	"""Overlap cold file reads only. Keep the SQLite writer and result order serial."""
	def load(Item):
		Name, Stamp, Size = Item
		try:
			Text = read(Root,Name) if readable(Name) and Size<=8_000_000 else ""
			return Name,Stamp,Text,None
		except (OSError,ValueError) as Error:
			return Name,Stamp,None,str(Error)
	Changed = []
	for Name,(Time,Size) in Files.items():
		Stamp = "full:"+Time+":"+str(Size)
		if(Old.get(Name)!=Stamp):
			Changed.append((Name,Stamp,Size))
	if(len(Changed)<12):
		yield from map(load,Changed)
		return
	from concurrent.futures import ThreadPoolExecutor
	from collections import deque
	with ThreadPoolExecutor(max_workers=3) as Pool:
		# Keep at most three document bodies waiting, even on Python before 3.14.
		Pending = deque()
		for Item in Changed:
			Pending.append(Pool.submit(load,Item))
			if(len(Pending)==3):
				yield Pending.popleft().result()
		while Pending:
			yield Pending.popleft().result()


def search(Root, Cache, Query, Offset=0, Limit=50):
	Query = harness.require_text(Query, "关键词", 180).strip()
	Files, Errors = inventory(Root)
	Files = {N:Info for N,Info in Files.items() if reader_file(N)}
	Db = sqlite3.connect(Cache / "library.sqlite3", timeout=30)
	try:
		with Db:
			Db.execute("CREATE TABLE IF NOT EXISTS materials(root TEXT, path TEXT, stamp TEXT, body TEXT, PRIMARY KEY(root,path))")
			Old = dict(Db.execute("SELECT path,stamp FROM materials WHERE root=?", (str(Root),)))
			for Name in Old.keys() - Files.keys():
				Db.execute("DELETE FROM materials WHERE root=? AND path=?", (str(Root), Name))
			for Name,Stamp,Body,Error in changed_texts(Root,Files,Old):
				if(Error is not None):
					Errors.append(f"{Name}: {Error}")
					Db.execute("DELETE FROM materials WHERE root=? AND path=?", (str(Root),Name))
					continue
				Db.execute("INSERT OR REPLACE INTO materials VALUES(?,?,?,?)", (str(Root),Name,Stamp,Body))
			# SQLite lower() folds ASCII only. Chinese and symbolic queries can
			# match UTF-8 literally without lowercasing the entire archive.
			Match = "instr(lower(body),lower(?))" if re.search("[a-zA-Z]",Query) else "instr(CAST(body AS BLOB),CAST(? AS BLOB))"
			Rows = Db.execute("""SELECT path,body FROM materials WHERE root=?
				AND (instr(lower(path),lower(?)) OR """+Match+""")
				ORDER BY instr(lower(path),lower(?))=0,length(path),path LIMIT ? OFFSET ?""",
				(str(Root),Query,Query,Query,Limit+1,Offset))
			Results = []
			for Name,Body in Rows:
				Pos = max(0,Body.lower().find(Query.lower()))
				Results.append(dict(path=Name,snippet=Body[max(0,Pos-46):Pos+100],offset=Pos//64000*64000,
					line=1+Body[:Pos].count("\n") if Body else 0))
	finally:
		Db.close()
	return dict(results=Results[:Limit],more=len(Results)>Limit,partial=bool(Errors),errors=Errors,count=len(Files))
