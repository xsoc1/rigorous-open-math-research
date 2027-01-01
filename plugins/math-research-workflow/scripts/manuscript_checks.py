"""Local reading cues, never a semantic verdict or an input to blind review."""
import re


MARKDOWN = (".md",".markdown")
COMPARISON = re.compile(r"需要额外假设|假设更强|条件更弱|requires? (?:additional|stronger) assumptions?", re.I)


def context_notes(Sources):
	"""Find missing witnesses and implicit conventions in offline excerpts."""
	Metric = None
	HasMetric = False
	for Name,Text in Sources.items():
		if(Text.rstrip().endswith(":=")):
			yield dict(path=Name,line=len(Text.rstrip().splitlines()),question="定义在赋值符号处中断，请附完整定义。")
		if(M:=COMPARISON.search(Text)):
			yield dict(path=Name,line=Text.count("\n",0,M.start())+1,question="比较两条定理的假设时，请同时附上两条原文。")
		if(not Metric and (M:=re.search(r"\b(?:E?Metric)\.(?:ball|closedBall|sphere)\b", Text))):
			Metric = dict(path=Name,line=Text.count("\n",0,M.start())+1,question="若把度量球写为坐标区域，请核对所用度量或附等价引理。")
		if(re.search(r"\b(?:[Ee]?[Mm]etricSpace|[A-Za-z.]+\.norm_def|[A-Za-z.]+\.dist_eq)\b",Text)):
			HasMetric = True
	if(Metric and not HasMetric):
		yield Metric


# Code and formulae are opaque to Markdown reference checks. Preserve offsets so
# the publication writer can splice new destinations into the original text.
TOKENS = re.compile(r"\\[\\`$()[\]]|\$+|`+")
CLOSE = {"$":"$","$$":"$$",r"\(":r"\)",r"\[":r"\]"}


def prose(Text, Warnings=None, *, KeepCode=False, KeepMath=False):
	"""Mask complete spans only. An unfinished formula may not hide a missing link."""
	Start = Offset = 0
	Fence = Pending = None
	Chunks = []
	def hide(A, B):
		nonlocal Start
		Chunks.extend((Text[Start:A],re.sub(r"[^\r\n]+",lambda M:" "*len(M[0]),Text[A:B])))
		Start = B

	def unfinished(Why=""):
		nonlocal Pending
		if(Pending and Warnings is not None):
			Warnings.append((Pending[2],Why or "公式定界符 "+Pending[0]+" 未配对，请核对这一段"))
		Pending = None

	for N,Line in enumerate(Text.splitlines(keepends=True),1):
		Base = Offset
		Offset += len(Line)
		if(Fence):
			if(re.fullmatch(r" {0,3}"+Fence[0]+"{"+str(len(Fence))+r",}\s*",Line)):
				Fence = None
			if(not KeepCode):
				hide(Base,Offset)
			continue
		if(M:=re.match(r" {0,3}(`{3,}|~{3,})",Line)):
			unfinished()
			Fence = M[1]
			if(not KeepCode):
				hide(Base,Offset)
			continue
		if(Pending and not Line.strip()):
			unfinished()
		elif(Pending and not Pending[3] and re.match(r"^ {0,3}>(?:\s*$|\s+(?:>|[#\u3400-\u9fff]))",Line)):
			# A bare quote marker in place of the closing fence must not let
			# the next display swallow prose, including real document links.
			unfinished(f"公式跨到第 {N} 行的引用段，请核对上一段的结束符 {CLOSE[Pending[0]]}")
		if(not any(C in Line for C in ("$","`","\\"))):
			continue
		Tick = None
		for M in TOKENS.finditer(Line):
			Token = M[0]
			if(Pending and Pending[0] in ("$$",r"\[") and Token in ("$",r"\(")):
				unfinished(f"展示公式内又出现行内公式（第 {N} 行），请核对结束符 {CLOSE[Pending[0]]}")
			if(Tick):
				if(Token==Tick[0]):
					if(not KeepCode):
						hide(Tick[1],Base+M.end())
					Tick = None
			elif(Pending and Token==CLOSE[Pending[0]]):
				if(not KeepMath):
					hide(Pending[1],Base+M.end())
				Pending = None
			elif(Token.startswith("`")):
				unfinished()
				Tick = Token,Base+M.start()
			elif(Token in CLOSE and not Pending):
				Pending = Token,Base+M.start(),N,Line.lstrip().startswith(">")
			elif(not Pending and Token in (r"\)",r"\]") and Warnings is not None):
				Warnings.append((N,"公式结束符 "+Token+" 缺少对应的起始符"))
	unfinished()
	return "".join(Chunks)+Text[Start:]


# Match the destination only, leaving a Markdown title and its delimiters intact.
DESTINATION = re.compile(r'((?:\]\(|^(?: {0,3}>[ \t]?)* {0,3}\[[^\]\n]+\]:)[ \t]*(?:\r?\n(?: {0,3}>[ \t]?)*[ \t]*)?)(<[^>\r\n]+>|(?:[^()\s<>]|\([^()\s]*\))+)',re.M)


REFERENCES = re.compile(r"(?<!\\)\[([^\[\]\r\n]{1,999})\](?!\()(?:\[([^\[\]\r\n]{0,999})\])?")


def link_matches(Visible):
	"""Keep each URL's location for editing and each use's location for attribution."""
	Uses = None
	for Match in DESTINATION.finditer(Visible):
		if(Match[1].startswith("](")):
			yield Match,(Match.start(),)
			continue
		if(Uses is None):
			Definitions = {M.start()+M[1].index("[") for M in DESTINATION.finditer(Visible)
				if not M[1].startswith("](")}
			Uses = {}
			for Use in REFERENCES.finditer(Visible):
				if(Use.start() not in Definitions):
					Label = " ".join((Use[2] or Use[1]).casefold().split())
					Uses.setdefault(Label,[]).append(Use.start())
		Label = Match[1].split("[",1)[1].split("]",1)[0]
		if(Positions:=Uses.pop(" ".join(Label.casefold().split()),None)):
			yield Match,Positions


def destinations(Text, Warnings=None):
	Visible = prose(Text,Warnings)
	Previous,Line = 0,1
	for Match,_ in link_matches(Visible):
		Line += Text.count("\n",Previous,Match.start())
		Previous = Match.start()
		yield Line,Match[2].strip("<>")


def replace_links(Text, Link, Replacement):
	Parts = []
	Pos = 0
	Visible = prose(Text)
	Matches = (M for M,_ in link_matches(Visible)) if Link is DESTINATION else Link.finditer(Visible)
	for Match in Matches:
		Parts.extend((Text[Pos:Match.start()],Replacement(Match)))
		Pos = Match.end()
	return "".join(Parts)+Text[Pos:]


def overview(Body):
	"""Use the same authored goal for the desk introduction and route version checks."""
	Headings = {"研究目标":"goal","研究目的":"goal","research goal":"goal","goal":"goal",
		"数学背景":"background","研究背景":"background","background":"background","mathematical background":"background"}
	Sections = re.split(r"(?m)^#{1,2}[ \t]+([^\r\n]+)\r?$",Body)
	Text = {}
	for Title, Content in zip(Sections[1::2],Sections[2::2]):
		Key = Headings.get(Title.strip().casefold())
		if(Key and Content.strip()):
			Text.setdefault(Key,Content.strip())
	return Sections[0],Text
