use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{fs, io::{self, Write}, path::{Path, PathBuf}};

const MANIFEST: &str = "workspace.json";
const NOTES: &str = "observations.json";

#[derive(Clone, Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Registry
{
	projects: Vec<PathBuf>,
	last_project: Option<PathBuf>,
	statement_preview: Option<bool>,
}

pub struct Workspace
{
	pub dir: PathBuf,
	inbox: PathBuf,
	registry: Registry,
}

fn read_json<T: serde::de::DeserializeOwned>(file: &Path) -> Result<T,String>
{
	let bytes = fs::read(file).map_err(|e| format!("{}: {e}", file.display()))?;
	serde_json::from_slice(bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes))
		.map_err(|e| format!("{}: {e}", file.display()))
}

fn replace(file: &Path, bytes: &[u8]) -> Result<(),String>
{
	let write = || -> io::Result<()> {
		let temp = file.with_extension("new");
		let mut out = fs::File::create(&temp)?;
		out.write_all(bytes)?;
		out.sync_all()?;
		drop(out);
		fs::rename(temp, file)
	};
	write().map_err(|e| format!("无法保存 {}: {e}", file.display()))
}

fn exists(file: &Path) -> Result<bool,String>
{
	file.try_exists().map_err(|e| format!("{}: {e}", file.display()))
}

// Keep the last two distinct, validated snapshots. Never treat a backup as an
// authorization to silently reopen a project that is no longer registered.
fn backup(dir: &Path, name: &str, bytes: &[u8]) -> Result<(),String>
{
	let copies = dir.join("backups");
	let current = copies.join(name);
	fs::create_dir_all(copies.join("previous")).map_err(|e| format!("{}: {e}", copies.display()))?;
	if exists(&current)?
	{
		let old = fs::read(&current).map_err(|e| format!("{}: {e}", current.display()))?;
		if old == bytes { return Ok(()); }
		replace(&copies.join("previous").join(name), &old)?;
	}
	replace(&current, bytes)
}

fn validate(registry: &Registry) -> Result<(),String>
{
	if registry.projects.iter().any(|p| !p.is_absolute())
	{
		return Err("项目目录必须为绝对路径".into());
	}
	if let Some(path) = &registry.last_project
	{
		if !registry.projects.contains(path) { return Err("上次项目不在登记列表中".into()); }
	}
	Ok(())
}

