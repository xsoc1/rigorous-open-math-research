//! Keep file-picker grants and confirmation state in the native process.
use super::Desk;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

#[derive(Clone)]
pub(crate) struct Preview
{
	root: PathBuf,
	body: Value,
	config: Value,
	source: Value,
	token: String,
}

impl Preview
{
	fn matches(&self, root: &Path, request: &Value) -> bool
	{
		self.root == root && self.body == request["flow"] && self.config == request["config"]
			&& request["confirm"].as_str() == Some(&self.token)
	}
}

pub(crate) fn observe(desk: &Desk, root: PathBuf, request: &Value, response: &Value)
{
	if response["status"] == "preview"
	{
		if let Some(token) = response["token"].as_str()
		{
			let preview = Preview { root, token: token.into(), body: request["flow"].clone(),
				config: request["config"].clone(), source: request["source"].clone() };
			*desk.flow.lock().unwrap() = Some(preview);
		}
	}
}

// No path from a request body or a returned file is itself a native grant.
pub(crate) async fn select(desk: &Desk, root: &Path, request: &mut Value) -> Result<bool,String>
{
	let action = request["flow"]["operation"].as_str().unwrap_or("").to_owned();
	request["source"] = Value::Null;
	if !request["confirm"].is_null()
	{
		let preview = desk.flow.lock().unwrap().clone().filter(|p|p.matches(root,request))
			.ok_or("接入范围或预览已变化，请重新核对")?;
		request["source"] = preview.source;
		if action == "stage"
		{
			let item = rfd::AsyncFileDialog::new().set_title("选择新分支目录的存放位置 · 位于研究项目之外").pick_folder().await;
			let Some(parent) = item else { return Ok(false); };
			request["output"] = json!(parent.path().join(format!("MathDesk-{}",preview.token.chars().take(12).collect::<String>())));
		}
		return Ok(true);
	}
	if matches!(action.as_str(),"assets"|"borrow"|"pins")
	{
		if let Some(value) = request["peer"].as_str()
		{
			let peer = PathBuf::from(value);
			if !desk.workspace.lock().unwrap().contains(&peer) { return Err("请选择工作区中的来源项目".into()); }
			request["source"] = json!(peer);
		}
	}
	else if action == "register" || action == "trace" || (action == "receive" && request["flow"]["link"].is_null())
	{
		let (title,ext) = match action.as_str() {
			"register" => ("选择独审封装中的 registration.json","json"),
			"trace" => ("选择 Lean 核验记录 run-manifest.json","json"),
			_ => ("选择协作者返回的成果包","zip"),
		};
		let item = rfd::AsyncFileDialog::new().set_title(title).add_filter(ext,&[ext]).pick_file().await;
		let Some(file) = item else { return Ok(false); };
		request["source"] = json!(file.path());
	}
	else if action == "pack" || action == "sources"
	{
		let (title,name) = if action == "pack" {
			("保存成果包 · 请选择项目外的新文件","result.mathdesk.zip")
		} else {
			("导出已核对的 Lean 源码 · 请选择项目外的新目录名","MathDesk-Sources")
		};
		let mut picker = rfd::AsyncFileDialog::new().set_title(title).set_file_name(name);
		if action == "pack" { picker = picker.add_filter("ZIP",&["zip"]); }
		let Some(file) = picker.save_file().await else { return Ok(false); };
		request["output"] = json!(file.path());
	}
	Ok(true)
}

#[cfg(test)]
mod tests
{
	use super::*;
	#[test]
	fn preview_cannot_cross_projects_or_accounts()
	{
		let mut req = json!({"flow":{"operation":"receive"},"config":{"account":"first"},"confirm":"token"});
		let item = Preview {root:"project".into(),body:req["flow"].clone(),config:req["config"].clone(),
			source:json!("selected.zip"),token:"token".into()};
		assert!(item.matches(Path::new("project"),&req));
		assert!(!item.matches(Path::new("another"),&req));
		req["config"]["account"] = json!("other");
		assert!(!item.matches(Path::new("project"),&req));
		req["config"]["account"] = json!("first");
		req["flow"]["operation"] = json!("publish");
		assert!(!item.matches(Path::new("project"),&req));
	}
}
