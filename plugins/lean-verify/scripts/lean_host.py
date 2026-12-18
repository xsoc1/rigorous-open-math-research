"""Stateless adapters for restricted Lean hosts. Compiler logs stay authoritative."""
import re

_MODULE = re.compile(r"Mathlib(?:\.[A-Za-z0-9_]+)+")
_DIAGNOSTIC = re.compile(r"(?m)^(?:[^\n]*?:\d+:\d+:\s*)?(error|warning|info)(?:\([^\n)]*\))?:")
_PUBLIC = re.compile(r"(?m)^public import (Mathlib\.[A-Za-z0-9_.]+)[ \t]*$")


def imports(Names):
	Unique = list(dict.fromkeys(Names))
	for Name in Unique:
		if(not _MODULE.fullmatch(Name)):
			raise ValueError("invalid Mathlib module: "+Name[:120])
	return Unique


def direct_imports(Names, Source):
	"""Drop explicit public re-exports only, never private imports."""
	Names = imports(Names)
	Included = set()
	for Name in Names:
		Path = Source.joinpath(*Name.split(".")).with_suffix(".lean")
		if(Path.is_file()):
			Header = Path.read_text(encoding="utf8").split("\nnamespace ",1)[0]
			Header = re.sub(r"/-.*?-/","",Header,flags=re.S)
			Included.update(_PUBLIC.findall(Header))
	return [Name for Name in Names if Name not in Included]


def diagnostic(Log, Limit=2200):
	"""Return errors with locations and goals first; skip machine audit metadata."""
	Text = Log.split("\nH16_RESULT ",1)[0]
	Marks = list(_DIAGNOSTIC.finditer(Text))
	Errors = [Text[M.start():Marks[I+1].start() if I+1<len(Marks) else len(Text)].strip()
		for I,M in enumerate(Marks) if M[1]=="error"]
	if(not Errors):
		return Text[:Limit]
	Parts = []
	for Error in Errors[:5]:
		Room = (Limit-30)//min(5,len(Errors))
		if(len(Error)>Room):
			Error = Error[:Room//2]+" …\n"+Error[-(Room//2-5):]
		Parts.append(Error)
	if(len(Errors)>5):
		Parts.append("… "+str(len(Errors)-5)+" more")
	return "\n".join(Parts)[:Limit]
