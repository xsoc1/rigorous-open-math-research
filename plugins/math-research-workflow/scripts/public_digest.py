"""Public math-frontier-digest data. Never evaluate the downloaded JavaScript."""
from datetime import date
from http.client import HTTPException
from pathlib import Path
import json
import os
import tempfile
import time
from urllib.parse import urlsplit

SOURCE = "https://raw.githubusercontent.com/xsoc1/math-frontier-digest/main/stories.js"
BUNDLED = Path(__file__).resolve().parents[3]/"core/stories.js"
CACHE = Path(os.getenv("LOCALAPPDATA") or Path.home()/".mathdesk")/"MathDesk/public/stories.js"
LIMIT = 24*1024*1024


def parse(Raw):
	if(len(Raw)>LIMIT):
		raise ValueError("资料库超过读取上限")
	Text = Raw.decode("utf-8-sig").strip()
	if(not Text.startswith("window.DIGEST=")):
		raise ValueError("无法识别日报格式")
	Data = json.loads(Text.removeprefix("window.DIGEST=").removesuffix(";"))
	Rows = Data.get("stories") if isinstance(Data,dict) else None
	if(not isinstance(Rows,list) or not Rows):
		raise ValueError("日报内容为空")
	Stories = []
	for Row in Rows:
		if(not isinstance(Row,list) or len(Row)<7 or not all(isinstance(Row[I],str) for I in (0,1,3,4,5))
			or not isinstance(Row[2],int) or not isinstance(Row[6],list)):
			raise ValueError("日报条目格式不符")
		date.fromisoformat(Row[0])
		Links = []
		for Url in Row[6]:
			if(not isinstance(Url,str)):
				raise ValueError("日报链接格式不符")
			Parts = urlsplit(Url)
			if(Parts.scheme in ("http","https") and Parts.hostname and Parts.username is None):
				Links.append(Url)
		Stories.append(Row[:6]+[Links])
	return sorted(Stories,key=lambda R:R[0],reverse=True)


def read(File):
	with File.open("rb") as Stream:
		return parse(Stream.read(LIMIT+1))


def local():
	# Prefer an updated package to an older cached archive.
	Best = None
	for File in (CACHE,BUNDLED):
		try:
			Rows = read(File)
			if(not Best or Rows[0][0]>Best[1][0][0]):
				Best = File,Rows
		except (OSError,ValueError,RecursionError):
			continue
	return Best


def default_feed():
	Override = os.getenv("MATH_RESEARCH_FEED")
	if(Override):
		return Path(Override)
	if(BUNDLED.is_file()):
		Best = local()
		if(Best):
			return Best[0]
	return None


def download():
	from urllib.request import HTTPRedirectHandler,build_opener
	class Fixed(HTTPRedirectHandler):
		def redirect_request(self,*Args):
			return None
	with build_opener(Fixed).open(SOURCE,timeout=8) as Reply:
		return Reply.read(LIMIT+1)


def archive(Update=False, Force=False):
	Best = local()
	Error = ""
	try:
		if(Update and (Force or not Best or Best[0]!=CACHE or time.time()-CACHE.stat().st_mtime>=86400)):
			Raw = download()
			Rows = parse(Raw)
			if(Best and Rows[0][0]<Best[1][0][0]):
				raise ValueError("远端期次早于本地")
			CACHE.parent.mkdir(parents=True,exist_ok=True)
			with tempfile.NamedTemporaryFile(dir=CACHE.parent,delete=False) as Temp:
				File = Path(Temp.name)
				try:
					Temp.write(Raw)
					Temp.close()
					File.replace(CACHE)
				finally:
					File.unlink(missing_ok=True)
			Best = CACHE,Rows
	except (OSError,ValueError,HTTPException,RecursionError) as Exc:
		Error = "更新失败，保留本地资料。"+str(Exc)[:140]
	if(not Best):
		raise ValueError(Error or "没有本地日报，请更新资料库。")
	File,Rows = Best
	return dict(rows=Rows,source=SOURCE,bundled=File==BUNDLED,warning=Error,
		due=File!=CACHE or time.time()-CACHE.stat().st_mtime>=86400)
