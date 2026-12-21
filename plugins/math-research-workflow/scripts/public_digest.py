"""Public math-frontier-digest data. Never evaluate the downloaded JavaScript."""
from datetime import date
from http.client import HTTPException
from pathlib import Path
import json
import os
import re
import tempfile
import time
from urllib.parse import urlsplit

SOURCE = "https://raw.githubusercontent.com/xsoc1/math-frontier-digest/main/stories.js"
CACHE = Path(os.getenv("LOCALAPPDATA") or Path.home()/".mathdesk")/"MathDesk/public/stories.js"
LIMIT = 24*1024*1024


def bundled():
	"""Locate an offline release as data only. Never import code from a user's cache."""
	Own = Path(__file__).resolve().parents[3]/"core/stories.js"
	Bin = CACHE.parent.parent/"bin"
	if(Own.is_file() or not Bin.is_dir()):
		return Own
	# The standalone compatibility plugins have no copy of the desktop archive.
	# Only consider completed single-file extractions, not staging directories.
	Available = []
	try:
		for Folder in Bin.iterdir():
			Match = re.fullmatch(r"(\d{1,5}\.\d{1,5}\.\d{1,5})-[a-f0-9]{12}",Folder.name)
			if(Match):
				Available.append((tuple(map(int,Match[1].split("."))),Folder))
	except OSError:
		return Own
	for Version,Folder in sorted(Available,reverse=True):
		try:
			File = Folder/"core/stories.js"
			if(File.is_file() and File.resolve().is_relative_to(Bin.resolve())
				and (Folder/".ready").read_bytes()==".".join(map(str,Version)).encode()):
				return File
		except OSError:
			continue
	return Own


BUNDLED = bundled()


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


def default_feed(*, Parsed=False):
	Override = os.getenv("MATH_RESEARCH_FEED")
	if(Override):
		return Path(Override)
	Best = local()
	return Best[1 if Parsed else 0] if Best else None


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
