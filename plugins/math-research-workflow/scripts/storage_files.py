"""Filesystem boundary for local, operator-selected storage. Never import a project."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import stat

from reading_materials import local
import research_state as state

CHUNK = 1024 * 1024
RUN = re.compile("[a-f0-9]{32}")
TOKEN = re.compile("[a-f0-9]{64}")


def require(Valid, Why):
	if(not Valid):
		raise ValueError(Why)


def linked(Info):
	return stat.S_ISLNK(Info.st_mode) or bool(getattr(Info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def ordinary(Pathname, *, Folder=False):
	Info = Pathname.lstat()
	require(not linked(Info), "路径含链接或联接点："+str(Pathname))
	if(Folder):
		require(stat.S_ISDIR(Info.st_mode), "目录不可用："+str(Pathname))
	else:
		require(stat.S_ISREG(Info.st_mode) and Info.st_nlink==1, "不是独占的普通文件："+str(Pathname))
	return Info


def absolute(Pathname, *, Missing=False):
	"""Reject redirection in the supplied path, before resolving any components."""
	File = Path(Pathname).expanduser()
	require(File.is_absolute() and ".." not in File.parts and File.parent!=File,"请选择明确的绝对路径，不能选择整个盘")
	if(os.name=="nt"):
		require(not File.drive.startswith("\\") and not any(":" in P for P in File.parts[1:]),"请选择本机磁盘中的路径")
	local(Path(File.anchor),"/".join(File.parts[1:]))
	if(not Missing):
		ordinary(File,Folder=True)
	return File


def directory(Root, Name):
	Dest = local(Root,Name)
	Dest.mkdir(exist_ok=True,parents=True)
	ordinary(Dest,Folder=True)
	return Dest


def small(File, Limit=8_000_000):
	Info = ordinary(File)
	require(0<Info.st_size<=Limit,"登记文件为空或过大："+File.name)
	with File.open("rb") as Input:
		Raw = Input.read(Limit+1)
	require(len(Raw)==Info.st_size,"读取时文件已变，请重新分析")
	return Raw


def document(File, Limit=8_000_000):
	import json
	Body = json.loads(small(File,Limit))
	require(isinstance(Body,dict),"无法识别登记格式："+File.name)
	return Body


def identity(Info):
	return (Info.st_dev,Info.st_ino,Info.st_nlink,Info.st_size,Info.st_mtime_ns,getattr(Info,"st_birthtime_ns",None))


def stamp(Info):
	return identity(Info)+(Info.st_ctime_ns,)


@contextmanager
def opened(File):
	Before = ordinary(File)
	with File.open("rb") as Handle:
		# On Windows, fstat and lstat can report different change times for
		# the same file. Check each clock for drift against its own baseline.
		Opened = os.fstat(Handle.fileno())
		require(identity(Opened)==identity(Before) and stamp(ordinary(File))==stamp(Before),"打开时原件已变化")
		yield Handle
		require(stamp(os.fstat(Handle.fileno()))==stamp(Opened) and stamp(ordinary(File))==stamp(Before),
			"读取时原件已变化")


def transfer(Input, Output=None):
	"""Per-file identity is part of the portable recovery contract."""
	Digest = hashlib.sha256()
	Count = 0
	for Block in iter(lambda: Input.read(CHUNK),b""):
		if(Output is not None):
			Output.write(Block)
		Digest.update(Block)
		Count += len(Block)
	return Count,Digest.hexdigest()


def inventory(Root):
	"""Stable names and attributes, including empty directories, before any source move."""
	absolute(Root)
	Device = ordinary(Root,Folder=True).st_dev
	Entries = {}
	Seen = set()
	def failed(Error):
		raise Error
	for Base,Dirs,Files in os.walk(Root,topdown=True,followlinks=False,onerror=failed):
		for Name in Dirs+Files:
			File = Path(Base)/Name
			Key = File.relative_to(Root).as_posix()
			require(len(Key)<=1024 and len(Entries)<50000 and Key.casefold() not in Seen,
				"核验目录过大或路径有歧义："+str(Root))
			Seen.add(Key.casefold())
			Folder = Name in Dirs
			Info = ordinary(local(Root,Key),Folder=Folder)
			require(Info.st_dev==Device,"核验目录跨越设备")
			Entries[Key] = dict(folder=True) if Folder else dict(size=Info.st_size,
				modified=Info.st_mtime_ns,mode=stat.S_IMODE(Info.st_mode))
	return Entries


def store_root(Workspace, *, Create=False):
	Workspace = absolute(Workspace,Missing=Create)
	if(Create):
		Workspace.mkdir(parents=True,exist_ok=True)
	ordinary(Workspace,Folder=True)
	Root = local(Workspace,"storage")
	if(Create):
		Root.mkdir(exist_ok=True)
	if(Root.exists()):
		ordinary(Root,Folder=True)
	return Root


def workspace_path(Chosen=None):
	if(Chosen is not None):
		return absolute(Chosen,Missing=True)
	Home = Path.home()/".mathdesk"
	Pointer = Home/"location.txt"
	if(Pointer.is_file()):
		return absolute(Path(small(Pointer,8192).decode("utf-8-sig").strip()))
	return absolute(Home/"data",Missing=True)


def write_record(Root, Name, Info):
	Output = local(Root,Name)
	if(Output.exists()):
		ordinary(Output)
	state.atomic_write(Output,state.json_bytes(Info))


def protected_path(Pathname):
	"""Even ignored files in a repository may be evidence. Never take over a checkout."""
	for Folder in (Pathname,*Pathname.parents):
		if(any(os.path.lexists(Folder/N) for N in (".git","blueprint-project.json"))):
			return True
	return False


def allocation(File):
	"""Allocated bytes for selected originals, not a forecast of free space."""
	if(os.name!="nt"):
		Info = ordinary(File)
		if(hasattr(os,"listxattr")):
			require(not os.listxattr(File,follow_symlinks=False),"文件有额外属性，须原位保留："+str(File))
		return Info.st_blocks*512
	import ctypes as c
	import msvcrt
	# FILE_STANDARD_INFO.AllocationSize and FILE_STREAM_INFO.NextEntryOffset.
	# The recovery format deliberately does not flatten NTFS alternate streams.
	with opened(File) as Stream:
		Handle = c.c_void_p(msvcrt.get_osfhandle(Stream.fileno()))
		Query = c.windll.kernel32.GetFileInformationByHandleEx
		Header,Streams = c.create_string_buffer(24),c.create_string_buffer(4096)
		require(Query(Handle,1,Header,len(Header)) and Query(Handle,7,Streams,len(Streams)),
			"无法确认文件的分配空间或数据流："+str(File))
		require(not any(Streams.raw[:4]),"含额外数据流，须原位保留："+str(File))
		return int.from_bytes(Header.raw[:8],"little")
