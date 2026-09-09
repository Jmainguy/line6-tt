use std::{
    env,
    fs::{self, OpenOptions},
    io::Write,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, bail, ensure};
use serde::{Deserialize, Serialize};
use serde_json::Value;

const NODE_NAME: &str = "amplifi_tt_playback_capture";
const NODE_DESCRIPTION: &str = "AMPLIFi TT USB Playback Monitor";
const RECORD_NAME: &str = "line6-tt-playback-loopback.json";

#[derive(Debug, Deserialize, Serialize)]
struct ProcessRecord {
    version: u32,
    pid: u32,
    start_ticks: u64,
    sink: String,
    argv: Vec<String>,
}

fn runtime_record_path() -> Result<PathBuf> {
    let directory = env::var_os("XDG_RUNTIME_DIR").context("XDG_RUNTIME_DIR is not set")?;
    let directory = PathBuf::from(directory);
    ensure!(directory.is_dir(), "XDG_RUNTIME_DIR is not a directory");
    Ok(directory.join(RECORD_NAME))
}

fn process_start_ticks(pid: u32) -> Result<u64> {
    let stat = fs::read_to_string(format!("/proc/{pid}/stat"))
        .with_context(|| format!("read /proc/{pid}/stat"))?;
    let close = stat.rfind(')').context("malformed process stat")?;
    // Fields after comm begin with field 3; starttime is field 22, index 19.
    stat[close + 1..]
        .split_whitespace()
        .nth(19)
        .context("process stat lacks starttime")?
        .parse()
        .context("invalid process starttime")
}

fn process_argv(pid: u32) -> Result<Vec<String>> {
    let bytes = fs::read(format!("/proc/{pid}/cmdline"))
        .with_context(|| format!("read /proc/{pid}/cmdline"))?;
    Ok(bytes
        .split(|byte| *byte == 0)
        .filter(|field| !field.is_empty())
        .map(|field| String::from_utf8_lossy(field).into_owned())
        .collect())
}

fn record_is_live(record: &ProcessRecord) -> bool {
    process_start_ticks(record.pid).ok() == Some(record.start_ticks)
        && process_argv(record.pid).ok().as_ref() == Some(&record.argv)
}

fn read_record(path: &Path) -> Result<ProcessRecord> {
    serde_json::from_slice(&fs::read(path).with_context(|| format!("read {}", path.display()))?)
        .with_context(|| format!("decode {}", path.display()))
}

fn find_tt_sink(document: &Value) -> Result<String> {
    let matches = document
        .as_array()
        .context("pw-dump root is not an array")?
        .iter()
        .filter_map(|object| object.pointer("/info/props"))
        .filter(|props| props.get("media.class").and_then(Value::as_str) == Some("Audio/Sink"))
        .filter_map(|props| props.get("node.name").and_then(Value::as_str))
        .filter(|name| name.starts_with("alsa_output.usb-Line_6_AMPLIFi_TT_"))
        .map(str::to_owned)
        .collect::<Vec<_>>();
    ensure!(
        matches.len() == 1,
        "expected one TT PipeWire sink, found {}",
        matches.len()
    );
    Ok(matches[0].clone())
}

fn live_tt_sink() -> Result<String> {
    let output = Command::new("pw-dump")
        .output()
        .context("run pw-dump (is PipeWire running?)")?;
    ensure!(output.status.success(), "pw-dump failed");
    find_tt_sink(&serde_json::from_slice(&output.stdout).context("decode pw-dump JSON")?)
}

fn loopback_argv(sink: &str) -> Vec<String> {
    vec![
        "pw-loopback".into(),
        "--name".into(),
        NODE_NAME.into(),
        "--channels".into(),
        "2".into(),
        "--channel-map".into(),
        "[ FL, FR ]".into(),
        "--capture".into(),
        sink.into(),
        "--capture-props".into(),
        "{ stream.capture.sink = true node.passive = true node.dont-reconnect = true }".into(),
        "--playback-props".into(),
        format!(
            "{{ node.name = \"{NODE_NAME}\" node.description = \"{NODE_DESCRIPTION}\" media.class = \"Audio/Source\" audio.position = [ FL FR ] }}"
        ),
    ]
}

fn source_is_live() -> Result<bool> {
    let output = Command::new("pw-dump").output().context("run pw-dump")?;
    ensure!(output.status.success(), "pw-dump failed");
    let document: Value = serde_json::from_slice(&output.stdout).context("decode pw-dump JSON")?;
    Ok(document.as_array().into_iter().flatten().any(|object| {
        let props = object.pointer("/info/props");
        props
            .and_then(|p| p.get("node.name"))
            .and_then(Value::as_str)
            == Some(NODE_NAME)
            && props
                .and_then(|p| p.get("media.class"))
                .and_then(Value::as_str)
                == Some("Audio/Source")
    }))
}

