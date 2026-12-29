"""Rank leads locally against the active question, methods and obstacles. Never execute feeds."""
from collections import Counter
from datetime import date
import heapq
import json
import re
import sqlite3
from urllib.parse import urlsplit

import research_notes as notes
import research_state as state
from reading_materials import local

INBOX = ".research-state/intake.json"


def feed(Path, Since):
	if(isinstance(Path,list)):
		# Already validated in public_digest. Do not reopen a different snapshot.
		Data = {"stories":Path}
	elif(Path.suffix in (".sqlite3",".db")):
		# Only a trusted local math-digest archive. No mail, notes or archive paths.
		Db = sqlite3.connect(Path.resolve(strict=True).as_uri()+"?mode=ro",uri=True)
		try:
			Db.execute("PRAGMA trusted_schema=OFF")
			for Day,Slot,Pos,Kind,Title,Body,Urls in Db.execute(
				"SELECT day,slot,pos,kind,title,body,urls FROM docs WHERE kind IN ('story','pool','decision') AND day>=?",(Since,)):
				yield Day,f"{Day}-{Slot}-{Pos}" if Kind=="story" else Day,Title,Body,json.loads(Urls or "[]")
		finally:
			Db.close()
		return
	else:
		Text = Path.read_text(encoding="utf-8-sig").strip()
		Data = json.loads(Text.removeprefix("window.DIGEST=").removesuffix(";"))
	if(isinstance(Data,dict) and "stories" in Data):
		for Day,Slot,Pos,Title,_,Body,Urls,*Rest in Data["stories"]:
			yield Day,f"{Day}-{Slot}-{Pos}",Title,Body,Urls
	else:
		for Row in Data:
			yield Row["date"],Row.get("version",Row["date"]),Row["title"],Row.get("text",""),[Row["url"]]


def terms(Text):
	Words = set(re.findall(r"[a-zα-ω][a-zα-ω0-9_-]{2,}|[\u3400-\u9fff]+",Text.casefold()))
	Out = set()
	for Word in Words:
		if(Word[0] >= "\u3400"):
			Out.update(Word[I:I+N] for N in (2,3,4) for I in range(len(Word)-N+1))
		else:
			Out.add(Word)
	return Out-{"and","for","the","from","with","that","this","have","are","证明","一个","问题","研究","是否","存在","给出","可以","对于","结果","我们","数学","定理"}


def cues(Root):
	_,Data = notes.load(Root)
	Rows = notes.claims(Root)
	Texts = {K:" ".join(R.get(F,"") for F in ("title","gap","text")) for K,R in Rows.items()
		if K in Data["main"]+Data["frontier"] or R["kind"] in ("open","question","method") or R.get("gap")}
	for Topic in Data["topics"].values():
		Key = Topic["claims"][0]
		Texts[Key] = Texts.get(Key,"")+" "+" ".join(Topic.get(F,"") for F in ("title","obstacle","revisit"))
	Page = notes.read(Root,"state/overview.md") or notes.read(Root,"README.md") or b""
	Texts[""] = Page[:4000].decode("utf-8-sig","ignore")
	return {K:terms(V) for K,V in Texts.items()}


def inbox(Root, Data):
	Raw = notes.read(Root,INBOX)
	Items = json.loads(Raw) if Raw else []
	Seen = {S.get("lead") for S in Data["sources"].values()}
	return [I for I in Items if I["key"] not in Seen]


def discover(Roots, Path, Since, Query, Limit, Save):
	date.fromisoformat(Since)
	if(not 1<=Limit<=50):
		raise ValueError("limit must be 1..50")
	Query = Query.strip()
	Needle = Query.casefold()
	Direct = {}
	Profiles = {Root:cues(Root) for Root in Roots}
	Index = {}
	for Root,Profile in Profiles.items():
		for Key,Words in Profile.items():
			for Word in Words:
				Index.setdefault(Word,[]).append((Root,Key))
	Ranked = {Root:{} for Root in Roots}
	for Day,Version,Title,Body,Urls in feed(Path,Since):
		if(Day<Since or not Title or not isinstance(Urls,list)):
			continue
		Url = next((U for U in Urls if isinstance(U,str) and re.match(r"^https?://",U)
			and urlsplit(U).hostname and not urlsplit(U).username),None)
		if(not Url):
			continue
		Key = Url+"@"+str(Version)
		if(Needle and (Needle in Title.casefold() or Needle in (Body or "").casefold())):
			Direct[Key] = (int(Needle in Title.casefold()),Day,dict(key=Key,url=Url,title=Title[:360],date=Day,claim="",match=[Query]))
		Matches = Counter()
		Head = terms(Title)
		Matched = (Head|terms((Body or "")[:3000])) & Index.keys()
		for Word in Matched:
			for Pair in Index[Word]:
				Matches[Pair] += (2 if Word in Head else 1)*min(len(Word)-1,6)
		for (Root,Claim),Score in Matches.most_common():
			if(Score<5):
				break
			Previous = Ranked[Root].get(Key)
			if(not Previous or Previous[0]<Score):
				Shared = sorted(Matched & Profiles[Root][Claim],key=lambda W:(W not in Head,-len(W),W))
				Short = []
				for Word in Shared:
					if(not any(Word in Other for Other in Short)):
						Short.append(Word)
					if(len(Short)==5):
						break
				Ranked[Root][Key] = Score,Day,dict(key=Key,url=Url,title=Title[:360],date=Day,claim=Claim,
					match=Short)
	Result = []
	for Root in Roots:
		def select():
			_,Data = notes.load(Root)
			Queue = inbox(Root,Data)
			Seen = {I["key"] for I in Queue}|{S.get("lead") for S in Data["sources"].values()}
			def top(Pool, Count, Excluded):
				Chosen = heapq.nlargest(Count,(Item for K,Item in Pool.items() if K not in Excluded),key=lambda T:T[:2])
				return [Item for _,_,Item in Chosen]
			Hits = top(Direct if Query else Ranked[Root],Limit,Seen)
			Extra = {}
			if(Query):
				Extra = dict(query=Query,related=top(Ranked[Root],min(3,Limit),Seen|Direct.keys()))
				Hits = [dict(I,claim=Ranked[Root][I["key"]][2]["claim"]) if I["key"] in Ranked[Root] else I for I in Hits]
			if(Save and Hits):
				Target = local(Root,INBOX)
				Payload = state.json_bytes(Queue+Hits)
				if(len(Payload)>8_000_000):
					raise ValueError("review existing leads first")
				state.atomic_write(Target,Payload,state.read_optional(Target))
			return dict(project=Root.name,leads=Hits,pending=len(Queue)+(len(Hits) if Save else 0),**Extra)
		if(Save):
			with state.writer_lock(local(Root,".research-state/claims.lock")):
				Result.append(select())
		else:
			Result.append(select())
	return Result
