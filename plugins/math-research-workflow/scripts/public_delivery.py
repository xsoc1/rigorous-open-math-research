"""Local Git working-tree helpers. No staging, network, hooks or recursive scans."""
import os
import posixpath
import re
import subprocess
from urllib.parse import quote, unquote, urlsplit

from reading_materials import local, reader_file
import research_state as state
import manuscript_checks

PAGE = "docs/survey-github.md"
PREVIEW = ".research-state/survey-github.md"
MARK = "<!-- math-research:survey-v1 -->"
PRIVATE = (".research-state/", ".lean-verify/", ".lake/", "research/work/local/")
LOCAL_PROGRESS = "state/lean-progress.json"
LEAN_OUTPUT = (".olean",".ilean",".ir",".ir.sig",".trace",".c.o",".bc")
BUILD_DIRS = {".lake",".lean-verify","mathdesk-evidence","lean-verification-runs"}
DEFAULTS = ("".join("/"+P+"\n" for P in PRIVATE[:-1]) + "/research/work/\n/notes/annotations/\n/"+LOCAL_PROGRESS+
	"\n__pycache__/\n.lake/\n.lean-verify/\nMathDesk-evidence/\nlean-verification-runs/\n*.olean.*\n"+
	"".join("*"+Ext+"\n" for Ext in LEAN_OUTPUT))


def git_paths(Root, *Args, Input=None):
	Env = {K:V for K,V in os.environ.items() if not K.upper().startswith("GIT_")}
	Env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1")
	try:
		Run = subprocess.run(["git","-c","core.fsmonitor=false","-c","core.longpaths=true",*Args],
			cwd=Root,env=Env,capture_output=True,input=Input,timeout=15,**state.hidden_child_options())
	except subprocess.TimeoutExpired as Error:
		raise ValueError("local Git path check timed out") from Error
	if(Run.returncode and not (Args[0]=="check-ignore" and Run.returncode==1)):
		raise ValueError("cannot check repository paths: "+Run.stderr.decode("utf8","replace")[:180])
	return set(filter(None,Run.stdout.decode().split("\0")))


def ignored(Root, Paths):
	return git_paths(Root,"check-ignore","-z","--stdin",Input=b"".join(P.encode()+b"\0" for P in sorted(Paths)))


def local_only(Root, Paths):
	"""Respect exact local-only entries and Git's directory, global and exception rules."""
	Names = set(Paths)
	Hidden = {N for N in Names if private_path(N)}
	if(Names-Hidden and (Root/".git").exists()):
		Hidden.update(ignored(Root,Names-Hidden))
	return Hidden


def records_for(Root, Keys, Entries=()):
	"""Find the original ledgers for shared claims, citations and copied survey terms."""
	import project_modules as modules
	if(not (Root/".git").exists()):
		return
	Keys = set(Keys)
	Rows,Question = modules.unpack(modules.files(Root))
	if(Question and "Q1" in Keys):
		yield modules.MARKER
	if(Keys-Rows.keys() and (Root/"state/claims.json").is_file()):
		yield "state/claims.json"
	for Key,Row in Rows.items():
		Data = Row.get("research",{})
		if(Key in Keys or any(Keys.intersection(S.get("depends",[])) for S in Data.get("sources",{}).values())
			or any(Id in Data.get(Group,{}) for Group,Id in Entries)):
			yield modules.RESULTS+Key+"/claim.json"


def require_shared(Root, Paths):
	Hidden = local_only(Root,Paths)
	if(Hidden):
		raise ValueError("此材料仅保留在本机："+min(Hidden))


