"""Read-only delivery scope. Lists paths, never opens ignored files or writes a survey."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import posixpath
import re
from urllib.parse import unquote, urlsplit

import public_delivery as edition
import research_notes as notes
import versions

ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError)


def folders(Paths):
	# Common prefixes can be hundreds of characters in archived proof packets.
	Group = defaultdict(list)
	for Path in sorted(Paths):
		Dir, _, Name = Path.rstrip("/").rpartition("/")
		Group[Dir].append(Name+("/" if Path.endswith("/") else ""))
	return list(Group.items())


def paths(Root, *Args):
	return set(versions.git(Root,"ls-files","-z",*Args).split("\0"))-{""}


def checks(Root, Pool):
	# Independent, read-only Git listings. Tracked paths can still match later ignore rules.
	return tuple(Pool.submit(paths,Root,Group,"--ignored","--exclude-standard") for Group in ("--others","--cached"))


def inventory(Root, Snapshot=None, Checks=None):
	HasGit = (Root/".git").exists()
	Remote = set(Snapshot.remote) if Snapshot else set()
	Ignored, New, Tracked, Matched = set(),set(),set(),set()
	if(HasGit):
		if(Checks is None):
			with ThreadPoolExecutor(max_workers=2) as Pool:
				Checks = checks(Root,Pool)
				if(not Snapshot):
					Pending = Pool.submit(paths,Root,"--others","--exclude-standard")
					Tracked = paths(Root,"--cached")
					New = Pending.result()
		Ignored,Matched = (F.result() for F in Checks)
		if(Snapshot):
			Tracked = set(Snapshot.local)
			for Name,Status in Snapshot.work.items():
				if(Status=="??"):
					New.add(Name)
				elif("D" in Status):
					Tracked.discard(Name)
				else:
					Tracked.add(Name)
	return dict(git=HasGit,ignored=folders(Ignored-Remote),remote=folders(Remote),
		tracked=folders(Tracked-Remote-Ignored-New),new=folders(New-Remote),
		overlap=sorted(Ignored&Remote),matched=folders(Matched))


def article(Text):
	"""Keep all prose, formulas and destinations. Compare keyed appendices independent of order."""
	Text = Text.replace("\r\n","\n").removeprefix(edition.MARK).strip()
	# Older hand-edited exports can have their own navigation and a provenance line.
	Text = re.sub(r"\A(#[^\n]+)\n\n\[[^\n]+\]\(\.\./README\.md\)[^\n]*\n\n",r"\1\n\n",Text)
	Text = re.sub(r"\n\n---\n\n[^\n]*\]\(living-survey\.md\)[^\n]*\Z","",Text)
	Parts = re.split(r"(?m)^## (记号|参考文献|Notation|References)$",Text)
	Groups = []
	for Heading,Section in zip(Parts[1::2],Parts[2::2]):
		Items = re.split(r'(?m)(?=^<a name="(?:notation|source)-[\w.-]+"></a>$)',Section.strip())
		Groups.append((Heading,sorted(X.strip() for X in Items if X.strip())))
	return Parts[0].strip(), Groups


def compare(Expected, Raw, Tree=None):
	if(Raw is None):
		return dict(state="missing")
	Text = Raw.decode("utf-8-sig").replace("\r\n","\n")
	if(Tree is not None):
		Broken = set()
		for Link in re.findall(r"\]\(([^)\n]+)\)",Text):
			Url = urlsplit(Link)
			if(not Url.scheme and not Url.netloc and Url.path):
				Path = posixpath.normpath(posixpath.join("docs",unquote(Url.path)))
				if(Path not in Tree or not Tree[Path][0].startswith("100")):
					Broken.add(Path)
		if(Broken):
			return dict(state="broken",detail="该提交缺少链接原件："+min(Broken))
	if(Expected is None):
		return dict(state="unverified")
	if(Text.strip()==Expected.strip()):
		return dict(state="same")
	Body,Appendix = article(Expected)
	Other,Notes = article(Text)
	if(Body==Other and Appendix==Notes):
		return dict(state="equivalent")
	return dict(state="different",detail="、".join(K for K,V in (("正文",Body!=Other),("附录",Appendix!=Notes)) if V)+"有差异")


def survey(Root, Snapshot=None):
	Report, Expected = dict(revisit=[],exists=False), None
	try:
		Inputs = getattr(Snapshot,"edition_inputs",None)
		if(Inputs is None):
			Data,Rows = notes.load(Root)[1],notes.claims(Root)
			Book = notes.survey(Root,Data,Rows)
		else:
			Data,Rows,Book = Inputs
		Report["exists"] = bool(Book)
		if(Book):
			Report["revisit"] = [S["title"] for S in Book["sections"] if S["issues"]]
			if(not Report["revisit"] and (Root/".git").exists()):
				Expected = edition.render(Root,Book,Rows,Data["topics"],notes.LINK).decode()
	except ERRORS as Error:
		Report["problem"] = str(Error)[:240]
	try:
		Report["page"] = compare(Expected, notes.read(Root,edition.PAGE))
	except ERRORS as Error:
		Report["page"] = dict(state="error",detail=str(Error)[:240])
	if(Snapshot):
		Key = Snapshot.pin["remote"]
		try:
			Snapshot.load([Key],[edition.PAGE])
			Report["online"] = compare(Expected,Snapshot.cache.get((Key,edition.PAGE)),Snapshot.remote)
		except ERRORS as Error:
			Report["online"] = dict(state="error",detail=str(Error)[:240])
	return Report


def inspect(Root, Snapshot=None, Checks=None):
	try:
		Out = inventory(Root,Snapshot,Checks)
	except ERRORS as Error:
		Out = dict(problem=str(Error)[:240],git=False,remote=folders(Snapshot.remote if Snapshot else []),
			ignored=[],new=[],tracked=[],overlap=[],matched=[])
	Out["survey"] = survey(Root,Snapshot)
	return Out
