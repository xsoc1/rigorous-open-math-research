#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod workspace;
mod update;
mod flow;
mod storage;
use workspace::Workspace;
use std::{io::Write, path::PathBuf, process::{Command, Stdio}, sync::Mutex};
use serde_json::{json, Value};
use tauri::{
	AppHandle, Emitter, Manager, State, WindowEvent,
	menu::{Menu, MenuItem, PredefinedMenuItem},
	tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
};
#[cfg(windows)]
use std::os::windows::process::CommandExt;

struct Desk
{
	base: PathBuf,
	data: PathBuf,
	workspace: Mutex<Workspace>,
	launch: Option<PathBuf>,
	pending: Mutex<Option<PathBuf>>,
	update: Mutex<update::Update>,
	flow: Mutex<Option<flow::Preview>>,
	storage: Mutex<storage::Storage>,
}

fn register(desk: &Desk, path: PathBuf) -> Result<String,String>
{
	desk.workspace.lock().unwrap().register(path.clone())?;
	Ok(path.to_string_lossy().into())
}

#[tauri::command]
fn catalog(desk: State<Desk>) -> Value
{
	let mut list = desk.workspace.lock().unwrap().catalog(&desk.base.join("example"));
	desk.update.lock().unwrap().acknowledge();
	list["launch"] = json!(desk.launch);
	list
}

#[tauri::command]
fn remember(desk: State<Desk>, project: Option<PathBuf>, preview: Option<bool>) -> Result<(),String>
{
	desk.workspace.lock().unwrap().remember(project,preview)
}

#[tauri::command]
fn quit_mathdesk(app: AppHandle)
{
	app.exit(0);
}

