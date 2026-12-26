"""Read the logical spine of a rechecked Lean expression, never the expected statement."""
from functools import lru_cache


def logical_view(Term, Describe):
	"""An index, not a replacement printer. Stop at opaque predicates and nested term arguments."""
	if(not Term or Term.get("encoding")!="lean-expr-dag-v2"):
		return None
	Nodes = Term["nodes"]
	# Bound variables are de Bruijn indices. Compute free slots once per shared node.
	Free = []
	for N in Nodes:
		Tag = N[0]
		if(Tag=="bvar"):
			if(not 0 <= N[1] < len(Nodes)):
				raise ValueError("out-of-scope variable in verified expression")
			Value = 1 << N[1]
		elif(Tag=="app"):
			Value = Free[N[1]]|Free[N[2]]
		elif(Tag in ("lam","forall")):
			Value = Free[N[2]] | (Free[N[3]] >> 1)
		elif(Tag=="let"):
			Value = Free[N[1]] | Free[N[2]] | (Free[N[3]] >> 1)
		elif(Tag=="mdata"):
			Value = Free[N[1]]
		elif(Tag=="projection"):
			Value = Free[N[3]]
		else:
			Value = 0
		Free.append(Value)

	def skip(I):
		while(Nodes[I][0]=="mdata"):
			I = Nodes[I][1]
		return I

	@lru_cache(maxsize=None)
	def application(I):
		Args = []
		while(Nodes[I][0]=="app"):
			Args.append(skip(Nodes[I][2]))
			I = skip(Nodes[I][1])
		N = Nodes[I]
		return (N[1][0] if N[0]=="const" else None),Args

	def split(I):
		N = Nodes[I]
		if(N[0]=="forall"):
			return ("∀" if Free[N[3]]&1 else "→"),(skip(N[2]),skip(N[3]))
		Head,Args = application(I)
		if(Head=="Exists" and len(Args)==2):
			Lambda = Nodes[Args[0]]
			if(Lambda[0]=="lam"):
				return "∃",(Args[1],skip(Lambda[3]))
		if(Head in ("And","Or","Iff") and len(Args)==2):
			return {"And":"∧","Or":"∨","Iff":"↔"}[Head],tuple(reversed(Args))
		if(Head=="Not" and len(Args)==1):
			return "¬",tuple(Args)
		return "",()

	def head_path(I):
		# Follow the final argument, including a predicate body. This distinguishes
		# two comparisons of cardinalities without guessing any implicit parameters.
		Parts = []
		for _ in range(6):
			if(Nodes[I][0]=="lam"):
				Parts.append("λ")
				I = skip(Nodes[I][3])
				continue
			Name,Args = application(I)
			if(not Name):
				break
			Parts.append(Name)
			if(not Args):
				break
			I = Args[0]
		return "/".join(Parts) or "#"+str(I)

	def atom(I):
		Name,Args = application(I)
		Display = (Name or "term")+"#"+str(I)
		if(Name in ("Eq","Ne","LE.le","LT.lt","GE.ge","GT.gt") and len(Args)>=2):
			Display += "{"+head_path(Args[1])+" | "+head_path(Args[0])+"}"
		return Display

	# Follow logical operators only. Nonlogical arguments (instances, proof
	# objects, type annotations) stay in the unabridged type, not the spine.
	Remaining = 384
	def walk(I, Depth=0):
		nonlocal Remaining
		Remaining -= 1
		if(Remaining<0 or Depth>60):
			raise OverflowError
		Op,Parts = split(I)
		if(not Op):
			return I
		if(Op in ("∀","∃")):
			return [Op,Parts[0],walk(Parts[1],Depth+1)]
		return [Op,*(walk(P,Depth+1) for P in Parts)]

	try:
		Tree = walk(skip(Term["root"]))
	except OverflowError:
		# Never substitute a truncated shape for the complete statement.
		return None
	Outline,Marks = Describe(Tree,atom)
	return (Tree,Outline) if Marks else None
