"""Opt-in lookup of the public Windows build. No project data or automatic installation."""
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "xsoc1/rigorous-open-math-research"
PAGE = "https://github.com/"+REPO+"/releases"


def stable(Releases):
	if(not isinstance(Releases,list)):
		raise ValueError("未取得 GitHub 发布清单，请稍后重试。")
	Builds = []
	for R in Releases:
		Tag = R["tag_name"]
		Match = re.fullmatch(r"mathdesk-v(\d+)\.(\d+)\.(\d+)",Tag)
		if(not Match or R["draft"] or R["prerelease"] or not R["published_at"]):
			continue
		Link = PAGE+"/download/"+Tag+"/MathDesk.exe"
		Asset = next((A for A in R["assets"] if A["name"]=="MathDesk.exe" and A["state"]=="uploaded"
			and A["size"]>0 and A["browser_download_url"]==Link),None)
		if(Asset):
			Builds.append((tuple(map(int,Match.groups())),dict(version=Tag.removeprefix("mathdesk-v"),date=R["published_at"][:10],
				size=Asset["size"],notes=PAGE+"/tag/"+Tag,download=Link)))
	if(not Builds):
		raise ValueError("暂未找到带 Windows 程序的 MathDesk 正式版，请查看发布页。")
	return max(Builds,key=lambda B:B[0])[1]


def public_json(Link):
	import pr_review as gh
	try:
		Tool = gh.cli()
		if(Tool and subprocess.run([Tool,"auth","status","--hostname","github.com","--active"],
			cwd=Path(__file__).parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
			timeout=10,**gh.state.hidden_child_options()).returncode==0):
			return gh.api(Link)
		Query = Request("https://api.github.com/"+Link,headers={"Accept":"application/vnd.github+json","User-Agent":"MathDesk"})
		with urlopen(Query,timeout=12) as Response:
			return json.loads(Response.read(2_000_000))
	except HTTPError as Error:
		if(Error.code in (403,429)):
			raise ValueError("GitHub 暂时限制版本查询，请稍后重试或查看发布页。") from Error
		raise ValueError("GitHub 版本接口暂时不可用。") from Error
	except (OSError,subprocess.TimeoutExpired,KeyError,TypeError,json.JSONDecodeError) as Error:
		raise ValueError("暂时无法读取 GitHub 版本信息。请检查网络，或直接前往发布页。") from Error


def latest():
	return stable(public_json("repos/"+REPO+"/releases?per_page=30"))
