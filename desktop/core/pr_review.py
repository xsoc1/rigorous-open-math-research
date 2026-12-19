"""Optional GitHub boundary. Read only on request. Never check out, execute or merge PR code."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote

import agent_review as review
from agent_review import ensure, state
import versions


def target(Url):
	M = re.fullmatch(r"https://github\.com/([a-zA-Z0-9][\w-]*/[\w.-]+)/pull/([1-9]\d{0,9})/?",Url.strip(),re.ASCII)
	ensure(M and M[1].split("/")[-1] not in (".",".."),"请输入完整的 github.com 仓库 PR 链接")
	return M[1],int(M[2])


def cli():
	Installed = Path(os.environ.get("ProgramFiles","C:/Program Files"))/"GitHub CLI/gh.exe"
	return str(Installed) if os.name=="nt" and Installed.is_file() else shutil.which("gh.exe") or shutil.which("gh")


def github(Args, Body=None):
	Exe = cli()
	ensure(Exe,"未安装 GitHub CLI，可复制审阅正文，在 GitHub 确认")
	Env = dict(os.environ,GH_HOST="github.com",GH_PROMPT_DISABLED="1",GH_NO_UPDATE_NOTIFIER="1")
	try:
		R = subprocess.run([Exe,*Args],cwd=Path(__file__).parent,env=Env,capture_output=True,timeout=22,
			input=Body or b"",**state.hidden_child_options())
	except subprocess.TimeoutExpired:
		raise ValueError("GitHub 超时，请核对远端状态") from None
	if(R.returncode):
		Error = R.stderr.lower()
		if(b"rate limit" in Error or b"429" in Error):
			raise ValueError("GitHub 限流，已暂停自动刷新，请稍后重试")
		if(any(S in Error for S in (b"timeout",b"dial tcp",b"connectex",b"network",b"eof",b"tls handshake"))):
			raise ValueError("GitHub 暂时离线，保留上次同步结果")
		if(b"409" in Error or b"405" in Error):
			raise ValueError("分支已变化、存在冲突或仓库规则不允许，请刷新 PR")
		if(b"422" in Error):
			raise ValueError("GitHub 拒绝了请求，请核对分支、已有 PR 和操作权限")
		raise ValueError("GitHub 请求未成功，请检查登录、仓库和权限")
	return json.loads(R.stdout)


def api(Route, Body=None):
	if(not cli() and Body is None):
		import urllib.request
		class Direct(urllib.request.HTTPRedirectHandler):
			def redirect_request(self,*Args):
				return None
		with urllib.request.build_opener(Direct).open("https://api.github.com/"+Route,timeout=15) as Response:
			return json.loads(Response.read(4_000_000))
	Args = ["api","--hostname","github.com",Route]
	if(Body is not None):
		Args.extend(["--method","POST","--input","-"])
	return github(Args,state.json_bytes(Body) if Body is not None else None)


def route(Pr):
	return "repos/"+Pr["repo"]+"/pulls/"+str(Pr["number"])


def live_base(Repo, Base):
	Name = Base["ref"]
	ensure(Name and not any(S in ("",".","..") for S in Name.split("/")),"目标分支无效")
	R = api("repos/"+Repo+"/git/ref/heads/"+quote(Name,safe="/"))
	O = R.get("object",{})
	ensure(R.get("ref")=="refs/heads/"+Name and O.get("type")=="commit" and re.fullmatch("[0-9a-f]{40}",O.get("sha","")),"无法确认 PR 目标分支当前版本")
	return O["sha"]


def pin(Url):
	Repo,Number = target(Url)
	D = api(route(dict(repo=Repo,number=Number)))
	B = D["base"]["repo"]
	ensure(B["full_name"].casefold()==Repo.casefold() and D["number"]==Number and D["state"]=="open","PR 已关闭或目标已变化")
	ensure(all(re.fullmatch("[0-9a-f]{40}",D[K]["sha"]) for K in ("head","base")),"PR 版本不完整")
	return dict(repo=B["full_name"],number=Number,repository=B["id"],head=D["head"]["sha"],base=live_base(Repo,D["base"]),
		visibility=B["visibility"],author=D["user"]["login"],draft=D["draft"],count=D["changed_files"])


def scope(Root, P):
	"""Only allow approval of fully accounted-for changes. No checkout or Git hooks."""
	Pr = P["pr"]
	ensure(versions.git(Root,"rev-parse","HEAD").strip()==Pr["head"],"本地 HEAD 不是该 PR 的最新提交")
	import project_modules as modules
	Names = set(P["inputs"])
	if(modules.enabled(Root)):
		from integration import tree
		Tracked = modules.tracked(tree(Root,None,Pr["head"])[0])
		ensure(set(Tracked)==set(modules.files(Root)),"本地成果目录和 PR 不同，请重新送审")
		Names.update(Tracked)
	if(not modules.enabled(Root) or (Root/"state/claims.json").exists()):
		Names.add("state/claims.json")
	if((Root/"state/research.json").exists()):
		Names.add("state/research.json")
	for Name in Names:
		Raw = review.read(review.local(Root,Name))
		ensure(b"\x00" not in Raw and versions.git(Root,"--no-replace-objects","cat-file","blob",Pr["head"]+":"+Name)
			.encode().replace(b"\r\n",b"\n")==Raw.replace(b"\r\n",b"\n"),"工作区与 PR 原件不一致或不是文本: "+Name)
		if(Name in P["inputs"]):
			ensure(P["inputs"][Name]["sha256"]==state.digest(Raw),"原件已变更")
	if(not 0<Pr["count"]<=100):
		return ["变更范围需人工核对"]
	Changes = api(route(Pr)+"/files?per_page=100")
	Allowed = {A["path"] for I in P["claims"] if not I["context"] for A in I["anchors"] if A["role"]=="proof"}
	if(len(Changes)!=Pr["count"] or any(C["filename"] not in Allowed or C["status"] not in ("added","modified") for C in Changes)):
		return ["还有证明文件以外的更改，整条 PR 需人工复核"]
	return []


def render(P, Decision, Action, Reasons):
	Claims = {I["id"]:I for I in P["claims"]}
	Goal = {"research":"研究稿","formal":"正式成果","strict":"严格核验"}[P["goal"]]
	R = Decision["report"]
	Lines = ["**数学审阅 · "+Goal+"** · "+Action,""]
	if(Decision["trust"]=="ADVISORY"):
		Lines.append("仅供讨论，独立审阅身份尚未确认。")
	for Vote in R["claim_results"]:
		C = Claims[Vote["id"]]
		Proof = next((A for A in C["anchors"] if A["role"]=="proof"),None)
		Link = ""
		if(Proof):
			Line = re.match(r"L([1-9]\d*)",Proof["locator"])
			Url = "https://github.com/"+P["pr"]["repo"]+"/blob/"+P["pr"]["head"]+"/"+quote(Proof["path"],safe="/")
			Link = " · [证明原文]("+Url+("#L"+Line[1] if Line else "")+")"
		Lines.append("- "+C["title"]+Link+" · "+Vote["verdict"]+"："+Vote["reason"])
	for S in Decision["status"]:
		Lines.extend("- 外部前提："+A for A in S["assumptions"])
	Existing = {V["reason"] for V in R["claim_results"]}
	Lines.extend("- "+T for T in dict.fromkeys(R["findings"]+R["limitations"]+Reasons) if T not in Existing)
	Lines.extend(["","版本 "+P["pr"]["head"][:12]+" · MathDesk "+Decision["packet"][:16]])
	Body = "\n".join(Lines)
	ensure(len(Body)<60000,"正文过长，请分开审阅")
	return Body


def preview(Root, Url, P, Decision):
	Pr = P["pr"]
	ensure(Pr and pin(Url)==Pr,"PR 已更新或目标已变，旧意见保留，请重新送审")
	Reasons = scope(Root,P)
	Account = api("user")["login"] if cli() else ""
	Writable = bool(Account and not Pr["draft"])
	Action = Decision["action"]
	if(not Writable):
		Reasons.append("草稿或未连接 GitHub CLI，仅预览")
	elif(Pr["author"].casefold()==Account.casefold()):
		Reasons.append("作者账号只能评论，不得自批或自退")
		Action = "COMMENT"
	if(Action=="APPROVE" and not Reasons):
		try:
			Checks = github(["pr","checks",str(Pr["number"]),"--repo",Pr["repo"],"--required","--json","name,bucket"])
			if(not Checks or not all(C["bucket"]=="pass" for C in Checks)):
				Reasons.append("必需检查尚未全部通过")
		except (ValueError,OSError,KeyError):
			Reasons.append("无法确认所有必需检查")
	if(Reasons and Action=="APPROVE"):
		Action = "COMMENT"
	return dict(account=Account,writable=Writable,action=Action,pr=Pr,
		body=render(P,Decision,Action,Decision["blocks"]+Reasons))


def publish(Folder, Preview):
	Pr = Preview["pr"]
	ensure(Preview["writable"],"此账号或 PR 不可提交")
	Body = dict(event=Preview["action"],commit_id=Pr["head"],body=Preview["body"])
	Endpoint = route(Pr)+"/reviews"
	Name = state.digest(state.json_bytes(Preview))
	File = Folder/(Name+".json")
	with state.writer_lock(Folder/"send.lock"):
		if(File.exists()):
			Old = review.parse(File.read_bytes())
			if(Old.get("url")):
				return Old
			Matches = [R for R in api(Endpoint+"?per_page=100") if R["user"]["login"]==Preview["account"]
				and R["commit_id"]==Pr["head"] and R["body"]==Body["body"]]
			ensure(Matches,"此前提交状态不明，请在 GitHub 核对；不重复发送")
			Sent = Matches[0]
		else:
			state.atomic_write(File,b'{"pending":true}')
			Sent = api(Endpoint,Body)
		Actual = api(Endpoint+"/"+str(int(Sent["id"])))
		ensure(Actual["user"]["login"]==Preview["account"] and Actual["commit_id"]==Pr["head"] and
			Actual["state"]=={"APPROVE":"APPROVED","REQUEST_CHANGES":"CHANGES_REQUESTED","COMMENT":"COMMENTED"}[Body["event"]],
			"远端回读不一致，请人工核对")
		Result = dict(url=Actual["html_url"],state=Actual["state"],commit=Actual["commit_id"])
		state.atomic_write(File,state.json_bytes(Result))
		return Result
