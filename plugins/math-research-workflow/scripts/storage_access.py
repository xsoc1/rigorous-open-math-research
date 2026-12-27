"""Shared local access during verification; no daemon and no stale PID lease."""
from pathlib import Path

from research_state import file_lease


def lease(Workspace=None, *, Exclusive=False):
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
	return file_lease(File,Exclusive)
