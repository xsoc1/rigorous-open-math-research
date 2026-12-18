#!/usr/bin/env python3
"""Opt-in cross-project discovery. Only a project can validate its own card."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import research_context as context
import research_corrections as corrections
import research_library as library


INDEX = "index/tools.json"
FIELDS = ("tool_id", "title", "aliases", "summary", "tags", "scope", "conditions",
	"objects", "problem_ids", "experience", "missing_bridges")
INVALID = (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError)


def search_text(Row):
	def words(Value):
		if(isinstance(Value, dict)):
			Value = list(Value.values())
		if(isinstance(Value, list)):
			return "\n".join(words(Item) for Item in Value)
		return str(Value)
	return "\n".join(words(Row.get(Key, "")) for Key in FIELDS).casefold()


def projects(File):
	Entries = library.read_json(File)
	if(not isinstance(Entries, dict)):
		raise ValueError("catalog must map aliases to project roots")
	Roots = {}
	for Name, Value in Entries.items():
		if(not Name.strip() or not isinstance(Value, str) or not Value.strip()):
			raise ValueError("expected nonempty alias and project path")
		Root = (File.parent / Value).resolve()
		if(Root in Roots.values()):
			raise ValueError("duplicate project: " + Name)
		Roots[Name] = Root
	return Roots


def stamp(Root):
	Stat = library.inside(Root, INDEX).stat()
	return json.dumps([str(Root), Stat.st_ino, Stat.st_size, Stat.st_mtime_ns, Stat.st_ctime_ns])


def pointers(Root):
	Index = library.read_json(library.inside(Root, INDEX))
	if(Index.get("pointer_schema") != library.POINTER_SCHEMA or not isinstance(Index.get("items"), list)):
		raise ValueError("refresh this project's v2 pointer index first")
	Rows = {}
	for Row in Index["items"]:
		if(Row["pointer_state"] != "CURRENT" or Row["lifecycle"] == "archived" or Row["reuse_allowed"] is not True):
			continue
		PathValue = Row["location"]
		if(PathValue in Rows):
			raise ValueError("duplicate location")
		Rows[PathValue] = (Row["tool_id"], Row["sha256"], search_text(Row))
	return Rows


def refresh(Db, Roots, Force):
	Db.execute("CREATE TABLE IF NOT EXISTS projects (name TEXT PRIMARY KEY, stamp TEXT)")
	Db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS cards USING fts5(
		project UNINDEXED, location UNINDEXED, tool UNINDEXED, version UNINDEXED, words, tokenize='trigram')""")
	Previous = dict(Db.execute("SELECT name,stamp FROM projects"))
	Stats = dict(refreshed=[], unchanged=[], removed=0, written=0, unavailable={})
	for Name in sorted(Roots.keys() | Previous.keys()):
		Rows, Epoch = {}, None
		if(Name in Roots):
			try:
				Epoch = stamp(Roots[Name])
				if(not Force and Previous.get(Name) == Epoch):
					Stats["unchanged"].append(Name)
					continue
				Rows = pointers(Roots[Name])
				if(Epoch != stamp(Roots[Name])):
					raise ValueError("project changed during refresh")
				Stats["refreshed"].append(Name)
			except INVALID as Error:
				Stats["unavailable"][Name] = str(Error)
				Rows, Epoch = {}, None
		Old = Db.execute("SELECT rowid,location,tool,version,words FROM cards WHERE project=?", (Name,)).fetchall()
		for Key, Location, Tool, Version, Words in Old:
			if(Rows.get(Location) == (Tool, Version, Words)):
				del Rows[Location]
			else:
				Db.execute("DELETE FROM cards WHERE rowid=?", (Key,))
				Stats["removed"] += 1
		Db.executemany("INSERT INTO cards VALUES (?,?,?,?,?)",
			((Name, Location, *Values) for Location, Values in Rows.items()))
		Stats["written"] += len(Rows)
		if(Epoch is None):
			Db.execute("DELETE FROM projects WHERE name=?", (Name,))
		else:
			Db.execute("INSERT OR REPLACE INTO projects VALUES (?,?)", (Name, Epoch))
	return Stats


