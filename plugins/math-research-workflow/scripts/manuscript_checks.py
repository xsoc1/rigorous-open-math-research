"""Local reading cues, never a semantic verdict or an input to blind review."""
import re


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
