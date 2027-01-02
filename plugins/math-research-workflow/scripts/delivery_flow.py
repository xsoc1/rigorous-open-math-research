"""Single versioned flow API. Only adapters grant a project, input, destination and confirmation."""
from pathlib import Path
import re
import subprocess
import sys

import agent_review as review
import flow_assets as assets
import flow_catalogue
import flow_exchange as exchange
import flow_impact as impact
import flow_materials as materials
import flow_release as release
import project_modules as modules
import research_state as state
from agent_review import ensure
from reading_materials import local

SCHEMA = "mathdesk/flow-v1"
# The same set of fields is enforced for flags, JSON and native calls. Paths and
# consent are capabilities of the calling host, not instructions in a packet.
FIELDS = {
	"capabilities":(), "plan":("base","claims","repository"), "assets":("query","claims","fields"),
	"impact":("base","claims"), "coverage":("claims",), "trace":("declaration",),
	"register":("claims","as"), "part":("claims","root","title","needs","as"),
	"borrow":("claims",), "pins":(), "receive":("link","withSurvey"),
	"sources":("claims",), "pack":("claims","owners","withSurvey"), "share":("claims","repository","branch","owners","withSurvey"),
	"stage":("claims","base","repository","branch","owners"), "publish":("claims","base","repository","branch","owners")
}
FILES = {"register","receive","trace"}
PROJECTS = {"borrow","pins","assets"}
CONFIRM = {"register","receive","borrow","part","stage","publish","share"}
NETWORK = {"publish","share"}
MULTIPLE = {"plan","sources","borrow","stage","publish","pack","share"}


def validate(Request, Source, Output, Confirm):
	ensure(isinstance(Request,dict) and Request.get("schema")==SCHEMA,"需要 "+SCHEMA+" 请求")
	Op = Request["operation"]
	ensure(Op in FIELDS,"操作不受支持，请先查询 capabilities")
	ensure(Request.keys()<={"schema","operation",*FIELDS[Op]},"请求含有无关字段")
	for K in FIELDS[Op]:
		if(K not in Request):
			continue
		Value = Request[K]
		if(K=="withSurvey"):
			ensure(isinstance(Value,bool),"请指定是否一并传递综述小节")
		elif(K=="owners"):
			ensure(isinstance(Value,dict) and len(Value)<=768 and all(
				re.fullmatch(r"(?:sym|topic|ref)-[\w.-]{1,72}",Name) and isinstance(Ids,list)
				and len(Ids)<=256 and all(isinstance(I,str) for I in Ids) and len(Ids)==len(set(Ids))
				for Name,Ids in Value.items()),"请核对附录标识和关联稿件")
		elif(K in ("claims","needs")):
			ensure(isinstance(Value,list) and len(Value)<=256 and all(isinstance(S,str)
				and re.fullmatch(r"[\w.-]{1,72}",S) for S in Value) and len(set(Value))==len(Value),"命题列表无效或重复")
		else:
			ensure(isinstance(Value,str) and 0<len(Value)<=512 and not re.search(r"[\x00-\x1f]",Value),"字段无效："+K)
	N = len(Request.get("claims",[]))
	if(Op!="plan" and (Op in MULTIPLE or Op in ("part","register","coverage"))):
		ensure(N,"请选择成果")
	ensure(Op in MULTIPLE or N<=1,"只选一项来查看详情")
	if(Op in ("stage","publish","impact")):
		ensure(Request.get("base"),"请提供本地可读取的目标主线版本")
	if(Op in NETWORK):
		ensure(Request.get("repository"),"请明确指定 GitHub 仓库")
	if(Op in ("stage","publish","share")):
		ensure(Request.get("branch"),"请指定新的工作分支")
	if(Source):
		ensure(Op in FILES|PROJECTS and not Request.get("link"),"来源与本操作不符")
	elif(Op in FILES or Op in ("borrow","pins")):
		ensure(Op=="receive" and Request.get("link"),"请选择来源")
	ensure(not Output or Op in ("stage","pack","sources"),"不支持指定输出路径")
	ensure(not Confirm or Op in CONFIRM and re.fullmatch(r"[a-f0-9]{64}",Confirm),"不能确认此请求")
	if(Op=="stage"):
		ensure(bool(Confirm)==bool(Output),"确认本地候选时需同时选择新目录")
	if(Op=="part"):
		ensure(Request.get("root") and Request.get("title"),"请选择封装内的分项和短题名")
	return Op


def view(Root, Base="", Cache=None):
	Root = Path(Root).resolve(strict=True)
	ensure(Root.is_dir() and (modules.enabled(Root) or local(Root,exchange.CLAIMS).is_file()),"请选择已登记命题的研究项目")
	# A staging cache is a destination, not a replacement source of review authority.
	View = assets.Library(Root,Base,review.registered_workspace(Root) or Cache)
	View.plan_home = Cache or View.workspace
	return View


