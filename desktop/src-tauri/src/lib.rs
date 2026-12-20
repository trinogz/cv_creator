use job_tracker_bridge::{sample_csv_path, TrackerClient};
use serde_json::Value;
use tauri::Manager;

#[tauri::command]
fn rpc(
    client: tauri::State<'_, TrackerClient>,
    method: String,
    params: Option<Value>,
) -> Result<Value, String> {
    client.call(&method, params.unwrap_or_else(|| serde_json::json!({})))
}

fn start_core(app: &tauri::App) -> Result<TrackerClient, Box<dyn std::error::Error>> {
    let directory = app.path().app_data_dir()?;
    std::fs::create_dir_all(&directory)?;
    let database = directory.join("applications.db");
    let sample = sample_csv_path();
    Ok(TrackerClient::spawn(&database, sample.as_deref())?)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let client = start_core(app)?;
            app.manage(client);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![rpc])
        .run(tauri::generate_context!())
        .expect("error while running Job Applications");
}
