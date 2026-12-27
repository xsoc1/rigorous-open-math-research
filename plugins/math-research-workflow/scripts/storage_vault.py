"""Byte-preserving batch archives. A recovery receipt never grants a proof grade."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import uuid
import zipfile
import zlib

from reading_materials import local
import research_state as state
from storage_files import (absolute, directory, document, inventory, ordinary, opened, protected_path,
	require, RUN, TOKEN, transfer, write_record)

PENDING = {"packing","retiring","restoring","parking","returning","emptying","deduplicating"}
MAX_BOOK = 24_000_000


def digest_tree(Folder):
	Tree = inventory(Folder)
	for Name,Item in Tree.items():
		if(Item.get("folder")):
			continue
		with opened(local(Folder,Name)) as Stream:
			Size,Item["digest"] = transfer(Stream)
		require(Size==Item["size"],"原件大小已变化")
	return Tree


def fingerprint(File):
	with opened(File) as Stream:
		return transfer(Stream)[1]


def entry_path(Home, Job):
	require(bool(RUN.fullmatch(Job)),"无效存储记录")
	return local(Home,"records/"+Job+".json")


def save(Home, Record, Phase):
	Record.update(phase=Phase,updated=state.utc_now())
	write_record(Home,"records/"+Record["id"]+".json",Record)
	sync_dir(local(Home,"records"))


def origin(Home, Record):
	Pathname = Path(Record["path"])
	require(Pathname.is_absolute(),"缺少原路径")
	absolute(Pathname.parent)
	if(Record["kind"]=="cache"):
		require(Pathname==Home.parent/"library.sqlite3","缓存位置已变")
	else:
		require(Record["kind"]=="batch" and RUN.fullmatch(Pathname.name)
			and Pathname.name==Record["run"] and not protected_path(Pathname),"不能移动项目目录")
		Scope = absolute(Record["scope"],Missing=Path(Record["scope"])==Pathname)
		require(Pathname.is_relative_to(Scope),"原件不在获准目录")
	return Pathname


def stored(Home, Record):
	Id = Record["id"]
	require(RUN.fullmatch(Id),"无效存储记录")
	return local(Home,("archives/"+Id+".zip") if Record["kind"]=="batch" else ("quarantine/"+Id+".sqlite3"))


def parking(Dir, Job):
	return local(Dir.parent,".mathdesk-recover-"+Job)


def load(Home, Job):
	Data = document(entry_path(Home,Job))
	require(Data.get("id")==Job and Data.get("schema")=="mathdesk/storage-copy-v1","恢复记录无效")
	return Data


def partial(Restore):
	return Restore.with_name(Restore.name+".part")


def unpack(Input, Dest, Restore, Item):
	"""Resume one member outside the tree. An unrelated partial is never replaced."""
	Temp = partial(Restore)
	Offset = 0
	Resume = os.path.lexists(Temp)
	if(Resume):
		with opened(Temp) as Before:
			for Block in iter(lambda: Before.read(1024*1024),b""):
				require(Input.read(len(Block))==Block,"恢复临时文件不一致，保留现场")
				Offset += len(Block)
	if(not Resume or Offset<Item["size"]):
		with Temp.open("ab" if Resume else "xb") as Output:
			transfer(Input,Output)
			Output.flush()
			os.fsync(Output.fileno())
	require(ordinary(Temp).st_size==Item["size"] and fingerprint(Temp)==Item["digest"],
		"归档成员损坏："+str(Dest))
	os.utime(Temp,ns=(Item["modified"],Item["modified"]))
	os.chmod(Temp,Item["mode"])
	require(not os.path.lexists(Dest),"恢复中出现同名文件："+str(Dest))
	os.rename(Temp,Dest)


def check_archive(Pathname, Record, Restore=None):
	"""No extractall: only an externally pinned inventory can name a member."""
	ordinary(Pathname)
	with opened(Pathname) as Raw, zipfile.ZipFile(Raw) as Zip:
		Info = Zip.getinfo("inventory.json")
		require(Info.file_size<=MAX_BOOK,"归档清单过大")
		Body = Zip.read(Info)
		require(state.digest(Body)==Record["inventory"],"归档索引与原版本不符")
		Book = json.loads(Body)
		require((Book["id"],Book["path"])==(Record["id"],Record["path"]),"恢复路径或批次不匹配")
		Tree = Book["files"]
		Members = {"content/"+K for K,F in Tree.items() if not F.get("folder")}
		require(len(Zip.infolist())==len(Members)+1 and set(Zip.namelist())==Members|{"inventory.json"},
			"归档有缺件、重复项或未登记路径")
		require(sum(F.get("size",0) for F in Tree.values())==Record["size"],"归档总量不符")
		for Name,Item in Tree.items():
			if(Item.get("folder")):
				if(Restore):
					directory(Restore,Name)
				continue
			Entry = Zip.getinfo("content/"+Name)
			require(Entry.file_size==Item["size"] and TOKEN.fullmatch(Item["digest"]),"归档成员信息不符："+Name)
			Dest = local(Restore,Name) if Restore else None
			with Zip.open(Entry) as Input:
				if(Dest is not None and not os.path.lexists(Dest)):
					Dest.parent.mkdir(exist_ok=True,parents=True)
					unpack(Input,Dest,Restore,Item)
				else:
					require(transfer(Input)==(Item["size"],Item["digest"]),"归档校验失败："+Name)
		return Tree


def pack(Home, Record, Tree):
	Pathname = stored(Home,Record)
	directory(Home,"archives")
	Folder = origin(Home,Record)
	Body = state.json_bytes(dict(id=Record["id"],path=str(Folder),files=Tree))
	require(len(Body)<=MAX_BOOK,"批次过大，请分批保留")
	Record["inventory"] = state.digest(Body)
	save(Home,Record,"packing")
	with Pathname.open("xb") as Raw:
		with zipfile.ZipFile(Raw,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as Zip:
			Zip.writestr("inventory.json",Body)
			for Name,Item in Tree.items():
				if(Item.get("folder")):
					continue
				with opened(local(Folder,Name)) as Input, Zip.open("content/"+Name,"w",force_zip64=True) as Output:
					require(transfer(Input,Output)==(Item["size"],Item["digest"]),"预览后原件已变化："+Name)
		Raw.flush()
		os.fsync(Raw.fileno())
	Record["stored"] = Pathname.stat().st_size
	require(check_archive(Pathname,Record)==Tree,"压缩回读不一致")
	require(Record["stored"]<Record["size"],"压缩无法节省空间，保留原件")


@contextmanager
def pinned_archive(Home, Record):
	"""Keep a recoverable copy throughout the irreversible portion of the move."""
	File = stored(Home,Record)
	ordinary(File)
	if(os.name=="nt"):
		import ctypes as c
		Kernel = c.WinDLL("kernel32",use_last_error=True)
		Open = Kernel.CreateFileW
		Open.restype = c.c_void_p
		# GENERIC_READ, SHARE_READ only, OPEN_EXISTING, OPEN_REPARSE_POINT.
		# Block write, unlink and replacement, including by another Desk.
		Handle = Open(str(File),0x80000000,1,None,3,0x00200000,None)
		if(Handle==c.c_void_p(-1).value):
			raise c.WinError(c.get_last_error())
		try:
			yield File
		finally:
			Kernel.CloseHandle(c.c_void_p(Handle))
	else:
		# POSIX file locks are advisory. Keep a separate, durable rescue copy
		# until the primary is still byte-identical after the final unlink.
		Rescue = File.with_suffix(".reserve")
		with opened(File) as Raw, Rescue.open("xb") as Output:
			Key = transfer(Raw,Output)
			Output.flush()
			os.fsync(Output.fileno())
		require(Key==(ordinary(Rescue).st_size,fingerprint(Rescue)),"备用归档回读失败")
		sync_dir(File.parent)
		try:
			yield File
		finally:
			if(not os.path.lexists(File)):
				os.rename(Rescue,File)
			elif(fingerprint(File)==Key[1]==fingerprint(Rescue)):
				Rescue.unlink()
			else:
				raise ValueError("归档已变化，保留备用副本："+str(Rescue))
			sync_dir(File.parent)


def sync_dir(Folder):
	if(os.name!="nt"):
		Handle = os.open(Folder,os.O_RDONLY)
		try:
			os.fsync(Handle)
		finally:
			os.close(Handle)


def release(Stage, Tree):
	for Name in sorted(Tree,key=lambda N:N.count("/"),reverse=True):
		Item = local(Stage,Name)
		Info = ordinary(Item,Folder=bool(Tree[Name].get("folder")))
		if(Tree[Name].get("folder")):
			Item.rmdir()
		else:
			require(Info.st_mtime_ns==Tree[Name]["modified"] and Info.st_size==Tree[Name]["size"]
				and fingerprint(Item)==Tree[Name]["digest"],"释放期间隔离文件已变，保留现场")
			Item.unlink()
	Stage.rmdir()


def retire(Home, Record, Tree, Revalidate):
	"""Detach on the same volume. Never recursively erase an uninspected directory."""
	Source = origin(Home,Record)
	Stage = parking(Source,Record["id"])
	require(not os.path.lexists(Stage) and not os.path.lexists(partial(Stage)),"隔离位置已占用")
	require(inventory(Source)=={K:{N:V for N,V in F.items() if N!="digest"} for K,F in Tree.items()},
		"目录成员已变，请重新预览")
	Revalidate(Record["id"])
	require(not os.path.lexists(stored(Home,Record).with_suffix(".reserve")),"备用归档路径已占用")
	save(Home,Record,"retiring")
	with pinned_archive(Home,Record) as Archive:
		os.rename(Source,Stage)
		try:
			require(digest_tree(Stage)==Tree,"隔离期间内容变化，停止释放")
			require(check_archive(Archive,Record)==Tree,"归档与待释放文件不一致")
			require(not os.path.lexists(Source),"原路径再次被占用，保留隔离副本")
		except Exception:
			if(not os.path.lexists(Source)):
				os.rename(Stage,Source)
			raise
		release(Stage,Tree)
	save(Home,Record,"archived")


def restore_batch(Home, Record):
	Source = origin(Home,Record)
	Stage = parking(Source,Record["id"])
	Archive = stored(Home,Record)
	if(Record["phase"]=="deduplicating"):
		ordinary(Source,Folder=True)
		if(not os.path.lexists(Archive)):
			save(Home,Record,"purged")
		else:
			redundant(Home,Record)
			save(Home,Record,"restored")
		return
	Rescue = Archive.with_suffix(".reserve")
	if(Record["phase"]=="retiring" and os.path.lexists(Rescue)):
		# A hard stop can leave the POSIX safety copy. Never overwrite a changed file.
		if(not os.path.lexists(Archive)):
			check_archive(Rescue,Record)
			os.rename(Rescue,Archive)
		else:
			try:
				check_archive(Archive,Record)
			except (OSError,ValueError,KeyError,zipfile.BadZipFile,zlib.error) as Error:
				check_archive(Rescue,Record)
				raise ValueError("归档已变化，备用副本已核对。请将受损文件移至别处后再次恢复："+str(Archive)) from Error
			# An interruption while making the safety copy leaves only a prefix.
			with opened(Archive) as Primary, opened(Rescue) as Backup:
				for Block in iter(lambda: Backup.read(1024*1024),b""):
					require(Primary.read(len(Block))==Block,"备用归档有冲突，保留现场")
			Rescue.unlink()
	if(Record["phase"]=="packing"):
		# No rename can have taken place. Interrupted compression never owns the original.
		ordinary(Source,Folder=True)
		if(Archive.exists()):
			ordinary(Archive)
			Original = state.json_bytes(dict(id=Record["id"],path=str(Source),files=digest_tree(Source)))
			require(state.digest(Original)==Record["inventory"],"原件已变化，保留中断现场")
			Archive.unlink()
		save(Home,Record,"cancelled")
		return
	if(Record["phase"]=="retiring" and os.path.lexists(Source) and not os.path.lexists(Stage)):
		Original = state.json_bytes(dict(id=Record["id"],path=str(Source),files=digest_tree(Source)))
		require(state.digest(Original)==Record["inventory"],"原件已变化，保留中断现场")
		try:
			check_archive(Archive,Record)
		except (OSError,zipfile.BadZipFile,zlib.error,ValueError,KeyError):
			save(Home,Record,"cancelled")
			return
	if(os.path.lexists(Source)):
		require(Record["phase"] in PENDING and not os.path.lexists(Stage),"原位置已有文件，禁止覆盖："+str(Source))
		require(digest_tree(Source)==check_archive(Archive,Record),"原位置已经变化，请保留并人工核对")
	else:
		if(Record["phase"]=="archived"):
			check_archive(Archive,Record)
			require(not os.path.lexists(Stage) and not os.path.lexists(partial(Stage)),"恢复暂存目录已存在")
		save(Home,Record,"restoring")
		Stage.mkdir(exist_ok=True)
		ordinary(Stage,Folder=True)
		Tree = check_archive(Archive,Record,Stage)
		require(digest_tree(Stage)==Tree,"解压后内容不一致，请保留归档和现场")
		absolute(Source.parent)
		require(not os.path.lexists(Source),"原位置已有内容，不能覆盖")
		os.rename(Stage,Source)
	save(Home,Record,"restored")


def cache_file(Home, Record, Action):
	Source,Park = origin(Home,Record),stored(Home,Record)
	if(Action=="empty"):
		require(Record["phase"]=="quarantined","只能清空已确认的检索缓存")
		require(fingerprint(Park)==Record["digest"],"隔离文件已变化")
		save(Home,Record,"emptying")
		Park.unlink()
		save(Home,Record,"purged")
		return
	if(Action=="tidy"):
		directory(Home,"quarantine")
		require(not os.path.lexists(Park) and fingerprint(Source)==Record["digest"],"缓存已变化")
		save(Home,Record,"parking")
		os.rename(Source,Park)
		require(fingerprint(Park)==Record["digest"],"缓存内容已变化")
		save(Home,Record,"quarantined")
		return
	if(Record["phase"]=="emptying" and not os.path.lexists(Park)):
		save(Home,Record,"purged")
		return
	if(os.path.lexists(Park) and (Record["phase"]=="emptying" or
		Record["phase"] in ("parking","returning") and os.path.lexists(Source))):
		require(fingerprint(Park)==Record["digest"],"隔离缓存已变化")
		save(Home,Record,"quarantined")
		return
	if(os.path.lexists(Source)):
		require(not os.path.lexists(Park) and Record["phase"] in PENDING and fingerprint(Source)==Record["digest"],
			"已重建索引，不能覆盖。可保留新索引并单独清空旧缓存。")
	else:
		require(fingerprint(Park)==Record["digest"],"隔离缓存已变化")
		save(Home,Record,"returning")
		os.rename(Park,Source)
	save(Home,Record,"restored")


def redundant(Home, Record):
	"""Compare ordinary restored paths, allowing additional later recheck logs."""
	Original = origin(Home,Record)
	Stored = stored(Home,Record)
	Expected = check_archive(Stored,Record)
	Current = digest_tree(Original)
	require(all(Current.get(Name)==Info for Name,Info in Expected.items()),"恢复后的原件有变化，保留归档副本")


def apply_one(Home, Task, Action, Revalidate):
	Reused = False
	if(Action=="tidy"):
		Record = {K:Task[K] for K in ("title","path","size","kind","scope","project","claim","count","targets")}
		Record.update(id=uuid.uuid4().hex,run=Task["id"],schema="mathdesk/storage-copy-v1",created=state.utc_now())
		Record.update({K:Task[K] for K in ("proof","section","uses","usedBy","owner") if K in Task})
		if(Task["kind"]=="batch"):
			# Re-archive without another persistent copy if nothing has changed.
			Recent = local(Home,"records")
			Reusable = None
			if(Recent.is_dir()):
				for F in Recent.glob("*.json"):
					R = load(Home,F.stem)
					if(R["phase"]=="restored" and R["kind"]=="batch" and R["path"]==Task["path"]
						and R["inventory"]==state.digest(state.json_bytes(dict(id=R["id"],path=R["path"],files=Task["tree"])))):
						require(check_archive(stored(Home,R),R)==Task["tree"],"归档副本已变化")
						Reusable = R
						break
			if(Reusable):
				Record = Reusable
				Reused = True
			else:
				pack(Home,Record,Task["tree"])
			retire(Home,Record,Task["tree"],Revalidate)
		else:
			Record["digest"] = Task["digest"]
			Revalidate()
			cache_file(Home,Record,Action)
	else:
		Record = load(Home,Task["id"])
		require(state.digest(state.json_bytes(Record))==Task["version"],"原始记录已变化")
		if(Record["kind"]=="cache"):
			cache_file(Home,Record,Action)
		elif(Action=="deduplicate" and Record["phase"]=="restored"):
			redundant(Home,Record)
			save(Home,Record,"deduplicating")
			stored(Home,Record).unlink()
			save(Home,Record,"purged")
		else:
			require(Action in ("restore","recover"),"不支持删除归档")
			restore_batch(Home,Record)
	return dict({K:Record[K] for K in ("id","title","phase","path","size","stored") if K in Record},reused=Reused)