def private_path(Name):
	P = Name.casefold()
	Leaf = P.split("/")[-1]
	return (P.startswith(PRIVATE+("notes/annotations/","research/work/")) or P==LOCAL_PROGRESS
		or not BUILD_DIRS.isdisjoint(P.split("/")[:-1]) or Leaf.endswith(LEAN_OUTPUT) or ".olean." in Leaf
		or Leaf in {".env",".netrc",".npmrc","id_rsa","id_ed25519","credentials.json"}
		or Leaf.startswith(".env.") and Leaf not in {".env.example",".env.sample",".env.template"}
		or Leaf.endswith((".pem",".key",".pfx",".p12")))


def pr_preview(Root, Remote, Base):
	"""Inspect a local candidate against a *previously fetched* target. Never publish."""
	if(not (Root/".git").exists() or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*",Remote)):
		raise ValueError("use a Git worktree root and a target remote name")
	Ref = "refs/remotes/"+Remote+"/"+Base
	if(Base=="HEAD" or Base.startswith("-")):
		raise ValueError("specify the actual default branch, not HEAD")
	git_paths(Root,"check-ref-format",Ref)
	def tip(Name):
		return next(iter(git_paths(Root,"rev-parse","--verify","--end-of-options",Name+"^{commit}"))).strip()
	Branch = next(iter(git_paths(Root,"branch","--show-current")),"").strip()
	if(not Branch or Branch==Base):
		raise ValueError("use a named topic branch, not detached HEAD or the default branch")
	Target,Head = tip(Ref),tip("HEAD")
	Common = next(iter(git_paths(Root,"merge-base",Target,Head))).strip()
	Options = ("--no-ext-diff","--no-textconv","--no-renames","--name-only","-z")
	Files = git_paths(Root,"diff",*Options,Common,Head,"--")
	# A final diff misses private files added and then deleted. Look at the
	# outgoing commits, including merge resolutions, without reading file bodies.
	History = git_paths(Root,"log","--no-show-signature","--format=","-m","--diff-filter=AMT",
		*Options,Target+".."+Head,"--")
	Hidden = {P for P in History if private_path(P)}
	if(History):
		Hidden.update(git_paths(Root,"check-ignore","--no-index","-z","--stdin",
			Input=b"".join(P.encode()+b"\0" for P in sorted(History))))
	Pending = git_paths(Root,"status","--porcelain=v1","-z","--no-renames","--untracked-files=normal","--ignore-submodules=all")
	if(tip("HEAD")!=Head or tip(Ref)!=Target or git_paths(Root,"branch","--show-current")!={Branch+"\n"}):
		raise ValueError("branch or revision changed during preview; check again")
	def sample(Paths):
		return dict(total=len(Paths),paths=sorted(Paths)[:30])
	Hold = []
	if(not Files):
		Hold.append("no_changes")
	if(Hidden):
		Hold.append("check_private_history")
	return dict(branch=Branch,head=Head,tracking_ref=Ref,base=Target,merge_base=Common,
		base_advanced=Common!=Target,uncommitted=len(Pending),changes=sample(Files),
		private_history=sample(Hidden),hold=Hold)


def protect(Root, Extra=()):
	"""Only reserved scratch roots, plus explicit exact untracked paths."""
	File = local(Root,".gitignore")
	Old = state.read_optional(File)
	Raw = Old or b""
	Lines = set(Raw.decode("utf-8-sig").splitlines())
	Missing = [P for P in PRIVATE if "/"+P not in Lines and not (P==PRIVATE[-1] and "/research/work/" in Lines)]
	if(not Missing and not Extra):
		return []
	Add = []
	if(Missing):
		# A bare trailing slash may match a blank pattern in older Git.
		Probes = {P+"math-research.local":P for P in Missing}
		Known = ignored(Root,Probes)
		for Probe,P in Probes.items():
			if(Probe in Known):
				continue
			if(any(Line.startswith("!") and P.rstrip("/") in Line for Line in Lines)):
				raise ValueError("review explicit .gitignore exception for "+P)
			Add.append("/"+P)
	if(Extra):
		for P in Extra:
			if(not local(Root,P).is_file() or P.casefold() in (PAGE,".gitignore","readme.md","docs/living-survey.md","agents.md","research_map.md")
				or P.casefold().startswith(("state/",".git/")) or any(ord(C)<32 or C in "*?[]" for C in P)):
				raise ValueError("use exact local files, not patterns or project records: "+P)
		Tracked = git_paths(Root,"--literal-pathspecs","ls-files","--cached","-z","--",*Extra)
		if(Tracked):
			raise ValueError("already tracked; review separately: "+min(Tracked))
		Add.extend("/"+P for P in sorted(set(Extra)-ignored(Root,Extra)))
	if(Add):
		Eol = b"\r\n" if b"\r\n" in Raw else b"\n"
		Prefix = Raw if not Raw or Raw.endswith(b"\n") else Raw+Eol
		Delta = Eol.join(S.encode() for S in Add)+Eol
		state.atomic_write(File,Prefix+Delta,Old)
	return Add


def render(Root, Book, Rows, Topics, Link):
	Sections = Book["sections"]
	Chinese = re.search(r"[\u3400-\u9fff]",Sections[0]["title"]+Sections[0]["text"]) is not None
	Notation,Refs = ("记号","参考文献") if Chinese else ("Notation","References")
	Parts = [MARK,"# "+Sections[0]["title"]]
	Symbols, Sources, Questions = {}, {}, {}
	Targets = {PAGE,"docs/living-survey.md"}
	def url(Path, Locator=""):
		# Resolve from the docs/ directory. GitHub renders Markdown, so source
		# line numbers apply only to files displayed as code.
		if(not local(Root,Path).is_file() or Path.casefold().startswith(PRIVATE)
			or any(P.startswith(".") for P in Path.split("/"))):
			raise ValueError("missing or local-only target: "+Path)
		Targets.add(Path)
		Line = re.search(r"\bL([1-9][0-9]*)\b",Locator) if Path.endswith((".tex",".texpart",".typ")) else None
		return quote(posixpath.relpath(Path,"docs"))+("#L"+Line[1] if Line else "")

	def target(Match):
		Kind,Key = Match.groups()
		if(Kind=="sym"):
			Symbols[Key] = Book["symbols"][Key]
			Dest = "#notation-"+Key
		elif(Kind=="ref"):
			Sources[Key] = Book["sources"][Key]
			Dest = "#source-"+Key
		elif(Kind=="topic"):
			Dest = url(Topics[Key]["path"])
		elif(Key=="Q1" and not Rows):
			Dest = url("state/overview.md")
		else:
			Row = Rows[Key]
			File = next((F for Role in ("proof","note","source") for F in Row.get("files",[])
				if F["role"]==Role and reader_file(F["path"]) and F["path"]!="state/RESUME.md"),None)
			if(File):
				Dest = url(File["path"],File.get("locator",""))
			elif(Row["kind"] in ("open","question","conjecture") and Row.get("text")):
				Questions[Key] = Row
				Dest = "#question-"+Key
			else:
				raise ValueError("choose a readable proof or note for "+Key)
		return Dest

	def relative(Match):
		Prefix = Body[Match.start(1):Match.end(1)]
		Target = Body[Match.start(2):Match.end(2)]
		if(Anchor:=Link.fullmatch("]("+Target.strip("<>")+")")):
			return Prefix+target(Anchor)
		Dest = urlsplit(Target.strip("<>"))
		if(not S.get("path","").startswith("research/survey/") or Dest.scheme or Dest.netloc or not Dest.path):
			return Prefix+Target
		File = posixpath.normpath(posixpath.join(posixpath.dirname(S["path"]),unquote(Dest.path)))
		return Prefix+Dest._replace(path=url(File)).geturl()

	for I,S in enumerate(Sections):
		if(I):
			Parts.append("## "+S["title"])
		if(S["text"]):
			Body = S["text"]
			Parts.append(manuscript_checks.replace_links(Body,manuscript_checks.DESTINATION,relative))
	if(Questions):
		Parts.append("## "+("相关问题" if Chinese else "Questions"))
		for Key,Q in Questions.items():
			Parts.extend(['<a name="question-'+Key+'"></a>',Q["text"]])
	# The notation appendix includes declared conventions even without inline links.
	for Key,Item in Book["symbols"].items():
		if(not re.fullmatch(r"[\w.-]{1,72}",Key)):
			raise ValueError("invalid notation anchor")
		Symbols.setdefault(Key,Item)
	if(Symbols):
		Parts.append("## "+Notation)
		for Key,V in Symbols.items():
			Parts.extend(['<a name="notation-'+Key+'"></a>',V["name"]+"　"+V["meaning"]])
	if(Sources):
		Parts.append("## "+Refs)
		for Key,V in sorted(Sources.items()):
			Source = V.get("url") or url(V["path"])
			Parts.extend(['<a name="source-'+Key+'"></a>',"["+V["title"]+"]("+Source+"). "+
				V["version"]+", "+V["locator"]+".",V["impact"]])
	Nav = []
	for Path,Zh,En in (("README.md","项目首页","Home"),("problems/README.md","问题地图","Problems"),
		("research_map.md","研究地图","Research map")):
		if(local(Root,Path).is_file()):
			Nav.append("["+(Zh if Chinese else En)+"]("+url(Path)+")")
	for Heading,Used in ((Notation,Symbols),(Refs,Sources)):
		if(Used):
			Nav.append("["+Heading+"](#"+Heading.lower()+")")
	if(Nav):
		Parts.insert(2," · ".join(Nav))
	Text = "\n\n".join(Parts)+"\n"
	# Also cover ordinary relative links and images written directly in the paper.
	# In a displayed formula f:\mathbb R is a map, not a Windows drive.
	Prose = manuscript_checks.prose(Text,KeepCode=True)
	if(re.search(r"(?i)file:/|\.research-state/|(?<![\w/])/(?:Users|home|mnt)/",Text)
		or re.search(r"(?i)(?<!\w)[a-z]:[\\/]",Prose)):
		raise ValueError("replace machine paths with a public source or reading note")
	for _,Dest in manuscript_checks.destinations(Text):
		Path = urlsplit(Dest)
		if(Path.scheme or Path.netloc):
			if(Path.scheme not in ("https","http") or not Path.hostname or Path.username or Path.password):
				raise ValueError("use public http(s) source links without credentials")
		elif(Path.path):
			url(posixpath.normpath(posixpath.join("docs",unquote(Path.path))))
	Hidden = ignored(Root,Targets)
	if(Hidden):
		raise ValueError("ignored survey target: "+min(Hidden)+"; cite a public source or guide")
	return Text.encode()


def refresh(Root, Book, Rows, Topics, Link):
	"""A derived page cannot veto a valid local result or acknowledge stale sections."""
	try:
		protect(Root)
		if(not Book):
			return dict(status="no_survey")
		if(any(S["issues"] for S in Book["sections"])):
			return dict(status="revisit")
		Body = render(Root,Book,Rows,Topics,Link)
		Dest = PAGE
		Old = state.read_optional(local(Root,Dest))
		if(Old is not None and not Old.startswith(MARK.encode())):
			Dest = PREVIEW
			Old = state.read_optional(local(Root,Dest))
			if(Old is not None and not Old.startswith(MARK.encode())):
				raise ValueError("preserve hand-written "+Dest+" before retrying")
		if(Old is None or Old.replace(b"\r\n",b"\n")!=Body):
			state.atomic_write(local(Root,Dest),Body,Old)
		return dict(status="current" if Dest==PAGE else "compare",path=Dest)
	except (OSError,ValueError,KeyError,TypeError,AttributeError) as Error:
		return dict(status="blocked",reason=str(Error)[:240])
