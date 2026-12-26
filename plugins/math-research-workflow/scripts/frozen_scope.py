# Bundled from manage-math-research-program/scripts/review_scope.py. Update there first.
"""Shared structural checks for a frozen readback, without importing a proof engine."""


class ScopeMismatch(ValueError):
	"""A claimed approval does not match the quantified roles of the declaration."""


def describe_scope(Tree, Atom=str, *, Questions=None):
	"""Only quantified premises and quantified arms of a compound result need a scope answer."""
	Marks = []
	Remaining = 384
	def visit(T, Position="root", Depth=0):
		nonlocal Remaining
		Remaining -= 1
		if(Remaining<0 or Depth>60):
			raise ValueError("oversized logic outline")
		if(type(T) is int and T>=0):
			return Atom(T)
		if(not isinstance(T,list) or not T or T[0] not in ("∀","∃","→","∧","∨","↔","¬")
			or len(T)!=(2 if T[0]=="¬" else 3)):
			raise ValueError("invalid logic outline")
		Op = T[0]
		if(Op in ("∀","∃")):
			if(type(T[1]) is not int or T[1]<0):
				raise ValueError("invalid quantifier domain")
			Label = ""
			if(Position in ("→","∧","∨","↔")):
				Marks.append(("all" if Op=="∀" else "some")+("_if" if Position=="→" else "_case"))
				Key = "Q"+str(len(Marks))
				Label = Key+":"
				if(Questions is not None):
					Questions[Key] = dict(quantifier=Op,parent=Position)
			return "("+Label+Op+" "+Atom(T[1])+". "+visit(T[2],"body",Depth+1)+")"
		if(Op=="¬"):
			return "¬"+visit(T[1],"body",Depth+1)
		return "("+visit(T[1],Op,Depth+1)+" "+Op+" "+visit(T[2],"body" if Op=="→" else Op,Depth+1)+")"

	Text = visit(Tree)
	return Text,Marks


def check_roles(Claims, Decisions):
	"""Two independent sets suffice: quantifier sign and position, not a transcription of the tree."""
	ById = {C["id"]:C for C in Decisions}
	for C in Claims:
		if("scope" not in C):
			continue
		_,Marks = describe_scope(C["scope"])
		Id = C["id"]
		Answer = ById[Id].get("scope_roles")
		if(not Marks or not isinstance(Answer,dict) or set(Answer)!={"exists","premises"}):
			raise ScopeMismatch("missing quantifier scope checks in "+Id)
		for Field,Role in (("exists","some"),("premises","if")):
			Expected = {"Q"+str(I) for I,Mark in enumerate(Marks,1) if Role in Mark.split("_")}
			Values = Answer[Field]
			if(not isinstance(Values,list) or not all(isinstance(V,str) for V in Values)
				or len(Values)!=len(Expected) or set(Values)!=Expected):
				raise ScopeMismatch("quantifier scope mismatch in "+Id+" ("+Field+
					"); keep the original response and request a fresh independent readback")
