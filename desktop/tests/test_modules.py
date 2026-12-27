"""Independent contributions should converge without a shared JSON merge."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DESK = Path(__file__).resolve().parents[1]
SCRIPTS = DESK.parent/"plugins/math-research-workflow/scripts"
sys.path[:0] = [str(DESK/"core"),str(SCRIPTS)]
import desk
import integration
import merged_results
import project_modules as modules
import research_notes as notes
import research_state as state
import result_record as results
import review_queue as queue
import start_project


class ModuleTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.Root = start_project.start_project(self.Base/"并行",start_project.opening_files("计数","上界是什么?","zh"))
		self.put(notes.PAPER,"# 计数\n\n从[有限情形](#claim-Q1)开始.\n")
		self.put("literature/one.md","共用一份定义.")
		notes.apply(self.Root,{"sync":"*"})
		self.git("add","--",".")
		self.git("commit","-m","base")

	def git(self,*Args,Root=None):
		return subprocess.check_output(["git","-c","user.name=Tester","-c","user.email=test@example.invalid",
			"-c","commit.gpgsign=false","-c","core.autocrlf=true",*Args],cwd=Root or self.Root).decode().strip()

	def put(self,Name,Value):
		P = self.Root/Name
		P.parent.mkdir(parents=True,exist_ok=True)
		P.write_bytes(Value.encode() if isinstance(Value,str) else state.json_bytes(Value))

	def op(self,Op,**Kw):
		return desk.dispatch(dict(op=Op,root=str(self.Root),**Kw),self.Base/"cache")

	def contribute(self,K,Needs=None):
		P = modules.RESULTS+K+"/"
		self.put(P+"proof.md","# "+K+"\n\n证明.")
		self.put(P+"claim.json",dict(id=K,title="上界 "+K,text="上界为 "+K,kind="lemma",needs=Needs or [],
			files=[dict(role="proof",path=P+"proof.md",locator="L3")],
			materials=[dict(path="literature/one.md",group="文献",title="同一界",usage="仅作比较")],
			research=dict(symbols={K:dict(name=K,meaning="界")}),links=[dict(type="question",id="Q1")]))
		subprocess.check_call([sys.executable,"-B",str(SCRIPTS/"result_record.py"),str(self.Root),"--bind",K],stdout=subprocess.DEVNULL)
		self.put("research/survey/"+K+".md",f"## 界 {K}\n\n[证明](#claim-{K}) 和 [记号](#sym-{K}).")
		return notes.apply(self.Root,{"sync":["界 "+K]})

	def test_review_excerpts_follow_the_exact_seal_into_the_desk_packet(self):
		Prefix = modules.RESULTS+"Cycle/"
		Folder = Prefix+"verification/"
		Terms,Refs = "review/definitions.txt","review/references.md"
		self.put(Prefix+"proof.md","Proof.")
		self.put(Folder+"material/"+Terms,"def cycle := Nat")
		self.put(Folder+Refs,"Definition used in the proof, p. 7.")
		self.put(Folder+"private.txt","not for export")
		Files = {Terms:state.file_hash(self.Root/Folder/"material"/Terms),Refs:state.file_hash(self.Root/Folder/Refs)}
		# Excerpts are evidence inputs, not approvals. This fixture has no reviewed root.
		self.put(Folder+"LEAN.json",dict(schema="lean-submission/v1",files=Files,review_sources=[Terms,Refs]))
		self.put(Prefix+"claim.json",dict(id="Cycle",title="周期",text="The period is positive.",kind="lemma",
			author_ids=["author"],needs=[],formal=dict(scope="fixture",root="Cycle",declaration="cycle_pos"),
			files=[dict(role="proof",path=Prefix+"proof.md",locator="L1"),
				dict(role="build",path=Folder+"LEAN.json",locator="roots.Cycle")]))
		Args = [sys.executable,"-B",str(SCRIPTS/"result_record.py"),str(self.Root),"--bind","Cycle"]
		Original = (self.Root/Folder/Refs).read_bytes()
		self.put(Folder+Refs,"changed")
		Failed = subprocess.run(Args,capture_output=True)
		self.assertNotEqual(Failed.returncode,0)
		self.assertNotIn("binding",json.loads((self.Root/Prefix/"claim.json").read_bytes()))
		(self.Root/Folder/Refs).write_bytes(Original)
		subprocess.check_call(Args,stdout=subprocess.DEVNULL)
		View = self.op("review-preview",selected=["Cycle"],goal="strict")
		self.assertEqual(View["excerpts"],{Folder+"material/"+Terms:"盲读定义",Folder+Refs:"对照原文"})
		self.assertNotIn(Folder+"private.txt",View["inputs"])
		self.assertEqual(set(View["inputs"]),set(View["excerpts"])|{Prefix+"proof.md",Folder+"LEAN.json"})
		self.assertNotEqual(results.evidence(self.Root,results.catalog(self.Root),"Cycle")["Cycle"]["code"],"strict")
		self.put(Folder+"material/"+Terms,"new definition")
		with self.assertRaisesRegex(ValueError,"已变化"):
			self.op("review-preview",selected=["Cycle"],goal="strict")

	def test_untrusted_review_paths_cannot_request_arbitrary_project_files(self):
		for Name in ("../private.txt","review/private.txt","/review/definitions.txt","review/../secret.md"):
			with self.assertRaises(ValueError):
				list(results.review_sources(dict(review_sources=[Name],files={Name:"0"*64})))
		self.assertEqual(list(results.review_sources({})),[])

	def test_opening_question_precedes_first_result(self):
		def questions(Summary):
			Snap = self.op("snapshot",summary=Summary,survey=True)
			self.assertEqual(Snap["warnings"],[])
			self.assertEqual(Snap["mode"],"claims")
			return [(R["id"],R["title"],R["text"]) for R in Snap["claims"] if R["kind"]=="question"]
		Original = [("Q1","计数","上界是什么?")]
		for Summary in (True,False):
			self.assertEqual(questions(Summary),Original)
		self.contribute("A")
		self.assertEqual(questions(True),Original)
		self.assertFalse((self.Root/"state/claims.json").exists())

	def test_empty_marker_keeps_existing_map(self):
		self.put(modules.MARKER,dict(schema=modules.SCHEMA))
		self.put("research_map.md",'```mermaid\nA["旧问题"] --> B["旧引理"]\n```\n')
		Snap = self.op("snapshot",summary=True)
		self.assertEqual(Snap["mode"],"legacy")
		self.assertEqual({R["id"]:R["title"] for R in Snap["claims"]},{"A":"旧问题","B":"旧引理"})

	def test_two_topics_and_fresh_clone(self):
		for K in "AB":
			self.git("switch","-qc","topic-"+K,"main")
			self.assertEqual(self.contribute(K)["sections"],["research/survey/"+K+".sync.json"])
			self.git("add","--","research")
			self.assertFalse(self.git("diff","--name-only"))
			self.git("commit","-m",K)
		self.git("switch","-q","main")
		for K in "AB":
			self.git("merge","--no-ff","-m","join","topic-"+K)
		self.assertFalse(self.git("status","--porcelain"))
		self.git("clone","-q","--no-local",".",str(self.Base/"clone"))
		self.Root = self.Base/"clone"
		Snap = self.op("snapshot",survey=True)
		self.assertEqual(Snap["warnings"],[])
		self.assertEqual([R["id"] for R in Snap["claims"]],["Q1","A","B"])
		self.assertEqual([F["related"]["claims"] for F in Snap["files"] if F["path"]=="literature/one.md"],[["A","B"]])
		self.assertFalse(notes.summary(self.Root)["revisit"])
		self.assertEqual(notes.publication(self.Root)["github"]["status"],"current")
		Body = (self.Root/"docs/survey-github.md").read_text(encoding="utf8")
		for K in "AB":
			self.assertIn("research/results/"+K+"/proof.md",Body)
		self.assertNotIn("#claim-",Body)
		self.assertFalse((self.Root/"state/claims.json").exists())
		self.contribute("C",["A"])
		self.put("research/results/A/proof.md","改动")
		self.assertEqual(notes.summary(self.Root)["revisit"],["界 A","界 C"])
		Check = results.evidence(self.Root,results.catalog(self.Root),"C")["C"]
		self.assertTrue(Check["issues"])
		self.assertEqual(notes.publication(self.Root)["github"]["status"],"revisit")

	def test_local_review_reads_the_whole_object_without_using_the_working_copy(self):
		from review_snapshot import Originals
		Name = "research/results/A/verification/LEAN.json"
		Body = '{"text":"' + 'x'*2_000_001 + '"}'
		self.put(Name,Body)
		self.git("add",Name)
		self.git("commit","-m","receipt")
		Head = self.git("rev-parse","HEAD")
		self.put(Name,"uncommitted")
		Reader = Originals(self.Root,None,[Head])
		with self.assertRaisesRegex(ValueError,"大小限制"):
			Reader.read([(Head,Name)])
		self.assertEqual(Reader.read([(Head,Name)],Limits=queue.EVIDENCE)[Head,Name],Body.encode())

	def test_local_and_remote_packets(self):
		self.contribute("A")
		self.git("add","research")
		self.git("commit","-m","lemma")
		Head,Base = self.git("rev-parse","HEAD"),self.git("rev-parse","HEAD^")
		Pr = dict(head=Head,base=Base)
		def fetch(Config,Qs,*,Limits=None,Media=False):
			return {(R,N):subprocess.check_output(["git","show",R+":"+N],cwd=self.Root) for R,N in Qs if N in Trees[R]}
		Trees = {R:integration.tree(self.Root,None,R)[0] for R in (Head,Base)}
		with patch.object(queue,"blobs",side_effect=fetch),patch.object(integration,"tree",side_effect=lambda _,C,R:(Trees[R],False)):
			self.assertTrue(queue.compare({},Pr,[])[0]["added"])
			with patch.object(queue,"blobs",side_effect=fetch) as Requests:
				self.assertTrue(queue.compare({},dict(Pr,merge="d"*40,sameTree=True),[],self.Root)[0]["added"])
				self.assertEqual(Requests.call_count,1)
				Queries = Requests.call_args.args[1]
				self.assertEqual(len({Trees[R][N][1] for R,N in Queries}),len(Queries))
			with patch.object(queue,"blobs",side_effect=fetch) as Requests:
				P,Files,_ = queue.packet({},Pr,["A"],"research")
				self.assertEqual({R for C in Requests.call_args_list for R,_ in C.args[1]},{Head})
			self.assertIn("proofs/research/results/A/proof.md",Files)
			self.assertEqual(P["selected"],["A"])
		with patch.object(integration,"pins",return_value=dict(head=Head,merged=Head,before=Base,remote=Head,number=1)):
			S = integration.Snapshot(self.Root,{},dict(number=1,op="board-versions"))
			self.assertTrue(any(R["id"]=="A" and R["impact"]=="新增" for R in S.research()[0]))

	def test_register_new_module_from_picker_uses_proof_directory(self):
		import research_check
		Pathname = modules.RESULTS+"Trial/"
		self.put(Pathname+"proof.md","Proof")
		self.put(Pathname+"verification.md","Verification status: draft\nScope: just the estimate\nLean build: not compiled")
		self.put(Pathname+"Draft.lean","-- uncompiled source")
		Paths = {F["path"]:F for F in self.op("catalogue")["files"]}
		self.assertTrue(Paths[Pathname+"Draft.lean"]["hidden"])
		self.assertFalse(Paths[Pathname+"Draft.lean"].get("external"))
		Files = [dict(role=Role,path=Pathname+File,stamp=Paths[Pathname+File]["stamp"],locator="L1" if Role=="proof" else "")
			for File,Role in (("proof.md","proof"),("verification.md","note"),("Draft.lean","lean"))]
		Key = self.op("register",module=True,kind="lemma",title="上界",text="结论",needs=[],files=Files,base="")
		self.assertEqual(Key,"Trial")
		self.assertTrue((self.Root/Pathname/"claim.json").is_file())
		Checks = research_check.check(self.Root,"HEAD")
		self.assertTrue(Checks["ok"],Checks)
		self.assertEqual(Checks["registrations"][0]["sources"],1)

	def test_ignored_module_does_not_publish_names_or_metadata(self):
		import zipfile
		import public_delivery
		import agent_review
		self.contribute("T")
		Name = modules.RESULTS+"Private/claim.json"
		Item = dict(id="Private",title="Not for distribution",text="private",kind="open",
			links=[dict(type="related",id="T")],files=[])
		self.put(Name,Item)
		public_delivery.protect(self.Root,[Name])
		Rows = self.op("snapshot")["claims"]
		Draft = self.Base/"draft.zip"
		self.op("export",id="T",output=str(Draft),selection=[R for R in Rows if R["id"]=="T"])
		with zipfile.ZipFile(Draft) as Z:
			self.assertNotIn(b"Not for distribution",Z.read("README.md"))
			self.assertNotIn(b"Private",Z.read("claims.json"))
		Item["research"] = dict(sources=dict(X=dict(title="private",locator="p.1",version="v1",status="used",
			url="https://example.org/",depends=["T"],claims=["T"],impact="estimate")))
		self.put(Name,Item)
		with self.assertRaisesRegex(ValueError,"Private/claim.json"):
			agent_review.prepare(self.Root,["T"])

	def test_mixed_and_invalid(self):
		Before = state.json_bytes(dict(schema="mathdesk/claims-v1",claims=[dict(id="old",kind="question",text="旧题",title="旧题")]))
		(self.Root/"state/claims.json").write_bytes(Before)
		self.contribute("A")
		P = self.Root/"README.md"
		self.op("register",module=True,id="B",kind="lemma",title="新界",text="说明",needs=["A"],
			files=[dict(role="proof",path=P.name,stamp=str(P.stat().st_mtime_ns))],
			base=str((self.Root/"state/claims.json").stat().st_mtime_ns))
		self.assertEqual((self.Root/"state/claims.json").read_bytes(),Before)
		self.assertTrue((self.Root/"research/results/B/claim.json").is_file())
		import math_harness
		Item = dict(path="README.md",group="笔记",claims=["B"],title="导读",usage="入口")
		self.assertEqual(math_harness.link(self.Root,[Item]),1)
		self.assertEqual(math_harness.link(self.Root,[Item]),0)
		self.assertFalse((self.Root/"state/materials.json").exists())
		self.assertFalse(results.evidence(self.Root,results.catalog(self.Root),"B")["B"]["issues"])
		notes.apply(self.Root,dict(main=["B"]))
		self.assertNotIn("A",json.loads((self.Root/notes.INDEX).read_bytes())["symbols"])
		with self.assertRaises(ValueError):
			notes.apply(self.Root,dict(symbols={"A":None}))
		self.put("research/results/X/claim.json",dict(id="old"))
		with self.assertRaises(ValueError):
			results.catalog(self.Root)
		self.assertTrue(self.op("snapshot",summary=True)["warnings"])
		self.put("research/results/X/claim.json",dict(id="X",kind="question",title="题"))
		self.put("research/results/old/claim.json",dict(id="old"))
		with self.assertRaises(ValueError):
			results.catalog(self.Root)
		with self.assertRaises(ValueError):
			merged_results.combine(self.Root,self.Root,self.Root)


if __name__=="__main__":
	unittest.main()
