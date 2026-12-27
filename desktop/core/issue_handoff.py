"""Match an explicit local handoff to the issue assigned to the connected account."""
import issue_assignments as tasks
from agent_review import ensure
import github_board as board


def belongs(Row, Config):
	return (Row["repository"],Row["account"])==(Config["repository"],Config["account"])


def ticket(Config, Number):
	ensure(type(Number)==int and Number>0,"请选择要交接的议题")
	Query = "item:issue(number:"+str(Number)+"){number title body updatedAt state assignees(first:12){nodes{login}}}"
	Item = board.verify(Config,Query)["item"]
	ensure(Item and Item["number"]==Number,"议题已移除或无法查看")
	return Item


def reason(Config, Item):
	if(Item["state"]!="OPEN"):
		return "议题已关闭"
	if(not any(P["login"]==Config["account"] for P in Item["assignees"]["nodes"])):
		return "已不由当前账号负责"
	return ""


def save(Root, Config, Number, Target, Focus=None):
	Item = ticket(Config,Number)
	Why = reason(Config,Item)
	ensure(not Why,Why)
	if("body" in Target):
		ensure(Item["title"]==Target["title"] and Item["body"]==Target["body"],"议题内容已变，请刷新后重新交接")
	else:
		ensure(Item["updatedAt"]==Target["updatedAt"],"议题已变化，请刷新后确认")
	Row = dict(repository=Config["repository"],repo=Config["repo"],account=Config["account"],number=Number,
		title=Item["title"],body=Item["body"],updated=Item["updatedAt"],reason="")
	if(Focus):
		import result_record
		ensure(isinstance(Focus,str) and any(R["id"]==Focus and R["kind"] in ("question","open")
			for R in result_record.catalog(Root)["claims"]),"关联的问题已变化，请刷新后选择")
		Row["focus"] = Focus
	def put(Rows):
		for I,R in enumerate(Rows):
			if(R["repository"]==Config["repository"] and R["number"]==Number):
				if(R["reason"]):
					Rows.pop(I)
					break
				if(Focus is None and "focus" in R):
					Row["focus"] = R["focus"]
				Rows[I] = Row
				return
		Rows.append(Row)
	return positions(tasks.update(Root,put),Config)[Number]


def positions(Rows, Config):
	Active = 0
	Out = {}
	for R in Rows:
		if(not R["reason"]):
			Active += 1
		if(belongs(R,Config)):
			Out[R["number"]] = dict(position=0 if R["reason"] else Active,reason=R["reason"])
			if(R.get("focus")):
				Out[R["number"]]["focus"] = R["focus"]
	return Out


def refresh(Root, Config, Data):
	_,Rows = tasks.read(Root)
	if(not Rows):
		return {}
	Visible = {I["number"]:I for I in Data["items"] if I["__typename"]=="Issue"}
	Updates = {}
	for R in Rows:
		if(R["reason"] or not belongs(R,Config)):
			continue
		Number = R["number"]
		Item = Visible.get(Number)
		if(Item and R["updated"]==Item["updatedAt"] and not reason(Config,Item)):
			continue
		try:
			Item = ticket(Config,Number)
			Why = reason(Config,Item)
			if(not Why and (Item["title"],Item["body"])!=(R["title"],R["body"])):
				Why = "议题内容已变"
			Updates[Number] = (R,dict(R,reason=Why,updated=Item["updatedAt"]))
		except ValueError:
			Updates[Number] = (R,dict(R,reason="暂时无法核对议题"))
	if(Updates):
		def change(Current):
			for I,Row in enumerate(Current):
				Pair = Updates.get(Row["number"])
				if(Pair and Row==Pair[0]):
					Current[I] = Pair[1]
		Rows = tasks.update(Root,change)
	return positions(Rows,Config)


def pause(Root, Config):
	if(any(belongs(R,Config) and not R["reason"] for R in tasks.read(Root)[1])):
		def change(Rows):
			for R in Rows:
				if(belongs(R,Config) and not R["reason"]):
					R["reason"] = "已断开仓库连接"
		tasks.update(Root,change)


def local_action(Root, Config, Request):
	Number = Request["number"]
	ensure(type(Number)==int and Number>0,"无效的议题")
	if(Request["op"]=="board-task-save"):
		return save(Root,Config,Number,dict(updatedAt=Request["updatedAt"]),Request.get("focus"))
	def remove(Rows):
		Rows[:] = [R for R in Rows if not (belongs(R,Config) and R["number"]==Number)]
	return positions(tasks.update(Root,remove),Config)
