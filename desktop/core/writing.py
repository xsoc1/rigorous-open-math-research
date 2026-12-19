"""Read only the official writing texts at a confirmed upstream revision."""
import base64
import re

import desktop_release
import writing_standard as profiles

REPO = "xsoc1/math-writing"
API = "repos/"+REPO


def version_key(Version):
	M = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-(?:candidate|rc)\.(\d+))?",Version)
	if(not M):
		raise ValueError("无法识别 math-writing 版本。")
	return (int(M[1]),int(M[2]),int(M[3]),M[4] is None,int(M[4] or 0))


def upstream_text(Revision, Path):
	Item = desktop_release.public_json(API+"/contents/"+Path+"?ref="+Revision)
	if(not isinstance(Item,dict) or Item.get("path")!=Path or Item.get("type")!="file"
		or Item.get("encoding")!="base64" or not isinstance(Item.get("content"),str)):
		raise ValueError("未找到所需的写作原文："+Path)
	try:
		Body = base64.b64decode(Item["content"].replace("\n",""),validate=True)
		if(len(Body)!=Item.get("size")):
			raise ValueError("incomplete")
		return profiles.content(Body.decode("utf8"))
	except ValueError as Error:
		raise ValueError("无法完整读取写作原文："+Path) from Error


def language(Text):
	Header,Marker,Body = Text.removeprefix("---\n").partition("\n---\n")
	Version = re.search(r'(?m)^ *version: *["\']?([0-9.a-z-]+)["\']? *$',Header)
	if(not Marker or not Version or not re.search(r"(?m)^name: math-writing *$",Header)):
		raise ValueError("math-writing 入口或版本不匹配。")
	version_key(Version[1])
	# Keep the language rules, not the skill's tool and navigation instructions.
	Parts = [S for S in re.split(r"(?m)(?=^## )",Body) if not S.startswith("## 按需读取\n")]
	Guide = "".join(Parts).strip()
	if(not Guide):
		raise ValueError("未读取到数学语言规范。")
	return Version[1],profiles.content(Guide+"\n\n研究稿、综述或复核按需查阅[研究规范与例稿](research-standards.md)。\n")


def latest(Cache):
	Recent = desktop_release.public_json(API+"/commits?per_page=1")
	Revision = Recent[0].get("sha","") if isinstance(Recent,list) and Recent and isinstance(Recent[0],dict) else ""
	if(not re.fullmatch("[a-f0-9]{40}",Revision)):
		raise ValueError("未取得 math-writing 的最新提交。")
	Choices = profiles.preview(Cache)["choices"]
	Installed = max((V for V in Choices.values() if "version" in V and V.get("available",True)),
		key=lambda V:version_key(V["version"]))
	Known = next((V for V in Choices.values() if V.get("available",True) and V.get("revision")==Revision),None)
	Version,Text = (Known["version"],None) if Known else language(upstream_text(Revision,"SKILL.md"))
	return dict(version=Version,revision=Revision,installed=Installed["version"],
		available=version_key(Version)>version_key(Installed["version"]),
		notes="https://github.com/"+REPO+"/blob/"+Revision+"/CHANGELOG.md"),Text


def dispatch(Cache, Request):
	Op = Request["op"]
	if(Op=="writing-check"):
		return latest(Cache)[0]
	if(Op=="writing-import"):
		Name = Request["name"]
		if(not isinstance(Name,str) or not re.fullmatch(r'[^/\\\x00-\x1F]{1,180}\.(?:md|markdown|txt)',Name,re.I)
			or not isinstance(Request["text"],str)):
			raise ValueError("请选择 Markdown 或纯文本文件。")
		return profiles.save(Cache,"personal",Request["text"],Name)
	if(Op=="writing-select"):
		return profiles.save(Cache,Request["choice"])
	if(Op=="writing-update"):
		Release,Text = latest(Cache)
		if(not Release["available"] or Release!=Request["confirmed"]):
			raise ValueError("版本已变化，请重新检查语言标准。")
		Revision = Release["revision"]
		Guide = upstream_text(Revision,"references/research-standards.md")
		return profiles.save(Cache,"official",Text,"更新版 · math-writing",Release,Guide)
	raise ValueError("未知语言标准操作。")
