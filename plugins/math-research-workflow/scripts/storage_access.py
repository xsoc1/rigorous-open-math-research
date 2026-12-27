"""Shared local access during verification; no daemon and no stale PID lease."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat


@contextmanager
def lease(Workspace=None, *, Exclusive=False):
	# The verifier must not import the workflow's research_state before loading
	# its own audited modules. Keep this tiny guard standard-library only.
	if(Workspace is None):
		Home = Path.home()/".mathdesk"
		Locator = Home/"location.txt"
		if(Locator.is_file()):
			Workspace = Path(Locator.read_text(encoding="utf-8-sig").strip())
		else:
			Workspace = Home/"data"
	File = Path(Workspace)/"storage"/"verification.lock"
	if(not File.is_absolute() or ".." in File.parts):
		raise ValueError("工作区须为本机绝对路径")
	with file_lease(File,Exclusive):
		yield


def project_lease(Root, *, Exclusive=False):
	# Outside the checkout, even when the project's first writer has not
	# created .research-state yet. Aliases of the same directory share a lock.
	Info = Root.stat()
	Name = f"{Info.st_dev:x}-{Info.st_ino:x}.lock"
	return file_lease(Path.home()/".mathdesk"/"locks"/Name,Exclusive)


@contextmanager
def file_lease(File, Exclusive):
	for P in (File,*File.parents):
		if(not os.path.lexists(P)):
			continue
		Info = P.lstat()
		if(stat.S_ISLNK(Info.st_mode) or getattr(Info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
			or (P==File and (Info.st_nlink!=1 or not stat.S_ISREG(Info.st_mode)))):
			raise ValueError("存储锁路径不是普通本地文件")
	File.parent.mkdir(parents=True,exist_ok=True)
	with File.open("a+b") as Stream:
		try:
			if(os.name=="nt"):
				import ctypes as c
				import msvcrt
				# LockFileEx fails immediately. The byte may be beyond EOF.
				Handle = c.c_void_p(msvcrt.get_osfhandle(Stream.fileno()))
				Offset = c.create_string_buffer(32)
				if(not c.windll.kernel32.LockFileEx(Handle,3 if Exclusive else 1,0,1,0,Offset)):
					raise OSError("locked")
			else:
				import fcntl
				fcntl.flock(Stream.fileno(),(fcntl.LOCK_EX if Exclusive else fcntl.LOCK_SH)|fcntl.LOCK_NB)
		except OSError as Error:
			raise ValueError("核验或存储整理正在使用这个工作区，结束后再试") from Error
		try:
			yield
		finally:
			if(os.name=="nt"):
				c.windll.kernel32.UnlockFileEx(Handle,0,1,0,Offset)
			else:
				fcntl.flock(Stream.fileno(),fcntl.LOCK_UN)
