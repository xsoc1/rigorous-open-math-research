"""Local safety boundaries; no synthetic storage record stands in for Lean approval."""
from pathlib import Path
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO/"core"),str(REPO/"plugins/math-research-workflow/scripts"),str(REPO/"desktop/core")]
import desk_storage as desk
import storage_files as files
import storage_vault as vault
import storage_catalog as catalog
import research_state as state
import desk as adapter


class StorageTests(unittest.TestCase):
	def setUp(self):
		Temp = tempfile.TemporaryDirectory()
		self.addCleanup(Temp.cleanup)
		self.Base = Path(Temp.name).resolve()
		self.Workspace = self.Base/"work space"
		self.Project = self.Base/"研究"
		self.Project.mkdir()
		self.Home = files.store_root(self.Workspace,Create=True)
		self.Library = self.Workspace/"library.sqlite3"
		self.Run = self.Base/"old-evidence"/("a"*32)

	def request(self, Action, Ids=None, Confirm=None, **Kw):
		return desk.execute(self.Workspace,self.Project,dict(operation=Action,ids=Ids or [],**Kw),Confirm=Confirm)

	def do(self, Action, Ids=None, **Kw):
		Plan = self.request(Action,Ids,**Kw)
		self.assertEqual(Plan["status"],"preview",Plan)
		Result = self.request(Action,Ids,Confirm=Plan["token"],**Kw)
		self.assertEqual(Result["status"],"completed",Result)
		return Result

	def create_index(self):
		DB = sqlite3.connect(self.Library)
		DB.execute("CREATE TABLE materials(root TEXT, path TEXT, stamp TEXT, body TEXT, PRIMARY KEY(root,path))")
		DB.execute("INSERT INTO materials VALUES ('p','q','s','search body')")
		DB.commit()
		DB.close()

	def task(self):
		# The archive codec is tested separately from eligibility.
		if(not self.Run.exists()):
			self.Run.mkdir(parents=True)
			(self.Run/"Empty").mkdir()
			(self.Run/"原始清单.json").write_bytes(b"[]\n"*4000)
			(self.Run/"empty.log").touch()
		Tree = vault.digest_tree(self.Run)
		return dict(id=self.Run.name,title="sample",claim="sample",kind="batch",scope=str(self.Run.parent),
			project=str(self.Project),targets=["item"],count=1,path=str(self.Run),tree=Tree,
			size=sum(T.get("size",0) for T in Tree.values()))

	def archive(self):
		Task = self.task()
		Row = vault.apply_one(self.Home,Task,"tidy",lambda Job:None)
		self.assertFalse(self.Run.exists())
		self.assertEqual(Row["phase"],"archived")
		return Row

	def test_unknown_project_and_folder_never_become_authority(self):
		Task = self.task()
		(self.Run/catalog.BATCH).write_text('{"status":"verified","exact_root_passed":true}')
		Z = desk.execute(self.Workspace,self.Project,dict(operation="scan"),Source=self.Run.parent)
		self.assertEqual(Z["items"][0]["status"],"protected")
		self.assertEqual(self.request("tidy",[Task["id"]])["status"],"blocked")
		self.assertEqual(self.request("scan",source=str(self.Base))["status"],"blocked")
		self.assertTrue(self.Run.exists())

	def test_shared_readers_protect_ongoing_verification(self):
		from storage_access import lease
		with lease(self.Workspace),lease(self.Workspace):
			with self.assertRaises(ValueError),lease(self.Workspace,Exclusive=True):
				self.fail("a writer interrupted active verification")
		with lease(self.Workspace,Exclusive=True):
			with self.assertRaises(ValueError),lease(self.Workspace):
				self.fail("a new reader used a moving batch")

	def test_first_scan_shows_the_running_claim_without_a_finished_report(self):
		self.Run.mkdir(parents=True)
		catalog.track(self.Workspace,self.Project,self.Run,dict(run=self.Run.name,claim="Pending",status="checking"))
		Result = self.request("scan")
		[Item] = Result["items"]
		self.assertEqual((Item["status"],Item["title"]),("protected","Pending"))
		self.assertIn("尚未结束",Item["reason"])
		self.assertNotIn("development-result.json",Item["reason"])
		self.assertEqual(self.request("tidy",[Item["id"]])["status"],"blocked")

	def test_active_project_and_failed_checks_remain_protected(self):
		self.Run.mkdir(parents=True)
		(self.Run/catalog.BATCH).write_text('{"status":"incomplete","targets":[{"id":"failed"}]}')
		Z = desk.execute(self.Workspace,self.Project,dict(operation="scan"),Source=self.Run.parent)
		self.assertEqual(Z["items"][0]["status"],"protected")
		self.assertIn("失败",Z["items"][0]["reason"])
		self.assertEqual(desk.execute(self.Workspace,self.Project,
			dict(operation="tidy",ids=[self.Run.name]),Source=self.Run.parent)["status"],"blocked")

	def test_disk_index_scope_preview_conflict_and_restore(self):
		self.create_index()
		Saved = self.Library.read_bytes()
		Plan = self.request("tidy",["search"])
		self.assertEqual(Plan["status"],"preview",Plan)
		self.assertTrue(self.Library.is_file())
		self.assertEqual(self.request("tidy",["search"],Confirm="incorrect")["status"],"blocked")
		with state.writer_lock(self.Workspace/"library.lock"):
			self.assertEqual(self.request("tidy",["search"],Confirm=Plan["token"])["status"],"blocked")
		Result = self.do("tidy",["search"])
		self.assertEqual(Result["saved"],0)
		self.assertEqual(Result["quarantined"],len(Saved))
		self.assertFalse(self.Library.exists())
		[Job] = Result["results"]
		self.do("restore",[Job["id"]])
		self.assertEqual(self.Library.read_bytes(),Saved)
		self.assertEqual(self.request("empty",[Job["id"]])["status"],"blocked")

	def test_quarantine_does_not_replace_rebuilt_cache(self):
		self.create_index()
		Result = self.do("tidy",["search"])
		Job = Result["results"][0]["id"]
		self.Library.write_bytes(b"a different file")
		self.assertEqual(self.request("restore",[Job])["status"],"blocked")
		self.do("empty",[Job])
		self.assertEqual(self.Library.read_bytes(),b"a different file")
		self.assertEqual(self.request("scan")["items"][0]["status"],"protected")

	def test_cache_change_even_with_same_mtime_invalidates_confirmation(self):
		self.create_index()
		Plan = self.request("tidy",["search"])
		Stamp = self.Library.stat().st_mtime_ns
		self.Library.write_bytes(self.Library.read_bytes().replace(b"search body",b"search edit"))
		os.utime(self.Library,ns=(Stamp,Stamp))
		self.assertEqual(self.request("tidy",["search"],Confirm=Plan["token"])["status"],"blocked")
		self.assertTrue(self.Library.is_file())

	def test_storage_api_is_identical_through_desk(self):
		self.create_index()
		Request = dict(op="storage",root=str(self.Project),storage=dict(operation="scan",scope="workspace"))
		self.assertEqual(adapter.dispatch(Request,self.Workspace),self.request("scan"))
		self.assertFalse(self.request("scan")["automatic"])
		self.do("policy",automatic=True)
		self.assertTrue(self.request("scan")["automatic"])
		self.assertEqual(self.request("policy",automatic=1)["status"],"blocked")

	def test_portable_archive_preserves_contents_and_times(self):
		Task = self.task()
		Job = self.archive()
		self.assertLess(Job["stored"],Task["size"])
		self.assertEqual(self.request("empty",[Job["id"]])["status"],"blocked")
		self.do("restore",[Job["id"]])
		self.assertEqual(Task["tree"],vault.digest_tree(self.Run))

	def test_unchanged_rearchive_reuses_verified_copy(self):
		First = self.archive()
		self.do("restore",[First["id"]])
		Second = self.archive()
		self.assertEqual(First["id"],Second["id"])
		self.assertEqual(len(list((self.Home/"archives").glob("*.zip"))),1)

	def test_redundant_archive_can_only_be_removed_with_all_restored_originals(self):
		Job = self.archive()
		Id = Job["id"]
		self.assertEqual(self.request("deduplicate",[Id])["status"],"blocked")
		self.do("restore",[Id])
		Plan = self.request("deduplicate",[Id])
		File = self.Run/"原始清单.json"
		Stamp,Raw = File.stat().st_mtime_ns,File.read_bytes()
		File.write_bytes(b"{}\n"*4000)
		os.utime(File,ns=(Stamp,Stamp))
		self.assertEqual(self.request("deduplicate",[Id],Confirm=Plan["token"])["status"],"blocked")
		Zip = vault.stored(self.Home,vault.load(self.Home,Id))
		self.assertTrue(Zip.is_file())
		File.write_bytes(Raw)
		os.utime(File,ns=(Stamp,Stamp))
		self.do("deduplicate",[Id])
		self.assertFalse(Zip.exists())
		self.assertEqual(File.read_bytes(),Raw)

	def test_archive_tampering_and_path_escapes_never_overwrite(self):
		Job = self.archive()
		Id = Job["id"]
		Zip = vault.stored(self.Home,vault.load(self.Home,Id))
		self.Run.mkdir()
		Other = self.Run/"unexpected"
		Other.write_bytes(b"keep")
		self.assertEqual(self.request("restore",[Id])["status"],"blocked")
		self.assertEqual(Other.read_bytes(),b"keep")
		Other.unlink()
		self.Run.rmdir()
		with zipfile.ZipFile(Zip,"a") as Archive:
			Archive.writestr("../escaped",b"not allowed")
		Restore = self.request("restore",[Id])
		Result = self.request("restore",[Id],Confirm=Restore.get("token"))
		self.assertIn(Result["status"],("blocked","partial"))
		self.assertFalse(self.Run.exists())
		self.assertFalse((self.Run.parent/"escaped").exists())

	def test_incomplete_compression_never_takes_the_original(self):
		Task = self.task()
		with patch.object(vault,"check_archive",side_effect=ValueError("unreadable archive")),self.assertRaises(ValueError):
			vault.apply_one(self.Home,Task,"tidy",lambda Id:None)
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])
		[Job] = catalog.history(self.Home)
		self.do("recover",[Job["id"]])
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])

	def test_recover_after_interrupted_retirement(self):
		Task = self.task()
		Original = Path.unlink
		def interrupt(File,*Args,**Kw):
			if(File.name=="原始清单.json"):
				raise InterruptedError("cut")
			return Original(File,*Args,**Kw)
		with patch.object(Path,"unlink",interrupt),self.assertRaises(InterruptedError):
			vault.apply_one(self.Home,Task,"tidy",lambda Id:None)
		[Job] = catalog.history(self.Home)
		self.assertEqual(Job["phase"],"retiring")
		self.assertTrue(vault.stored(self.Home,Job).is_file())
		self.do("recover",[Job["id"]])
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])

	def test_inbound_references_do_not_use_the_scan_cache_for_release(self):
		self.Run.mkdir(parents=True)
		Other = self.Run.parent/("b"*32)
		Other.mkdir()
		Pathname = Other/catalog.INPUTS
		Pathname.write_bytes(state.json_bytes(dict(ref=str(self.Run/"targets"/"K"/"lib"))))
		self.assertEqual(catalog.references(Other,None,True),[self.Run.name])
		Pathname.write_bytes(state.json_bytes(dict(ref=str(Other/"targets"/"K"/"lib"))))
		self.assertEqual(catalog.references(Other,None,True),[])

	def test_git_content_hardlinks_and_symlinks_are_not_candidates(self):
		self.task()
		(self.Run.parent/".git").mkdir()
		self.assertTrue(files.protected_path(self.Run))
		Copy = self.Run/"duplicate"
		os.link(self.Run/"empty.log",Copy)
		with self.assertRaises(ValueError):
			vault.digest_tree(self.Run)
		Copy.unlink()
		try:
			os.symlink(self.Project,self.Run/"redirect",target_is_directory=True)
		except OSError:
			return
		with self.assertRaises(ValueError):
			vault.digest_tree(self.Run)

	def test_archive_disappears_or_changes_during_final_revalidation(self):
		Task = self.task()
		def remove(Job):
			vault.stored(self.Home,vault.load(self.Home,Job)).unlink()
		with self.assertRaises(OSError):
			vault.apply_one(self.Home,Task,"tidy",remove)
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])
		[Broken] = catalog.history(self.Home)
		self.do("recover",[Broken["id"]])
		Id = self.archive()["id"]
		self.do("restore",[Id])
		def damage(Job):
			self.assertEqual(Job,Id)
			vault.stored(self.Home,vault.load(self.Home,Job)).write_bytes(b"changed")
		with self.assertRaises(zipfile.BadZipFile):
			vault.apply_one(self.Home,Task,"tidy",damage)
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])
		self.do("recover",[Id])
		self.assertEqual(vault.load(self.Home,Id)["phase"],"cancelled")

	def test_archive_survives_removal_attempt_at_first_unlink(self):
		Task = self.task()
		Actual = vault.release
		def race(Stage, Tree):
			[Zip] = (self.Home/"archives").glob("*.zip")
			if(os.name=="nt"):
				with self.assertRaises(PermissionError):
					Zip.unlink()
				with self.assertRaises(PermissionError):
					Zip.write_bytes(b"unexpected")
			else:
				Zip.unlink()
			Actual(Stage,Tree)
		with patch.object(vault,"release",race):
			Job = self.archive()
		self.do("restore",[Job["id"]])
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])

	def test_database_with_non_cache_objects_is_never_eligible(self):
		self.create_index()
		DB = sqlite3.connect(self.Library)
		DB.execute("CREATE TABLE sqliteNotes(personal TEXT)")
		DB.commit()
		DB.close()
		self.assertEqual(self.request("scan")["items"][0]["status"],"protected")
		self.assertEqual(self.request("tidy",["search"])["status"],"blocked")

	def test_interrupted_cache_move_with_new_index(self):
		self.create_index()
		Job = self.do("tidy",["search"])["results"][0]["id"]
		vault.save(self.Home,vault.load(self.Home,Job),"parking")
		self.Library.write_bytes(b"recreated")
		R = self.do("recover",[Job])
		self.assertEqual(R["results"][0]["phase"],"quarantined")
		self.assertEqual(self.request("restore",[Job])["status"],"blocked")
		self.do("empty",[Job])
		self.assertEqual(self.Library.read_bytes(),b"recreated")

	def test_interrupted_extraction_does_not_pollute_the_tree(self):
		import subprocess
		Task = self.task()
		Job = self.archive()
		Child = """
import sys,os
sys.path.insert(0,sys.argv[1])
import storage_vault as v
from pathlib import Path
Home = Path(sys.argv[2])
Original = v.transfer
def interrupt(Input,Output=None):
	if Output:
		Block = Input.read(6)
		if not Block:
			return Original(Input,Output)
		Output.write(Block)
		Output.flush()
		os._exit(23)
	return Original(Input,Output)
v.transfer=interrupt
v.restore_batch(Home,v.load(Home,sys.argv[3]))
"""
		Command = [sys.executable,"-I","-B","-c",Child,Path(vault.__file__).parent,self.Home,Job["id"]]
		self.assertEqual(subprocess.run(Command,timeout=30).returncode,23)
		self.assertFalse(self.Run.exists())
		Part = vault.partial(vault.parking(self.Run,Job["id"]))
		self.assertEqual(Part.stat().st_size,6)
		self.do("recover",[Job["id"]])
		self.assertFalse(Part.exists())
		self.assertEqual(vault.digest_tree(self.Run),Task["tree"])

	def test_first_use_locks_both_readers_and_future_project_writers(self):
		from storage_access import lease
		Fresh = self.Base/"new"
		with lease(Fresh):
			with self.assertRaises(ValueError),lease(Fresh,Exclusive=True):
				self.fail("first reader was not protected")
		Lock = self.Project/".research-state/claims.lock"
		with state.project_lease(self.Project,Exclusive=True):
			with self.assertRaises(ValueError),state.writer_lock(Lock):
				self.fail("a writer entered during storage maintenance")
		self.assertFalse(Lock.exists())
		with state.writer_lock(Lock):
			with self.assertRaises(ValueError),state.project_lease(self.Project,Exclusive=True):
				self.fail("storage maintenance entered while writing")

	def test_only_newly_authorized_runs_are_automatic(self):
		import lean_profiles
		from types import SimpleNamespace
		def create(Key):
			Args = SimpleNamespace(workspace=self.Workspace,managed_output=True,output=None,environment=None)
			lean_profiles.configure(self.Project,Args)
			Folder = Args.output/(Key*32)
			Folder.mkdir()
			Goal = dict(run=Folder.name,claim="C",status="checking")
			lean_profiles.note_run(self.Project,Folder,Goal,Args)
			return Folder,Goal,Args
		Old,Goal,Args = create("a")
		self.do("policy",automatic=True)
		Goal["status"] = "checked_targets"
		lean_profiles.note_run(self.Project,Old,Goal,Args)
		self.assertIsNone(catalog.tracked(self.Home)[Old.name]["generation"])
		self.assertIsNone(desk.after_registration(self.Workspace,self.Project,["C"]))
		New,_,_ = create("b")
		Tag = catalog.generation(self.Home)
		self.assertEqual(Tag,catalog.tracked(self.Home)[New.name]["generation"])
		self.do("policy",automatic=False)
		self.do("policy",automatic=True)
		self.assertNotEqual(catalog.generation(self.Home),Tag)
		R = desk.execute(self.Workspace,self.Project,dict(operation="tidy",ids=[New.name]),Confirm="old",Automatic=Tag)
		self.assertEqual(R["status"],"blocked")
		self.assertIn("设置已变化",R["error"])

	def test_sources_cannot_be_redefined_by_the_batch(self):
		Folder = self.Base/"snapshot"
		Folder.mkdir()
		Root = dict(run_id="a"*32,declaration="N.test",file="X/M.lean",source_sha256="a"*64,source_inputs={"Lib.lean":"b"*64})
		Sources = {"X/M.lean":"a"*64,"Lib.lean":"b"*64}
		Doc = dict(target_list="targets.json",target_list_sha256="c"*64)
		Data = dict(inputs=Sources,run_id=Root["run_id"],contract=dict(declaration="N.test",file="X/M.lean",
			input_file_hashes={"targets.json":"c"*64}))
		(Folder/"input.json").write_bytes(state.json_bytes(Data))
		def check():
			catalog.check_sources(Folder,"input.json",Root,Sources,Doc)
		check()
		Sources["Lib.lean"]="c"*64
		with self.assertRaises(ValueError):
			check()
		(Folder/"input.json").write_bytes(state.json_bytes(Data))
		with self.assertRaises(ValueError):
			check()

	def test_unfinished_snapshot_is_a_reader_even_without_a_result(self):
		self.Run.mkdir(parents=True)
		(self.Run/catalog.BATCH).write_bytes(b"{}")
		for Child in ("b"*32,"waiting"):
			Reader = self.Run.parent/Child
			Reader.mkdir()
			(Reader/catalog.INPUTS).write_bytes(state.json_bytes({"dependency":str(self.Run/"targets"/"M")}))
		Readers,Folders = set(),set()
		catalog.walk(self.Run.parent,self.Workspace,set(),Folders,Readers,[])
		self.assertEqual(Folders,{self.Run})
		self.assertEqual(len(Readers),2)
		for Reader in Readers:
			self.assertIn(self.Run.name,catalog.references(Reader,None,True))
		(Reader/catalog.INPUTS).write_bytes(b"partial")
		R = desk.execute(self.Workspace,self.Project,dict(operation="scan"),Source=self.Run.parent)
		self.assertTrue(R["warnings"])

	def test_v3_source_relocation_requires_full_original_path_and_digest(self):
		import result_record
		Name = "X/M.lean"
		Packet = dict(review_index=3,catalog_goal="Old",roots={"Old":dict(file=Name,source_sha256="a"*64)},
			files={"research/results/Old/src/"+Name:"a"*64})
		Rows = [dict(role="lean",path="research/results/New/src/"+Name,sha256="a"*64),
			dict(role="build",path="research/results/New/verification/LEAN.json")]
		self.assertEqual(result_record.source_files(Packet,dict(files=Rows))[Name],"a"*64)
		Rows[0]["sha256"]="b"*64
		self.assertNotIn(Name,result_record.source_files(Packet,dict(files=Rows)))
		Rows[0] = dict(role="lean",path="research/results/New/else/"+Name,sha256="a"*64)
		self.assertNotIn(Name,result_record.source_files(Packet,dict(files=Rows)))

	def test_machine_evidence_is_bound_to_the_run_and_its_products(self):
		Dir = self.Run/"targets"/"T"/"lean-verification-runs"/("d"*32)
		Dir.mkdir(parents=True)
		Root = dict(run_id=Dir.name,input_snapshot_sha256="1"*64)
		Location = str(Dir/"lib/T.olean")
		Job = str(Dir/"logs"/("a"*32+".job.json"))
		Info = dict(run_directory=str(Dir),snapshot_sha256="1"*64,extraction_sha256="2"*64,
			generated_sources={},compiled_artifacts={Location:"3"*64})
		Command = dict(status="passed",exit_code=0,job_id="a"*32,command=["lean"],cwd=str(Dir),
			job_record=Job,stdout_log=str(Dir/"stdout"),
			stdout_sha256="4"*64,stderr_log=str(Dir/"stderr"),stderr_sha256="5"*64)
		Source = {"T.lean":"6"*64}
		Meta = dict(schema_version=2,run_id=Dir.name,exact_root_passed=True,project_root=str(self.Run/"source"),
			input_hashes=Source,target={},build=dict(commands=[Command]),evidence=Info)
		Master = Dir/"run-manifest.json"
		Raw = json.dumps(Meta,separators=(",",":")).encode("utf8")
		Master.write_bytes(Raw)
		Root["manifest_sha256"] = state.digest(Raw)
		Path(Job).parent.mkdir()
		Path(Job).write_bytes(state.json_bytes(Command))
		Tree = vault.digest_tree(self.Run)
		Required = {}
		Name = Master.relative_to(self.Run).as_posix()
		catalog.check_outputs(self.Run,Name,Root,Source,True,Required,Tree)
		self.assertEqual(Required[Path(Location).relative_to(self.Run).as_posix()],"3"*64)
		Path(Job).unlink()
		Path(Job).mkdir()
		with self.assertRaisesRegex(ValueError,"缺少已完成"):
			catalog.check_outputs(self.Run,Name,Root,Source,True,{},vault.digest_tree(self.Run))
		# Relabel an isolated run as a legacy one and move it: both must fail.
		with self.assertRaises(ValueError):
			catalog.check_outputs(self.Run,Name,Root,Source,False,{},Tree)
		Other = self.Run.with_name("b"*32)
		self.Run.rename(Other)
		with self.assertRaises(ValueError):
			catalog.check_outputs(Other,Name,Root,Source,False,{},Tree)

	def test_unregistered_managed_neighbor_and_live_job_protect_a_batch(self):
		Home = self.Project.parent/"MathDesk-evidence"
		Job = Home/("c"*32)
		Job.mkdir(parents=True)
		Claim = dict(run=Job.name,id="C",claim="C",status="checked_targets")
		catalog.track(self.Workspace,self.Project,Job,Claim,Managed=True)
		Neighbor = Home/("d"*32)
		Neighbor.mkdir()
		(Neighbor/catalog.INPUTS).write_bytes(state.json_bytes({"ref":str(Job/"targets"/"C")}))
		Records = catalog.tracked(self.Home)
		self.assertIn(Neighbor,set(catalog.managed_readers(Records)))
		with state.project_lease(self.Project,Exclusive=True),self.assertRaisesRegex(ValueError,"使用"):
			state.create_job(self.Project,"pending",dict(kind="local",command=[str(Job)]))
		Task = self.Project/".research-state/jobs/local.json"
		Task.parent.mkdir(exist_ok=True,parents=True)
		Task.write_bytes(state.json_bytes(dict(state="TIMEOUT",command=[str(Job).upper()],descendants_may_still_run=True)))
		Holds = {}
		catalog.inspect_project(self.Project,self.Workspace,{Job.name:{}},[],Holds,{})
		self.assertIn(Job.name,Holds)

	def test_duplicate_archive_deletion_can_resume_on_either_side_of_unlink(self):
		Id = self.archive()["id"]
		self.do("restore",[Id])
		R = vault.load(self.Home,Id)
		vault.save(self.Home,R,"deduplicating")
		self.assertEqual(self.do("recover",[Id])["results"][0]["phase"],"restored")
		vault.save(self.Home,R,"deduplicating")
		vault.stored(self.Home,R).unlink()
		Closed = self.do("recover",[Id])
		self.assertEqual(Closed["results"][0]["phase"],"purged")
		self.assertEqual(Closed["saved"],0)
		self.assertNotEqual(self.archive()["id"],Id)

	def test_interrupted_rescue_copy_keeps_full_originals(self):
		Id = self.archive()["id"]
		self.do("restore",[Id])
		R = vault.load(self.Home,Id)
		vault.save(self.Home,R,"retiring")
		Zip = vault.stored(self.Home,R)
		Reserve = Zip.with_suffix(".reserve")
		Reserve.write_bytes(Zip.read_bytes()[:30])
		self.assertEqual(self.do("recover",[Id])["results"][0]["phase"],"restored")
		self.assertFalse(Reserve.exists())
		self.assertTrue(self.Run.is_dir())

	def test_one_bound_list_cannot_be_split_even_if_the_paper_has_other_batches(self):
		Targets = [dict(id=K,declaration="M."+K) for K in ("A","B")]
		Raw = state.json_bytes(dict(targets=Targets))
		Pathname = self.Project/"targets.json"
		Pathname.write_bytes(Raw)
		Pin = state.digest(Raw)
		Claim = dict(files=[dict(path="targets.json",role="build",sha256=Pin)])
		Doc = dict(target_list_sha256=Pin,targets=Targets)
		catalog.check_targets(self.Project,Claim,Doc)
		with self.assertRaisesRegex(ValueError,"目标清单"):
			catalog.check_targets(self.Project,Claim,dict(Doc,targets=Targets[:1]))

	def test_path_and_handle_clocks_are_independent_but_both_must_be_stable(self):
		from types import SimpleNamespace
		self.Library.write_bytes(b"clock")
		Original = self.Library.lstat()
		def handle(Offset, Id=Original.st_ino):
			return SimpleNamespace(st_ino=Id,st_dev=Original.st_dev,st_nlink=Original.st_nlink,
				st_size=Original.st_size,st_mtime_ns=Original.st_mtime_ns,
				st_birthtime_ns=getattr(Original,"st_birthtime_ns",None),st_ctime_ns=Original.st_ctime_ns+Offset)
		with patch.object(os,"fstat",return_value=handle(5)), files.opened(self.Library) as File:
			self.assertEqual(File.read(),b"clock")
		with patch.object(os,"fstat",side_effect=[handle(5),handle(6)]),self.assertRaisesRegex(ValueError,"读取时"):
			with files.opened(self.Library):
				pass
		with patch.object(os,"fstat",return_value=handle(5,Original.st_ino+1)),self.assertRaisesRegex(ValueError,"打开时"):
			with files.opened(self.Library):
				self.fail("different file identity")

	def test_standalone_job_module_honors_the_same_project_lease(self):
		# lean_develop loads research_state by filename, without putting the
		# workflow package or the project on its import path.
		import subprocess
		Code = """
import importlib.util,sys
from pathlib import Path
Spec = importlib.util.spec_from_file_location("lean_develop_research_state",sys.argv[1])
Module = importlib.util.module_from_spec(Spec)
Spec.loader.exec_module(Module)
try:
	Module.create_job(Path(sys.argv[2]),"pending",dict(kind="local",command=["lean"]))
except ValueError as Error:
	if "正在使用" not in str(Error):
		raise
else:
	raise AssertionError("job creation entered a locked project")
"""
		with state.project_lease(self.Project,Exclusive=True):
			Job = subprocess.run([sys.executable,"-I","-B","-X","utf8","-c",Code,state.__file__,self.Project],
				cwd=self.Project,capture_output=True,timeout=30)
		self.assertEqual(Job.returncode,0,Job.stderr.decode("utf-8","replace"))
		self.assertFalse((self.Project/".research-state/jobs/pending.json").exists())

	@unittest.skipUnless(os.name=="nt","Windows file ID representation")
	def test_windows_project_guard_does_not_depend_on_python_stat_width(self):
		from types import SimpleNamespace
		Original = Path.stat
		def wide_or_narrow(Pathname,*Args,**Kw):
			Result = Original(Pathname,*Args,**Kw)
			if(Pathname==self.Project):
				return SimpleNamespace(st_dev=Result.st_dev^(1<<39),st_ino=Result.st_ino)
			return Result
		with state.project_lease(self.Project,Exclusive=True),patch.object(Path,"stat",wide_or_narrow):
			with self.assertRaisesRegex(ValueError,"正在使用"),state.project_lease(self.Project):
				self.fail("different interpreter used another project lock")


if __name__=="__main__":
	unittest.main()