pub fn start() -> Result<()> {
    let path = runtime_record_path()?;
    if path.exists() {
        let old = read_record(&path)?;
        if record_is_live(&old) {
            bail!("TT playback loopback is already active as PID {}", old.pid);
        }
        fs::remove_file(&path).context("remove stale loopback process record")?;
    }
    let sink = live_tt_sink()?;
    let argv = loopback_argv(&sink);
    let child = Command::new(&argv[0])
        .args(&argv[1..])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .context("start pw-loopback")?;
    let pid = child.id();
    let start_ticks = match process_start_ticks(pid) {
        Ok(value) => value,
        Err(error) => {
            let _ = Command::new("kill")
                .args(["-TERM", &pid.to_string()])
                .status();
            return Err(error);
        }
    };
    let record = ProcessRecord {
        version: 1,
        pid,
        start_ticks,
        sink,
        argv,
    };
    let encoded = serde_json::to_vec_pretty(&record)?;
    let mut file = match OpenOptions::new().write(true).create_new(true).open(&path) {
        Ok(file) => file,
        Err(error) => {
            let _ = Command::new("kill")
                .args(["-TERM", &pid.to_string()])
                .status();
            return Err(error).with_context(|| format!("create {}", path.display()));
        }
    };
    file.write_all(&encoded)?;
    file.write_all(b"\n")?;
    file.sync_all()?;
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline {
        if !record_is_live(&record) {
            fs::remove_file(&path).ok();
            bail!("pw-loopback exited before publishing its source")
        }
        if source_is_live()? {
            println!(
                "playback_loopback=active pid={pid} source={NODE_NAME} sink={}",
                record.sink
            );
            return Ok(());
        }
        thread::sleep(Duration::from_millis(50));
    }
    bail!("pw-loopback did not publish {NODE_NAME} within 3 seconds; process record retained")
}

pub fn status() -> Result<()> {
    let path = runtime_record_path()?;
    ensure!(path.exists(), "TT playback loopback has no process record");
    let record = read_record(&path)?;
    ensure!(record.version == 1, "unsupported loopback record version");
    ensure!(
        record_is_live(&record),
        "loopback process record is stale; refusing to signal its PID"
    );
    ensure!(
        source_is_live()?,
        "managed process is live but Audio/Source is absent"
    );
    println!(
        "playback_loopback=active pid={} source={NODE_NAME} sink={}",
        record.pid, record.sink
    );
    Ok(())
}

pub fn stop() -> Result<()> {
    let path = runtime_record_path()?;
    ensure!(path.exists(), "TT playback loopback has no process record");
    let record = read_record(&path)?;
    ensure!(record.version == 1, "unsupported loopback record version");
    ensure!(
        record_is_live(&record),
        "loopback process record is stale; refusing to signal its PID"
    );
    let status = Command::new("kill")
        .args(["-TERM", &record.pid.to_string()])
        .status()
        .context("signal managed pw-loopback")?;
    ensure!(status.success(), "could not signal managed pw-loopback");
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline && record_is_live(&record) {
        thread::sleep(Duration::from_millis(50));
    }
    ensure!(
        !record_is_live(&record),
        "managed pw-loopback did not exit after SIGTERM"
    );
    fs::remove_file(&path).context("remove loopback process record")?;
    println!("playback_loopback=inactive source={NODE_NAME}");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn exact_unique_tt_sink_is_required() {
        let one = json!([{"info":{"props":{"media.class":"Audio/Sink","node.name":"alsa_output.usb-Line_6_AMPLIFi_TT_0-02.analog-stereo"}}}]);
        assert_eq!(
            find_tt_sink(&one).unwrap(),
            "alsa_output.usb-Line_6_AMPLIFi_TT_0-02.analog-stereo"
        );
        assert!(find_tt_sink(&json!([])).is_err());
        assert!(find_tt_sink(&json!([one[0].clone(), one[0].clone()])).is_err());
    }

    #[test]
    fn argv_pins_monitor_capture_and_virtual_source() {
        let argv = loopback_argv("sink-name");
        assert_eq!(argv[0], "pw-loopback");
        assert!(
            argv.iter()
                .any(|arg| arg.contains("stream.capture.sink = true"))
        );
        assert!(
            argv.iter()
                .any(|arg| arg.contains("media.class = \"Audio/Source\""))
        );
        assert!(argv.iter().any(|arg| arg == "sink-name"));
    }
}
