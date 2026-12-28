//! Vòng đời của backend Python: bật, đọc cổng, theo dõi và tắt êm.

use serde::{Deserialize, Serialize};
use std::{
    io::{BufRead, BufReader},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{mpsc, Arc, Mutex},
    time::{Duration, Instant},
};
use tauri::{AppHandle, Manager};

#[derive(Clone, Serialize, Deserialize)]
pub struct Info {
    port: u16,
    token: String,
}

#[derive(Default)]
struct Inner {
    child: Option<Child>,
    info: Option<Info>,
}

#[derive(Clone, Default)]
pub struct Backend(Arc<Mutex<Inner>>);

/// Bản đóng gói dùng exe đi kèm; khi phát triển dùng môi trường Python trong repo.
fn command(app: &AppHandle) -> Result<Command, String> {
    let exe = if cfg!(windows) { "aivc-backend.exe" } else { "aivc-backend" };
    let resources = app.path().resource_dir().map_err(|e| e.to_string())?;
    let packed = resources.join("backend").join(exe);
    if packed.is_file() {
        let mut c = Command::new(&packed);
        c.env("AIVC_FFMPEG_DIR", resources.join("ffmpeg"));
        return Ok(c);
    }
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../backend");
    let python = root.join(if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" });
    if cfg!(debug_assertions) && python.is_file() {
        let mut c = Command::new(python);
        c.args(["-m", "aivc"]).current_dir(root);
        return Ok(c);
    }
    Err(format!("Thiếu tệp {}. Hãy cài lại ứng dụng.", packed.display()))
}

fn session_token() -> Result<String, String> {
    let mut b = [0u8; 32];
    getrandom::fill(&mut b).map_err(|e| e.to_string())?;
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

impl Backend {
    pub fn ensure(&self, app: &AppHandle) -> Result<Info, String> {
        let mut s = self.0.lock().map_err(|e| e.to_string())?;
        let alive = matches!(s.child.as_mut().map(|c| c.try_wait()), Some(Ok(None)));
        if let (true, Some(info)) = (alive, &s.info) {
            return Ok(info.clone());
        }
        s.info = None;
        if let Some(mut old) = s.child.take() {
            let _ = old.kill();
            let _ = old.wait();
        }

        let mut cmd = command(app)?;
        cmd.args(["serve", "--parent-pid", &std::process::id().to_string()])
            .env("AIVC_TOKEN", session_token()?)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        let mut child = cmd.spawn().map_err(|e| format!("Không chạy được bộ xử lý video: {e}"))?;
        let out = child.stdout.take().ok_or("Không đọc được bộ xử lý video.")?;
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if let Ok(info) = serde_json::from_str::<Info>(&line) {
                    let _ = tx.send(info);
                }
            }
        });

        // Lần mở đầu tiên có thể chậm vì phần mềm diệt virus quét tệp.
        let start = Instant::now();
        loop {
            if let Ok(info) = rx.recv_timeout(Duration::from_millis(200)) {
                s.child = Some(child);
                s.info = Some(info.clone());
                return Ok(info);
            }
            if let Ok(Some(status)) = child.try_wait() {
                return Err(format!("Bộ xử lý video dừng ngay khi mở ({status}). Phần mềm diệt virus có thể đã chặn tệp aivc-backend."));
            }
            if start.elapsed() > Duration::from_secs(90) {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Bộ xử lý video khởi động quá lâu.".into());
            }
        }
    }

    /// Backend tự theo dõi tiến trình cha nên sẽ lưu trạng thái rồi tắt trong khoảng 2 giây;
    /// ở đây chỉ bỏ tham chiếu để không cắt ngang lúc nó đang ghi dữ liệu.
    pub fn stop(&self) {
        if let Ok(mut s) = self.0.lock() {
            s.child = None;
            s.info = None;
        }
    }
}
