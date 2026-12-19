"""Read-only discovery and confirmation of MathDesk's official Windows release."""
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

REPO = "xsoc1/rigorous-open-math-research"
PAGE = "https://github.com/"+REPO+"/releases"
ROUTE = "repos/"+REPO+"/releases"
API = "https://api.github.com/"+ROUTE


def install_pin(Release, Asset, Version):
	# Keep the manual link available for old releases without a GitHub digest.
	Rid, Aid, Digest = Release.get("id"), Asset.get("id"), Asset.get("digest")
	if(not all(type(N) is int and N>0 for N in (Rid,Aid))
		or Release.get("url")!=API+"/"+str(Rid)
		or Release.get("html_url")!=PAGE+"/tag/mathdesk-v"+Version
		or Asset.get("url")!=API+"/assets/"+str(Aid)
		or not isinstance(Digest,str) or not re.fullmatch("sha256:[a-f0-9]{64}",Digest)):
		return None
	return dict(version=Version,release=Rid,asset=Aid,published=Release["published_at"],
		size=Asset["size"],digest=Digest)


def stable(Releases):
	if(not isinstance(Releases,list)):
		raise ValueError("未取得 GitHub 发布清单，请稍后重试。")
	Builds = []
	for R in Releases:
		if(not isinstance(R,dict) or not isinstance(R.get("tag_name"),str)):
			continue
		Tag = R["tag_name"]
		Match = re.fullmatch(r"mathdesk-v(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})",Tag)
		if(not Match or R.get("draft") is not False or R.get("prerelease") is not False
			or not isinstance(R.get("published_at"),str) or not R["published_at"] or not isinstance(R.get("assets"),list)):
			continue
		Key = tuple(map(int,Match.groups()))
		if(max(Key)>65534):
			continue
		Version = Tag.removeprefix("mathdesk-v")
		Link = PAGE+"/download/"+Tag+"/MathDesk.exe"
		Files = [A for A in R["assets"] if isinstance(A,dict) and A.get("name")=="MathDesk.exe"]
		if(len(Files)!=1):
			continue
		Asset = Files[0]
		if(Asset.get("state")=="uploaded" and type(Asset.get("size")) is int and Asset["size"]>0
			and Asset.get("browser_download_url")==Link):
			Builds.append((Key,dict(version=Version,date=R["published_at"][:10],size=Asset["size"],
				notes=PAGE+"/tag/"+Tag,download=Link,pin=install_pin(R,Asset,Version))))
	if(not Builds):
		raise ValueError("暂未找到带 Windows 程序的 MathDesk 正式版，请查看发布页。")
	return max(Builds,key=lambda B:B[0])[1]


class Direct(HTTPRedirectHandler):
	def redirect_request(self,*Args):
		return None


def public_json(Link, DirectOnly=False):
	import pr_review as gh
	try:
		Tool = None if DirectOnly else gh.cli()
		if(Tool and subprocess.run([Tool,"auth","status","--hostname","github.com","--active"],
			cwd=Path(__file__).parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
			timeout=10,**gh.state.hidden_child_options()).returncode==0):
			return gh.api(Link)
		Query = Request("https://api.github.com/"+Link,headers={"Accept":"application/vnd.github+json","User-Agent":"MathDesk"})
		Open = build_opener(Direct).open if DirectOnly else urlopen
		with Open(Query,timeout=12) as Response:
			return json.loads(Response.read(2_000_000))
	except HTTPError as Error:
		if(Error.code in (403,429)):
			raise ValueError("GitHub 暂时限制版本查询，请稍后重试或查看发布页。") from Error
		raise ValueError("GitHub 版本接口暂时不可用。") from Error
	except (OSError,subprocess.TimeoutExpired,KeyError,TypeError,json.JSONDecodeError) as Error:
		raise ValueError("暂时无法读取 GitHub 版本信息。请检查网络，或直接前往发布页。") from Error


def latest(Confirm=False):
	# Before any download, obtain the pin directly from the fixed public API,
	# independent of gh credentials, PATH, or a redirected metadata endpoint.
	return stable(public_json(ROUTE+"?per_page=30",DirectOnly=Confirm))