def intake(View, Op, Request, Source, Confirm):
	Origin,Chapters,Supplied = {},{},()
	WithSurvey = Request.get("withSurvey",False)
	Keys = Request.get("claims")
	if(Op=="receive"):
		if(Source):
			Raw = review.read(Source,materials.MAX_TOTAL+8_000_000)
		else:
			import flow_github
			Raw = flow_github.download(Request["link"])
		Manifest,Writes,Old,Added = exchange.receive(View,Raw,WithSurvey=WithSurvey)
		if(not Source):
			ensure(flow_github.LINK.fullmatch(Request["link"])[1].casefold()==Manifest["repository"].casefold(),
				"附件仓库与成果来源不一致，请向发送者核实")
		Records = Manifest["records"]
		Chapters = Manifest.get("chapters",{})
		Supplied = set(Manifest["files"]) - (set() if WithSurvey else Chapters.keys())
		Origin = dict(repository=Manifest["repository"],commit=Manifest["commit"],link=Request.get("link"),
			package=state.digest(Raw),versions=Manifest["pins"])
	else:
		if(Op=="borrow"):
			Peer = view(Source)
			ensure(Peer.root!=View.root,"同项目请直接引用命题版本")
			Group = exchange.borrow(Peer,Keys,View)
			Records,Blobs = Group.records,Group.paths
			Origin = dict(repository=exchange.source_id(Peer),commit=Group.commit)
		elif(Op=="part"):
			Records,Blobs = exchange.published_part(View,Keys[0],Request["root"],Request["title"],
				Request.get("needs",[]),Request.get("as"))
		else:
			Records,Blobs = exchange.registration(View,Source,Keys[0],Request.get("as"))
		Writes,Old,Added = exchange.proposal(View,Records,Blobs,Sender=Origin.get("repository",""))
		Supplied = Blobs
	if(Chapters):
		Origin.update(chapters={P:C["title"] for P,C in Chapters.items()},withSurvey=WithSurvey)
	Preview = exchange.preview(View,Op,Records,Writes,Added,Origin,Supplied=Supplied)
	if(not Writes):
		return dict(Preview,status="unchanged")
	if(Confirm):
		ensure(Confirm==Preview["token"],"来源、项目或接入范围已变化，请重新预览")
		exchange.commit_additions(View,Writes,Old,Chapters=Chapters if WithSurvey else None)
	return dict(Preview,status="applied" if Confirm else "preview")


def outbound(View, Op, Request, Output, Confirm, Connection):
	Account = None
	Repo = Request.get("repository","")
	Keys = Request["claims"]
	if(Op in NETWORK):
		import flow_github
		ensure(Repo.casefold()==materials.source_repo(View.root).casefold(),"交付目标须与本项目的 origin 一致")
		Account = flow_github.identity(Repo)
		ensure(re.fullmatch(r"[\w][\w.-]*(?:/[\w][\w.-]*)+",Request["branch"],re.ASCII)
			and Request["branch"]!=Account["base"],"请使用独立的交付分支")
		if(Connection):
			Bound = (Connection["repository"],Connection["account"],Connection["base"],Connection["visibility"]=="private")
			ensure(Bound==(Account["id"],Account["account"],Account["base"],Account["private"]),"登录、仓库或可见性已变化，请重新连接")
	if(Op in ("stage","publish")):
		if(Account):
			flow_github.check_target(Account,View.base,Fresh=True)
		Result = release.stage(View,Keys,Repo,Request["branch"],Output,Confirm,Account,Request.get("owners"))
		Status = "blocked" if not Result["checks"]["ok"] else "published" if "pull" in Result else "staged" if Output else "preview"
		return dict(Result,status=Status)
	Group = materials.Collection(View,Keys,Owners=Request.get("owners"))
	Raw,Manifest = exchange.pack(Group,WithSurvey=Request.get("withSurvey",False))
	Result = dict(Group.describe(),status="preview",repository=Group.repository,commit=Group.commit,
		versions=Manifest["pins"],bytes=len(Raw))
	if(Statements:=exchange.route_summary(Group.records,View.raw)):
		Result["routeContext"] = Statements
	if(Account):
		Result.update(account=Account,branch=Request["branch"])
		Result["token"] = exchange.fingerprint([Request,Account,Manifest])
		if(Confirm):
			ensure(Confirm==Result["token"],"账号、来源或范围已变化，请重新确认")
			Attachment = flow_github.send_package(Raw,Account,Request["branch"])
			Result.update(status="shared",attachment=Attachment)
	elif(Output):
		Pathname = Output.resolve()
		ensure(Pathname.suffix.lower()==".zip" and not Pathname.is_relative_to(View.root),"请在项目之外新建 ZIP 文件")
		review.fresh_file(Pathname,Raw)
		Result.update(status="saved",file=str(Pathname))
	return Result