impl Workspace
{
	// The locator lives in the user's home, outside packaged Windows AppData.
	// Only the first run without a locator can import the old recent list.
	pub fn open(home: &Path, legacy: &Path) -> Result<Self,String>
	{
		let locator = home.join("location.txt");
		let configured = exists(&locator)?;
		let dir = if configured
		{
			let text = fs::read_to_string(&locator).map_err(|e| format!("{}: {e}", locator.display()))?;
			let path = PathBuf::from(text.trim_start_matches('\u{feff}').trim());
			if !path.is_absolute() { return Err(format!("{} 必须写入工作区绝对路径", locator.display())); }
			path
		}
		else { home.join("data") };
		let file = dir.join(MANIFEST);
		if !configured && !exists(&file)?
		{
			if exists(&dir.join("backups"))? { return Err(format!("请从备份恢复 {}",file.display())); }
			let list = legacy.join("projects.json");
			let mut registry = Registry::default();
			if exists(&list)? { registry.projects = read_json(&list)?; }
			validate(&registry)?;
			fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}",dir.display()))?;
			let notes = legacy.join(NOTES);
			if exists(&notes)? && !exists(&dir.join(NOTES))?
			{
				let raw = fs::read(&notes).map_err(|e| format!("{}: {e}",notes.display()))?;
				replace(&dir.join(NOTES), &raw)?;
			}
			replace(&file, &serde_json::to_vec_pretty(&registry).map_err(|e| e.to_string())?)?;
		}
		let registry: Registry = read_json(&file)?;
		validate(&registry).map_err(|e| format!("{}: {e}",file.display()))?;
		backup(&dir, MANIFEST, &serde_json::to_vec_pretty(&registry).map_err(|e| e.to_string())?)?;
		if !configured { replace(&locator,dir.to_string_lossy().as_bytes())?; }
		Ok(Self { dir, registry, inbox:home.join("project-inbox") })
	}

	pub fn contains(&self, path: &Path) -> bool
	{
		self.registry.projects.iter().any(|p| p == path)
	}

	fn save(&mut self, next: Registry) -> Result<(),String>
	{
		if next == self.registry { return Ok(()); }
		let file = self.dir.join(MANIFEST);
		if read_json::<Registry>(&file)? != self.registry
		{
			return Err("工作区已被其他程序更改, 请完全退出后重新打开".into());
		}
		let bytes = serde_json::to_vec_pretty(&next).map_err(|e| e.to_string())?;
		replace(&file, &bytes)?;
		self.registry = next;
		backup(&self.dir, MANIFEST, &bytes).map_err(|e| format!("工作区已保存, 备份失败: {e}"))
	}

	pub fn register(&mut self, path: PathBuf) -> Result<(),String>
	{
		if !path.is_absolute() || !path.is_dir() { return Err("目录已移动或不可访问".into()); }
		if self.contains(&path) { return Ok(()); }
		let mut next = self.registry.clone();
		next.projects.push(path);
		self.save(next)
	}

	pub fn remember(&mut self, project: Option<PathBuf>, preview: Option<bool>) -> Result<(),String>
	{
		let mut next = self.registry.clone();
		if let Some(path) = project
		{
			if !self.contains(&path) { return Err("请选择已登记项目".into()); }
			next.last_project = Some(path);
		}
		if preview.is_some() { next.statement_preview = preview; }
		self.save(next)
	}

	fn observations(&self) -> Result<Value,String>
	{
		let file = self.dir.join(NOTES);
		let mut result = json!({});
		if exists(&file)?
		{
			let notes: serde_json::Map<String,Value> = read_json(&file)?;
			backup(&self.dir, NOTES, &serde_json::to_vec_pretty(&notes).map_err(|e| e.to_string())?)?;
			for path in self.registry.projects.iter().filter_map(|p| p.to_str())
			{
				if let Some(note) = notes.get(path) { result[path] = note.clone(); }
			}
		}
		Ok(result)
	}

	fn pick_up_projects(&mut self) -> Result<(),String>
	{
		// Only an explicit local "init --workspace" may queue a directory.
		// The desktop stays the sole writer of the registry, preferences and backups.
		if !exists(&self.inbox)? { return Ok(()); }
		let mut next = self.registry.clone();
		let mut received = Vec::new();
		let mut skipped = 0;
		for item in fs::read_dir(&self.inbox).map_err(|e| e.to_string())?
		{
			let entry = item.map_err(|e| e.to_string())?;
			let file = entry.path();
			let id = file.file_stem().and_then(|s| s.to_str()).unwrap_or("");
			if file.extension().and_then(|s| s.to_str()) != Some("json") || id.len()!=32
				|| !id.bytes().all(|b| b.is_ascii_hexdigit())
				|| !entry.file_type().map_err(|e| e.to_string())?.is_file()
			{ continue; }
			let Ok(path) = read_json::<PathBuf>(&file) else { skipped += 1; continue; };
			if !path.is_absolute() || path.is_symlink() || !path.join(".git").is_dir()
				|| !path.join("research/modules.json").is_file()
			{
				skipped += 1;
				continue;
			}
			if !next.projects.contains(&path) { next.projects.push(path); }
			received.push(file);
		}
		self.save(next)?;
		for file in received { fs::remove_file(&file).map_err(|e| e.to_string())?; }
		if skipped>0 { return Err(format!("{skipped} 个待加入的项目无法读取，请核对目录或重新打开文件夹")); }
		Ok(())
	}

	pub fn catalog(&mut self, example: &Path) -> Value
	{
		let mut warnings = Vec::new();
		if let Err(reason) = self.pick_up_projects() { warnings.push(reason); }
		let mut result = json!({"roots": self.registry.projects, "example": example, "workspace": self.dir,
			"lastProject": self.registry.last_project, "preview": self.registry.statement_preview});
		match self.observations()
		{
			Ok(notes) => result["observations"] = notes,
			Err(error) => warnings.push(format!("无法载入研究记录: {error}"))
		}
		if !warnings.is_empty() { result["warning"] = json!(warnings.join(" · ")); }
		result
	}
}

#[cfg(test)]
mod tests;