#[tauri::command]
async fn choose(desk: State<'_,Desk>, create: bool) -> Result<Option<String>,String>
{
	let title = if create { "选择一个空文件夹, 也可在此新建" } else { "打开研究项目" };
	let picked = rfd::AsyncFileDialog::new().set_title(title).pick_folder().await;
	match picked
	{
		Some(item) if create => {
			let folder = item.path().to_path_buf();
			*desk.pending.lock().unwrap() = Some(folder.clone());
			Ok(Some(folder.to_string_lossy().into()))
		}
		Some(item) => register(&desk, item.path().into()).map(Some),
		None => Ok(None)
	}
}

fn execute(base: PathBuf, data: PathBuf, request: Value) -> Result<Value,String>
{
	let mut cmd = Command::new(base.join("runtime/python.exe"));
	cmd.env_remove("MATHDESK_ENTRY").env_remove("MATHDESK_RESTART");
	cmd.current_dir(&base).args(["-I","-B","-X","utf8"]).arg(base.join("core/desk.py"));
	#[cfg(windows)]
	cmd.creation_flags(0x08000000);
	let mut child = cmd.arg(data).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
		.spawn().map_err(|e| format!("无法启动本地研究核心: {e}"))?;
	child.stdin.take().unwrap().write_all(request.to_string().as_bytes()).map_err(|e| e.to_string())?;
	let output = child.wait_with_output().map_err(|e| e.to_string())?;
	if !output.status.success()
	{
		return Err(String::from_utf8_lossy(&output.stderr).chars().take(900).collect());
	}
	let res:Value = serde_json::from_slice(&output.stdout).map_err(|e| e.to_string())?;
	if let Some(error) = res["error"].as_str() { return Err(error.to_owned()); }
	Ok(res)
}

#[tauri::command]
async fn desk_call(desk: State<'_,Desk>, mut request: Value) -> Result<Value,String>
{
	let root = PathBuf::from(request["root"].as_str().ok_or("未选择项目")?);
	let base = desk.base.clone();
	let data = desk.data.clone();
	let create = request["op"] == "init";
	if create
	{
		if desk.pending.lock().unwrap().as_ref() != Some(&root)
		{
			return Err("请选择新项目目录".into());
		}
	}
	else if root != base.join("example") && !desk.workspace.lock().unwrap().contains(&root)
	{
		return Err("请从系统文件对话框选择此项目".into());
	}
	request["output"] = Value::Null;
	request["frozen"] = Value::Null;
	if request["op"] == "storage"
	{
		if !storage::select(&desk.storage,&root,&mut request).await? { return Ok(Value::Null); }
		let grant = request.clone();
		let result = tauri::async_runtime::spawn_blocking(move || execute(base,data,request))
			.await.map_err(|e|e.to_string())??;
		storage::observe(&desk.storage,root,&grant,&result);
		return Ok(result);
	}
	if request["op"] == "flow"
	{
		if !flow::select(&desk,&root,&mut request).await? { return Ok(Value::Null); }
		let grant = request.clone();
		let result = tauri::async_runtime::spawn_blocking(move || execute(base,data,request))
			.await.map_err(|e|e.to_string())??;
		flow::observe(&desk,root,&grant,&result);
		return Ok(result);
	}
	if request["op"] == "review-frozen-open"
	{
		let picked = rfd::AsyncFileDialog::new().set_title("选择独审任务 · packet.json")
			.add_filter("JSON", &["json"]).pick_file().await;
		let Some(file) = picked else { return Ok(Value::Null); };
		request["frozen"] = json!(file.path());
	}
	else if request["op"] == "review-export" || request["op"] == "review-frozen-export" || request["op"] == "review-natural"
	{
		let (name, ext) = if request["op"] != "review-natural" { ("review.zip", "zip") } else { ("natural-review.json", "json") };
		let picked = rfd::AsyncFileDialog::new().set_title("另存审阅资料 · 选择新文件")
			.set_file_name(name).add_filter(ext, &[ext]).save_file().await;
		let Some(file) = picked else { return Ok(Value::Null); };
		request["output"] = json!(file.path());
	}
	else if request["op"] == "export"
	{
		let picked = rfd::AsyncFileDialog::new().set_title("导出研究稿 · 选择新文件")
			.set_file_name("research-draft.zip").add_filter("ZIP", &["zip"]).save_file().await;
		let Some(file) = picked else { return Ok(Value::Null); };
		request["output"] = json!(file.path());
	}
	let checking = request["op"] == "app-update";
	let toolkit = request["op"] == "toolkit";
	let mut result = tauri::async_runtime::spawn_blocking(move || execute(base, data, request))
		.await.map_err(|e| e.to_string())??;
	if checking { desk.update.lock().unwrap().observe(&desk.base,&mut result); }
	if toolkit
	{
		// Copy the portable entry, not a version-specific extraction path.
		if let Some(entry) = std::env::var_os("MATHDESK_ENTRY").map(PathBuf::from)
			.filter(|p| p.is_absolute() && p.is_file())
		{
			result["launcher"] = json!(entry);
		}
	}
	if create
	{
		*desk.pending.lock().unwrap() = None;
		register(&desk,root)?;
	}
	Ok(result)
}

fn show_main(app: &AppHandle)
{
	if let Some(window) = app.get_webview_window("main")
	{
		let _ = window.show();
		if window.is_minimized().unwrap_or(false) { let _ = window.unminimize(); }
		let _ = window.set_focus();
	}
}

fn install_tray(app: &tauri::App) -> tauri::Result<()>
{
	let Some(icon) = app.default_window_icon() else { return Ok(()) };
	let open = MenuItem::with_id(app, "show", "打开 MathDesk", true, None::<&str>)?;
	let separator = PredefinedMenuItem::separator(app)?;
	let quit = MenuItem::with_id(app, "quit", "退出 MathDesk", true, None::<&str>)?;
	let menu = Menu::with_items(app, &[&open, &separator, &quit])?;
	TrayIconBuilder::with_id("mathdesk")
		.icon(icon.clone())
		.tooltip("MathDesk · 单击打开，右键退出")
		.menu(&menu)
		.show_menu_on_left_click(false)
		.on_menu_event(|app, event| match event.id.as_ref() {
			"show" => show_main(app),
			"quit" => app.exit(0),
			_ => {}
		})
		.on_tray_icon_event(|tray, event| {
			if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event
			{
				show_main(tray.app_handle());
			}
		})
		.build(app)?;

	// Only intercept close when a tray icon exists and the window can actually hide.
	if let Some(window) = app.get_webview_window("main")
	{
		let main = window.clone();
		window.on_window_event(move |event| {
			if let WindowEvent::CloseRequested { api, .. } = event
			{
				if main.hide().is_ok() { api.prevent_close(); }
			}
		});
	}
	Ok(())
}

fn launch_folder(arg: Option<impl Into<PathBuf>>) -> Option<PathBuf>
{
	arg.map(Into::into).filter(|path| path.is_absolute() && path.is_dir())
}

fn main()
{
	tauri::Builder::default()
		.plugin(tauri_plugin_single_instance::init(|app, args, _| {
			show_main(app);
			if let (Some(desk), Some(path)) = (app.try_state::<Desk>(), launch_folder(args.into_iter().nth(1)))
			{
				let result = register(&desk, path);
				let _ = app.emit_to("main", "project-requested", result);
			}
		}))
		.setup(|app| {
			let base = std::env::current_exe()?.parent().unwrap().to_owned();
			let mut home = app.path().home_dir()?.join(".mathdesk");
			let id = &app.config().identifier;
			if id != "org.xsoc1.mathdesk" { home.push(id); }
			let mut workspace = match Workspace::open(&home, &app.path().app_local_data_dir()?)
			{
				Ok(value) => value,
				Err(error) => {
					rfd::MessageDialog::new().set_title("无法打开 MathDesk 工作区")
						.set_level(rfd::MessageLevel::Error)
						.set_description(format!("{error}\n请检查工作区位置、磁盘和权限。若清单损坏，请从 backups 恢复后再打开。\n位置文件: {}",home.join("location.txt").display())).show();
					app.handle().exit(1);
					return Ok(());
				}
			};
			let launch = launch_folder(std::env::args_os().nth(1));
			if let Some(path) = &launch { workspace.register(path.clone())?; }
			app.manage(Desk {base, data:workspace.dir.clone(), workspace:Mutex::new(workspace),
				launch, pending:Mutex::new(None), flow:Mutex::new(None), storage:Mutex::default(), update:Mutex::new(update::Update::new())});
			if let Err(error) = install_tray(app)
			{
				eprintln!("无法创建托盘图标, 关闭窗口将退出 MathDesk: {error}");
			}
			Ok(())
		})
		.invoke_handler(tauri::generate_handler![catalog, choose, desk_call, remember, quit_mathdesk, update::install_update])
		.run(tauri::generate_context!()).expect("MathDesk could not start");
}

#[cfg(test)]
#[test]
#[ignore = "requires a packaged Windows build; set MATHDESK_TEST_PACKAGE from --plugin-root"]
fn bundled_reader()
{
	let base = PathBuf::from(std::env::var_os("MATHDESK_TEST_PACKAGE").unwrap());
	let root = base.join("example");
	let call = |op| execute(base.clone(), std::env::temp_dir(), json!({"op": op, "root": root})).unwrap();
	let kit = call("toolkit");
	assert_eq!(kit["version"], env!("CARGO_PKG_VERSION"));
	assert!(std::path::Path::new(kit["agent"].as_str().unwrap()).is_file());
	assert!(std::path::Path::new(kit["cli"].as_str().unwrap()).is_file());
	let plugins = kit["skills"].as_array().unwrap();
	assert_eq!(plugins.len(), 4);
	for skill in plugins { assert!(std::path::Path::new(skill["file"].as_str().unwrap()).is_file()); }
	let guide = call("standards");
	let path = base.join("plugins/math-research-workflow/skills/math-research-workflow/references/research-standards.md");
	assert_eq!(guide["text"], std::fs::read_to_string(path).unwrap());
	let data = call("snapshot");
	assert!(data["research"].get("inbox").is_none());
}