def dispatch(Root, Request, Source, Output, Confirm, Cache, Connection):
	Op = validate(Request,Source,Output,Confirm)
	if(Op=="capabilities"):
		return dict(operations=FIELDS,confirm=sorted(CONFIRM),files=sorted(FILES),projects=sorted(PROJECTS),
			multiple=sorted(MULTIPLE),network=sorted(NETWORK),bundle=exchange.FORMAT)
	Key = next(iter(Request.get("claims",())),None)
	View = view(Source if Source and Op=="assets" else Root,Request.get("base",""),Cache)
	if(Op=="plan"):
		Keys = Request.get("claims",[])
		ensure(set(Keys)<=View.rows.keys(),"未找到指定命题")
		Repo = Request.get("repository","")
		Plan = release.plan(View,Repo,Key if len(Keys)==1 else None)
		if(len(Keys)>1):
			Plan["selection"] = release.batch(View,Keys,Repo,Detailed=True)
		return Plan
	if(Op=="assets"):
		ensure(Request.get("fields","summary") in ("summary","index"),"fields 选 summary 或 index")
		return dict(items=View.assets(Request.get("query",""),Key,Request.get("fields")=="index"),
			repository=materials.source_repo(View.root))
	if(Op=="coverage"):
		ensure(Key in View.rows,"未找到指定命题")
		return impact.coverage(View,Key)
	if(Op=="impact"):
		return impact.impact(View,Key)
	if(Op=="pins"):
		Peer = view(Source)
		Repo = exchange.source_id(Peer)
		return dict(repository=Repo,items=impact.compare_pins(View,Peer,Repo))
	if(Op=="trace"):
		return assets.inspect_calls(View,review.read(Source,256_000_000),Request.get("declaration"))
	if(Op=="sources"):
		return materials.sources(View,Request["claims"],Output)
	if(Op in ("stage","pack","share","publish")):
		return outbound(View,Op,Request,Output,Confirm,Connection)
	return intake(View,Op,Request,Source,Confirm)


def execute(Root, Request, *, Source=None, Output=None, Confirm=None, Cache=None, Connection=None):
	"""Recheck inputs from the selected project on every confirmation. Never trust UI state."""
	Op = Request.get("operation") if isinstance(Request,dict) else None
	try:
		with modules.snapshot():
			Result = dispatch(Root,Request,Source,Output,Confirm,Cache,Connection)
		if(Op=="register" and Confirm and Result.get("status")=="applied"):
			import desk_storage
			try:
				Project = Path(Root).resolve(strict=True)
				Workspace = Cache or review.registered_workspace(Project)
				if(Workspace and (Report:=desk_storage.after_registration(Workspace,Project,Result["added"]))):
					Result["storage"] = Report
			except desk_storage.FAILURES as Error:
				Result["storage"] = dict(status="blocked",error=str(Error))
		return dict(schema=SCHEMA,operation=Op,status="ok") | Result
	except exchange.RouteDifference as Error:
		return dict(schema=SCHEMA,operation=Op,status="blocked",error=str(Error),routeDifference=Error.comparison)
	except flow_catalogue.AppendixDifference as Error:
		return dict(schema=SCHEMA,operation=Op,status="blocked",error=str(Error),appendixDifference=Error.comparison)
	except subprocess.TimeoutExpired:
		Message = "Git 或 GitHub 未在限时内返回。若正在提交，请先核对远端分支，再按原预览重试。"
	except (KeyError,TypeError,AttributeError,IndexError,RecursionError,StopIteration) as Error:
		Message = "材料格式或字段不完整："+str(Error)[:160]
	except (OSError,ValueError,RuntimeError) as Error:
		Message = str(Error)
	return dict(schema=SCHEMA,operation=Op,status="blocked",error=Message)


def cli(Args):
	try:
		return from_args(Args)
	except (OSError,ValueError,TypeError,RecursionError) as Error:
		return dict(schema=SCHEMA,operation=Args.operation,status="blocked",error=str(Error))


def from_args(Args):
	FromFlags = {K:getattr(Args,K) for K in ("claims","needs","query","link","base","branch","repository","title","root","declaration","as","fields")
		if getattr(Args,K) is not None}
	if(getattr(Args,"withSurvey",False)):
		FromFlags["withSurvey"] = True
	if(Args.input):
		ensure(not FromFlags and not Args.operation,"JSON 和命令行操作只选择一种")
		Raw = sys.stdin.buffer.read(1_000_001) if str(Args.input)=="-" else review.read(Args.input,1_000_000)
		ensure(len(Raw)<=1_000_000,"请求过长")
		Request = review.parse(Raw)
	else:
		Request = dict(schema=SCHEMA,operation=Args.operation or "capabilities",**FromFlags)
	if(Request.get("operation")!="capabilities"):
		ensure(Args.project,"请选择 --project")
	Cache = getattr(Args,"workspace",None)
	if(Cache):
		import storage_files
		ensure(Request["operation"] in ("register","stage","publish"),"仅在登记或准备交付分支时指定工作区")
		Cache = storage_files.absolute(Cache)
	return execute(Args.project,Request,Source=Args.source,Output=Args.output,Confirm=Args.confirm,Cache=Cache)
