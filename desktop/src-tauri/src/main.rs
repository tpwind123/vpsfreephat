#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;

use backend::{Backend, Info};
use tauri::{Manager, State};

/// Giao diện gọi khi mở và mỗi khi mất kết nối: trả cổng + mã phiên, tự bật lại backend nếu đã chết.
#[tauri::command]
async fn backend_info(app: tauri::AppHandle, state: State<'_, Backend>) -> Result<Info, String> {
    let backend = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || backend.ensure(&app))
        .await
        .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Backend::default())
        .invoke_handler(tauri::generate_handler![backend_info])
        .build(tauri::generate_context!())
        .expect("không khởi động được ứng dụng")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                app.state::<Backend>().stop();
            }
        });
}
