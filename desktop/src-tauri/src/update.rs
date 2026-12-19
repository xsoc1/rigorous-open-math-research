use super::{execute, Desk};
use serde::Deserialize;
use serde_json::{json, Value};
use std::{
	io::{BufRead, BufReader, Write},
	path::{Path, PathBuf},
	process::{Command, Stdio},
};
use tauri::{ipc::Channel, AppHandle, State};
#[cfg(windows)]
use std::os::windows::process::CommandExt;

const CURRENT: &str = env!("CARGO_PKG_VERSION");
const HELPER: &str = "MathDesk.Update.exe";
const CHANGED: &str = "发布版本或安装包已变化，请重新检查后再确认。";

#[derive(Deserialize,PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Pin
{
	version: String,
	release: u64,
	asset: u64,
	published: String,
	size: u64,
	digest: String,
}

#[derive(Default)]
pub struct Update
{
	preview: Option<Pin>,
	installing: bool,
	restart: Option<String>,
}

impl Update
{
	pub fn new() -> Self
	{
		Self { restart: std::env::var("MATHDESK_RESTART").ok(), ..Self::default() }
	}

	pub fn acknowledge(&mut self)
	{
		// catalog is called by the loaded UI, after workspace and single-instance setup.
		if let Some(token) = self.restart.take()
		{
			if token.len()==32 && token.bytes().all(|b| b.is_ascii_hexdigit())
			{
				let name = format!(r"\\.\pipe\MathDesk-{token}-{CURRENT}");
				let _ = std::fs::OpenOptions::new().write(true).open(name);
			}
		}
	}

	pub fn observe(&mut self, base: &Path, release: &mut Value)
	{
		let portable = std::env::var_os("MATHDESK_ENTRY").is_some() && base.join(HELPER).is_file();
		release["portable"] = json!(portable);
		self.preview = if portable { serde_json::from_value(release["pin"].clone()).ok() } else { None };
	}

	fn begin(&mut self, confirmed: &Pin) -> Result<(),String>
	{
		if self.installing { return Err("更新正在进行，请稍候。".into()); }
		if self.preview.as_ref()!=Some(confirmed) { return Err(CHANGED.into()); }
		self.installing = true;
		Ok(())
	}
}

fn recheck(confirmed: Pin, latest: &Value) -> Result<Pin,String>
{
	let pin:Pin = serde_json::from_value(latest["pin"].clone()).map_err(|_| CHANGED)?;
	if pin!=confirmed { return Err(CHANGED.into()); }
	Ok(pin)
}

fn install(base: PathBuf, data: PathBuf, confirmed: Pin, progress: Channel<Value>) -> Result<(),String>
{
	// Only public metadata crosses the preview boundary. Re-resolve every field;
	// no executable, download address, target path or host PID comes from the page.
	let latest = execute(base.clone(),data,json!({"op":"app-update","confirm":true}))?;
	let pin = recheck(confirmed,&latest)?;

	let mut cmd = Command::new(base.join(HELPER));
	cmd.current_dir(&base).arg(std::process::id().to_string()).arg(CURRENT)
		.arg(&pin.version).arg(pin.size.to_string()).arg(&pin.digest)
		.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
	#[cfg(windows)]
	cmd.creation_flags(0x08000000);
	let mut helper = cmd.spawn().map_err(|e| format!("无法启动更新程序，请改用手动下载。{e}"))?;
	let output = BufReader::new(helper.stdout.take().unwrap());
	for line in output.lines()
	{
		let line = line.map_err(|e| format!("更新通信中断：{e}"))?;
		if let Some(error) = line.strip_prefix("error:") { return Err(error.into()); }
		if line=="ready"
		{
			let _ = progress.send(json!({"stage":"restart"}));
			helper.stdin.take().unwrap().write_all(b"exit\n").map_err(|_| "未能确认退出，请重试。")?;
			// The helper owns the backup and waits on this exact process handle.
			return Ok(());
		}
		if line=="verify" { let _ = progress.send(json!({"stage":"verify"})); }
		else if let Ok(n) = line.parse::<u64>()
		{
			let _ = progress.send(json!({"stage":"download","bytes":n}));
		}
	}
	Err("更新程序意外退出，请检查程序目录或手动下载。".into())
}

#[tauri::command]
pub async fn install_update(app: AppHandle, desk: State<'_,Desk>, confirmed: Pin, progress: Channel<Value>) -> Result<(),String>
{
	desk.update.lock().unwrap().begin(&confirmed)?;
	let base = desk.base.clone();
	let data = desk.data.clone();
	let result = tauri::async_runtime::spawn_blocking(move || install(base,data,confirmed,progress))
		.await.map_err(|e| e.to_string()).and_then(|r| r);
	if result.is_ok() { app.exit(0); }
	else { desk.update.lock().unwrap().installing = false; }
	result
}

#[cfg(test)]
mod tests
{
	use super::*;

	fn pin() -> Value
	{
		json!({"version":"0.10.0","release":10,"asset":20,"size":80,
			"published":"2026-12-19T00:00:00Z","digest":format!("sha256:{}", "a".repeat(64))})
	}

	#[test]
	fn requires_the_preview_and_only_one_install()
	{
		let mut state = Update::default();
		let confirmed = serde_json::from_value(pin()).unwrap();
		assert!(state.begin(&confirmed).is_err());
		state.preview = Some(serde_json::from_value(pin()).unwrap());
		let mut changed = pin();
		changed["asset"] = json!(21);
		assert!(state.begin(&serde_json::from_value(changed).unwrap()).is_err());
		assert!(state.begin(&confirmed).is_ok());
		assert!(state.begin(&confirmed).is_err());
	}

	#[test]
	fn no_web_paths_and_no_changed_asset_after_preview()
	{
		let confirmed = || serde_json::from_value(pin()).unwrap();
		for field in ["path","entry","command","url","download"]
		{
			let mut injected = pin();
			injected[field] = json!("untrusted");
			assert!(serde_json::from_value::<Pin>(injected).is_err());
		}
		let latest = json!({"pin":pin()});
		assert!(recheck(confirmed(),&latest).is_ok());
		for (field,value) in [("version",json!("0.10.1")),("release",json!(11)),("asset",json!(21)),
			("size",json!(81)),("digest",json!("changed")),("published",json!("later"))]
		{
			let mut changed = latest.clone();
			changed["pin"][field] = value;
			assert!(recheck(confirmed(),&changed).is_err());
		}
		assert!(recheck(confirmed(),&json!({"pin":null})).is_err());
	}
}