def lookup(Db, Roots, Query, Limit, Name, Verify=None):
	Terms = list(dict.fromkeys(Query.casefold().split()))
	if(not Terms or len(Terms) > 12 or not 1 <= Limit <= 10):
		raise ValueError("use 1-12 terms and limit 1-10")
	if(Name is not None and Name not in Roots):
		raise ValueError("unknown project: " + Name)
	Long = ['"' + Term.replace('"', '""') + '"' for Term in Terms if len(Term) >= 3]
	Clauses, Values = [], []
	if(Long):
		Clauses.append("cards MATCH ?")
		Values.append(" AND ".join(Long))
	for Term in Terms:
		if(len(Term) < 3):
			Clauses.append("instr(words, ?) > 0")
			Values.append(Term)
	if(Name is not None):
		Clauses.append("project=?")
		Values.append(Name)
	Budget = 4 * Limit
	Order = "rank, " if Long else ""
	Sql = "SELECT project,location,tool,version FROM cards WHERE " + " AND ".join(Clauses)
	Candidates = Db.execute(Sql + " ORDER BY " + Order + "project,location LIMIT ?", Values + [Budget + 1]).fetchall()
	Epochs = dict(Db.execute("SELECT name,stamp FROM projects"))
	Hits, Issues = [], []
	Pending = Candidates[:Budget]
	while(Pending and len(Hits) < Limit):
		Alias = Pending[0][0]
		Root = Roots[Alias]
		Selected = []
		while(Pending and Pending[0][0] == Alias and len(Selected) < Limit - len(Hits)):
			Selected.append(Pending.pop(0))
		Batch = []
		try:
			with corrections.read_batch(Root):
				if(stamp(Root) != Epochs[Alias]):
					raise ValueError("index changed; repeat lookup")
				for _, Location, Tool, Version in Selected:
					try:
						Lead = checked_lead(Root, Location, Tool, Version, Terms)
						Batch.append(dict(Lead, project=Alias))
					except INVALID as Error:
						Issues.append(dict(project=Alias, location=Location, reason=str(Error)))
		except INVALID as Error:
			Issues.extend(dict(project=Alias, location=Item[1], reason=str(Error)) for Item in Selected)
			continue
		for Lead in Batch:
			try:
				if(Verify):
					Verify(Alias, Lead)
				Hits.append(Lead)
			except INVALID as Error:
				Issues.append(dict(project=Alias, location=Lead["location"], reason=str(Error)))
	return dict(hits=Hits, withheld=Issues, more_candidates=len(Candidates) > len(Hits) + len(Issues))


def checked_lead(Root, Location, Tool, Version, Terms):
	Row = library.read_card(Root, Location, _Locked=True)
	return validate_lead(Root, Row, Location, Tool, Version, Terms)


def validate_lead(Root, Row, Location, Tool, Version, Terms):
	# parse_card regenerates these display fields from live text or defaults.
	# A previous-index-only label is not an inherited assertion or a search hit.
	Dropped = [Key for Key in Row.get("inherited_metadata", [])
		if Key in ("kind", "summary", "title") and Row["historical_metadata"][Key].get("origin") == "previous_index"]
	if((Row["tool_id"], Row["sha256"], Row["location"]) != (Tool, Version, Location)
		or Row["lifecycle"] == "archived" or set(Row.get("inherited_metadata", [])) - set(Dropped)):
		raise ValueError("stale or inherited fields; revalidate in the source project")
	Words = search_text(Row)
	if(not all(Term in Words for Term in Terms)):
		raise ValueError("stale search metadata")
	Problems = []
	Lead = context.reuse_preview(Root, Row, [], {}, Problems)
	if(not Lead):
		raise ValueError(str(Problems))
	if(Dropped):
		Lead["ignored_index_labels"] = Dropped
	return dict(Lead, tool_id=Tool, trust=Row["trust"])


def catalog(File, Query=None, Limit=3, Name=None, Force=False):
	File = Path(File).resolve()
	Roots = projects(File)
	with closing(sqlite3.connect(str(File) + ".fts.sqlite3")) as Db, Db:
		Db.execute("BEGIN IMMEDIATE")
		Result = dict(sync=refresh(Db, Roots, Force))
		if(Query is not None):
			Verify = None
			if(File.with_name(File.name + ".assets").exists() or File.with_name(File.name + ".assets-required").exists()):
				import research_assets as assets
				State = assets.load(File)
				def verify(Alias, Lead):
					assets.verify_hit(Roots, State, Alias, Lead, {})
				Verify = verify
			Result.update(lookup(Db, Roots, Query, Limit, Name, Verify))
	return Result


if(__name__ == "__main__"):
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--catalog", type=Path, required=True)
	Sub = Parser.add_subparsers(dest="command", required=True)
	Sub.add_parser("sync").add_argument("--force", action="store_true")
	Find = Sub.add_parser("find")
	Find.add_argument("query")
	Find.add_argument("--limit", type=int, default=3)
	Find.add_argument("--project", help="restrict to one alias")
	Args = Parser.parse_args()
	try:
		Result = catalog(Args.catalog, Force=Args.force) if Args.command == "sync" else catalog(Args.catalog, Args.query, Args.limit, Args.project)
	except (*INVALID, sqlite3.Error) as Error:
		Parser.error(str(Error))
	print(json.dumps(Result, ensure_ascii=False, indent=2))
