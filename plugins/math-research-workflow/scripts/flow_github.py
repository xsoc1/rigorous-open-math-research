"""Optional GitHub transport. The portable objects and the gate are forge independent."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import base64
import json
import os
import re
import subprocess
import tempfile

import research_state as state
from agent_review import ensure
from flow_materials import REPO, MAX_TOTAL
from flow_release import git

FILE = "mathdesk-result.zip"
LINK = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/blob/([0-9a-f]{40})/mathdesk-result\.zip",re.ASCII)


def gh(*Args, Data=None):
	Env = dict(os.environ,GH_NO_UPDATE_NOTIFIER="1",GH_PROMPT_DISABLED="1",GH_PAGER="")
	try:
		P = subprocess.run(["gh","api","--hostname","github.com",*Args],input=Data,
			capture_output=True,env=Env,timeout=125,**state.hidden_child_options())
	except FileNotFoundError as Error:
		raise ValueError("GitHub 传输需要 gh。也可以使用本地 ZIP。") from Error
	ensure(P.returncode==0,"GitHub 未完成："+P.stderr.decode("utf8","replace")[:280])
	return json.loads(P.stdout)


def download(Link):
	Hit = LINK.fullmatch(Link)
	ensure(Hit and not {".",".."}&set(Hit[1].split("/")),"请给出指向固定提交的 GitHub 成果包链接")
	Repo,Rev = Hit.groups()
	Endpoint = "repos/"+Repo+"/contents/"+FILE+"?ref="+Rev
	About = gh(Endpoint)
	ensure(About["type"]=="file" and About["path"]==FILE and About["size"]<=MAX_TOTAL+8_000_000,"附件类型或大小不符")
	# Raw terminal output on some platforms passes through a character transcoder.
	# The JSON API transports binary originals without changing a single byte.
	Blob = About
	if(About["encoding"]!="base64"):
		ensure(re.fullmatch("[0-9a-f]{40}",About["sha"]),"附件标识无效")
		Blob = gh("repos/"+Repo+"/git/blobs/"+About["sha"])
	ensure(Blob["sha"]==About["sha"] and Blob["encoding"]=="base64","无法确认附件版本")
	Raw = base64.b64decode("".join(Blob["content"].split()),validate=True)
	ensure(len(Raw)==About["size"],"未完整收到成果包")
	return Raw


def identity(Repo):
	ensure(REPO.fullmatch(Repo) and not {".",".."}&set(Repo.split("/")),"请先确认连接的 GitHub 仓库")
	with ThreadPoolExecutor(2) as Pool:
		Target,User = Pool.map(gh,("repos/"+Repo,"user"))
	ensure(Target["full_name"].casefold()==Repo.casefold() and Target["permissions"]["push"],"当前身份不能推送到该仓库")
	ensure(re.fullmatch(r"[\w-]+",User["login"],re.ASCII),"不支持的 GitHub 提交身份")
	return dict(repository=Target["full_name"],base=Target["default_branch"],id=Target["id"],
		private=Target["private"],account=User["login"],actor=User["id"])


def check_target(Info, Base, *, Fresh=False):
	if(not Fresh):
		ensure(identity(Info["repository"])==Info,"账号、仓库或默认分支有变化，请重新预览")
	if(Base):
		from urllib.parse import quote
		Remote = gh("repos/"+Info["repository"]+"/commits/"+quote(Info["base"],safe=""))
		ensure(Remote["sha"]==Base,"主线已变化，请先更新并重新预演")


def push(Folder, Info, Branch, Title, Parent=None):
	"""Create only a new topic ref. A retry may reuse an exact, already uploaded tree."""
	check_target(Info,Parent)
	Repo = Info["repository"]
	ensure(re.fullmatch(r"[\w][\w.-]*(?:/[\w][\w.-]*)+",Branch,re.ASCII) and Branch!=Info["base"],"请使用独立的交付分支")
	git(Folder,"check-ref-format","--branch",Branch)
	Actor = Info["account"]
	Mail = str(Info["actor"])+"+"+Actor+"@users.noreply.github.com"
	git(Folder,"-c","user.name="+Actor,"-c","user.email="+Mail,"commit","-q","-m",Title)
	Tree = git(Folder,"rev-parse","HEAD^{tree}")
	Target = "refs/heads/"+Branch
	Remote = "https://github.com/"+Repo+".git"
	Settings = ("-c","credential.helper=","-c","credential.helper=!gh auth git-credential","-c","credential.username="+Actor)
	Existing = git(Folder,*Settings,"ls-remote","--heads",Remote,Target,Timeout=120)
	if(Existing):
		Head = Existing.split()[0]
		Entry = gh("repos/"+Repo+"/commits/"+Head)
		ensure((Entry.get("author") or {}).get("id")==Info["actor"] and Entry["commit"]["tree"]["sha"]==Tree and [P["sha"] for P in Entry["parents"]]==([Parent] if Parent else []),
			"远端分支已有其他内容。请选择新分支")
	else:
		Head = git(Folder,"rev-parse","HEAD")
		git(Folder,*Settings,"push","--porcelain",Remote,"HEAD:"+Target,Timeout=200)
	try:
		ensure(gh("repos/"+Repo+"/git/ref/heads/"+Branch)["object"]["sha"]==Head,"远端分支已变化")
	except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as Error:
		State = "已有同版提交" if Existing else "推送已返回成功"
		raise ValueError(f"{Repo}:{Branch} · {State} {Head}，远端版本未确认，请先回查分支："+str(Error)[:200]) from Error
	return Head


def send_pull(Folder, Info, Detail):
	ensure(Detail["checks"]["ok"] and Detail["checks"]["review"],"只提交整批检查通过的成果")
	Repo,Branch = Info["repository"],Detail["branch"]
	Head = push(Folder,Info,Branch,Detail["title"],Detail["base"])
	# The branch now exists. A later timeout or base change must not look like
	# a failed push, and an uncertain POST must not trigger another write.
	from urllib.parse import urlencode
	Endpoint = "repos/"+Repo+"/pulls"
	Query = Endpoint+"?"+urlencode(dict(state="all",head=Repo.split("/")[0]+":"+Branch,base=Info["base"]))
	try:
		check_target(Info,Detail["base"])
		Items = gh(Query)
		if(not Items):
			Data = dict(head=Branch,base=Info["base"],title=Detail["title"],body=Detail["body"],draft=True)
			try:
				Items = [gh(Endpoint,"--method","POST","--input","-",Data=state.json_bytes(Data))]
			except (OSError,ValueError,subprocess.TimeoutExpired):
				Items = gh(Query)
		ensure(len(Items)==1 and Items[0]["state"]=="open" and Items[0]["head"]["sha"]==Head
			and Items[0]["base"]["sha"]==Detail["base"],"未找到唯一的同版开放 PR")
		return dict(head=Head,url=Items[0]["html_url"],number=Items[0]["number"],draft=Items[0]["draft"])
	except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as Error:
		raise ValueError(f"分支 {Repo}:{Branch} 已推送至 {Head}。PR 未确认，请先按分支核对远端："+str(Error)[:200]) from Error


def send_package(Raw, Info, Branch):
	with tempfile.TemporaryDirectory() as Tmp:
		Folder = Path(Tmp)
		git(Folder,"init","--quiet","--template=","--initial-branch=mathdesk-transfer")
		(Folder/FILE).write_bytes(Raw)
		git(Folder,"add","--",FILE)
		Head = push(Folder,Info,Branch,"MathDesk · 成果交接")
		Url = "https://github.com/"+Info["repository"]+"/blob/"+Head+"/"+FILE
		ensure(download(Url)==Raw,"GitHub 附件未能完整回读，请核对后再发送")
		return dict(head=Head,url=Url)
