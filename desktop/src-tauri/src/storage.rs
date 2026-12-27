//! Only native folder selection grants access to a legacy folder. Pin each preview.
use serde_json::{json, Value};
use std::{path::{Path, PathBuf}, sync::Mutex};

#[derive(Default)]
pub struct Storage
{
	folder: Option<(PathBuf,PathBuf)>,
	preview: Option<(PathBuf,Value,Value,String)>,
}

impl Storage
{
	fn authorize(&mut self, root:&Path, request:&mut Value) -> Result<(),String>
	{
		request["source"] = Value::Null;
		let body = &request["storage"];
		let op = body["operation"].as_str().ok_or("请选择存储操作")?;
		let scope = body["scope"].as_str().ok_or("请先选择存储范围")?;
		let source = match scope {
			"workspace" => Value::Null,
			"folder" if matches!(op,"scan"|"tidy") => {
				let (_, path) = self.folder.as_ref().filter(|(project,_)|project==root)
					.ok_or("请从系统对话框选择旧目录")?;
				json!(path)
			},
			_ => return Err("存储范围无效".into()),
		};
		let preview = self.preview.take();
		if !request["confirm"].is_null()
		{
			preview.filter(|(project,subject,path,token)| project==root && subject==body &&
				path==&source && request["confirm"].as_str()==Some(token.as_str()))
				.ok_or("范围或预览已变化，请重新确认")?;
		}
		request["source"] = source;
		Ok(())
	}
}

pub async fn select(storage:&Mutex<Storage>, root:&Path, request:&mut Value) -> Result<bool,String>
{
	if request["storage"]["operation"]=="scan" && request["storage"]["scope"]=="pick"
	{
		let item = rfd::AsyncFileDialog::new().set_title("选择要分析的本地目录 · 不会登记为研究项目").pick_folder().await;
		let Some(folder) = item else { return Ok(false); };
		storage.lock().unwrap().folder = Some((root.to_owned(),folder.path().to_owned()));
		request["storage"]["scope"] = json!("folder");
	}
	storage.lock().unwrap().authorize(root,request)?;
	Ok(true)
}

pub fn observe(storage:&Mutex<Storage>, root:PathBuf, request:&Value, result:&Value)
{
	if result["status"]=="preview"
	{
		if let Some(token) = result["token"].as_str()
		{
			storage.lock().unwrap().preview = Some((root, request["storage"].clone(),
				request["source"].clone(), token.to_string()));
		}
	}
}

#[cfg(test)]
mod tests
{
	use super::*;

	#[test]
	fn only_the_same_native_selection_can_be_confirmed()
	{
		let root = Path::new("one");
		let mut state = Storage::default();
		let mut req = json!({"storage":{"operation":"tidy","scope":"folder","ids":["x"]},"source":"forged"});
		assert!(state.authorize(root,&mut req).is_err());
		state.folder = Some((root.into(),"chosen".into()));
		state.authorize(root,&mut req).unwrap();
		assert_eq!(req["source"],"chosen");
		let storage = Mutex::new(state);
		observe(&storage, root.into(),&req,&json!({"status":"preview","token":"stamp"}));
		req["confirm"] = json!("stamp");
		let mut changed = req.clone();
		changed["storage"]["ids"] = json!(["another"]);
		assert!(storage.lock().unwrap().authorize(root,&mut changed).is_err());
		observe(&storage,root.into(),&req,&json!({"status":"preview","token":"stamp"}));
		storage.lock().unwrap().authorize(root,&mut req).unwrap();
		assert!(storage.lock().unwrap().authorize(root,&mut req).is_err());
	}
}
