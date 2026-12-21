use super::*;

fn isolated(check: impl FnOnce(&Path,&Path))
{
	let temp = std::env::temp_dir().canonicalize().unwrap();
	let stamp = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
	let root = temp.join(format!("mathdesk-{}-{stamp}",std::process::id()));
	fs::create_dir(&root).unwrap();
	let legacy = root.join("AppData");
	fs::create_dir(&legacy).unwrap();
	check(&root.join("用户 配置"),&legacy);
	assert_eq!(root.canonicalize().unwrap().parent(),Some(temp.as_path()));
	fs::remove_dir_all(root).unwrap();
}

#[test]
fn migrate_once_then_use_the_same_registry_across_launchers()
{
	isolated(|home,legacy| {
		let first = legacy.join("离线项目");
		let other = legacy.join("未授权");
		fs::write(legacy.join("projects.json"),serde_json::to_vec(&[&first]).unwrap()).unwrap();
		fs::write(legacy.join(NOTES),json!({
			(first.to_str().unwrap()):{"alias":"A"}, (other.to_str().unwrap()):{"alias":"B"}
		}).to_string()).unwrap();
		let mut desk = Workspace::open(home,legacy).unwrap();
		assert!(!desk.contains(&other));
		assert!(desk.remember(Some(other.clone()),None).is_err());
		assert!(desk.contains(&first));
		let catalog = desk.catalog(legacy);
		assert_eq!(catalog["observations"].as_object().unwrap().len(),1);
		assert_eq!(catalog["observations"][first.to_str().unwrap()]["alias"],"A");
		assert!(desk.dir.join("backups").join(NOTES).is_file());
		desk.remember(Some(first.clone()),Some(false)).unwrap();
		let moved = legacy.join("独立 工作区");
		fs::rename(&desk.dir,&moved).unwrap();
		fs::write(home.join("location.txt"),moved.to_str().unwrap()).unwrap();
		let restarted = Workspace::open(home,&other).unwrap();
		assert_eq!(restarted.dir,moved);
		assert!(restarted.contains(&first));
		assert_eq!(restarted.registry.statement_preview,Some(false));
		assert_eq!(restarted.registry.last_project,Some(first));
	});
}

#[test]
fn registrations_survive_the_old_limit_and_backups_recover_the_last_change()
{
	isolated(|home,legacy| {
		let mut desk = Workspace::open(home,legacy).unwrap();
		for n in 0..26
		{
			let dir = legacy.join(n.to_string());
			fs::create_dir(&dir).unwrap();
			desk.register(dir).unwrap();
		}
		desk.register(legacy.join("0")).unwrap();
		assert_eq!(Workspace::open(home,legacy).unwrap().registry.projects.len(),26);
		let copy = desk.dir.join("backups");
		assert_eq!(read_json::<Registry>(&copy.join(MANIFEST)).unwrap().projects.len(),26);
		assert_eq!(read_json::<Registry>(&copy.join("previous").join(MANIFEST)).unwrap().projects.len(),25);
		let file = desk.dir.join(MANIFEST);
		fs::write(&file,b"{").unwrap();
		assert!(Workspace::open(home,legacy).is_err());
		assert!(desk.remember(None,Some(false)).is_err());
		assert_eq!(fs::read(&file).unwrap(),b"{");
		fs::copy(copy.join(MANIFEST),&file).unwrap();
		assert_eq!(Workspace::open(home,legacy).unwrap().registry.projects.len(),26);
	});
}

#[test]
fn never_replace_a_missing_workspace_or_import_bad_data()
{
	isolated(|home,legacy| {
		fs::write(legacy.join("projects.json"),b"bad").unwrap();
		assert!(Workspace::open(home,legacy).is_err());
		assert!(!home.join("location.txt").exists());
		fs::write(legacy.join("projects.json"),b"[]").unwrap();
		let mut desk = Workspace::open(home,legacy).unwrap();
		fs::write(desk.dir.join(NOTES),b"[").unwrap();
		assert!(desk.catalog(legacy)["warning"].is_string());
		let file = desk.dir.join(MANIFEST);
		fs::write(&file,json!({"projects":[legacy]}).to_string()).unwrap();
		assert!(desk.remember(None,Some(false)).is_err());
		assert_eq!(read_json::<Registry>(&file).unwrap().projects.len(),1);
		fs::remove_file(&file).unwrap();
		assert!(Workspace::open(home,legacy).is_err());
		assert!(!file.exists());
	});
}

#[test]
fn headless_handoff_registers_once_without_switching_the_reader()
{
	isolated(|home,legacy| {
		let old = legacy.join("Current project");
		let new = legacy.join("外部助手新项目");
		fs::create_dir(&old).unwrap();
		fs::create_dir_all(new.join(".git")).unwrap();
		fs::create_dir_all(new.join("research")).unwrap();
		fs::write(new.join("research/modules.json"),b"{}").unwrap();
		let mut desk = Workspace::open(home,legacy).unwrap();
		desk.register(old.clone()).unwrap();
		desk.remember(Some(old.clone()),Some(false)).unwrap();
		let inbox = home.join("project-inbox");
		fs::create_dir(&inbox).unwrap();
		let request = inbox.join("a".repeat(32)+".json");
		let not_a_request = inbox.join("other.json");
		fs::write(&request,serde_json::to_vec(&new).unwrap()).unwrap();
		fs::write(&not_a_request,b"{}").unwrap();
		let list = desk.catalog(legacy);
		assert_eq!(list["roots"],json!([old,new]));
		assert_eq!(list["lastProject"],json!(old));
		assert_eq!(list["preview"],false);
		assert!(not_a_request.exists() && !request.exists());
		fs::write(&request,serde_json::to_vec(&new).unwrap()).unwrap();
		assert_eq!(desk.catalog(legacy)["roots"],list["roots"]);
		fs::write(&request,br#""relative/project""#).unwrap();
		assert!(desk.catalog(legacy)["warning"].is_string());
		assert!(request.exists());
		assert_eq!(Workspace::open(home,legacy).unwrap().registry.projects,vec![old,new]);
	});
}
