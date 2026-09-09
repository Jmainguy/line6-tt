use std::{
    env, fs,
    path::Path,
    process::{Command, Stdio},
};

use anyhow::{Context, Result, ensure};

const INTERFACE_AGENT_SHA256: &str =
    "1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e";
const LIBRARIAN_AGENT_SHA256: &str =
    "d23bbc3b05090c406aec6cb4aa231f53e76579284a90387b7604a6b93393c7cb";

pub fn project_path(relative: &str) -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join(relative)
}

pub fn run_librarian(arguments: &[String]) -> Result<String> {
    let script = project_path("packaging/line6-tt-librarian.sh");
    let executable = env::current_exe().context("locate current line6-tt executable")?;
    let output = Command::new(&script)
        .args(arguments)
        .env("LINE6_TT_BIN", executable)
        .stdin(Stdio::null())
        .output()
        .with_context(|| format!("run {}", script.display()))?;
    let stdout = String::from_utf8_lossy(&output.stdout);
    let stderr = String::from_utf8_lossy(&output.stderr);
    ensure!(
        output.status.success(),
        "{}{}{}",
        stderr,
        if stderr.is_empty() || stdout.is_empty() {
            ""
        } else {
            "\n"
        },
        stdout
    );
    Ok(stdout.into_owned())
}

fn run_cli(arguments: &[&str]) -> Result<String> {
    let executable = env::current_exe().context("locate current line6-tt executable")?;
    let output = Command::new(executable)
        .args(arguments)
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .stdin(Stdio::null())
        .output()?;
    let stdout = String::from_utf8_lossy(&output.stdout);
    let stderr = String::from_utf8_lossy(&output.stderr);
    ensure!(
        output.status.success(),
        "{}{}{}",
        stderr,
        if stderr.is_empty() || stdout.is_empty() {
            ""
        } else {
            "\n"
        },
        stdout
    );
    Ok(stdout.into_owned())
}

fn runtime_record() -> std::path::PathBuf {
    // SAFETY: geteuid has no preconditions and does not access memory.
    let effective_uid = unsafe { libc::geteuid() };
    env::var_os("XDG_RUNTIME_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::path::PathBuf::from("/tmp"))
        .join(format!("line6-tt-agent-mode-{effective_uid}"))
}

fn generation(status: &str) -> Result<u32> {
    status
        .split_whitespace()
        .find_map(|field| field.strip_prefix("generation="))
        .context("loader status lacks generation")?
        .parse()
        .context("invalid loader generation")
}

fn recorded_mode(status: &str) -> Option<String> {
    let record = fs::read_to_string(runtime_record()).ok()?;
    let (mode, saved_generation) = record.trim().split_once(' ')?;
    (saved_generation.parse::<u32>().ok()? == generation(status).ok()?).then(|| mode.to_owned())
}

fn save_mode(mode: &str, status: &str) -> Result<()> {
    let path = runtime_record();
    let temporary = path.with_extension("tmp");
    fs::write(&temporary, format!("{mode} {}\n", generation(status)?))?;
    fs::rename(temporary, path)?;
    Ok(())
}

fn clear_mode() {
    let _ = fs::remove_file(runtime_record());
}

pub fn retire_mode() -> Result<String> {
    let status = run_cli(&["agent-info"])?;
    match recorded_mode(&status).as_deref() {
        Some("interface") => {
            run_cli(&["agent-interface-restore", "--confirm-volatile-write"])?;
            run_cli(&["agent-interface-retire"])?;
            run_cli(&["agent-stop"])?;
        }
        Some("library") => {
            run_cli(&["librarian-agent-retire"])?;
        }
        Some(_) => unreachable!(),
        None if status.contains("state=0 error=0") => {
            clear_mode();
            return Ok("control_mode=idle already_retired=true\n".into());
        }
        None => ensure!(
            false,
            "active module is not generation-bound to a known product mode; refusing to retire it"
        ),
    }
    clear_mode();
    Ok(
        "control_mode=idle restored=true retired=true restart_required_before_other_mode=true\n"
            .into(),
    )
}

pub fn activate_interface() -> Result<String> {
    let status = run_cli(&["agent-info"])?;
    match recorded_mode(&status).as_deref() {
        Some("interface") => return Ok("control_mode=interface already_active=true\n".into()),
        Some("library") => ensure!(
            false,
            "library mode is active; retire it, restart the TT to release its stock RTOS task record, then activate interface mode"
        ),
        Some(_) => unreachable!(),
        None if status.contains("state=3") => ensure!(
            false,
            "an unrecorded volatile agent is active; refusing to guess its ABI"
        ),
        None => ensure!(
            status.contains("state=0 error=0") && status.contains("last_fault=0"),
            "loader is not clean and idle; refusing mode switch: {status}"
        ),
    }
    let image = project_path("evidence/derived/firmware/phase10/interface-agent-v13/interface.bin");
    let started = run_cli(&[
        "agent-start",
        image
            .to_str()
            .context("interface-agent path is not UTF-8")?,
        "--confirm-sha256",
        INTERFACE_AGENT_SHA256,
    ])?;
    let prepared = run_cli(&["agent-interface-prepare"])?;
    save_mode("interface", &run_cli(&["agent-info"])?)?;
    Ok(format!("control_mode=interface\n{started}{prepared}"))
}

pub fn activate_library() -> Result<String> {
    let status = run_cli(&["agent-info"])?;
    match recorded_mode(&status).as_deref() {
        Some("library") => return Ok("control_mode=library already_active=true\n".into()),
        Some("interface") => ensure!(
            false,
            "interface mode is active; restore and retire it, restart the TT to release its stock RTOS task record, then activate library mode"
        ),
        Some(_) => unreachable!(),
        None if status.contains("state=3") => ensure!(
            false,
            "an unrecorded volatile agent is active; refusing to guess its ABI"
        ),
        None => ensure!(
            status.contains("state=0 error=0") && status.contains("last_fault=0"),
            "loader is not clean and idle; refusing mode switch: {status}"
        ),
    }
    let image =
        project_path("evidence/derived/firmware/phase10/librarian-agent-v18/build3/librarian.bin");
    let started = run_cli(&[
        "agent-start",
        image
            .to_str()
            .context("librarian-agent path is not UTF-8")?,
        "--confirm-sha256",
        LIBRARIAN_AGENT_SHA256,
    ])?;
    save_mode("library", &run_cli(&["agent-info"])?)?;
    Ok(format!("control_mode=library\n{started}"))
}

pub fn launch_gui() -> Result<()> {
    let current = env::current_exe().context("locate current line6-tt executable")?;
    let gui = current.with_file_name("line6-tt-control");
    ensure!(
        gui.is_file(),
        "GUI binary is not installed next to {}",
        current.display()
    );
    Command::new(&gui)
        .spawn()
        .with_context(|| format!("launch {}", gui.display()))?;
    println!("gui=launched executable={}", gui.display());
    Ok(())
}
