//! Speaks the jobtracker newline-delimited JSON protocol.
//!
//! The desktop shell keeps one Python process alive for the session so opening
//! the list does not pay a process start on every click.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{json, Value};

pub struct TrackerClient {
    stdin: Mutex<ChildStdin>,
    pending: Arc<Mutex<HashMap<u64, Sender<Value>>>>,
    next_id: AtomicU64,
    child: Mutex<Child>,
}

impl TrackerClient {
    pub fn spawn(database: &Path, sample_csv: Option<&Path>) -> Result<Self, String> {
        let mut command = python_command();
        command.arg("-m").arg("jobtracker").arg("--db").arg(database);
        if let Some(sample) = sample_csv {
            command.arg("--sample").arg(sample);
        }
        command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = command.spawn().map_err(|error| {
            format!(
                "Could not start the Python core ({error}). Install it with `uv sync` inside core/."
            )
        })?;
        let stdin = child.stdin.take().ok_or("Python core stdin is missing.")?;
        let stdout = child.stdout.take().ok_or("Python core stdout is missing.")?;
        let stderr = child.stderr.take().ok_or("Python core stderr is missing.")?;

        let pending = Arc::new(Mutex::new(HashMap::<u64, Sender<Value>>::new()));
        let pending_reader = Arc::clone(&pending);
        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines() {
                let Ok(line) = line else { break };
                if line.trim().is_empty() {
                    continue;
                }
                let Ok(value) = serde_json::from_str::<Value>(&line) else {
                    continue;
                };
                if let Some(id) = value.get("id").and_then(Value::as_u64) {
                    if let Ok(mut waiting) = pending_reader.lock() {
                        if let Some(sender) = waiting.remove(&id) {
                            let _ = sender.send(value);
                        }
                    }
                }
            }
            if let Ok(mut waiting) = pending_reader.lock() {
                for (_, sender) in waiting.drain() {
                    let _ = sender.send(json!({
                        "ok": false,
                        "error": {"code": "internal", "message": "Python core stopped."}
                    }));
                }
            }
        });
        std::thread::spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines().map_while(Result::ok) {
                eprintln!("jobtracker: {line}");
            }
        });

        let client = Self {
            stdin: Mutex::new(stdin),
            pending,
            next_id: AtomicU64::new(1),
            child: Mutex::new(child),
        };
        client.call("ping", json!({}))?;
        Ok(client)
    }

    pub fn call(&self, method: &str, params: Value) -> Result<Value, String> {
        let id = self.next_id.fetch_add(1, Ordering::Relaxed);
        let (sender, receiver): (Sender<Value>, Receiver<Value>) = mpsc::channel();
        self.pending
            .lock()
            .map_err(|_| "Tracker client lock failed.")?
            .insert(id, sender);

        let mut line = request_line(id, method, &params);
        line.push('\n');
        if let Err(error) = write_line(&self.stdin, &line) {
            let _ = self.pending.lock().map(|mut waiting| waiting.remove(&id));
            return Err(error);
        }

        let response = match receiver.recv_timeout(Duration::from_secs(30)) {
            Ok(value) => value,
            Err(_) => {
                let _ = self.pending.lock().map(|mut waiting| waiting.remove(&id));
                return Err(format!("Python core timed out during {method}."));
            }
        };

        if response.get("ok").and_then(Value::as_bool) == Some(true) {
            Ok(response.get("result").cloned().unwrap_or(Value::Null))
        } else {
            let message = response
                .pointer("/error/message")
                .and_then(Value::as_str)
                .unwrap_or("Request failed.");
            Err(message.to_string())
        }
    }
}

impl Drop for TrackerClient {
    fn drop(&mut self) {
        if let Ok(mut child) = self.child.lock() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

pub fn request_line(id: u64, method: &str, params: &Value) -> String {
    json!({
        "id": id,
        "method": method,
        "params": params,
    })
    .to_string()
}

pub fn sample_csv_path() -> Option<PathBuf> {
    let path = repo_path("../../application.csv");
    path.is_file().then_some(path)
}

fn write_line(stdin: &Mutex<ChildStdin>, line: &str) -> Result<(), String> {
    let mut stdin = stdin.lock().map_err(|_| "Tracker client lock failed.")?;
    stdin
        .write_all(line.as_bytes())
        .map_err(|_| "Python core stopped.".to_string())?;
    stdin
        .flush()
        .map_err(|_| "Python core stopped.".to_string())?;
    Ok(())
}

fn python_command() -> Command {
    let source = repo_path("../../core/src");
    let mut command = if let Ok(binary) = std::env::var("JOBTRACKER_PYTHON") {
        Command::new(binary)
    } else {
        let venv = repo_path("../../core/.venv/bin/python");
        if venv.is_file() {
            Command::new(venv)
        } else {
            Command::new("python3")
        }
    };
    command.env("PYTHONPATH", source);
    command
}

fn repo_path(relative: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(relative)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn request_line_is_one_json_object() {
        let line = request_line(4, "ping", &json!({}));
        assert!(!line.contains('\n'));
        let value: Value = serde_json::from_str(&line).unwrap();
        assert_eq!(value["id"], 4);
        assert_eq!(value["method"], "ping");
        assert_eq!(value["params"], json!({}));
    }

    #[test]
    fn python_core_imports_and_rejects_a_blank_position() {
        let directory = std::env::temp_dir().join(format!(
            "jobtracker-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&directory).unwrap();
        let database = directory.join("applications.db");
        let client = TrackerClient::spawn(&database, None).expect("start python core");

        let csv = format!(
            "\
company,recruiter,position,application_date,invitation_date,rejected_date,job_type,salary,platform,notes,chances
Google,,Data Engineer,{today},,,None,None,Google,,Low
",
            today = iso_today(),
        );
        let imported = client
            .call("import_csv", json!({ "csv_text": csv }))
            .expect("import");
        assert_eq!(imported["imported"], 1);

        let listed = client
            .call("list_applications", json!({}))
            .expect("list");
        assert_eq!(listed["total"], 1);
        assert_eq!(listed["applications"][0]["company_name"], "Google");
        assert_eq!(listed["applications"][0]["status"], "application_submitted");

        let error = client
            .call("save_application", json!({ "title": "  " }))
            .expect_err("blank title");
        assert!(error.contains("Position"), "{error}");

        drop(client);
        std::fs::remove_dir_all(&directory).unwrap();
    }

    /// UTC calendar day. An old fixed date would be hidden by the three-week list rule.
    fn iso_today() -> String {
        let days = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs()
            / 86_400;
        let z = days as i64 + 719_468;
        let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
        let doe = (z - era * 146_097) as u64;
        let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
        let year = yoe as i64 + era * 400;
        let day_of_year = doe - (365 * yoe + yoe / 4 - yoe / 100);
        let month_part = (5 * day_of_year + 2) / 153;
        let day = day_of_year - (153 * month_part + 2) / 5 + 1;
        let month = if month_part < 10 { month_part + 3 } else { month_part - 9 };
        let year = if month <= 2 { year + 1 } else { year };
        format!("{year:04}-{month:02}-{day:02}")
    }
}
