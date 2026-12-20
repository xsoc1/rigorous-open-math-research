"""Local reading cues, never a semantic verdict or an input to blind review."""
import re


# Flag independent assertions inside an argument. An exact locator already puts
# that paragraph on the comparison sheet. Do not send the whole paper to a model.
CLAIMS = [
	(r"不(?:保证|蕴含|足以|必然)|反例|不能推出|need not|does not (?:imply|ensure)|counterexample", "否定结论是否另有证明？"),
	(r"(?:维数|基的大小|基数|元素个数|解的个数)(?:正好|恰好|恰)?(?:等于|为)|(?:dimension|cardinality) (?:is|equals) ", "证明的是等式还是上界？"),
	(r"(?:若|当|如果|if|when)\s*\$[^$]{1,40}=\s*[01]\$[^。]{1,100}(?:为|只有|等于|无|is |only )", "退化情形的额外结论是否单独覆盖？"),
	(r"(?:任意|任取|每个|任一|对指定|对一般|对所有|for (?:any|every|each))[^。；]{0,75}(?:点.{0,10}取值|可逆|双射|唯一存在|解数|个数|至多为|at most|invertible|bijective)", "这里的量词和结论是否超出所列声明？"),
]
CHECKS = [(re.compile(Pattern,re.I),Question) for Pattern,Question in CLAIMS]
COMPARISON = re.compile(r"需要额外假设|假设更强|条件更弱|requires? (?:additional|stronger) assumptions?", re.I)


def attention(Text, Locators=()):
	"""Keep a small set of line references; skip definitions, tables and code."""
	Anchored = {int(M[1]) for Loc in Locators if (M:=re.match(r"^L([1-9]\d{0,8})\b",Loc))}
	Seen = {}
	Fence = ""
	for I,Line in enumerate(Text.splitlines(),1):
		Line = Line.strip()
		if(Line.startswith(("```","~~~"))):
			if(not Fence or Line.startswith(Fence)):
				Fence = "" if Fence else Line[:3]
			continue
		if(Fence or not Line or I in Anchored or "是指" in Line or Line.startswith(("#","|",">","**引理","**定理"))):
			continue
		for Pattern,Question in CHECKS:
			if(Seen.get(Question,0)<2 and Pattern.search(Line)):
				Seen[Question] = Seen.get(Question,0)+1
				yield dict(line=I,question=Question)
				break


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
