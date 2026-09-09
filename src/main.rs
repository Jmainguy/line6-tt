use std::{
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    process::Command as ProcessCommand,
    thread,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, anyhow, bail, ensure};
use clap::{Parser, Subcommand, ValueEnum};
use flate2::read::ZlibDecoder;
use md5::{Digest as _, Md5};
use rusb::{DeviceHandle, GlobalContext};
use sha2::Sha256;

mod agent;
mod ahb_dump;
mod bridge;
mod callback_dump;
mod dsp_read;
mod flash_dump;
mod flash_metadata;
mod interface_profile;
mod librarian;
mod monitor;
mod playback_loopback;
mod product;
mod service_dump;

const VID: u16 = 0x0e41;
const PID_TT: u16 = 0x5064;
const TIMEOUT: Duration = Duration::from_secs(5);
const REQUEST_TONEMATCH_VERSION: u8 = 0x01;
const REQUEST_UPDATE_STREAM: u8 = 0x68;
const EDITOR_MESSAGE_TYPE_SYNC: u32 = 1;
const EDITOR_JOURNAL_MAGIC: &[u8; 4] = b"TTJR";
const EDITOR_JOURNAL_VERSION: u32 = 1;
// The official updater chunks request 0x68 at 64 bytes.  Live probing also
// established that a larger EP0 read can wedge the TT until a power cycle.
const MAX_CONTROL_TRANSFER: usize = 64;
const UPDATE_REPLY_TIMEOUT: Duration = Duration::from_secs(2);
// L6LibUsbControlEndpointItf::ControlRequest sleeps exactly 20 ms after an
// empty transfer or a retryable libusb timeout.
const UPDATE_POLL_INTERVAL: Duration = Duration::from_millis(20);
const UPDATE_USB_TIMEOUT_RETRIES: usize = 10;
const LIBRARIAN_V17_SHA256: &str =
    "f7445723035754cdd9de5c87892da8716b0145fbf2725f768152cb0a9fc903b7";
const LIBRARIAN_V18_SHA256: &str =
    "d23bbc3b05090c406aec6cb4aa231f53e76579284a90387b7604a6b93393c7cb";
// The Windows control endpoint retries 3,000 zero-byte transfers with 20 ms
// pacing.  This transport-level wait is longer than UUE's advertised 10 s
// Begin constraint and must be honored while the TT prepares its flash state.
const OFFICIAL_BEGIN_READ_WINDOW: Duration = Duration::from_secs(65);
// Windows L6AmplifiUsbControlPortUpdateEngine::UpdateProc initializes
// UpdateOptions::streamBufferBytes to 0x200. DoUpdate divides that by the
// four-byte archive element size and takes the minimum with the device limit.
const WINDOWS_UPDATE_BUFFER_BYTES: usize = 0x200;
const STOCK_TMF_SHA256: &str = "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4";
const USB_READ_TMF_SHA256: &str =
    "c1326453b1545004873ff1c4e2d3f492444b01b88982f90dcedf941b26a8acf1";
const USB_READ_V2_TMF_SHA256: &str =
    "dffbadaf5e4350b46bcdaf405aaecc7660c770a575213032ee6881a3c2af8bb1";
const SHARC_PBEN_TMF_SHA256: &str =
    "27ed4c0869cf485a5e0e36301b85c091d5f414d8d916a02c946930914ad27a8c";
const SHARC_PBEN_IMAGE_SHA256: &str =
    "f974dfc81506deee22e6701bf4baa578ec5eb9d35c0ebaaeb26bfccf688ce606";
const IMAGE4_STOCK_SLOT_SHA256: &str =
    "cdb563ba86a3b2c5a97fa4f1c988255e8265854ec51c8256ef081f53619abf52";
const IMAGE4_PBEN_SLOT_SHA256: &str =
    "53a45dbff772f23c0095f57b9fde652ee289dcab42084f84adfb96d73b959150";
const IMAGE4_WRITER_SHA256: &str =
    "a974be5d91b04c8387d5c7197633c2422d1a72dc4e4d501c8d93cc2900d35820";
const USB_READ_V2_ENTRY_ADDRESS: u32 = 0x1000_29fc;
const USB_READ_V2_ENTRY_BYTES: &[u8] =
    &[0x2d, 0xe9, 0xf6, 0x41, 0x00, 0xbf, 0xaf, 0xf3, 0x00, 0x80];
const USB_READ_V2_COPY_ADDRESS: u32 = 0x1000_2a8c;
const USB_READ_V2_COPY_BYTES: &[u8] = &[
    0x01, 0x2d, 0x05, 0xd1, 0xc2, 0xea, 0x00, 0x41, 0x40, 0x46, 0x22, 0x46, 0x75, 0xf0, 0x23, 0xf8,
];
type ParsedDeviceInfo = (u32, Vec<(u32, bool)>, u32);
type ConstraintEntry = (u32, u32, u32);

#[derive(Parser)]
#[command(version, about)]
struct Cli {
    /// TT symbol table used to resolve editor names and annotate IDs.
    #[arg(
        long,
        global = true,
        default_value = "evidence/incoming/defaultSymbolTable_TT.bin"
    )]
    symbols: PathBuf,
    /// Explicitly permit a command that can latch or modify recovery state.
    #[arg(long, global = true)]
    allow_recovery_state_change: bool,
    #[command(subcommand)]
    command: Command,
}

#[derive(Clone, ValueEnum)]
enum PlaybackLoopbackAction {
    Start,
    Status,
    Stop,
}

#[derive(Subcommand)]
enum Command {
    /// Launch the native Rust tone/settings/firmware control panel.
    Gui,
    /// Safely restore/retire the current known agent and activate tone controls.
    ModeInterface,
    /// Safely restore/retire the current known agent and activate the 100-slot librarian.
    ModeLibrary,
    /// Restore and retire the active known product mode before a TT restart.
    ModeRetire,
    /// Find the attached AMPLIFi TT and print its USB identity.
    Info,
    /// Show the stock USB-audio topology and matching live JACK ports.
    AudioInfo,
    /// Route one TT capture channel through an external effects host and return it to both outputs.
    RouteExternalProcessor {
        /// JACK client name used by the external effects host.
        #[arg(long, default_value = "effect-host")]
        client: String,
        /// Capture side carrying the guitar input (FL or FR).
        #[arg(long, default_value = "FL")]
        capture: String,
    },
    /// Route one TT USB capture channel directly to fixed TT playback outputs.
    RouteDirectMonitor {
        /// Capture side carrying the desired input (FL or FR).
        #[arg(long, default_value = "FL")]
        capture: String,
        /// Playback destination: left, right, or stereo.
        #[arg(long, default_value = "stereo")]
        destination: String,
        #[arg(long)]
        confirm_feedback_risk: bool,
    },
    /// Remove the exact fixed TT direct-monitor connections.
    UnrouteDirectMonitor {
        #[arg(long, default_value = "FL")]
        capture: String,
        #[arg(long, default_value = "stereo")]
        destination: String,
    },
    /// Manage TT USB playback as a protected stereo PipeWire recording source.
    PlaybackLoopback { action: PlaybackLoopbackAction },
    /// Read the firmware version through TONEMATCH_CMD_VERSION.
    Version,
    /// Query and validate the installed read-only monitor.
    MonitorInfo {
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Read the bounded architectural health record.
    MonitorHealth {
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Read bytes from one of the monitor's two firmware allowlist ranges.
    MonitorRead {
        address: String,
        length: usize,
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Capture both allowed firmware ranges in a SHA-256-protected snapshot.
    MonitorSnapshot {
        output: PathBuf,
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Compare two monitor snapshots without accessing USB.
    MonitorDiff { before: PathBuf, after: PathBuf },
    /// Decode a saved FLS1 cached-RAM record offline; never accesses USB.
    DecodeFlashMetadata { input: PathBuf },
    /// Poll bounded health state repeatedly.
    MonitorWatch {
        #[arg(long, default_value_t = 10)]
        count: usize,
        #[arg(long, default_value_t = 1000)]
        interval_ms: u64,
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Reset stateless monitor state, or explicitly reset the complete device.
    MonitorReset {
        #[arg(long)]
        device: bool,
        #[arg(long)]
        confirm_device_reset: bool,
        #[arg(long)]
        transcript: Option<PathBuf>,
    },
    /// Read the USB slot-bridge transaction state.
    BridgeStatus,
    /// Query the fixed-window volatile-agent loader.
    AgentInfo,
    /// Read one bounded reply from an already-active volatile agent.
    #[allow(clippy::enum_variant_names)]
    AgentCommand { command: String, length: usize },
    /// Send one bounded payload to an active v2 volatile agent.
    #[allow(clippy::enum_variant_names)]
    AgentCommandOutput {
        command: String,
        input: PathBuf,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Upload, run, query and stop the harmless NOP1 acceptance agent.
    AgentRunNoop {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Upload and start an agent, leaving it active for reconnect/reset tests.
    AgentStart {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Query the active Phase 8 reader's fixed capability record.
    AgentReaderInfo,
    /// Read one fixed Root field: four jack-state mirrors plus guitar enable.
    AgentReaderQuery { selector: u16 },
    /// Poll the latest Phase 8 asynchronous reader result.
    AgentReaderResult,
    /// Pulse one jack-state mirror for explicit historical diagnostics only.
    AgentReaderPulse { selector: u16 },
    /// Read the fixed GuitarProc policy-provenance diagnostic record.
    AgentGuitarDiagnostic,
    /// Read the fixed Amp service/model provenance diagnostic record.
    AgentModelDiagnostic,
    /// Read all fixed scheduler task records without changing device state.
    AgentTaskCensus,
    /// Run the stock-equivalent No-Amp model transaction and verify rollback.
    AgentModelPulse {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Poll the active No-Amp worker without changing its state.
    AgentModelStatus,
    /// Arm the active No-Amp worker challenge without queueing it.
    AgentModelArm,
    /// Queue the armed No-Amp worker transaction.
    AgentModelQueue,
    /// Inspect the active model worker's scheduler record.
    AgentModelTaskStatus,
    /// Arm the fixed ten-second Phase 9 clean measurement session.
    AgentCleanArm,
    /// Queue the armed Phase 9 clean measurement session.
    AgentCleanQueue,
    /// Poll the Phase 9 clean session and rollback state.
    AgentCleanStatus,
    /// Ask the persistent Phase 9 worker to retire after rollback is complete.
    AgentCleanRetire,
    /// Poll whether the persistent Phase 9 worker has fully left its task entry.
    AgentCleanTaskStatus,
    /// Create and verify the idle Phase 10 worker without publishing an operation.
    AgentInterfacePrepare,
    /// Override one physical-jack presence mirror for explicit diagnostics only.
    AgentInterfaceOverrideJackState {
        /// main-left, main-right, amp-out, or headphone.
        jack: String,
        #[arg(action = clap::ArgAction::Set)]
        enabled: bool,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Select the proven stock guitar branch between Main outputs and Amp Out.
    AgentInterfaceRouteGuitar {
        /// main or amp. This is volatile and must be restored before agent teardown.
        route: String,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Set the Phase 10 top-level guitar-enable control.
    AgentInterfaceSetGuitar {
        #[arg(action = clap::ArgAction::Set)]
        enabled: bool,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Enter the persistent measured No-Amp/all-processing-disabled state.
    AgentInterfaceCleanEnable {
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Restore the model and processing state journaled by clean enable.
    AgentInterfaceCleanRestore {
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Open the TT's bounded Bluetooth page window through its stock button handler.
    AgentInterfaceBluetoothPage {
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Set one exact stock Master table index (0..24).
    AgentInterfaceSetMaster {
        index: u8,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Select front-panel preset A, B, C, or D through the persistent worker.
    AgentInterfaceSetPreset {
        preset: String,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Read the Phase 10 preset journal without changing the device.
    AgentInterfacePresetStatus,
    /// Set one closed, typed GuitarFlow control; continuous controls use 0..100,
    /// while boolean/two-value controls accept only 0 or 100.
    AgentInterfaceSetTone {
        control: String,
        value: u8,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Read the compact Phase 10 tone-editor journal masks.
    AgentInterfaceToneStatus,
    /// Validate a CRC-protected host-side interface profile without USB access.
    InterfaceProfileValidate { profile: PathBuf },
    /// Canonicalize and checksum a profile into a new file without USB access.
    InterfaceProfileSeal { source: PathBuf, output: PathBuf },
    /// Apply a validated host profile through the volatile v11 journals.
    InterfaceProfileApply {
        profile: PathBuf,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Restore every journaled Phase 10 output/guitar control.
    AgentInterfaceRestore {
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Read the primary Phase 10 interface-worker status page.
    AgentInterfaceStatus,
    /// Read the detailed Phase 10 journal status page.
    AgentInterfaceJournalStatus,
    /// Retire the Phase 10 worker after all journals are restored.
    AgentInterfaceRetire,
    /// Exercise corrupt, partial and rejected-command RAM-agent recovery.
    AgentFailureTest {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Run the bounded read-only output/tone discovery agent once.
    AgentDiscoverySnapshot {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Save a CRC-protected read-only discovery snapshot without overwriting.
    AgentDiscoverySave {
        image: PathBuf,
        output: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Compare two saved discovery snapshots without accessing the TT.
    AgentDiscoveryDiff { before: PathBuf, after: PathBuf },
    /// Run one fixed-duration, self-restoring FX1 pulse through the stock setter.
    AgentPulseFx1 {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Temporarily disable and restore FX1-FX4 plus PostComp as one journaled transaction.
    AgentPulseEffectGroup {
        image: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_volatile_write: bool,
    },
    /// Stop an active volatile agent and reset its session state.
    AgentStop,
    /// Save the physically read active envelope without overwriting an existing file.
    BridgeBackup { output: PathBuf },
    /// Read the custom firmware build identifier (requires identity-capable firmware).
    BuildId,
    /// Read raw local effect shadows; NOT applied DSP state or bypass proof.
    EffectShadows,
    /// Read fixed audio-ring metadata; non-atomic, no PCM or pointer following.
    AudioRings,
    /// Read fixed task records and CONTROL; requires task-snapshot firmware.
    TaskSnapshot,
    /// Read cached flash metadata; only after booting the FLS1 diagnostic image.
    FlashMetadataSnapshot {
        #[arg(long)]
        confirm_flash_metadata_firmware: bool,
    },
    /// Save a fixed 512-KiB U6 dump; requires the booted FRP1 diagnostic.
    FlashDump {
        output: PathBuf,
        #[arg(long)]
        confirm_flash_page_firmware: bool,
    },
    /// Save the fixed 8028-byte candidate AHB tail; requires booted AHW1 firmware.
    AhbDump {
        output: PathBuf,
        #[arg(long)]
        confirm_ahb_word_firmware: bool,
    },
    /// Save fixed service SRAM records; requires booted SWV1 firmware.
    ServiceDump {
        output: PathBuf,
        #[arg(long)]
        confirm_service_word_firmware: bool,
    },
    /// Save fixed USB callback-table words; requires verified CBR1 firmware.
    CallbackDump {
        output: PathBuf,
        #[arg(long)]
        confirm_callback_word_firmware: bool,
    },
    /// Read fixed DSP TX metadata; requires DTX1-capable firmware.
    DspTxSnapshot,
    /// Read the bounded, FIFO-safe LPC I2S0 register snapshot.
    I2s0Snapshot,
    /// Read the bounded LPC audio-clock and I2S branch-clock snapshot.
    AudioClockSnapshot,
    /// Read four fixed SHARC clock/routing registers; requires SRU1 firmware.
    SharcAudioSnapshot,
    /// Identify which supplied LPC image owns fixed runtime address 0x10080000.
    CompanionSignature,
    /// Read a bounded, FIFO-free USB0 device-controller snapshot.
    Usb0Snapshot,
    /// Read GPDMA controller and channels 0/1 without changing them.
    GpdmaSnapshot,
    /// Build and stage one decoded MainCode image; never changes the active slot.
    BridgeStage {
        image: PathBuf,
        #[arg(long)]
        confirm_active_sha256: String,
    },
    /// Commit an already verified stage and physically reread active MainCode.
    BridgeCommit {
        #[arg(long)]
        confirm_staged_sha256: String,
    },
    /// Read editor RPC version through the custom request-0x68 editor route.
    EditorVersion,
    /// Read the resident ToneMatch librarian version over stock USB request 0x68.
    LibrarianVersion,
    /// Read the resident preset-bank count over stock USB request 0x68.
    LibrarianPresetCount,
    /// Download and atomically verify the complete preset bank into a new directory.
    LibrarianBackup { directory: PathBuf },
    /// List the 100 preset slots, starting the pinned volatile librarian when idle.
    ToneList,
    /// Select any persistent preset-bank slot from 0 through 99.
    ToneSelect { slot: u8 },
    /// Download one slot and export it as stable named tone JSON.
    ToneExport { slot: u8, directory: PathBuf },
    /// Import an official .l6p with complete backup, journal, and exact readback.
    ToneImport {
        slot: u8,
        preset: PathBuf,
        operation_directory: PathBuf,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Apply a named JSON patch with complete backup, journal, and exact readback.
    ToneApplyPatch {
        slot: u8,
        patch: PathBuf,
        operation_directory: PathBuf,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// List the DSP slots addressable through the custom editor route.
    EditorSlots,
    /// Snapshot firmware/editor versions and every addressable slot's current model.
    EditorSnapshot,
    /// Read the DSP model symbol currently loaded in one slot.
    EditorCurrentModel { slot: String },
    /// Read one typed DSP parameter value without changing it.
    EditorGetParam { slot: String, parameter: String },
    /// Set one typed DSP parameter. Requires the explicit write gate.
    EditorSetParam {
        slot: String,
        parameter: String,
        type_tag: String,
        value_bits: String,
        #[arg(long)]
        confirm_write: bool,
    },
    /// Change one parameter, verify it, then restore and verify its original value.
    EditorChangeRestore {
        slot: String,
        parameter: String,
        value_bits: String,
        /// Durable journal retaining the original value until restore verifies.
        #[arg(long, default_value = "line6-tt-restore.bin")]
        journal: PathBuf,
        #[arg(long)]
        confirm_write: bool,
    },
    /// Restore and verify the original parameter retained by a change/restore journal.
    EditorRestoreJournal {
        #[arg(default_value = "line6-tt-restore.bin")]
        journal: PathBuf,
        #[arg(long)]
        confirm_write: bool,
    },
    /// Encode one recovered ToneMatch librarian request offline; never accesses USB.
    LibrarianEncode {
        /// version, symbol-table-size, symbol-table, handshake, preset-count,
        /// preset-name, preset-uuid, preset-checksum, move, preset-file-size,
        /// get-preset, set-preset, load-preset, or preset-info.
        operation: String,
        #[arg(long)]
        index: Option<u32>,
        #[arg(long)]
        destination: Option<u32>,
        /// Raw request body for handshake, or the preset blob for upload operations.
        #[arg(long)]
        input: Option<PathBuf>,
        /// Save the encoded wire frame without overwriting an existing file.
        #[arg(long)]
        output: Option<PathBuf>,
    },
    /// Decode one saved librarian response offline; never accesses USB.
    LibrarianDecode {
        /// scalar, result, result-scalar, result-uuid, result-name,
        /// result-info, or result-blob.
        kind: String,
        input: PathBuf,
        /// Save a decoded result blob without overwriting an existing file.
        #[arg(long)]
        output: Option<PathBuf>,
    },
    /// Validate a downloaded or candidate preset offline; never accesses USB.
    LibrarianValidatePreset { input: PathBuf },
    /// Verify every file and hash in a non-overwriting bank backup offline.
    LibrarianVerifyBank { directory: PathBuf },
    /// Encode a replay-safe v16 librarian-agent read and optionally decode its reply offline.
    LibrarianAgentFrame {
        /// info or file-chunk.
        operation: String,
        index: u32,
        #[arg(long)]
        transaction: u32,
        #[arg(long, default_value_t = 0)]
        offset: u32,
        #[arg(long, default_value_t = 0)]
        length: u32,
        /// Optional saved response frame to CRC-check and bind to this request.
        #[arg(long)]
        response: Option<PathBuf>,
    },
    /// Encode a hash-bound v17 upload-begin frame offline; never accesses USB.
    LibrarianAgentUploadBegin {
        index: u32,
        #[arg(long)]
        transaction: u32,
        input: PathBuf,
    },
    /// Encode one sequential v17 upload-data frame offline; never accesses USB.
    LibrarianAgentUploadChunk {
        #[arg(long)]
        transaction: u32,
        #[arg(long)]
        offset: u32,
        input: PathBuf,
    },
    /// Read and assemble one preset's metadata through an active v16 agent.
    LibrarianAgentInfo { index: u32 },
    /// List all 100 preset names through one active-agent USB session.
    LibrarianAgentList,
    /// Read one exact raw working-preset object through an active v16 agent.
    LibrarianAgentDownload {
        index: u32,
        /// Create this file exclusively; existing paths are refused.
        output: PathBuf,
    },
    /// Acquire and verify all 100 raw working presets through an active v16 agent.
    LibrarianAgentBackup { directory: PathBuf },
    /// Retire the v16 worker and stop the volatile librarian agent.
    LibrarianAgentRetire,
    /// Re-upload one unchanged slot through v17 after a complete durable backup.
    LibrarianAgentIdentityUpload {
        index: u32,
        input: PathBuf,
        backup: PathBuf,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Upload a different valid raw preset, verify it, then restore the original slot.
    LibrarianAgentUploadPulse {
        index: u32,
        input: PathBuf,
        backup: PathBuf,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Pulse and exactly restore one preset through an already-active v17/v18 agent.
    LibrarianAgentUploadPulseActive {
        index: u32,
        input: PathBuf,
        /// Previously verified complete bank that must exactly match the live target slot.
        backup: PathBuf,
        /// Activate the candidate for this bounded interval before automatic rollback (v18 only).
        #[arg(long, default_value_t = 0)]
        activate_hold_ms: u32,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Persist a different raw preset with a full backup and crash-recovery journal.
    LibrarianAgentUploadCommit {
        index: u32,
        input: PathBuf,
        backup: PathBuf,
        journal: PathBuf,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Commit one preset through an already-active agent with a durable recovery journal.
    LibrarianAgentUploadCommitActive {
        index: u32,
        input: PathBuf,
        /// Previously verified complete bank that must exactly match the live target slot.
        backup: PathBuf,
        journal: PathBuf,
        /// Select the committed preset in hardware after upload (v18 only).
        #[arg(long)]
        activate: bool,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Select one of all 100 bank slots through an already-active v18 agent.
    LibrarianAgentSelectActive {
        index: u32,
        #[arg(long)]
        confirm_volatile_activation: bool,
    },
    /// Restore the original preset named by an incomplete upload journal.
    LibrarianAgentUploadRecover {
        journal: PathBuf,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Move one bank entry, determine the exact effect, then restore the full bank.
    LibrarianAgentMovePulse {
        source: u32,
        destination: u32,
        backup: PathBuf,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_persistent_write: bool,
    },
    /// Activate one of 100 slots, verify it, then restore the prior selection.
    LibrarianAgentActivatePulse {
        index: u32,
        agent: PathBuf,
        #[arg(long)]
        confirm_sha256: String,
        #[arg(long)]
        confirm_volatile_activation: bool,
    },
    /// Verify a complete raw v16 bank backup without accessing USB.
    LibrarianVerifyRawBank { directory: PathBuf },
    /// Prove strict decode/re-encode byte identity for one raw preset; never accesses USB.
    LibrarianVerifyRawRoundtrip { input: PathBuf },
    /// Change one unique native property by catalog name without resizing the object.
    LibrarianEditRawProperty {
        input: PathBuf,
        output: PathBuf,
        property: String,
        #[arg(long)]
        object: Option<String>,
        #[arg(long)]
        model: Option<String>,
        /// Exact u32 bits; booleans are 0/1 and floats must be finite native scalars.
        value_bits: String,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
    },
    /// Export a validated native preset as stable named editor JSON.
    LibrarianExportToneJson {
        input: PathBuf,
        output: PathBuf,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
    },
    /// Apply a catalog-bounded named JSON patch to a native preset offline.
    LibrarianApplyTonePatch {
        input: PathBuf,
        patch: PathBuf,
        output: PathBuf,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
        semantic_catalog: PathBuf,
    },
    /// Convert an official AMPLIFi L6Preset v5 JSON tone into native TT bytes.
    LibrarianImportL6preset {
        /// Validated native TT preset supplying hierarchy and preserved bank metadata.
        template: PathBuf,
        /// Official .l6p or JSON preset to import.
        input: PathBuf,
        output: PathBuf,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
        semantic_catalog: PathBuf,
        /// Replace native bank-name metadata with data.meta.name.
        #[arg(long)]
        import_name: bool,
        /// Import every TT-native metadata field: name, tnid, tempo and tweak assignment.
        #[arg(long)]
        import_metadata: bool,
    },
    /// Switch one object to a complete known-good model block from a donor preset.
    LibrarianTransplantModel {
        target: PathBuf,
        donor: PathBuf,
        output: PathBuf,
        object: String,
        donor_model: String,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
    },
    /// Build a replay-locked catalog model candidate with no saved overrides.
    LibrarianSelectCatalogModel {
        input: PathBuf,
        output: PathBuf,
        object: String,
        model: String,
        symbol_map: PathBuf,
        firmware_catalog: PathBuf,
        semantic_catalog: PathBuf,
    },
    /// Decode strict raw working-preset record framing without accessing USB.
    LibrarianDecodeRaw {
        input: PathBuf,
        /// Validate recovered section/object/property nesting without remapping symbols.
        #[arg(long)]
        validate_structure: bool,
        /// Apply the hash-pinned TT 2.61 saved stored-to-runtime symbol map.
        #[arg(long, requires = "firmware_catalog")]
        symbol_map: Option<PathBuf>,
        /// Exact firmware symbol catalog bound by the saved map's SHA-256.
        #[arg(long, requires = "symbol_map")]
        firmware_catalog: Option<PathBuf>,
        #[arg(long)]
        output: Option<PathBuf>,
    },
    /// Read up to 64 bytes through the custom read-only request-1 bridge.
    MemoryRead {
        address: String,
        length: usize,
        /// Require acknowledgement of the corrected v2 bridge ABI before USB opens.
        #[arg(long)]
        confirm_bridge_sha256: String,
    },
    /// Verify corrected-v2 addressing against its two exact executable patches.
    MonitorSelfTest {
        /// Require acknowledgement of the corrected v2 bridge ABI before USB opens.
        #[arg(long)]
        confirm_bridge_sha256: String,
    },
    /// Perform one read-only poll of the official update transport.
    UpdateStatus,
    /// Query the official UUE protocol description without starting an update.
    UpdateProtocol,
    /// Query one installed firmware image descriptor without starting an update.
    UpdateImageInfo { image_id: u32 },
    /// Query the raw device capability descriptor without starting an update.
    UpdateDeviceInfo,
    /// Enter a non-erasing recovery session and list installed image descriptors 0-5.
    UpdateInventory,
    /// Perform the non-erasing firmware compatibility handshake for image 0.
    UpdateHandshake { firmware: PathBuf },
    /// Abort a prepared/in-progress recovery transaction and print DeviceResult.
    UpdateAbort,
    /// Close an already-open UUE session with the official command-10 teardown.
    UpdateSessionEnd,
    /// Run the exact stock preflight through Begin, then abort; never sends image data.
    StockBeginProbe {
        firmware: PathBuf,
        /// Must exactly equal the verified stock TMF SHA-256.
        #[arg(long)]
        confirm_sha256: String,
    },
    /// After Begin, send a zero-element command 7, then abort; sends no image bytes.
    StockZeroChunkProbe {
        firmware: PathBuf,
        /// Must exactly equal the verified stock TMF SHA-256.
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Reflash the official images 0-5 script from the verified stock 2.61 TMF.
    StockReflash {
        firmware: PathBuf,
        /// Must exactly equal the verified stock TMF SHA-256.
        #[arg(long)]
        confirm_sha256: String,
    },
    /// Validate all records and flash device-selected images 0-5 from a custom TMF.
    CustomReflash {
        firmware: PathBuf,
        /// Must exactly equal the selected file's SHA-256.
        #[arg(long)]
        confirm_sha256: String,
        /// Acknowledge that custom images may require physical SD-card recovery.
        #[arg(long)]
        confirm_custom_firmware_risk: bool,
    },
    /// Flash the exact pinned read-only USB memory-monitor image.
    FlashUsbReadMonitor {
        firmware: PathBuf,
        /// Must exactly equal the pinned monitor TMF SHA-256.
        #[arg(long)]
        confirm_sha256: String,
        /// Proceed to command 7 despite the unit's established silent Begin response.
        #[arg(long)]
        accept_silent_begin: bool,
    },
    /// Flash only the exact pinned read-only SHARC PBEN-query image 4.
    FlashSharcPbenSnapshot {
        firmware: PathBuf,
        /// Must exactly equal the pinned PBEN-query TMF SHA-256.
        #[arg(long)]
        confirm_sha256: String,
        /// Proceed to command 7 despite the unit's established silent Begin response.
        #[arg(long)]
        accept_silent_begin: bool,
    },
    /// Install the pinned PBEN image through the volatile normal-mode SD writer.
    InstallSharcPbenViaAgent {
        writer: PathBuf,
        firmware: PathBuf,
        backup_directory: PathBuf,
        #[arg(long)]
        confirm_writer_sha256: String,
        #[arg(long)]
        confirm_firmware_sha256: String,
        #[arg(long)]
        confirm_persistent_image4_write: bool,
    },
    /// Restore the exact pinned stock image-4 slot through the volatile writer.
    RestoreSharcPbenViaAgent {
        writer: PathBuf,
        stock_slot: PathBuf,
        backup_directory: PathBuf,
        #[arg(long)]
        confirm_writer_sha256: String,
        #[arg(long)]
        confirm_stock_slot_sha256: String,
        #[arg(long)]
        confirm_persistent_image4_write: bool,
    },
    /// Validate a TMF container and every embedded L6IA image CRC.
    Inspect { firmware: PathBuf },
    /// Build and summarize image-0 update chunks offline; never accesses USB.
    PlanUpdate {
        firmware: PathBuf,
        #[arg(long, default_value_t = 128)]
        max_elements: usize,
    },
    /// Print the recovered, offline UUE command framing (does not access USB).
    RecoveryProtocol,
}

fn changes_recovery_state(command: &Command) -> bool {
    matches!(
        command,
        Command::UpdateInventory
            | Command::UpdateHandshake { .. }
            | Command::UpdateAbort
            | Command::UpdateSessionEnd
            | Command::StockBeginProbe { .. }
            | Command::StockZeroChunkProbe { .. }
            | Command::StockReflash { .. }
            | Command::CustomReflash { .. }
            | Command::FlashUsbReadMonitor { .. }
            | Command::FlashSharcPbenSnapshot { .. }
            | Command::BridgeStage { .. }
            | Command::BridgeCommit { .. }
    )
}

fn jack_ports() -> Result<Vec<String>> {
    let output = ProcessCommand::new("jack_lsp")
        .output()
        .context("run jack_lsp (is PipeWire/JACK running?)")?;
    ensure!(output.status.success(), "jack_lsp failed");
    Ok(String::from_utf8(output.stdout)
        .context("jack_lsp returned non-UTF-8 output")?
        .lines()
        .map(str::to_owned)
        .collect())
}

fn unique_matching_port(ports: &[String], needle: &str, suffix: &str) -> Result<String> {
    let matches = ports
        .iter()
        .filter(|port| port.contains(needle) && port.ends_with(suffix))
        .collect::<Vec<_>>();
    ensure!(
        matches.len() == 1,
        "expected one JACK port matching {needle:?} + {suffix:?}, found {}",
        matches.len()
    );
    Ok(matches[0].to_string())
}

fn jack_connect(source: &str, destination: &str) -> Result<()> {
    let status = ProcessCommand::new("jack_connect")
        .arg(source)
        .arg(destination)
        .status()
        .with_context(|| format!("run jack_connect for {source} -> {destination}"))?;
    if !status.success() {
        let output = ProcessCommand::new("jack_lsp")
            .arg("-c")
            .arg(source)
            .output()
            .context("verify existing JACK connection")?;
        let graph = String::from_utf8_lossy(&output.stdout);
        ensure!(
            graph.lines().any(|line| line.trim() == destination),
            "could not connect {source} -> {destination}"
        );
    }
    println!("connected {source} -> {destination}");
    Ok(())
}

fn jack_disconnect(source: &str, destination: &str) -> Result<()> {
    let status = ProcessCommand::new("jack_disconnect")
        .arg(source)
        .arg(destination)
        .status()
        .with_context(|| format!("run jack_disconnect for {source} -> {destination}"))?;
    if !status.success() {
        let output = ProcessCommand::new("jack_lsp")
            .arg("-c")
            .arg(source)
            .output()
            .context("verify absent JACK connection")?;
        let graph = String::from_utf8_lossy(&output.stdout);
        ensure!(
            !graph.lines().any(|line| line.trim() == destination),
            "could not disconnect {source} -> {destination}"
        );
    }
    println!("disconnected {source} -> {destination}");
    Ok(())
}

fn direct_monitor_pairs(
    ports: &[String],
    capture: &str,
    destination: &str,
) -> Result<Vec<(String, String)>> {
    ensure!(
        capture == "FL" || capture == "FR",
        "capture must be FL or FR"
    );
    ensure!(
        matches!(destination, "left" | "right" | "stereo"),
        "destination must be left, right, or stereo"
    );
    let source = unique_matching_port(ports, "AMPLIFi TT", &format!("capture_{capture}"))?;
    let mut pairs = Vec::new();
    if destination == "left" || destination == "stereo" {
        pairs.push((
            source.clone(),
            unique_matching_port(ports, "AMPLIFi TT", "playback_FL")?,
        ));
    }
    if destination == "right" || destination == "stereo" {
        pairs.push((
            source.clone(),
            unique_matching_port(ports, "AMPLIFi TT", "playback_FR")?,
        ));
    }
    Ok(pairs)
}

fn uue_command(command: u8) -> [u8; 4] {
    [0xaa, 0, 0, command]
}

fn uue_image_info_segments(image_id: u32) -> [Vec<u8>; 2] {
    [uue_command(4).to_vec(), image_id.to_le_bytes().to_vec()]
}

fn uue_handshake(fields: [u32; 5]) -> Vec<u8> {
    uue_handshake_segments(fields).concat()
}

fn uue_handshake_segments(fields: [u32; 5]) -> Vec<Vec<u8>> {
    let mut segments = Vec::with_capacity(9);
    segments.push(uue_command(5).to_vec());
    for field in fields {
        segments.push(field.to_le_bytes().to_vec());
    }
    // The updater creates an ElemBuffer with one 32-bit element whose value is
    // zero, then clears the optional-parameter map. Each serializer invocation
    // reaches L6ControlRequestIoStream separately, so these remain distinct
    // four-byte USB control transfers rather than one 36-byte transfer.
    segments.push(1_u32.to_le_bytes().to_vec());
    segments.push(0_u32.to_le_bytes().to_vec());
    segments.push(0_u32.to_le_bytes().to_vec());
    segments
}

#[derive(Clone, Debug, Eq, PartialEq)]
struct UpdateImagePlan {
    image_id: u32,
    fields: [u32; 5],
    payload: Vec<u8>,
}

fn archive_update_images(decoded: &[u8]) -> Result<Vec<UpdateImagePlan>> {
    ensure!(decoded.len() >= 0x18, "L6IA archive header is truncated");
    let image_count = be32(decoded, 0x14)? as usize;
    let mut offset = 0x18_usize;
    let mut images = Vec::with_capacity(image_count);
    for expected_id in 0..image_count {
        ensure!(
            decoded.len() >= offset + 0x224,
            "L6IA image {expected_id} metadata is truncated"
        );
        let image_id = be32(decoded, offset)?;
        ensure!(
            image_id == expected_id as u32,
            "unexpected L6IA image order"
        );
        ensure!(
            be32(decoded, offset + 12)? == 4,
            "image {image_id} does not target device 4"
        );
        let stored_elements = be32(decoded, offset + 16)? as usize;
        let payload_len = be32(decoded, offset + 48)? as usize;
        let stream_start = offset + 36;
        let stream_len = stored_elements
            .checked_mul(4)
            .context("stored image length overflow")?;
        let stream_end = stream_start
            .checked_add(stream_len)
            .context("image stream overflow")?;
        let record_end = (offset + 0x224)
            .checked_add(payload_len)
            .context("image record overflow")?;
        ensure!(
            stream_end == record_end,
            "image {image_id} length fields disagree"
        );
        ensure!(record_end <= decoded.len(), "image {image_id} is truncated");
        images.push(UpdateImagePlan {
            image_id,
            fields: [
                image_id,
                be32(decoded, offset + 28)?,
                be32(decoded, offset + 16)?,
                be32(decoded, offset + 20)?,
                be32(decoded, offset + 24)?,
            ],
            payload: reverse_words(&decoded[stream_start..stream_end])?,
        });
        offset = record_end;
    }
    ensure!(offset == decoded.len(), "L6IA archive has trailing bytes");
    Ok(images)
}

fn official_stock_update_script(decoded: &[u8]) -> Result<Vec<UpdateImagePlan>> {
    let images = archive_update_images(decoded)?;
    ensure!(
        images.len() == 10,
        "stock archive does not contain ten images"
    );
    // Windows BuildUpdateScript matches archive IDs against the live installed
    // map. This TT exposes IDs 0..5, all in status 1, so no 4/5 priority move
    // occurs and Windows ShouldUpdateImage accepts the six equal-version records
    // in this order.
    Ok(images.into_iter().take(6).collect())
}

fn image_zero_update_fields(decoded: &[u8]) -> Result<[u32; 5]> {
    Ok(archive_update_images(decoded)?
        .first()
        .context("L6IA archive contains no images")?
        .fields)
}

fn image_zero_payload(decoded: &[u8]) -> Result<Vec<u8>> {
    Ok(archive_update_images(decoded)?
        .into_iter()
        .next()
        .context("L6IA archive contains no images")?
        .payload)
}

fn fletcher_u32(data: &[u8]) -> Result<[u32; 2]> {
    ensure!(
        data.len().is_multiple_of(4),
        "checksum data is not word aligned"
    );
    let mut sum = 0_u32;
    let mut cumulative = 0_u32;
    for word in data.chunks_exact(4) {
        sum = sum.wrapping_add(u32::from_le_bytes(word.try_into()?));
        cumulative = cumulative.wrapping_add(sum);
    }
    Ok([sum, cumulative])
}

fn uue_update_chunk(sequence: u32, payload: &[u8]) -> Result<Vec<u8>> {
    Ok(uue_update_chunk_segments(sequence, payload)?.concat())
}

fn uue_update_chunk_segments(sequence: u32, payload: &[u8]) -> Result<Vec<Vec<u8>>> {
    ensure!(!payload.is_empty(), "update chunk cannot be empty");
    let count = u32::try_from(payload.len() / 4).context("chunk element count overflow")?;
    ensure!(
        payload.len() == count as usize * 4,
        "chunk is not word aligned"
    );
    let checksum = fletcher_u32(payload)?;
    let mut segments = Vec::with_capacity(5 + payload.len().div_ceil(MAX_CONTROL_TRANSFER));
    segments.push(uue_command(7).to_vec());
    segments.push(sequence.to_le_bytes().to_vec());
    segments.push(checksum[0].to_le_bytes().to_vec());
    segments.push(checksum[1].to_le_bytes().to_vec());
    segments.push(count.to_le_bytes().to_vec());
    segments.extend(
        payload
            .chunks(MAX_CONTROL_TRANSFER)
            .map(|chunk| chunk.to_vec()),
    );
    Ok(segments)
}

fn uue_zero_element_chunk_probe_segments() -> Vec<Vec<u8>> {
    vec![
        uue_command(7).to_vec(),
        0_u32.to_le_bytes().to_vec(), // sequence
        0_u32.to_le_bytes().to_vec(), // Fletcher sum
        0_u32.to_le_bytes().to_vec(), // Fletcher cumulative sum
        0_u32.to_le_bytes().to_vec(), // element count
    ]
}

fn uue_end_session() -> [u8; 12] {
    [
        0xaa, 0, 0, 10, // command 10
        1, 0, 0, 0, // Optional<u32> present flag has four-byte wire width
        0, 0, 0, 0, // optional value
    ]
}

fn uue_end_session_segments() -> Vec<Vec<u8>> {
    vec![
        uue_command(10).to_vec(),
        1_u32.to_le_bytes().to_vec(),
        0_u32.to_le_bytes().to_vec(),
    ]
}

fn parse_update_constraints(data: &[u8]) -> Result<(u32, Vec<ConstraintEntry>)> {
    ensure!(
        le_u32(data, 0)? == 1,
        "handshake did not return constraints"
    );
    let max_elements = le_u32(data, 4)?;
    ensure!(max_elements != 0, "device returned a zero chunk limit");
    let count = le_u32(data, 8)? as usize;
    let expected = 12_usize
        .checked_add(count.checked_mul(12).context("constraint count overflow")?)
        .context("constraint length overflow")?;
    ensure!(
        data.len() == expected,
        "constraint response has unexpected length"
    );
    let mut constraints = Vec::with_capacity(count);
    for index in 0..count {
        let offset = 12 + index * 12;
        constraints.push((
            le_u32(data, offset)?,
            le_u32(data, offset + 4)?,
            le_u32(data, offset + 8)?,
        ));
    }
    Ok((max_elements, constraints))
}

fn read_handshake_response(handle: &DeviceHandle<GlobalContext>) -> Result<Vec<u8>> {
    let mut data = read_update_words_default(handle, 1)?;
    match le_u32(&data, 0)? {
        0 => data.extend_from_slice(&read_update_words_default(handle, 1)?),
        1 => {
            // Windows reads maxChunkSize and map count as two scalar
            // transactions, then every key/type/value as three more.
            data.extend_from_slice(&read_update_words_default(handle, 2)?);
            let constraint_count = le_u32(&data, 8)? as usize;
            let tail_words = constraint_count
                .checked_mul(3)
                .context("constraint response overflow")?;
            if tail_words != 0 {
                data.extend_from_slice(&read_update_words_default(handle, tail_words)?);
            }
        }
        kind => anyhow::bail!("unknown handshake response kind {kind}"),
    }
    Ok(data)
}

fn ensure_device_result(data: &[u8], operation: &str) -> Result<()> {
    ensure!(data.len() >= 4, "{operation} response is truncated");
    let result = le_u32(data, 0)?;
    ensure!(
        result == 0,
        "{operation} rejected with device result 0x{result:08x}"
    );
    Ok(())
}

fn validate_stock_tmf(raw: &[u8], confirmation: &str) -> Result<Vec<u8>> {
    let actual = hex(Sha256::digest(raw).as_slice());
    ensure!(
        confirmation == STOCK_TMF_SHA256,
        "confirmation does not match pinned stock SHA-256"
    );
    ensure!(
        actual == STOCK_TMF_SHA256,
        "input is not the pinned stock 2.61 TMF ({actual})"
    );
    let (decoded, _) = inspect_tmf(raw)?;
    Ok(decoded)
}

fn validate_custom_tmf(raw: &[u8], confirmation: &str) -> Result<(String, Vec<UpdateImagePlan>)> {
    let actual = hex(Sha256::digest(raw).as_slice());
    ensure!(
        confirmation == actual,
        "custom firmware SHA-256 confirmation mismatch (actual {actual})"
    );
    ensure!(
        actual != STOCK_TMF_SHA256,
        "this is the pinned stock archive; use stock-reflash instead"
    );
    let (decoded, image_count) = inspect_tmf(raw)?;
    let archive_images = archive_update_images(&decoded)?;
    ensure!(
        archive_images.len() == image_count,
        "custom archive image plan does not cover every validated image"
    );
    ensure!(
        archive_images.len() == 10,
        "custom TT archive must contain images 0..9"
    );
    // BuildUpdateScript matches the archive against the TT's live installed
    // map. This hardware exposes only IDs 0..5; records 6..9 are validated
    // archive resources and are never sent by the official updater either.
    let images = archive_images.into_iter().take(6).collect::<Vec<_>>();
    let mut ids = std::collections::HashSet::new();
    for image in &images {
        ensure!(
            image.image_id <= 5,
            "custom recovery flashing selected an image outside device IDs 0..5"
        );
        ensure!(
            ids.insert(image.image_id),
            "custom archive contains duplicate image identifier {}",
            image.image_id
        );
    }
    Ok((actual, images))
}

fn validate_usb_read_tmf(raw: &[u8], confirmation: &str) -> Result<Vec<u8>> {
    let actual = hex(Sha256::digest(raw).as_slice());
    ensure!(
        confirmation == USB_READ_TMF_SHA256,
        "confirmation does not match pinned USB-read monitor SHA-256"
    );
    ensure!(
        actual == USB_READ_TMF_SHA256,
        "input is not the pinned USB-read monitor TMF ({actual})"
    );
    let (decoded, images) = inspect_tmf(raw)?;
    ensure!(
        images == 10,
        "monitor TMF does not contain the expected ten images"
    );
    Ok(decoded)
}

fn validate_sharc_pben_tmf(raw: &[u8], confirmation: &str) -> Result<Vec<u8>> {
    let actual = hex(Sha256::digest(raw).as_slice());
    ensure!(
        confirmation == SHARC_PBEN_TMF_SHA256,
        "confirmation does not match pinned SHARC PBEN-query SHA-256"
    );
    ensure!(
        actual == SHARC_PBEN_TMF_SHA256,
        "input is not the pinned SHARC PBEN-query TMF ({actual})"
    );
    let (decoded, images) = inspect_tmf(raw)?;
    ensure!(
        images == 10,
        "SHARC PBEN-query TMF does not contain the expected ten images"
    );
    let image = archive_update_images(&decoded)?
        .into_iter()
        .find(|image| image.image_id == 4)
        .context("SHARC PBEN-query TMF has no image 4")?;
    ensure!(
        image.payload.len() >= 0x200,
        "SHARC PBEN-query image-4 update object is truncated"
    );
    ensure!(
        hex(Sha256::digest(&image.payload[0x200..]).as_slice()) == SHARC_PBEN_IMAGE_SHA256,
        "SHARC PBEN-query image-4 payload hash mismatch"
    );
    Ok(decoded)
}

fn image4_writer_status<T: agent::Transport>(client: &mut agent::Client<T>) -> Result<Vec<u8>> {
    let status = client.command(0x401, 36)?;
    ensure!(
        status.len() == 36 && &status[..4] == b"I4W1",
        "image-4 writer status mismatch"
    );
    Ok(status)
}

fn ensure_interface_stop_safe(status: &[u8], retired: Option<&[u8]>) -> Result<()> {
    if status.len() != 64 || &status[..4] != b"P10S" {
        return Ok(());
    }
    let task_id = le_u32(status, 12)?;
    ensure!(
        le_u32(status, 24)? == le_u32(status, 28)?,
        "refusing to stop interface agent with an unfinished command"
    );
    ensure!(
        le_u32(status, 56)? == 0,
        "refusing to stop interface agent with a live rollback journal; restore first"
    );
    if task_id != 0 {
        ensure!(
            le_u32(status, 32)? == 1,
            "refusing to stop interface agent before retire"
        );
        let retired = retired.context("missing interface retirement status")?;
        ensure!(
            retired.len() == 12
                && &retired[..4] == b"P10T"
                && le_u32(retired, 4)? == task_id
                && le_u32(retired, 8)? == 1,
            "refusing to stop interface agent before worker retirement is verified"
        );
    }
    Ok(())
}

fn install_image4_via_agent(writer: &[u8], image4: &[u8], backup_directory: &Path) -> Result<()> {
    ensure!(
        hex(Sha256::digest(writer).as_slice()) == IMAGE4_WRITER_SHA256,
        "image-4 writer binary hash mismatch"
    );
    ensure!(
        image4.len() == 170_184,
        "image-4 slot envelope length mismatch"
    );
    ensure!(
        le_u32(image4, 0)? == 0x5611_2603 && le_u32(image4, 4)? == 0x0261_0000,
        "image-4 candidate slot header mismatch"
    );
    let target_crc = le_u32(image4, 8)?;
    let target_sha = hex(Sha256::digest(image4).as_slice());
    ensure!(
        le_u32(image4, 12)? == 169_672
            && matches!(target_crc, 0x62a4_3bbe | 0x3640_33d3)
            && matches!(
                target_sha.as_str(),
                IMAGE4_STOCK_SLOT_SHA256 | IMAGE4_PBEN_SLOT_SHA256
            ),
        "image-4 target is neither the exact stock nor PBEN slot"
    );
    fs::create_dir(backup_directory).with_context(|| {
        format!(
            "create new backup directory {} (it must not already exist)",
            backup_directory.display()
        )
    })?;
    let handle = open_tt()?;
    let mut client = agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(10)));
    let initial = client.status()?;
    ensure!(
        initial.state == 0
            && initial.error == 0
            && initial.agent_state == 0
            && initial.last_fault == 0,
        "loader is not clean and idle: {initial:?}"
    );
    client.upload(writer)?;
    client.start()?;
    let result = (|| -> Result<()> {
        let loader_info = client.info()?;
        ensure!(
            loader_info.features & 1 != 0,
            "installed loader lacks command-OUT support"
        );
        let info = client.command(0x400, 32)?;
        ensure!(
            info.len() == 32
                && &info[..4] == b"I4W1"
                && le_u32(&info, 8)? == 0x29000
                && le_u32(&info, 12)? == 0x50000
                && le_u32(&info, 16)? == 169_672
                && le_u32(&info, 20)? == 0x62a4_3bbe
                && le_u32(&info, 24)? == 0x3640_33d3,
            "image-4 writer capability mismatch"
        );
        let mut original = Vec::with_capacity(image4.len());
        for packet in 0..image4.len().div_ceil(64) {
            let wanted = (image4.len() - original.len()).min(64);
            original.extend_from_slice(&client.command(0x5000 + u16::try_from(packet)?, wanted)?);
        }
        let active_crc = le_u32(&original, 8)?;
        let active_sha = hex(Sha256::digest(&original).as_slice());
        ensure!(
            original.len() == image4.len()
                && le_u32(&original, 0)? == 0x5611_2603
                && le_u32(&original, 4)? == 0x0261_0000
                && le_u32(&original, 12)? == 169_672
                && matches!(active_crc, 0x62a4_3bbe | 0x3640_33d3)
                && matches!(
                    active_sha.as_str(),
                    IMAGE4_STOCK_SLOT_SHA256 | IMAGE4_PBEN_SLOT_SHA256
                ),
            "live image-4 slot is neither exact stock nor exact PBEN"
        );
        ensure!(
            active_sha != target_sha,
            "target image-4 slot is already active"
        );
        let backup = backup_directory.join("image-04-prewrite-slot.bin");
        let mut out = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&backup)?;
        out.write_all(&original)?;
        out.sync_all()?;
        let mut manifest = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(backup_directory.join("manifest.txt"))?;
        writeln!(
            manifest,
            "slot_sha256={}",
            hex(Sha256::digest(&original).as_slice())
        )?;
        writeln!(
            manifest,
            "payload_sha256={}",
            hex(Sha256::digest(&original[0x200..]).as_slice())
        )?;
        writeln!(manifest, "target_slot_sha256={target_sha}")?;
        manifest.sync_all()?;
        let mut begin = Vec::new();
        begin.extend_from_slice(&(image4.len() as u32).to_le_bytes());
        begin.extend_from_slice(&target_crc.to_le_bytes());
        begin.extend_from_slice(&active_crc.to_le_bytes());
        client.command_output_after_v2_check(0x402, &begin)?;
        for (sequence, chunk) in image4.chunks(56).enumerate() {
            let mut frame = Vec::with_capacity(64);
            frame.extend_from_slice(&(u32::try_from(sequence * 56)?).to_le_bytes());
            frame.extend_from_slice(&(u32::try_from(chunk.len())?).to_le_bytes());
            frame.extend_from_slice(chunk);
            client.command_output_after_v2_check(0x403, &frame)?;
        }
        client.command_output_after_v2_check(0x404, &0x3446_5256u32.to_le_bytes())?;
        let verified = image4_writer_status(&mut client)?;
        let verified_words = (4..36)
            .step_by(4)
            .map(|offset| le_u32(&verified, offset))
            .collect::<Result<Vec<_>>>()?;
        ensure!(
            le_u32(&verified, 4)? == 2
                && le_u32(&verified, 8)? == 0
                && le_u32(&verified, 16)? == image4.len() as u32
                && le_u32(&verified, 20)? == target_crc
                && le_u32(&verified, 24)? == target_crc,
            "staged image-4 verification failed: words={verified_words:08x?}"
        );
        client.command_output_after_v2_check(0x405, &0x344d_4f43u32.to_le_bytes())?;
        let committed = image4_writer_status(&mut client)?;
        ensure!(
            le_u32(&committed, 4)? == 3 && le_u32(&committed, 8)? == 0,
            "image-4 commit failed"
        );
        let mut readback = Vec::with_capacity(image4.len());
        for packet in 0..image4.len().div_ceil(64) {
            let wanted = (image4.len() - readback.len()).min(64);
            readback.extend_from_slice(&client.command(0x5000 + u16::try_from(packet)?, wanted)?);
        }
        ensure!(
            readback == image4,
            "committed image-4 readback differs byte-for-byte"
        );
        Ok(())
    })();
    if result.is_err() {
        let _ = client.command_output_after_v2_check(0x406, &0x3454_4241u32.to_le_bytes());
    }
    let stopped = client.stop();
    match (result, stopped) {
        (Ok(()), Ok(_)) => Ok(()),
        (Err(e), _) => Err(e),
        (Ok(()), Err(e)) => Err(e),
    }
}

fn open_tt() -> Result<DeviceHandle<GlobalContext>> {
    rusb::open_device_with_vid_pid(VID, PID_TT)
        .context("AMPLIFi TT 0e41:5064 not found or permission denied")
}

fn with_monitor<T>(
    transcript: Option<&Path>,
    operation: impl FnOnce(&mut monitor::Client<monitor::UsbTransport<'_>>) -> Result<T>,
) -> Result<T> {
    let handle = open_tt()?;
    let mut client = monitor::Client::new(monitor::UsbTransport {
        handle: &handle,
        timeout: TIMEOUT,
    });
    let result = operation(&mut client);
    let transcript_result = transcript.map_or(Ok(()), |path| client.write_transcript(path));
    match (result, transcript_result) {
        (Ok(value), Ok(())) => Ok(value),
        (Err(error), Ok(())) => Err(error),
        (Ok(_), Err(error)) => Err(error),
        (Err(operation), Err(logging)) => Err(operation.context(format!(
            "monitor operation failed and transcript logging also failed: {logging:#}"
        ))),
    }
}

fn tone_version(handle: &DeviceHandle<GlobalContext>) -> Result<(u32, String)> {
    let mut data = [0_u8; 4];
    let count = handle
        .read_control(0xc0, REQUEST_TONEMATCH_VERSION, 0, 0, &mut data, TIMEOUT)
        .context("TONEMATCH_CMD_VERSION failed")?;
    ensure!(
        count == data.len(),
        "expected 4 version bytes, received {count}"
    );
    let raw = u32::from_le_bytes(data);
    let formatted = format!("{}.{}{}", raw >> 24, (raw >> 20) & 0xf, (raw >> 16) & 0xf);
    Ok((raw, formatted))
}

fn parse_address(value: &str) -> Result<u32> {
    let value = value.strip_prefix("0x").unwrap_or(value);
    u32::from_str_radix(value, 16).with_context(|| format!("invalid hexadecimal address {value}"))
}

fn parse_sha256(value: &str) -> Result<[u8; 32]> {
    ensure!(
        value.len() == 64,
        "SHA-256 confirmation must contain 64 hex digits"
    );
    let mut result = [0_u8; 32];
    for (index, byte) in result.iter_mut().enumerate() {
        *byte = u8::from_str_radix(&value[index * 2..index * 2 + 2], 16)
            .with_context(|| format!("invalid SHA-256 confirmation {value:?}"))?;
    }
    Ok(result)
}

fn memory_read(
    handle: &DeviceHandle<GlobalContext>,
    address: u32,
    length: usize,
) -> Result<Vec<u8>> {
    validate_control_transfer_len(length)?;
    ensure!(length != 0, "memory read length must be nonzero");
    let mut data = [0_u8; MAX_CONTROL_TRANSFER];
    let count = handle
        .read_control(
            0xc0,
            REQUEST_TONEMATCH_VERSION,
            (address >> 16) as u16,
            address as u16,
            &mut data[..length],
            TIMEOUT,
        )
        .context("custom memory read failed")?;
    ensure!(count == length, "short custom memory read: {count}");
    Ok(data[..count].to_vec())
}

fn ensure_v2_confirmation(confirmation: &str) -> Result<()> {
    ensure!(
        confirmation == USB_READ_V2_TMF_SHA256,
        "custom bridge command is disabled unless --confirm-bridge-sha256 exactly equals the corrected v2 TMF SHA-256"
    );
    Err(anyhow::anyhow!(
        "custom v2 request-1 bridge is live-disproven and disabled: its first self-test transfer timed out and wedged front-panel control until reboot"
    ))
}

fn monitor_self_test(handle: &DeviceHandle<GlobalContext>) -> Result<()> {
    let entry = memory_read(
        handle,
        USB_READ_V2_ENTRY_ADDRESS,
        USB_READ_V2_ENTRY_BYTES.len(),
    )?;
    ensure!(
        entry == USB_READ_V2_ENTRY_BYTES,
        "v2 entry mismatch: expected {}, received {}",
        hex(USB_READ_V2_ENTRY_BYTES),
        hex(&entry)
    );
    let copy = memory_read(
        handle,
        USB_READ_V2_COPY_ADDRESS,
        USB_READ_V2_COPY_BYTES.len(),
    )?;
    ensure!(
        copy == USB_READ_V2_COPY_BYTES,
        "v2 copy mismatch: expected {}, received {}",
        hex(USB_READ_V2_COPY_BYTES),
        hex(&copy)
    );
    Ok(())
}

fn validate_control_transfer_len(len: usize) -> Result<()> {
    ensure!(
        len <= MAX_CONTROL_TRANSFER,
        "control transfer length {len} exceeds safe maximum {MAX_CONTROL_TRANSFER}"
    );
    Ok(())
}

fn write_update_stream(handle: &DeviceHandle<GlobalContext>, data: &[u8]) -> Result<()> {
    validate_control_transfer_len(data.len())?;
    let count = handle
        .write_control(0x40, REQUEST_UPDATE_STREAM, 0, 0, data, TIMEOUT)
        .context("update transport write failed")?;
    ensure!(count == data.len(), "short update transport write: {count}");
    Ok(())
}

fn write_update_transaction(handle: &DeviceHandle<GlobalContext>, data: &[u8]) -> Result<()> {
    ensure!(!data.is_empty(), "update transaction cannot be empty");
    for packet in data.chunks(MAX_CONTROL_TRANSFER) {
        write_update_stream(handle, packet)?;
    }
    Ok(())
}

fn write_update_segments(
    handle: &DeviceHandle<GlobalContext>,
    segments: impl IntoIterator<Item = impl AsRef<[u8]>>,
) -> Result<()> {
    for segment in segments {
        let segment = segment.as_ref();
        ensure!(!segment.is_empty(), "update segment cannot be empty");
        write_update_stream(handle, segment)?;
    }
    Ok(())
}

fn read_update_stream(handle: &DeviceHandle<GlobalContext>) -> Result<Vec<u8>> {
    let mut data = [0_u8; MAX_CONTROL_TRANSFER];
    let count = handle
        .read_control(0xc0, REQUEST_UPDATE_STREAM, 0, 0, &mut data, TIMEOUT)
        .context("update transport read failed")?;
    Ok(data[..count].to_vec())
}

fn read_update_exact(handle: &DeviceHandle<GlobalContext>, len: usize) -> Result<Vec<u8>> {
    read_update_exact_with_timeout(handle, len, UPDATE_REPLY_TIMEOUT)
}

fn read_update_bytes(handle: &DeviceHandle<GlobalContext>, count: usize) -> Result<Vec<u8>> {
    let mut data = Vec::with_capacity(count);
    for _ in 0..count {
        // ProtocolInfo uses a four-byte destination stride but a one-byte wire
        // width. Windows therefore performs one request-0x68 IN transfer for
        // each byte and zero-extends it into the host structure.
        data.extend_from_slice(&read_update_exact(handle, 1)?);
    }
    Ok(data)
}

fn read_update_words(
    handle: &DeviceHandle<GlobalContext>,
    count: usize,
    timeout: Duration,
) -> Result<Vec<u8>> {
    let mut data = Vec::with_capacity(count.saturating_mul(4));
    for _ in 0..count {
        // Windows scalar deserialization (FUN_004c6ee0, width 4/count 1)
        // performs one request-0x68 IN control transfer per word. Preserve
        // those EP0 boundaries because recovery signals its event after every
        // nonempty stream read.
        data.extend_from_slice(&read_update_exact_with_timeout(handle, 4, timeout)?);
    }
    Ok(data)
}

fn read_update_words_default(
    handle: &DeviceHandle<GlobalContext>,
    count: usize,
) -> Result<Vec<u8>> {
    read_update_words(handle, count, UPDATE_REPLY_TIMEOUT)
}

fn editor_transaction(
    handle: &DeviceHandle<GlobalContext>,
    command: u32,
    body: &[u8],
) -> Result<Vec<u8>> {
    let request = editor_request(command, body)?;
    write_update_transaction(handle, &request)?;

    let header = read_update_exact_with_timeout(handle, 8, Duration::from_secs(5))?;
    let body_len = parse_editor_response_header(&header)?;
    read_update_exact_with_timeout(handle, body_len, Duration::from_secs(10))
}

fn librarian_scalar_transaction(
    handle: &DeviceHandle<GlobalContext>,
    command: librarian::Command,
    body: &[u8],
) -> Result<Vec<u8>> {
    let request = librarian::request(command, body)?;
    write_update_transaction(handle, &request)?;

    // The ring-backed request-0x68 adapter may return only the bytes currently
    // available. Match the firmware producer's scalar boundaries exactly and
    // consume the complete transaction without pausing between reads.
    let message_type = read_update_exact_with_timeout(handle, 4, Duration::from_secs(5))?;
    let message_type_raw = le_u32(&message_type, 0)?;
    ensure!(
        message_type_raw == librarian::MESSAGE_TYPE_SYNC,
        "librarian response is not synchronous type 1: raw=0x{message_type_raw:08x} bytes={}",
        hex(&message_type)
    );
    let length = read_update_exact_with_timeout(handle, 4, Duration::from_secs(5))?;
    ensure!(
        le_u32(&length, 0)? == 4,
        "librarian scalar response length is not four bytes"
    );
    read_update_exact_with_timeout(handle, 4, Duration::from_secs(5))
}

fn read_librarian_exact(
    handle: &DeviceHandle<GlobalContext>,
    len: usize,
    timeout: Duration,
) -> Result<Vec<u8>> {
    ensure!(
        len <= librarian::MAX_PRESET_BYTES,
        "librarian read exceeds bound"
    );
    let deadline = Instant::now() + timeout;
    let mut result = Vec::with_capacity(len);
    while result.len() < len {
        let request_len = (len - result.len()).min(MAX_CONTROL_TRANSFER);
        let mut packet = [0_u8; MAX_CONTROL_TRANSFER];
        match handle.read_control(
            0xc0,
            REQUEST_UPDATE_STREAM,
            0,
            0,
            &mut packet[..request_len],
            TIMEOUT,
        ) {
            Ok(0) if Instant::now() < deadline => thread::sleep(UPDATE_POLL_INTERVAL),
            Ok(0) => bail!(
                "librarian read timed out after {} of {len} bytes",
                result.len()
            ),
            Ok(count) => result.extend_from_slice(&packet[..count]),
            Err(rusb::Error::Timeout) if Instant::now() < deadline => {
                thread::sleep(UPDATE_POLL_INTERVAL)
            }
            Err(error) => return Err(error).context("librarian transport read failed"),
        }
    }
    Ok(result)
}

fn librarian_response_length(handle: &DeviceHandle<GlobalContext>) -> Result<usize> {
    let header = read_librarian_exact(handle, 8, Duration::from_secs(5))?;
    ensure!(
        le_u32(&header, 0)? == librarian::MESSAGE_TYPE_SYNC,
        "librarian response is not synchronous type 1"
    );
    let length = usize::try_from(le_u32(&header, 4)?).context("librarian length overflow")?;
    ensure!(
        length <= librarian::MAX_PRESET_BYTES,
        "librarian response exceeds bound"
    );
    Ok(length)
}

fn librarian_preset_info(
    handle: &DeviceHandle<GlobalContext>,
    index: u32,
) -> Result<librarian::PresetInfo> {
    write_update_transaction(
        handle,
        &librarian::indexed(librarian::Command::PresetInfo, index)?,
    )?;
    let length = librarian_response_length(handle)?;
    ensure!(
        (24..=92).contains(&length),
        "preset-info response length is invalid"
    );
    let body = read_librarian_exact(handle, length, Duration::from_secs(10))?;
    librarian::result_info_response(&body, "preset info")
}

fn librarian_preset_file(
    handle: &DeviceHandle<GlobalContext>,
    index: u32,
    expected_size: u32,
) -> Result<Vec<u8>> {
    let size = usize::try_from(expected_size).context("preset size overflow")?;
    ensure!(
        size > 0 && size <= librarian::MAX_PRESET_BYTES - 4,
        "preset size is invalid"
    );
    write_update_transaction(
        handle,
        &librarian::indexed(librarian::Command::GetPresetFile, index)?,
    )?;
    let length = librarian_response_length(handle)?;
    ensure!(
        length == size + 4,
        "preset download envelope length mismatch"
    );
    let result = read_librarian_exact(handle, 4, Duration::from_secs(5))?;
    librarian::result_response(&result, "preset download")?;
    read_librarian_exact(handle, size, Duration::from_secs(30))
}

#[derive(Clone, Copy)]
struct LibrarianAgentCapabilities {
    protocol: u32,
    features: u32,
}

fn librarian_agent_capabilities<T: agent::Transport>(
    client: &mut agent::Client<T>,
) -> Result<LibrarianAgentCapabilities> {
    let data = client.command(0x302, 20)?;
    let protocol = le_u32(&data, 4)?;
    let features = le_u32(&data, 16)?;
    ensure!(
        data.len() == 20
            && &data[..4] == b"LBR1"
            && matches!((protocol, features), (2, 7) | (3, 15) | (4, 31))
            && le_u32(&data, 8)? == 100
            && le_u32(&data, 12)? == librarian::AGENT_CHUNK_BYTES as u32,
        "active agent is not a recognized asynchronous librarian"
    );
    let prepared = client.command(0x303, 12)?;
    ensure!(
        prepared.len() == 12
            && &prepared[..4] == b"LBRW"
            && le_u32(&prepared, 4)? == 0
            && (1..16).contains(&le_u32(&prepared, 8)?),
        "v16 librarian worker preparation failed"
    );
    Ok(LibrarianAgentCapabilities { protocol, features })
}

fn librarian_agent_transaction() -> Result<u32> {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)?
        .subsec_nanos();
    let value = nanos ^ std::process::id() ^ 0x4c42_5231;
    Ok(if value == 0 { 1 } else { value })
}

fn librarian_agent_chunk<T: agent::Transport>(
    client: &mut agent::Client<T>,
    request: librarian::AgentReadRequest,
) -> Result<librarian::AgentReadResponse> {
    client.command_output(0x300, &request.encode()?)?;
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        let status = client.command(0x304, 32)?;
        ensure!(
            status.len() == 32 && &status[..4] == b"LBRT",
            "v16 status ABI mismatch"
        );
        let pending = le_u32(&status, 4)?;
        let busy = le_u32(&status, 8)?;
        let response_length = usize::try_from(le_u32(&status, 12)?)?;
        let task_id = le_u32(&status, 16)?;
        let shutdown = le_u32(&status, 20)?;
        let retired = le_u32(&status, 24)?;
        ensure!(
            pending <= 1
                && busy <= 1
                && response_length <= 64
                && (1..16).contains(&task_id)
                && shutdown == 0
                && retired == 0,
            "v16 worker status is invalid"
        );
        if pending == 0 && busy == 0 && response_length >= 32 {
            return librarian::AgentReadResponse::decode(&client.command(0x301, 64)?, request);
        }
        ensure!(Instant::now() < deadline, "v16 librarian worker timed out");
        thread::sleep(Duration::from_millis(10));
    }
}

fn librarian_agent_info_v16<T: agent::Transport>(
    client: &mut agent::Client<T>,
    index: u32,
) -> Result<librarian::PresetInfo> {
    let transaction = librarian_agent_transaction()?;
    let mut object = Vec::new();
    let mut total: Option<u32> = None;
    let mut offset = 0_u32;
    loop {
        let wanted = match total {
            None => 24,
            Some(total) => (total - offset).min(librarian::AGENT_CHUNK_BYTES as u32),
        };
        if wanted == 0 {
            break;
        }
        let request = librarian::AgentReadRequest {
            transaction,
            operation: librarian::AgentReadOperation::PresetInfo,
            index,
            offset,
            length: wanted,
        };
        let response = librarian_agent_chunk(client, request)?;
        ensure!(
            response.result == 0,
            "v16 librarian result {}",
            response.result
        );
        ensure!(
            response.payload.len() == wanted as usize,
            "v16 librarian returned a short metadata chunk"
        );
        if let Some(expected) = total {
            ensure!(
                response.total_length == expected,
                "metadata total changed mid-read"
            );
        } else {
            ensure!(
                (24..=92).contains(&response.total_length),
                "metadata total is outside firmware bounds"
            );
            total = Some(response.total_length);
        }
        object.extend_from_slice(&response.payload);
        offset += wanted;
    }
    ensure!(Some(offset) == total, "metadata acquisition ended early");
    librarian::result_info_response(&object, "v16 preset info")
}

fn librarian_agent_file_v16<T: agent::Transport>(
    client: &mut agent::Client<T>,
    index: u32,
    total: u32,
) -> Result<Vec<u8>> {
    ensure!(
        total > 0 && total <= 4096,
        "v16 working preset size is invalid"
    );
    let transaction = librarian_agent_transaction()?;
    let mut result = Vec::with_capacity(total as usize);
    let mut offset = 0_u32;
    while offset < total {
        let wanted = (total - offset).min(librarian::AGENT_CHUNK_BYTES as u32);
        let request = librarian::AgentReadRequest {
            transaction,
            operation: librarian::AgentReadOperation::PresetFileChunk,
            index,
            offset,
            length: wanted,
        };
        let response = librarian_agent_chunk(client, request)?;
        ensure!(
            response.result == 0,
            "v16 preset read result {}",
            response.result
        );
        ensure!(
            response.total_length == total,
            "preset size changed mid-read"
        );
        ensure!(
            response.payload.len() == wanted as usize,
            "v16 librarian returned a short preset chunk"
        );
        result.extend_from_slice(&response.payload);
        offset += wanted;
    }
    Ok(result)
}

fn librarian_agent_acquire_raw_bank<T: agent::Transport>(
    client: &mut agent::Client<T>,
) -> Result<(Vec<librarian::PresetInfo>, Vec<Vec<u8>>)> {
    let mut infos = Vec::with_capacity(100);
    let mut files = Vec::with_capacity(100);
    for slot in 0..100 {
        let before = librarian_agent_info_v16(client, slot)?;
        let data = librarian_agent_file_v16(client, slot, before.file_size)?;
        let after = librarian_agent_info_v16(client, slot)?;
        ensure!(before == after, "preset {slot} changed during acquisition");
        infos.push(before);
        files.push(data);
    }
    Ok((infos, files))
}

fn librarian_agent_upload_cancel<T: agent::Transport>(
    client: &mut agent::Client<T>,
    transaction: u32,
) {
    let mut frame = [0_u8; 12];
    frame[..4].copy_from_slice(b"LBWA");
    frame[4..8].copy_from_slice(&1_u32.to_le_bytes());
    frame[8..12].copy_from_slice(&transaction.to_le_bytes());
    let _ = client.command_output(0x30a, &frame);
}

fn librarian_agent_upload_clear<T: agent::Transport>(
    client: &mut agent::Client<T>,
    transaction: u32,
) -> Result<()> {
    let mut frame = [0_u8; 12];
    frame[..4].copy_from_slice(b"LBWC");
    frame[4..8].copy_from_slice(&1_u32.to_le_bytes());
    frame[8..12].copy_from_slice(&transaction.to_le_bytes());
    client.command_output(0x309, &frame)
}

fn librarian_agent_upload_once<T: agent::Transport>(
    client: &mut agent::Client<T>,
    index: u32,
    data: &[u8],
) -> Result<()> {
    let report = librarian::decode_raw_preset(data)?;
    ensure!(
        librarian::encode_raw_preset(&report)? == data,
        "upload candidate is not a lossless raw preset"
    );
    let transaction = librarian_agent_transaction()?;
    let expected_crc = crc32fast::hash(data);
    let begin = librarian::AgentUploadBegin {
        transaction,
        index,
        total_length: u32::try_from(data.len())?,
        payload_crc32: expected_crc,
    }
    .encode()?;
    client.command_output(0x306, &begin)?;
    let result = (|| -> Result<()> {
        let deadline = Instant::now() + Duration::from_secs(30);
        loop {
            let status = client.command(0x308, 40)?;
            ensure!(
                status.len() == 40
                    && &status[..4] == b"LBWS"
                    && le_u32(&status, 4)? == transaction
                    && le_u32(&status, 8)? == index
                    && le_u32(&status, 12)? as usize == data.len(),
                "v17 upload status correlation mismatch"
            );
            let received = usize::try_from(le_u32(&status, 16)?)?;
            let consumed = usize::try_from(le_u32(&status, 20)?)?;
            let buffered = usize::try_from(le_u32(&status, 24)?)?;
            let busy = le_u32(&status, 28)?;
            let response_length = le_u32(&status, 32)?;
            ensure!(
                received <= data.len()
                    && consumed <= received
                    && buffered <= librarian::AGENT_UPLOAD_CHUNK_BYTES
                    && busy <= 1
                    && matches!(response_length, 0 | 24),
                "v17 upload status is invalid"
            );
            if busy == 1 && buffered == 0 && received < data.len() {
                let end = (received + librarian::AGENT_UPLOAD_CHUNK_BYTES).min(data.len());
                let chunk = librarian::AgentUploadChunk {
                    transaction,
                    offset: u32::try_from(received)?,
                    payload: &data[received..end],
                }
                .encode()?;
                client.command_output(0x307, &chunk)?;
            } else if busy == 0 && response_length == 24 {
                let response = client.command(0x301, 64)?;
                ensure!(
                    response.len() == 24
                        && &response[..4] == b"LBWU"
                        && le_u32(&response, 4)? == 1
                        && le_u32(&response, 8)? == transaction
                        && le_u32(&response, 12)? as i32 == 0
                        && le_u32(&response, 16)? as usize == data.len()
                        && le_u32(&response, 20)? == expected_crc,
                    "v17 stock upload did not verify"
                );
                return Ok(());
            }
            ensure!(Instant::now() < deadline, "v17 stock upload timed out");
            thread::sleep(Duration::from_millis(2));
        }
    })();
    if result.is_err() {
        librarian_agent_upload_cancel(client, transaction);
        let deadline = Instant::now() + Duration::from_secs(5);
        while Instant::now() < deadline {
            if let Ok(status) = client.command(0x308, 40)
                && status.len() == 40
                && le_u32(&status, 28).ok() == Some(0)
                && le_u32(&status, 32).ok() == Some(24)
            {
                break;
            }
            thread::sleep(Duration::from_millis(5));
        }
    }
    let clear = librarian_agent_upload_clear(client, transaction);
    match (result, clear) {
        (Ok(()), Ok(())) => Ok(()),
        (Err(primary), Ok(())) => Err(primary),
        (Ok(()), Err(cleanup)) => {
            Err(cleanup).context("upload succeeded but transaction clear failed")
        }
        (Err(primary), Err(cleanup)) => {
            bail!("upload failed: {primary:#}; transaction clear also failed: {cleanup:#}")
        }
    }
}

fn librarian_agent_selection<T: agent::Transport>(client: &mut agent::Client<T>) -> Result<u32> {
    let data = client.command(0x30c, 12)?;
    ensure!(
        data.len() == 12 && &data[..4] == b"LBSL" && le_u32(&data, 4)? == 1,
        "v18 selection ABI mismatch"
    );
    let selection = le_u32(&data, 8)?;
    ensure!(selection < 100, "v18 selection exceeds TT bank");
    Ok(selection)
}

fn librarian_agent_bank_operation<T: agent::Transport>(
    client: &mut agent::Client<T>,
    operation: librarian::AgentBankOperation,
    source: u32,
    destination: u32,
) -> Result<librarian::AgentBankResponse> {
    let request = librarian::AgentBankRequest {
        transaction: librarian_agent_transaction()?,
        operation,
        source,
        destination,
    };
    client.command_output(0x30b, &request.encode()?)?;
    let deadline = Instant::now() + Duration::from_secs(30);
    loop {
        let status = client.command(0x304, 32)?;
        ensure!(
            status.len() == 32 && &status[..4] == b"LBRT",
            "v18 worker status ABI mismatch"
        );
        let pending = le_u32(&status, 4)?;
        let busy = le_u32(&status, 8)?;
        let response_length = le_u32(&status, 12)?;
        ensure!(
            pending <= 1 && busy <= 1 && response_length <= 64,
            "v18 worker status invalid"
        );
        if pending == 0 && busy == 0 && response_length == 24 {
            let response =
                librarian::AgentBankResponse::decode(&client.command(0x301, 64)?, request)?;
            ensure!(
                response.result == 0,
                "stock bank operation failed with {}",
                response.result
            );
            return Ok(response);
        }
        ensure!(Instant::now() < deadline, "v18 bank operation timed out");
        thread::sleep(Duration::from_millis(10));
    }
}

fn librarian_agent_retire<T: agent::Transport>(
    client: &mut agent::Client<T>,
) -> Result<agent::Status> {
    let reply = client.command(0x305, 8)?;
    ensure!(
        reply.len() == 8 && &reply[..4] == b"LBRX" && le_u32(&reply, 4)? < 16,
        "librarian retire acknowledgement is invalid"
    );
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        let status = client.command(0x304, 32)?;
        ensure!(
            status.len() == 32 && &status[..4] == b"LBRT",
            "librarian status ABI mismatch"
        );
        ensure!(
            le_u32(&status, 4)? == 0 && le_u32(&status, 8)? == 0 && le_u32(&status, 20)? == 1,
            "librarian worker was not idle during retirement"
        );
        if le_u32(&status, 24)? == 1 && le_u32(&status, 28)? == 1 {
            break;
        }
        ensure!(
            Instant::now() < deadline,
            "librarian worker retirement timed out"
        );
        thread::sleep(Duration::from_millis(10));
    }
    let status = client.stop()?;
    ensure!(
        status.state == 0 && status.error == 0,
        "librarian loader stop failed"
    );
    Ok(status)
}

fn load_exact_librarian_v17<T: agent::Transport>(
    client: &mut agent::Client<T>,
    agent_path: &Path,
    confirmation: &str,
) -> Result<Vec<u8>> {
    ensure!(
        confirmation == LIBRARIAN_V17_SHA256,
        "confirmation is not the accepted v17 SHA-256"
    );
    let bytes =
        fs::read(agent_path).with_context(|| format!("read agent {}", agent_path.display()))?;
    ensure!(
        hex(&Sha256::digest(&bytes)) == LIBRARIAN_V17_SHA256,
        "v17 agent file SHA-256 mismatch"
    );
    let initial = client.status()?;
    ensure!(
        initial.state == 0 && initial.error == 0 && initial.last_fault == 0,
        "loader is not clean and idle before v17"
    );
    client.upload(&bytes)?;
    client.start()?;
    let caps = librarian_agent_capabilities(client)?;
    ensure!(
        caps.protocol == 3 && caps.features == 15,
        "active agent lacks v17 upload ABI"
    );
    Ok(bytes)
}

fn load_exact_librarian_v18<T: agent::Transport>(
    client: &mut agent::Client<T>,
    agent_path: &Path,
    confirmation: &str,
) -> Result<Vec<u8>> {
    ensure!(
        confirmation == LIBRARIAN_V18_SHA256,
        "confirmation is not the accepted v18 SHA-256"
    );
    let bytes =
        fs::read(agent_path).with_context(|| format!("read agent {}", agent_path.display()))?;
    ensure!(
        hex(&Sha256::digest(&bytes)) == LIBRARIAN_V18_SHA256,
        "v18 agent file SHA-256 mismatch"
    );
    let initial = client.status()?;
    ensure!(
        initial.state == 0 && initial.error == 0 && initial.last_fault == 0,
        "loader is not clean and idle before v18"
    );
    client.upload(&bytes)?;
    client.start()?;
    let caps = librarian_agent_capabilities(client)?;
    ensure!(
        caps.protocol == 4 && caps.features == 31,
        "active agent lacks v18 bank-operation ABI"
    );
    Ok(bytes)
}

fn editor_request(command: u32, body: &[u8]) -> Result<Vec<u8>> {
    ensure!(body.len() <= 4096, "editor request body exceeds 4096 bytes");
    let mut request = Vec::with_capacity(8 + body.len());
    request.extend_from_slice(&command.to_le_bytes());
    // This is an input-message type, not a byte count.  Every synchronous
    // command in ToneMatchEdit_Remote::DoCommandCommon passes enum value 1.
    request.extend_from_slice(&EDITOR_MESSAGE_TYPE_SYNC.to_le_bytes());
    request.extend_from_slice(body);
    Ok(request)
}

fn parse_editor_response_header(header: &[u8]) -> Result<usize> {
    ensure!(
        header.len() == 8,
        "editor response header must be eight bytes"
    );
    let message_type = le_u32(header, 0)?;
    let body_len =
        usize::try_from(le_u32(header, 4)?).context("editor response length overflow")?;
    ensure!(
        message_type == EDITOR_MESSAGE_TYPE_SYNC,
        "editor response message type {message_type} is not synchronous type 1"
    );
    ensure!(body_len <= 65_536, "editor response exceeds 65536 bytes");
    Ok(body_len)
}

fn editor_handshake(handle: &DeviceHandle<GlobalContext>, symbol_table: &[u8]) -> Result<()> {
    // The official FirmwareServiceInterfaceBase passes the raw symbol table to
    // DoHandshake; ToneMatchEdit_Remote reduces it to this CRC32 word.
    let crc = crc32fast::hash(symbol_table);
    let response = editor_transaction(handle, 4, &crc.to_le_bytes())?;
    editor_result(&response, 4, "editor symbol-table handshake")
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct EditorTypedValue {
    type_tag: u32,
    value_bits: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct EditorRestoreJournal {
    slot: u32,
    parameter: u32,
    original: EditorTypedValue,
}

impl EditorRestoreJournal {
    fn encode(self) -> Vec<u8> {
        let mut data = Vec::with_capacity(28);
        data.extend_from_slice(EDITOR_JOURNAL_MAGIC);
        data.extend_from_slice(&EDITOR_JOURNAL_VERSION.to_le_bytes());
        data.extend_from_slice(&self.slot.to_le_bytes());
        data.extend_from_slice(&self.parameter.to_le_bytes());
        data.extend_from_slice(&self.original.type_tag.to_le_bytes());
        data.extend_from_slice(&self.original.value_bits.to_le_bytes());
        let crc = crc32fast::hash(&data);
        data.extend_from_slice(&crc.to_le_bytes());
        data
    }

    fn decode(data: &[u8]) -> Result<Self> {
        ensure!(data.len() == 28, "editor restore journal must be 28 bytes");
        ensure!(
            &data[..4] == EDITOR_JOURNAL_MAGIC,
            "invalid editor restore journal magic"
        );
        ensure!(
            le_u32(data, 4)? == EDITOR_JOURNAL_VERSION,
            "unsupported editor restore journal version"
        );
        ensure!(
            crc32fast::hash(&data[..24]) == le_u32(data, 24)?,
            "editor restore journal CRC mismatch"
        );
        Ok(Self {
            slot: le_u32(data, 8)?,
            parameter: le_u32(data, 12)?,
            original: EditorTypedValue {
                type_tag: le_u32(data, 16)?,
                value_bits: le_u32(data, 20)?,
            },
        })
    }

    fn create(self, path: &Path) -> Result<()> {
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(path)
            .with_context(|| format!("create new restore journal {} (refusing to overwrite an existing recovery record)", path.display()))?;
        file.write_all(&self.encode())
            .with_context(|| format!("write restore journal {}", path.display()))?;
        file.sync_all()
            .with_context(|| format!("sync restore journal {}", path.display()))
    }

    fn load(path: &Path) -> Result<Self> {
        let data =
            fs::read(path).with_context(|| format!("read restore journal {}", path.display()))?;
        Self::decode(&data)
    }
}

fn restore_editor_journal(
    handle: &DeviceHandle<GlobalContext>,
    journal_path: &Path,
    journal: EditorRestoreJournal,
) -> Result<()> {
    restore_editor_journal_with(
        journal_path,
        journal,
        |slot, parameter, value| editor_set_param(handle, slot, parameter, value),
        |slot, parameter| editor_get_param(handle, slot, parameter),
    )
}

fn restore_editor_journal_with<Set, Get>(
    journal_path: &Path,
    journal: EditorRestoreJournal,
    mut set: Set,
    mut get: Get,
) -> Result<()>
where
    Set: FnMut(u32, u32, EditorTypedValue) -> Result<()>,
    Get: FnMut(u32, u32) -> Result<EditorTypedValue>,
{
    set(journal.slot, journal.parameter, journal.original)
        .context("CRITICAL: failed to restore the journaled DSP parameter")?;
    let restored =
        get(journal.slot, journal.parameter).context("journaled restore could not be read back")?;
    ensure!(
        restored == journal.original,
        "journaled restore readback does not match the original value"
    );
    fs::remove_file(journal_path).with_context(|| {
        format!(
            "restored successfully but could not remove journal {}",
            journal_path.display()
        )
    })
}

fn editor_change_restore_with<Get, Set>(
    journal_path: &Path,
    slot: u32,
    parameter: u32,
    changed_bits: u32,
    mut get: Get,
    mut set: Set,
) -> Result<EditorTypedValue>
where
    Get: FnMut(u32, u32) -> Result<EditorTypedValue>,
    Set: FnMut(u32, u32, EditorTypedValue) -> Result<()>,
{
    let original = get(slot, parameter).context("read original DSP parameter")?;
    let changed = EditorTypedValue {
        type_tag: original.type_tag,
        value_bits: changed_bits,
    };
    ensure!(changed != original, "requested value is already active");
    let journal = EditorRestoreJournal {
        slot,
        parameter,
        original,
    };
    journal.create(journal_path)?;
    set(slot, parameter, changed).context("parameter change failed; restore journal retained")?;
    let changed_readback = get(slot, parameter);

    // Always attempt restoration after a successful change, even if the
    // changed-value readback failed. The journal is deleted only after exact
    // restored-value readback.
    restore_editor_journal_with(journal_path, journal, &mut set, &mut get)?;

    let changed_readback = changed_readback
        .context("change readback failed; original value was nevertheless restored and verified")?;
    ensure!(
        changed_readback == changed,
        "changed value did not verify; original value was restored and verified"
    );
    Ok(original)
}

#[derive(Debug)]
struct EditorSymbolTable {
    names: Vec<String>,
}

impl EditorSymbolTable {
    fn parse(data: &[u8]) -> Result<Self> {
        ensure!(data.len() >= 8, "symbol table is shorter than its header");
        let count = usize::try_from(le_u32(data, 0)?).context("symbol count overflow")?;
        ensure!(
            usize::try_from(le_u32(data, 4)?).context("symbol table size overflow")? == data.len(),
            "symbol table declared size does not match file size"
        );
        let pool_offset = count
            .checked_mul(12)
            .and_then(|size| size.checked_add(8))
            .context("symbol entry table overflow")?;
        ensure!(pool_offset <= data.len(), "symbol entries exceed file size");
        let mut names = Vec::with_capacity(count);
        for symbol_id in 0..count {
            let entry = 8 + symbol_id * 12;
            let offset =
                usize::try_from(le_u32(data, entry)?).context("symbol string offset overflow")?;
            let stored_crc = le_u32(data, entry + 4)?;
            let length = usize::try_from(le_u32(data, entry + 8)?)
                .context("symbol string length overflow")?;
            let start = pool_offset
                .checked_add(offset)
                .context("symbol string offset overflow")?;
            let end = start
                .checked_add(length)
                .context("symbol string length overflow")?;
            ensure!(
                end < data.len() && data[end] == 0,
                "symbol {symbol_id} has invalid string bounds"
            );
            let raw = &data[start..end];
            ensure!(
                crc32fast::hash(raw) == stored_crc,
                "symbol {symbol_id} CRC32 mismatch"
            );
            names.push(
                std::str::from_utf8(raw)
                    .with_context(|| format!("symbol {symbol_id} is not UTF-8"))?
                    .to_owned(),
            );
        }
        Ok(Self { names })
    }

    fn load_and_handshake(handle: &DeviceHandle<GlobalContext>, path: &PathBuf) -> Result<Self> {
        let data =
            fs::read(path).with_context(|| format!("read symbol table {}", path.display()))?;
        let table = Self::parse(&data)?;
        editor_handshake(handle, &data)?;
        Ok(table)
    }

    fn resolve(&self, value: &str) -> Result<u32> {
        if let Ok(id) = parse_u32(value) {
            ensure!(
                usize::try_from(id).is_ok_and(|index| index < self.names.len()),
                "symbol ID {id} is outside this table"
            );
            return Ok(id);
        }
        let matches = self
            .names
            .iter()
            .enumerate()
            .filter(|(_, name)| name.as_str() == value)
            .map(|(id, _)| id)
            .collect::<Vec<_>>();
        ensure!(matches.len() == 1, "unknown or ambiguous symbol {value:?}");
        u32::try_from(matches[0]).context("symbol ID overflow")
    }

    fn name(&self, id: u32) -> &str {
        usize::try_from(id)
            .ok()
            .and_then(|index| self.names.get(index))
            .map_or("<unknown>", String::as_str)
    }
}

fn parse_u32(value: &str) -> Result<u32> {
    if let Some(hex) = value
        .strip_prefix("0x")
        .or_else(|| value.strip_prefix("0X"))
    {
        u32::from_str_radix(hex, 16).with_context(|| format!("invalid hexadecimal u32 {value:?}"))
    } else {
        value
            .parse::<u32>()
            .with_context(|| format!("invalid decimal u32 {value:?}"))
    }
}

fn editor_result(data: &[u8], expected_len: usize, operation: &str) -> Result<()> {
    ensure!(
        data.len() == expected_len,
        "{operation} response is {} bytes, expected {expected_len}",
        data.len()
    );
    let result = le_u32(data, 0)?;
    ensure!(result == 0, "{operation} device result is 0x{result:08x}");
    Ok(())
}

fn parse_editor_slots(count_data: &[u8], slots_data: &[u8]) -> Result<Vec<u32>> {
    ensure!(
        count_data.len() == 4,
        "addressable slot count response is not four bytes"
    );
    let count =
        usize::try_from(le_u32(count_data, 0)?).context("addressable slot count overflow")?;
    ensure!(count <= 1024, "addressable slot count exceeds 1024");
    ensure!(
        slots_data.len() == count * 4,
        "addressable slots response is {} bytes, expected {}",
        slots_data.len(),
        count * 4
    );
    (0..count)
        .map(|index| le_u32(slots_data, index * 4))
        .collect()
}

fn editor_slots(handle: &DeviceHandle<GlobalContext>) -> Result<Vec<u32>> {
    let count = editor_transaction(handle, 5, &[])?;
    let slots = editor_transaction(handle, 6, &[])?;
    parse_editor_slots(&count, &slots)
}

fn parse_editor_current_model(data: &[u8]) -> Result<u32> {
    editor_result(data, 8, "query current DSP model")?;
    le_u32(data, 4)
}

fn editor_current_model(handle: &DeviceHandle<GlobalContext>, slot: u32) -> Result<u32> {
    parse_editor_current_model(&editor_transaction(handle, 7, &slot.to_le_bytes())?)
}

fn editor_get_param(
    handle: &DeviceHandle<GlobalContext>,
    slot: u32,
    parameter: u32,
) -> Result<EditorTypedValue> {
    let body = [slot.to_le_bytes(), parameter.to_le_bytes()].concat();
    let data = editor_transaction(handle, 9, &body)?;
    editor_result(&data, 12, "get DSP parameter")?;
    Ok(EditorTypedValue {
        type_tag: le_u32(&data, 4)?,
        value_bits: le_u32(&data, 8)?,
    })
}

fn editor_set_param(
    handle: &DeviceHandle<GlobalContext>,
    slot: u32,
    parameter: u32,
    value: EditorTypedValue,
) -> Result<()> {
    let body = [
        slot.to_le_bytes(),
        parameter.to_le_bytes(),
        value.type_tag.to_le_bytes(),
        value.value_bits.to_le_bytes(),
    ]
    .concat();
    let data = editor_transaction(handle, 10, &body)?;
    editor_result(&data, 4, "set DSP parameter")
}

fn print_editor_value(value: EditorTypedValue) {
    println!(
        "type_tag={} value_bits=0x{:08x} value_u32={} value_i32={} value_f32={}",
        value.type_tag,
        value.value_bits,
        value.value_bits,
        value.value_bits as i32,
        f32::from_bits(value.value_bits)
    );
}

fn read_update_exact_with_timeout(
    handle: &DeviceHandle<GlobalContext>,
    len: usize,
    timeout: Duration,
) -> Result<Vec<u8>> {
    let mut result = Vec::with_capacity(len);
    let deadline = Instant::now() + timeout;
    while result.len() < len {
        let request_len = (len - result.len()).min(MAX_CONTROL_TRANSFER);
        let mut packet = [0_u8; MAX_CONTROL_TRANSFER];
        let mut timeout_retries = 0_usize;
        let count = loop {
            match handle.read_control(
                0xc0,
                REQUEST_UPDATE_STREAM,
                0,
                0,
                &mut packet[..request_len],
                TIMEOUT,
            ) {
                Ok(count) => break count,
                Err(rusb::Error::Timeout)
                    if timeout_retries < UPDATE_USB_TIMEOUT_RETRIES
                        && Instant::now() < deadline =>
                {
                    timeout_retries += 1;
                    thread::sleep(UPDATE_POLL_INTERVAL);
                }
                Err(error) => return Err(error).context("update transport read failed"),
            }
        };
        if count == 0 {
            ensure!(
                Instant::now() < deadline,
                "update transport timed out after {} bytes: {}; the TT returned no request-0x68 data (for preflight commands, power on while holding Tone+Tap until the recovery lights remain lit)",
                result.len(),
                hex(&result)
            );
            thread::sleep(UPDATE_POLL_INTERVAL);
            continue;
        }
        // The official ControlRequest wrapper accepts either the complete
        // requested transfer or zero.  A nonzero short transfer is an error;
        // it is not concatenated with a later request.
        ensure!(
            count == request_len,
            "partial update transport read: expected {request_len}, got {count}, bytes={}",
            hex(&packet[..count])
        );
        result.extend_from_slice(&packet[..count]);
    }
    Ok(result)
}

fn parse_protocol_info(data: &[u8]) -> Result<[u8; 4]> {
    ensure!(
        data.len() >= 4,
        "UUE protocol response is only {} bytes",
        data.len()
    );
    Ok(data[..4].try_into()?)
}

fn query_update_protocol(handle: &DeviceHandle<GlobalContext>) -> Result<Vec<u8>> {
    for attempt in 0..2 {
        write_update_transaction(handle, &uue_command(1))?;
        let protocol = read_update_bytes(handle, 4)?;
        if parse_protocol_info(&protocol)? == [1, 4, 4, 4] {
            return Ok(protocol);
        }
        // UpdateDevice::GetProtocol maps invalid protocol fields to
        // 0x80000003. Session::InitSession recognizes that exact result as
        // -0x7ffffffd and performs one retry. The fresh live TT returns four
        // zero fields on the first request while initializing its resident
        // stream service.
        ensure!(
            protocol == [0, 0, 0, 0] && attempt == 0,
            "unsupported recovery protocol: {}",
            hex(&protocol)
        );
    }
    unreachable!("bounded protocol loop returns or errors")
}

fn le_u32(data: &[u8], offset: usize) -> Result<u32> {
    Ok(u32::from_le_bytes(
        data.get(offset..offset + 4)
            .context("truncated little-endian word")?
            .try_into()?,
    ))
}

fn parse_interface_status(data: &[u8]) -> Result<[u32; 15]> {
    ensure!(
        data.len() == 64 && &data[..4] == b"P10S",
        "Phase 10 status response mismatch"
    );
    let mut values = [0_u32; 15];
    for (index, value) in values.iter_mut().enumerate() {
        *value = le_u32(data, 4 + index * 4)?;
    }
    ensure!(
        values[6] <= values[5],
        "Phase 10 completed epoch exceeds command epoch"
    );
    ensure!(
        values[11] < 128 && values[13] <= 1 && values[14] <= 1,
        "Phase 10 status contains noncanonical journal/task state"
    );
    Ok(values)
}

fn format_interface_status(data: &[u8]) -> Result<String> {
    let v = parse_interface_status(data)?;
    Ok(format!(
        "generation={} phase={} task_id={} command_epoch={} completed_epoch={} last_operation=0x{:x} last_result={} first_error={} journal_mask=0x{:x} applied_mask=0x{:x} clean_active={}",
        v[0], v[1], v[2], v[5], v[6], v[8], v[9], v[10], v[11], v[12], v[14]
    ))
}

fn run_interface_mutation(command: u16) -> Result<Vec<u8>> {
    ensure!(
        (0x181..=0x183).contains(&command)
            || (0x190..=0x199).contains(&command)
            || (0x1a0..=0x1b8).contains(&command)
            || (0x1e0..=0x1e3).contains(&command)
            || (0x200..=0xb12).contains(&command)
            || command == 0x1c0,
        "command is outside the fixed Phase 10 mutation namespace"
    );
    let handle = open_tt()?;
    let mut client = agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
    let worker = client.command(0x17f, 12)?;
    ensure!(
        worker.len() == 12
            && &worker[..4] == b"P10W"
            && le_u32(&worker, 4)? == 0
            && (1..16).contains(&le_u32(&worker, 8)?),
        "Phase 10 idle-worker preparation failed"
    );
    let arm = client.command(0x180, 12)?;
    ensure!(
        arm.len() == 12 && &arm[..4] == b"P10A",
        "Phase 10 arm response mismatch"
    );
    let generation = le_u32(&arm, 4)?;
    ensure!(
        le_u32(&arm, 8)? == (generation ^ 0x10face01),
        "Phase 10 arm nonce mismatch"
    );
    let queued = client.command(command, 8)?;
    ensure!(
        queued.len() == 8 && &queued[..4] == b"P10Q" && le_u32(&queued, 4)? == 0,
        "Phase 10 worker rejected queued operation"
    );
    thread::sleep(Duration::from_millis(100));
    for _ in 0..100 {
        let status = client.command(0x1d0, 64)?;
        let values = parse_interface_status(&status)?;
        ensure!(
            values[0] == generation,
            "Phase 10 generation changed during operation"
        );
        if values[5] == values[6] {
            ensure!(
                values[3] != 0 && values[8] == u32::from(command),
                "Phase 10 completed the wrong operation"
            );
            ensure!(
                values[9] == 0 && values[1] == 4,
                "Phase 10 operation failed with status {}",
                values[9]
            );
            return Ok(status);
        }
        thread::sleep(Duration::from_millis(20));
    }
    bail!("Phase 10 operation did not complete within 2.1 seconds")
}

fn parse_device_info(data: &[u8]) -> Result<ParsedDeviceInfo> {
    let product = le_u32(data, 0)?;
    let capability_count = le_u32(data, 4)? as usize;
    let property_count_offset = 8_usize
        .checked_add(
            capability_count
                .checked_mul(8)
                .context("capability overflow")?,
        )
        .context("capability offset overflow")?;
    ensure!(
        property_count_offset + 4 <= data.len(),
        "truncated device capabilities"
    );
    let mut capabilities = Vec::with_capacity(capability_count);
    for index in 0..capability_count {
        let offset = 8 + index * 8;
        capabilities.push((le_u32(data, offset)?, le_u32(data, offset + 4)? != 0));
    }
    let property_count = le_u32(data, property_count_offset)?;
    Ok((product, capabilities, property_count))
}

fn query_image_info(handle: &DeviceHandle<GlobalContext>, image_id: u32) -> Result<[u32; 7]> {
    write_update_segments(handle, uue_image_info_segments(image_id))?;
    let data = read_update_words_default(handle, 7)?;
    let mut fields = [0_u32; 7];
    for (index, field) in fields.iter_mut().enumerate() {
        *field = le_u32(&data, index * 4)?;
    }
    Ok(fields)
}

fn query_device_info(handle: &DeviceHandle<GlobalContext>) -> Result<Vec<u8>> {
    write_update_transaction(handle, &uue_command(3))?;
    let mut data = read_update_words_default(handle, 2)?;
    let capability_count = le_u32(&data, 4)? as usize;
    ensure!(capability_count <= 32, "implausible capability count");
    let tail_words = capability_count
        .checked_mul(2)
        .and_then(|words| words.checked_add(1))
        .context("device descriptor length overflow")?;
    data.extend_from_slice(&read_update_words_default(handle, tail_words)?);
    Ok(data)
}

fn validate_installed_image(image_id: u32, installed: [u32; 7], expected_type: u32) -> Result<()> {
    ensure!(
        installed[0] == 1
            && matches!(installed[1], 0x0260_0000 | 0x0261_0000)
            && installed[2] == expected_type
            && installed[3] == 4,
        "unexpected installed image {image_id} descriptor: {installed:08x?}"
    );
    Ok(())
}

fn enter_update_session(handle: &DeviceHandle<GlobalContext>) -> Result<()> {
    // The Windows direct-USB path opens an Interposer control-endpoint pipe and
    // begins UUE immediately with command 1.  Android's raw service-mode-zero
    // select belongs to its multiplexed BSP stream and must not be injected
    // into the direct request-0x68 USB byte stream.

    // Windows starts with command 1 OUT, then deserializes four one-byte wire
    // fields through four distinct one-byte IN transfers. Its Session retries
    // once when the fresh resident service returns the invalid all-zero tuple.
    let protocol = query_update_protocol(handle)?;
    ensure!(
        parse_protocol_info(&protocol)? == [1, 4, 4, 4],
        "unsupported recovery protocol: {}",
        hex(&protocol)
    );
    eprintln!("stage=recovery-protocol-accepted raw={}", hex(&protocol));

    // UpdateEngine::Session::InitSession first calls the UpdateDevice command-2
    // method, then RefreshDeviceInfo (command 3), then enumerates images with
    // command 4.  Keep this order identical to the Windows reference updater;
    // command 3 happened to work before command 2 on the live TT, but that was
    // an implementation divergence and may leave different recovery state.
    write_update_transaction(handle, &uue_command(2))?;
    let enter_result = read_update_exact(handle, 4)?;
    ensure!(
        le_u32(&enter_result, 0)? == 0,
        "device rejected enter-update-mode: {}",
        hex(&enter_result)
    );

    // Windows deserializes every device-info scalar through a distinct
    // four-byte control IN transfer.
    let device_info = query_device_info(handle)?;
    let (product, _, property_count) = parse_device_info(&device_info)?;
    ensure!(
        product == 10,
        "recovery target is product {product}, not AMPLIFi TT"
    );
    ensure!(
        property_count == 0,
        "unsupported nonempty device property dictionary"
    );

    // The official Session::InitSession calls RefreshDeviceImageInfo before
    // any handshake.  The TT reports six installed slots, and that routine
    // queries every slot rather than only the image selected for transfer.
    // Live inventory confirmed IDs 0..=5, all present and targeting device 4.
    // This unit has legitimately exposed both 2.60 and 2.61 across its normal
    // and recovery images.  The official updater does not require the installed
    // version to equal the incoming archive version, so accept those two
    // observed stock versions while keeping the structural checks strict.
    const EXPECTED_IMAGE_TYPES: [u32; 6] = [2, 3, 2, 2, 6, 6];
    for (image_id, expected_type) in EXPECTED_IMAGE_TYPES.into_iter().enumerate() {
        let image_id = u32::try_from(image_id).context("image ID overflow")?;
        let installed = query_image_info(handle, image_id)?;
        validate_installed_image(image_id, installed, expected_type)?;
        eprintln!(
            "stage=inventory image={} status={} version=0x{:08x} type={} target={} raw={:08x?}",
            image_id, installed[0], installed[1], installed[2], installed[3], installed
        );
    }
    Ok(())
}

fn end_update_session(handle: &DeviceHandle<GlobalContext>) -> Result<()> {
    // UpdateEngine::Session::EndSession passes Optional<u32>{true, 0} to
    // UpdateDevice command 10.  The reply is DeviceResult followed by another
    // Optional<u32> tag and, when present, its value.
    let request = uue_end_session();
    eprintln!("stage=session-end-send raw={}", hex(&request));
    write_update_segments(handle, uue_end_session_segments())?;
    let result = read_update_exact_with_timeout(handle, 4, OFFICIAL_BEGIN_READ_WINDOW)?;
    ensure_device_result(&result, "end update session")?;
    let present = le_u32(
        &read_update_exact_with_timeout(handle, 4, OFFICIAL_BEGIN_READ_WINDOW)?,
        0,
    )?;
    let optional = if present == 0 {
        None
    } else {
        Some(le_u32(
            &read_update_exact_with_timeout(handle, 4, OFFICIAL_BEGIN_READ_WINDOW)?,
            0,
        )?)
    };
    eprintln!("stage=session-ended optional={optional:?}");
    Ok(())
}

fn with_update_session<T>(
    handle: &DeviceHandle<GlobalContext>,
    operation: impl FnOnce() -> Result<T>,
) -> Result<T> {
    enter_update_session(handle)?;
    let operation_result = operation();
    let cleanup_result = end_update_session(handle);
    match (operation_result, cleanup_result) {
        (Ok(value), Ok(())) => Ok(value),
        (Ok(_), Err(cleanup)) => {
            Err(cleanup).context("update succeeded but session cleanup failed")
        }
        (Err(operation), Ok(())) => Err(operation),
        (Err(operation), Err(cleanup)) => anyhow::bail!(
            "update operation failed: {operation:#}; command-10 session cleanup also failed: {cleanup:#}"
        ),
    }
}

fn perform_stock_reflash(
    handle: &DeviceHandle<GlobalContext>,
    images: &[UpdateImagePlan],
    accept_silent_begin: bool,
) -> Result<()> {
    ensure!(!images.is_empty(), "update script is empty");
    eprintln!("stage=preflight images={}", images.len());
    with_update_session(handle, || {
        for (image_index, image) in images.iter().enumerate() {
            eprintln!(
                "stage=image-start image={} ordinal={}/{} elements={}",
                image.image_id,
                image_index + 1,
                images.len(),
                image.payload.len() / 4
            );
            perform_one_image_update(handle, image, accept_silent_begin)?;
            eprintln!("stage=image-complete image={}", image.image_id);
        }
        Ok(())
    })
}

fn perform_one_image_update(
    handle: &DeviceHandle<GlobalContext>,
    image: &UpdateImagePlan,
    accept_silent_begin: bool,
) -> Result<()> {
    let fields = image.fields;
    let payload = &image.payload;
    let result = (|| -> Result<()> {
        eprintln!("stage=handshake-send");
        write_update_segments(handle, uue_handshake_segments(fields))?;
        let handshake = read_handshake_response(handle)?;
        if le_u32(&handshake, 0)? == 0 {
            ensure!(
                handshake.len() >= 8,
                "rejected handshake response is truncated"
            );
            anyhow::bail!(
                "stock handshake rejected with device result 0x{:08x}",
                le_u32(&handshake, 4)?
            );
        }
        let (max_elements, constraints) = parse_update_constraints(&handshake)?;
        eprintln!(
            "stage=handshake-accepted max_elements={} constraints={constraints:?}",
            max_elements
        );
        let max_elements = usize::try_from(max_elements).context("chunk limit overflow")?;
        ensure!(
            max_elements <= 65_536,
            "device chunk limit is implausibly large"
        );
        let chunk_bytes = max_elements
            .checked_mul(4)
            .context("chunk byte count overflow")?
            .min(WINDOWS_UPDATE_BUFFER_BYTES);
        ensure!(
            chunk_bytes >= 4,
            "effective Windows chunk size is too small"
        );
        eprintln!(
            "stage=chunk-plan device_max_elements={} windows_buffer_bytes={} effective_elements={}",
            max_elements,
            WINDOWS_UPDATE_BUFFER_BYTES,
            chunk_bytes / 4
        );
        let operation_timeout = |id: u32, fallback_ms: u64| {
            constraints
                .iter()
                .find(|(constraint_id, value_type, _)| *constraint_id == id && *value_type == 1)
                .map_or(fallback_ms, |(_, _, value)| u64::from(*value))
        };
        let begin_timeout =
            Duration::from_millis(operation_timeout(1, 10_000)).max(OFFICIAL_BEGIN_READ_WINDOW);
        let write_timeout = Duration::from_millis(operation_timeout(2, 5_000));
        let end_timeout = Duration::from_millis(operation_timeout(3, 5_000));

        eprintln!("stage=begin-send timeout_ms={}", begin_timeout.as_millis());
        write_update_transaction(handle, &uue_command(6))?;
        match read_update_exact_with_timeout(handle, 4, begin_timeout) {
            Ok(reply) => {
                ensure_device_result(&reply, "begin update")?;
                eprintln!("stage=begin-accepted");
            }
            Err(error) if accept_silent_begin => {
                eprintln!("stage=begin-silent-explicitly-accepted error={error:#}");
            }
            Err(error) => return Err(error),
        }

        let transfer = (|| -> Result<()> {
            let chunk_count = payload.len().div_ceil(chunk_bytes);
            for (sequence, chunk) in payload.chunks(chunk_bytes).enumerate() {
                let request = uue_update_chunk_segments(
                    u32::try_from(sequence).context("chunk sequence overflow")?,
                    chunk,
                )?;
                write_update_segments(handle, request)?;
                // Windows deserializes DeviceResult and the auxiliary word in
                // two scalar reads.
                let result = read_update_words(handle, 1, write_timeout)?;
                ensure_device_result(&result, "write chunk")?;
                let auxiliary = le_u32(&read_update_words(handle, 1, write_timeout)?, 0)?;
                eprintln!(
                    "chunk={}/{} elements={} auxiliary=0x{auxiliary:08x}",
                    sequence + 1,
                    chunk_count,
                    chunk.len() / 4
                );
            }
            write_update_transaction(handle, &uue_command(9))?;
            ensure_device_result(
                &read_update_exact_with_timeout(handle, 4, end_timeout)?,
                "end update",
            )
        })();

        if transfer.is_err() {
            let _ = write_update_transaction(handle, &uue_command(8))
                .and_then(|_| read_update_exact(handle, 4).map(|_| ()));
        }
        transfer
    })();
    result.with_context(|| format!("update image {}", image.image_id))
}

fn perform_stock_begin_probe(handle: &DeviceHandle<GlobalContext>, fields: [u32; 5]) -> Result<()> {
    eprintln!("stage=preflight mode=no-image-data");
    with_update_session(handle, || {
        eprintln!("stage=handshake-send");
        write_update_segments(handle, uue_handshake_segments(fields))?;
        let handshake = read_handshake_response(handle)?;
        ensure!(
            le_u32(&handshake, 0)? == 1,
            "stock handshake was not accepted: {}",
            hex(&handshake)
        );
        let (_, constraints) = parse_update_constraints(&handshake)?;
        let begin_timeout = Duration::from_millis(
            constraints
                .iter()
                .find(|(id, value_type, _)| *id == 1 && *value_type == 1)
                .map_or(10_000, |(_, _, value)| u64::from(*value)),
        )
        .max(OFFICIAL_BEGIN_READ_WINDOW);
        eprintln!("stage=begin-send timeout_ms={}", begin_timeout.as_millis());
        write_update_transaction(handle, &uue_command(6))?;
        let begin = read_update_exact_with_timeout(handle, 4, begin_timeout);

        /* This command is deliberately incapable of constructing command 7.
         * Whether Begin succeeds or times out, request an abort before returning. */
        let abort = write_update_transaction(handle, &uue_command(8))
            .and_then(|_| read_update_exact_with_timeout(handle, 4, Duration::from_secs(5)));
        let begin = begin?;
        ensure_device_result(&begin, "begin update")?;
        let abort = abort.context("Begin succeeded, but the no-data abort failed")?;
        ensure_device_result(&abort, "abort no-data probe")?;
        Ok(())
    })
}

fn perform_stock_zero_chunk_probe(
    handle: &DeviceHandle<GlobalContext>,
    fields: [u32; 5],
) -> Result<()> {
    eprintln!("stage=preflight mode=zero-element-no-image-data");
    with_update_session(handle, || {
        eprintln!("stage=handshake-send");
        write_update_segments(handle, uue_handshake_segments(fields))?;
        let handshake = read_handshake_response(handle)?;
        ensure!(
            le_u32(&handshake, 0)? == 1,
            "stock handshake was not accepted: {}",
            hex(&handshake)
        );
        let (_, constraints) = parse_update_constraints(&handshake)?;
        let timeout_for = |id: u32, fallback: u64| {
            Duration::from_millis(
                constraints
                    .iter()
                    .find(|(candidate, value_type, _)| *candidate == id && *value_type == 1)
                    .map_or(fallback, |(_, _, value)| u64::from(*value)),
            )
        };

        eprintln!("stage=begin-send");
        write_update_transaction(handle, &uue_command(6))?;
        let begin = read_update_exact_with_timeout(
            handle,
            4,
            timeout_for(1, 10_000).max(OFFICIAL_BEGIN_READ_WINDOW),
        );
        match &begin {
            Ok(reply) => eprintln!("stage=begin-reply raw={}", hex(reply)),
            Err(error) => eprintln!("stage=begin-no-reply error={error:#}"),
        }

        /* This is a structurally valid command 7 with sequence/checksums/count all
         * zero and no element bytes.  It cannot carry or write firmware payload. */
        let zero_chunk = uue_zero_element_chunk_probe_segments();
        ensure!(
            zero_chunk.len() == 5 && zero_chunk.iter().all(|segment| segment.len() == 4),
            "zero-element chunk framing changed"
        );
        eprintln!("stage=zero-chunk-send segments=5 bytes=20");
        write_update_segments(handle, zero_chunk)?;
        let zero_reply = read_update_words(handle, 2, timeout_for(2, 5_000));

        let abort = write_update_transaction(handle, &uue_command(8))
            .and_then(|_| read_update_exact_with_timeout(handle, 4, Duration::from_secs(5)));
        let zero_reply = zero_reply?;
        ensure_device_result(&zero_reply[..4], "zero-element chunk")?;
        let auxiliary = le_u32(&zero_reply, 4)?;
        eprintln!("stage=zero-chunk-reply auxiliary=0x{auxiliary:08x}");
        let abort = abort.context("zero-element probe replied, but abort failed")?;
        ensure_device_result(&abort, "abort zero-element probe")?;
        if let Ok(begin) = begin {
            ensure_device_result(&begin, "begin update")?;
        }
        Ok(())
    })
}

fn be32(data: &[u8], offset: usize) -> Result<u32> {
    let bytes: [u8; 4] = data
        .get(offset..offset + 4)
        .context("truncated 32-bit field")?
        .try_into()?;
    Ok(u32::from_be_bytes(bytes))
}

fn reverse_words(data: &[u8]) -> Result<Vec<u8>> {
    ensure!(
        data.len().is_multiple_of(4),
        "image is not 32-bit word aligned"
    );
    let mut result = Vec::with_capacity(data.len());
    for word in data.chunks_exact(4) {
        result.extend(word.iter().rev());
    }
    Ok(result)
}

fn inspect_tmf(raw: &[u8]) -> Result<(Vec<u8>, usize)> {
    ensure!(
        raw.len() >= 12 && &raw[..4] == b"FORM" && &raw[8..12] == b"L6FF",
        "not FORM/L6FF"
    );
    ensure!(
        be32(raw, 4)? as usize + 8 == raw.len(),
        "FORM length mismatch"
    );
    let mut offset = 12;
    let mut head = None;
    let mut compressed = None;
    while offset < raw.len() {
        ensure!(offset + 8 <= raw.len(), "truncated TMF chunk header");
        let size = be32(raw, offset + 4)? as usize;
        let start = offset + 8;
        let end = start.checked_add(size).context("TMF chunk overflow")?;
        ensure!(end <= raw.len(), "TMF chunk exceeds container");
        match &raw[offset..offset + 4] {
            b"HEAD" => head = Some((start, size)),
            b"data" => compressed = Some(&raw[start..end]),
            _ => {}
        }
        offset = end + (size & 1);
    }
    let (head_start, head_size) = head.context("TMF HEAD chunk missing")?;
    ensure!(head_size >= 36, "TMF HEAD is too short");
    let mut decoded = Vec::new();
    ZlibDecoder::new(compressed.context("TMF data chunk missing")?)
        .read_to_end(&mut decoded)
        .context("invalid TMF zlib stream")?;
    ensure!(
        be32(raw, head_start + 16)? as usize == decoded.len(),
        "TMF decoded length mismatch"
    );
    let digest = Md5::digest(&decoded);
    ensure!(
        digest.as_slice() == &raw[head_start + 20..head_start + 36],
        "TMF decoded MD5 mismatch"
    );
    let images = inspect_l6ia(&decoded)?;
    Ok((decoded, images))
}

fn inspect_l6ia(data: &[u8]) -> Result<usize> {
    ensure!(
        data.len() >= 0x18 && &data[..4] == b"L6IA",
        "decoded payload is not L6IA"
    );
    let image_count = be32(data, 20)? as usize;
    let mut offset = 0x18;
    for expected_id in 0..image_count {
        ensure!(
            offset + 0x224 <= data.len(),
            "image {expected_id} metadata is truncated"
        );
        ensure!(
            be32(data, offset)? as usize == expected_id,
            "unexpected L6IA image id"
        );
        ensure!(
            be32(data, offset + 12)? == 4,
            "unsupported L6IA element size"
        );
        ensure!(
            be32(data, offset + 36)? == 0x5611_2603,
            "invalid L6IA image marker"
        );
        let stored_crc = be32(data, offset + 44)?;
        let payload_len = be32(data, offset + 48)? as usize;
        let start = offset + 0x224;
        let end = start
            .checked_add(payload_len)
            .context("L6IA payload overflow")?;
        ensure!(
            end <= data.len(),
            "image {expected_id} payload is truncated"
        );
        let decoded = reverse_words(&data[start..end])?;
        ensure!(
            crc32fast::hash(&decoded) == stored_crc,
            "image {expected_id} CRC mismatch"
        );
        offset = end;
    }
    ensure!(offset == data.len(), "L6IA archive has trailing bytes");
    Ok(image_count)
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    ensure!(
        !changes_recovery_state(&cli.command) || cli.allow_recovery_state_change,
        "refusing a recovery-state-changing command without --allow-recovery-state-change"
    );
    let symbols_path = cli.symbols;
    match cli.command {
        Command::Gui => product::launch_gui()?,
        Command::ModeInterface => print!("{}", product::activate_interface()?),
        Command::ModeLibrary => print!("{}", product::activate_library()?),
        Command::ModeRetire => print!("{}", product::retire_mode()?),
        Command::Info => {
            let handle = open_tt()?;
            let device = handle.device();
            let descriptor = device.device_descriptor()?;
            println!(
                "{:04x}:{:04x} bus={} address={}",
                descriptor.vendor_id(),
                descriptor.product_id(),
                device.bus_number(),
                device.address()
            );
        }
        Command::AudioInfo => {
            let ports = jack_ports()?;
            let tt_ports = ports
                .iter()
                .filter(|port| port.contains("AMPLIFi TT"))
                .collect::<Vec<_>>();
            ensure!(!tt_ports.is_empty(), "AMPLIFi TT has no live JACK ports");
            println!("usb_audio=stereo-duplex format=S32_LE bits=24 rate=48000");
            println!("stock_usb_playback_channels=2 stock_usb_capture_channels=2");
            println!("stock_usb_independent_physical_output_buses=false");
            for port in tt_ports {
                println!("jack_port={port}");
            }
        }
        Command::RouteExternalProcessor { client, capture } => {
            ensure!(
                capture == "FL" || capture == "FR",
                "capture must be FL or FR"
            );
            let ports = jack_ports()?;
            let tt_capture =
                unique_matching_port(&ports, "AMPLIFi TT", &format!("capture_{capture}"))?;
            let tt_left = unique_matching_port(&ports, "AMPLIFi TT", "playback_FL")?;
            let tt_right = unique_matching_port(&ports, "AMPLIFi TT", "playback_FR")?;
            let processor_in = unique_matching_port(&ports, &client, ":in")?;
            let processor_out = unique_matching_port(&ports, &client, ":out")?;
            jack_connect(&tt_capture, &processor_in)?;
            jack_connect(&processor_out, &tt_left)?;
            jack_connect(&processor_out, &tt_right)?;
        }
        Command::RouteDirectMonitor {
            capture,
            destination,
            confirm_feedback_risk,
        } => {
            ensure!(
                confirm_feedback_risk,
                "direct monitor requires --confirm-feedback-risk"
            );
            let pairs = direct_monitor_pairs(&jack_ports()?, &capture, &destination)?;
            let mut connected: Vec<(String, String)> = Vec::new();
            for (source, target) in &pairs {
                if let Err(error) = jack_connect(source, target) {
                    for (rollback_source, rollback_target) in connected.iter().rev() {
                        let _ = jack_disconnect(rollback_source, rollback_target);
                    }
                    return Err(error);
                }
                connected.push((source.clone(), target.clone()));
            }
            println!("direct_monitor=active capture={capture} destination={destination}");
        }
        Command::UnrouteDirectMonitor {
            capture,
            destination,
        } => {
            let pairs = direct_monitor_pairs(&jack_ports()?, &capture, &destination)?;
            for (source, target) in pairs {
                jack_disconnect(&source, &target)?;
            }
            println!("direct_monitor=inactive capture={capture} destination={destination}");
        }
        Command::PlaybackLoopback { action } => match action {
            PlaybackLoopbackAction::Start => playback_loopback::start()?,
            PlaybackLoopbackAction::Status => playback_loopback::status()?,
            PlaybackLoopbackAction::Stop => playback_loopback::stop()?,
        },
        Command::Version => {
            let (raw, version) = tone_version(&open_tt()?)?;
            println!("version={version} raw=0x{raw:08x}");
        }
        Command::MonitorInfo { transcript } => {
            with_monitor(transcript.as_deref(), |client| {
                client.ping(1)?;
                let (commands, packet, body, blocks) = client.capabilities()?;
                let firmware = client.firmware_info()?;
                ensure!(commands == 0x7f, "monitor command bitmap mismatch");
                ensure!(
                    packet == 64 && body == 48 && blocks == u32::from(monitor::BLOCK_COUNT),
                    "monitor capability bounds mismatch"
                );
                ensure!(
                    firmware
                        == [
                            0x0261_0000,
                            monitor::PRIMARY_BASE,
                            monitor::PRIMARY_LENGTH as u32,
                            monitor::SECONDARY_BASE,
                            monitor::SECONDARY_LENGTH as u32,
                        ],
                    "monitor firmware map mismatch: {firmware:08x?}"
                );
                println!(
                    "monitor_version=1 commands=0x{commands:08x} packet_bytes={packet} body_bytes={body} blocks={blocks}"
                );
                println!(
                    "firmware_version=0x{:08x} primary=0x{:08x}+{} secondary=0x{:08x}+{}",
                    firmware[0], firmware[1], firmware[2], firmware[3], firmware[4]
                );
                Ok(())
            })?;
        }
        Command::MonitorHealth { transcript } => {
            with_monitor(transcript.as_deref(), |client| {
                let health = client.health(0)?;
                println!(
                    "cpuid=0x{:08x} aircr=0x{:08x} shcsr=0x{:08x} ipsr=0x{:08x}",
                    health[0], health[1], health[2], health[3]
                );
                Ok(())
            })?;
        }
        Command::MonitorRead {
            address,
            length,
            transcript,
        } => {
            let address = parse_address(&address)?;
            with_monitor(transcript.as_deref(), |client| {
                let data = client.read(address, length)?;
                println!(
                    "address=0x{address:08x} bytes={} data={}",
                    data.len(),
                    hex(&data)
                );
                Ok(())
            })?;
        }
        Command::MonitorSnapshot { output, transcript } => {
            with_monitor(transcript.as_deref(), |client| {
                let snapshot = client.snapshot()?;
                snapshot.write(&output)?;
                println!(
                    "snapshot={} bytes={} primary_sha256={} secondary_sha256={}",
                    output.display(),
                    snapshot.data.len(),
                    hex(&snapshot.primary_sha256),
                    hex(&snapshot.secondary_sha256)
                );
                Ok(())
            })?;
        }
        Command::MonitorDiff { before, after } => {
            let before_snapshot = monitor::Snapshot::read(&before)?;
            let after_snapshot = monitor::Snapshot::read(&after)?;
            let differences = before_snapshot.diff(&after_snapshot);
            println!("differences={}", differences.len());
            for (address, old, new) in differences {
                println!("address=0x{address:08x} before=0x{old:02x} after=0x{new:02x}");
            }
        }
        Command::DecodeFlashMetadata { input } => {
            let file = fs::File::open(&input).context("open saved FLS1 record")?;
            let mut bytes = Vec::new();
            file.take(21).read_to_end(&mut bytes)?;
            let record = flash_metadata::CachedFlashMetadata::decode(&bytes)?;
            println!("{record}");
        }
        Command::MonitorWatch {
            count,
            interval_ms,
            transcript,
        } => {
            with_monitor(transcript.as_deref(), |client| {
                for (index, health) in client
                    .watch_health(count, Duration::from_millis(interval_ms))?
                    .into_iter()
                    .enumerate()
                {
                    println!(
                        "sample={index} cpuid=0x{:08x} aircr=0x{:08x} shcsr=0x{:08x} ipsr=0x{:08x}",
                        health[0], health[1], health[2], health[3]
                    );
                }
                Ok(())
            })?;
        }
        Command::MonitorReset {
            device,
            confirm_device_reset,
            transcript,
        } => {
            ensure!(
                !device,
                "architectural device reset is live-disproven and disabled; use the physical power button until the stock reboot contract is recovered"
            );
            ensure!(
                !confirm_device_reset || device,
                "--confirm-device-reset requires --device"
            );
            ensure!(
                !device || confirm_device_reset,
                "device reset requires --confirm-device-reset"
            );
            with_monitor(transcript.as_deref(), |client| {
                if device {
                    client.reset_device()?;
                    println!("device_reset=requested");
                } else {
                    client.reset_monitor()?;
                    println!("monitor_reset=acknowledged stateless=true");
                }
                Ok(())
            })?;
        }
        Command::BridgeStatus => {
            let handle = open_tt()?;
            let status = bridge::Client::new(&handle, Duration::from_secs(15)).status()?;
            println!(
                "bridge_state={} error={} total_length={} next_packet={} payload_crc=0x{:08x}",
                status.state,
                status.error,
                status.total_length,
                status.next_packet,
                status.observed_payload_crc
            );
        }
        Command::AgentInfo => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let info = client.info()?;
            let status = client.status()?;
            println!(
                "agent_abi={} window=0x{:08x}..0x{:08x} entry_offset={} max_chunk={} state_bytes={} features=0x{:08x}",
                info.abi,
                info.window_start,
                info.window_end,
                info.entry_offset,
                info.max_chunk,
                info.state_bytes,
                info.features
            );
            println!(
                "state={} error={} generation={} heartbeat={} last_fault={}",
                status.state, status.error, status.generation, status.heartbeat, status.last_fault
            );
        }
        Command::AgentCommand { command, length } => {
            ensure!(
                (1..=64).contains(&length),
                "agent reply length must be 1..64"
            );
            let command =
                u16::try_from(parse_u32(&command)?).context("agent command does not fit u16")?;
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(command, length)?;
            println!(
                "usb_accessed=true mutation_semantics=agent-defined command=0x{command:04x} bytes={} data={}",
                data.len(),
                hex(&data)
            );
        }
        Command::AgentCommandOutput {
            command,
            input,
            confirm_volatile_write,
        } => {
            ensure!(confirm_volatile_write, "requires --confirm-volatile-write");
            let command =
                u16::try_from(parse_u32(&command)?).context("agent command does not fit u16")?;
            let data = fs::read(&input)
                .with_context(|| format!("read command payload {}", input.display()))?;
            ensure!(data.len() <= 64, "agent command payload exceeds 64 bytes");
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            client.command_output(command, &data)?;
            println!(
                "usb_accessed=true volatile_payload_sent=true command=0x{command:04x} bytes={} sha256={}",
                data.len(),
                hex(&Sha256::digest(&data))
            );
        }
        Command::AgentRunNoop {
            image,
            confirm_sha256,
        } => {
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let (digest, status) = client.run_noop_acceptance(&bytes)?;
            println!(
                "noop_agent_sha256={} stopped=true generation={} last_fault={}",
                hex(&digest),
                status.generation,
                status.last_fault
            );
        }
        Command::AgentStart {
            image,
            confirm_sha256,
        } => {
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 0
                    && initial.error == 0
                    && initial.agent_state == 0
                    && initial.last_fault == 0,
                "loader is not clean and idle; refusing to replace or resume an uncertain agent: {initial:?}"
            );
            let digest = client.upload(&bytes)?;
            let status = client.start()?;
            println!(
                "agent_sha256={} active=true generation={} heartbeat={} last_fault={}",
                hex(&digest),
                status.generation,
                status.heartbeat,
                status.last_fault
            );
        }
        Command::AgentReaderInfo => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(1, 28)?;
            ensure!(
                data.len() == 28
                    && matches!(&data[..4], b"P8R1" | b"P8G1" | b"P8S1" | b"P8Q1" | b"P8B1"),
                "Phase 8 reader capability mismatch"
            );
            println!(
                "profile={} reader_exec=0x{:08x}+{} reader_load=0x{:08x}+{} reader_state=0x{:08x}+{}",
                std::str::from_utf8(&data[..4])?,
                le_u32(&data, 4)?,
                le_u32(&data, 8)?,
                le_u32(&data, 12)?,
                le_u32(&data, 16)?,
                le_u32(&data, 20)?,
                le_u32(&data, 24)?
            );
        }
        Command::AgentReaderQuery { selector } => {
            ensure!(selector < 5, "reader selector must be 0..4");
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x100 + selector, 16)?;
            ensure!(
                data.len() == 16 && &data[..4] == b"RQP1",
                "Phase 8 reader request mismatch"
            );
            println!(
                "prepared={} submitted={} request_id=0x{:08x}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)? as i32,
                le_u32(&data, 12)?
            );
        }
        Command::AgentReaderResult => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x110, 20)?;
            ensure!(
                data.len() == 20 && &data[..4] == b"RQR1",
                "Phase 8 reader result mismatch"
            );
            println!(
                "phase={} request_id=0x{:08x} error={} value_bits=0x{:08x}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)?,
                le_u32(&data, 12)? as i32,
                le_u32(&data, 16)?
            );
        }
        Command::AgentReaderPulse { selector } => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let result = client.pulse_root_output(selector)?;
            println!(
                "selector={} original={} requested={} write_status={} applied={} restore_status={} restored={} rollback_verified=true",
                result.selector,
                result.original,
                result.requested,
                result.write_status,
                result.applied,
                result.restore_status,
                result.restored
            );
        }
        Command::AgentGuitarDiagnostic => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x140, 64)?;
            ensure!(
                data.len() == 64 && &data[..4] == b"P8D1",
                "GuitarProc diagnostic mismatch"
            );
            let names = [
                "root",
                "service_root",
                "root_parent",
                "root_marker",
                "guitar",
                "descriptors",
                "capacity",
                "count",
                "catalog",
                "peer",
                "parent",
                "bad_index",
                "bad_key",
                "bad_tag",
                "bad_wire",
            ];
            for (index, name) in names.iter().enumerate() {
                println!("{name}=0x{:08x}", le_u32(&data, 4 + index * 4)?);
            }
        }
        Command::AgentModelDiagnostic => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x141, 64)?;
            ensure!(
                data.len() == 64 && &data[..4] == b"P8M1",
                "Amp model diagnostic mismatch"
            );
            let names = [
                "root",
                "service_root",
                "guitar",
                "amp_catalog",
                "amp",
                "descriptors",
                "capacity",
                "count",
                "peer",
                "parent",
                "marker",
                "current_global_model",
                "object_word_14",
                "object_word_18",
                "object_word_1c",
            ];
            for (index, name) in names.iter().enumerate() {
                println!("{name}=0x{:08x}", le_u32(&data, 4 + index * 4)?);
            }
        }
        Command::AgentTaskCensus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            for index in 0_u16..16 {
                let data = client.command(0x160 + index, 52)?;
                ensure!(
                    data.len() == 52
                        && &data[..4] == b"P8T1"
                        && le_u32(&data, 4)? == u32::from(index),
                    "task census record mismatch at index {index}"
                );
                print!("task={index}");
                for word in 0..11 {
                    print!(" w{word}=0x{:08x}", le_u32(&data, 8 + word * 4)?);
                }
                println!();
            }
        }
        Command::AgentModelPulse {
            image,
            confirm_sha256,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "No-Amp transaction requires --confirm-volatile-write"
            );
            let bytes = fs::read(&image)
                .with_context(|| format!("read model worker {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "model worker SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let result = client.run_model_pulse(&bytes)?;
            println!(
                "original_global={} original_ordinal={} bypass_global={} applied_global={} final_global={} apply_status={} restore_status={} rollback_verified=true",
                result.original_global,
                result.original_ordinal,
                result.bypass_global,
                result.applied_global,
                result.final_global,
                result.apply_status,
                result.restore_status
            );
        }
        Command::AgentModelStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x152, 64)?;
            ensure!(
                data.len() == 64 && &data[..4] == b"MWS1",
                "model worker status mismatch"
            );
            let names = [
                "generation",
                "phase",
                "task_id",
                "amp",
                "peer",
                "original_global",
                "original_ordinal",
                "bypass_ordinal",
                "bypass_global",
                "applied_global",
                "final_global",
                "resolve_status",
                "task_status",
                "apply_status",
                "restore_status",
            ];
            for (index, name) in names.iter().enumerate() {
                println!("{name}=0x{:08x}", le_u32(&data, 4 + index * 4)?);
            }
        }
        Command::AgentModelArm => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x150, 12)?;
            ensure!(
                data.len() == 12 && &data[..4] == b"MWA1",
                "model worker arm mismatch"
            );
            println!(
                "generation={} nonce=0x{:08x}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)?
            );
        }
        Command::AgentModelQueue => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x151, 8)?;
            ensure!(
                data.len() == 8 && &data[..4] == b"MWQ1",
                "model worker queue mismatch"
            );
            println!("queue_status={}", le_u32(&data, 4)?);
        }
        Command::AgentModelTaskStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x153, 28)?;
            ensure!(
                data.len() == 28 && &data[..4] == b"P8T2",
                "model worker task status mismatch"
            );
            let names = [
                "task_id",
                "stack_pointer",
                "stack_top",
                "flags",
                "entry",
                "next",
            ];
            for (index, name) in names.iter().enumerate() {
                println!("{name}=0x{:08x}", le_u32(&data, 4 + index * 4)?);
            }
        }
        Command::AgentCleanArm => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x170, 12)?;
            ensure!(
                data.len() == 12 && &data[..4] == b"C9A1",
                "clean-session arm mismatch"
            );
            println!(
                "generation={} nonce=0x{:08x}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)?
            );
        }
        Command::AgentCleanQueue => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x171, 8)?;
            ensure!(
                data.len() == 8 && &data[..4] == b"C9Q1",
                "clean-session queue mismatch"
            );
            println!("queue_status={}", le_u32(&data, 4)?);
        }
        Command::AgentCleanStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x172, 64)?;
            ensure!(
                data.len() == 64 && &data[..4] == b"C9S1",
                "clean-session status mismatch"
            );
            let names = [
                "generation",
                "phase",
                "task_id",
                "amp",
                "original_model",
                "original_ordinal",
                "applied_model",
                "final_model",
                "original_mask",
                "disabled_mask",
                "restored_mask",
                "task_status",
                "model_apply_status",
                "model_restore_status",
                "first_error",
            ];
            for (index, name) in names.iter().enumerate() {
                println!("{name}=0x{:08x}", le_u32(&data, 4 + index * 4)?);
            }
        }
        Command::AgentCleanRetire => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x173, 8)?;
            ensure!(
                data.len() == 8 && &data[..4] == b"C9X1",
                "clean-session retire mismatch"
            );
            println!("task_id={}", le_u32(&data, 4)?);
        }
        Command::AgentCleanTaskStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x174, 12)?;
            ensure!(
                data.len() == 12 && &data[..4] == b"C9T1",
                "clean-session task status mismatch"
            );
            println!(
                "task_id={} retired={}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)?
            );
        }
        Command::AgentInterfacePrepare => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let worker = client.command(0x17f, 12)?;
            ensure!(
                worker.len() == 12
                    && &worker[..4] == b"P10W"
                    && le_u32(&worker, 4)? == 0
                    && (1..16).contains(&le_u32(&worker, 8)?),
                "Phase 10 idle-worker preparation failed"
            );
            println!("worker_prepared=true task_id={}", le_u32(&worker, 8)?);
        }
        Command::AgentInterfaceOverrideJackState {
            jack,
            enabled,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "jack-state override requires --confirm-volatile-write"
            );
            let selector = match jack.as_str() {
                "main-left" => 0,
                "main-right" => 1,
                "amp-out" => 2,
                "headphone" => 3,
                _ => bail!("jack must be main-left, main-right, amp-out, or headphone"),
            };
            let status = run_interface_mutation(0x190 + selector * 2 + u16::from(enabled))?;
            println!(
                "jack={jack} reported_present={enabled} warning=diagnostic_override_not_output_control {}",
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfaceRouteGuitar {
            route,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "guitar route selection requires --confirm-volatile-write"
            );
            let request = match route.as_str() {
                "main" => 0x194,
                "amp" => 0x195,
                _ => bail!("route must be main or amp"),
            };
            let status = run_interface_mutation(request)?;
            println!(
                "guitar_route={route} scope=stock_amp_main_split volatile=true {}",
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfaceSetGuitar {
            enabled,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "interface control requires --confirm-volatile-write"
            );
            let status = run_interface_mutation(0x198 + u16::from(enabled))?;
            println!(
                "guitar_enabled={enabled} {}",
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfaceCleanEnable {
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "clean enable requires --confirm-volatile-write"
            );
            let status = run_interface_mutation(0x181)?;
            println!("clean_enabled=true {}", format_interface_status(&status)?);
        }
        Command::AgentInterfaceCleanRestore {
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "clean restore requires --confirm-volatile-write"
            );
            let status = run_interface_mutation(0x182)?;
            ensure!(
                le_u32(&status, 60)? == 0,
                "clean journal remains live after restore"
            );
            println!("clean_restored=true {}", format_interface_status(&status)?);
        }
        Command::AgentInterfaceBluetoothPage {
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "Bluetooth page requires --confirm-volatile-write"
            );
            let status = run_interface_mutation(0x183)?;
            ensure!(
                le_u32(&status, 36)? == 0x183 && le_u32(&status, 40)? == 0,
                "Bluetooth page worker did not complete successfully"
            );
            println!(
                "bluetooth_page=true stock_handler=0x1008733d bounded=true {}",
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfaceSetMaster {
            index,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "Master control requires --confirm-volatile-write"
            );
            ensure!(index <= 24, "Master index must be 0..24");
            let status = run_interface_mutation(0x1a0 + u16::from(index))?;
            println!("master_index={index} {}", format_interface_status(&status)?);
        }
        Command::AgentInterfaceSetPreset {
            preset,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "preset control requires --confirm-volatile-write"
            );
            let index = match preset.to_ascii_uppercase().as_str() {
                "A" => 0,
                "B" => 1,
                "C" => 2,
                "D" => 3,
                _ => bail!("preset must be A, B, C, or D"),
            };
            let status = run_interface_mutation(0x1e0 + index)?;
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let detail = client.command(0x1d2, 16)?;
            ensure!(
                detail.len() == 16
                    && &detail[..4] == b"P10P"
                    && le_u32(&detail, 12)? == u32::from(index),
                "Phase 10 preset readback mismatch"
            );
            println!(
                "preset={} original_index={} applied_index={} {}",
                preset.to_ascii_uppercase(),
                le_u32(&detail, 8)?,
                le_u32(&detail, 12)?,
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfacePresetStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let detail = client.command(0x1d2, 16)?;
            ensure!(
                detail.len() == 16
                    && &detail[..4] == b"P10P"
                    && le_u32(&detail, 4)? <= 1
                    && le_u32(&detail, 8)? <= 3
                    && le_u32(&detail, 12)? <= 3,
                "Phase 10 preset status mismatch"
            );
            println!(
                "journal_valid={} original_index={} applied_index={}",
                le_u32(&detail, 4)?,
                le_u32(&detail, 8)?,
                le_u32(&detail, 12)?
            );
        }
        Command::AgentInterfaceSetTone {
            control,
            value,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "tone control requires --confirm-volatile-write"
            );
            ensure!(value <= 100, "tone value must be 0..100");
            let normalized = control.to_ascii_lowercase().replace(['_', ' '], "-");
            let selector = interface_profile::TONE_NAMES
                .iter()
                .position(|name| *name == normalized)
                .ok_or_else(|| {
                    anyhow!("unknown tone control; use a name from the fixed 23-control allowlist")
                })?;
            let continuous = selector < 4 || selector == 17;
            ensure!(
                continuous || value == 0 || value == 100,
                "boolean and mix-type controls accept only 0 or 100"
            );
            let command = 0x200_u16 + u16::try_from(selector)? * 101 + u16::from(value);
            let status = run_interface_mutation(command)?;
            println!(
                "tone_control={} value={} {}",
                interface_profile::TONE_NAMES[selector],
                value,
                format_interface_status(&status)?
            );
        }
        Command::AgentInterfaceToneStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let detail = client.command(0x1d3, 16)?;
            ensure!(
                detail.len() == 16 && &detail[..4] == b"P10E" && le_u32(&detail, 12)? == 23,
                "Phase 10 tone status mismatch"
            );
            println!(
                "tone_journal_mask=0x{:x} tone_changed_mask=0x{:x} controls={}",
                le_u32(&detail, 4)?,
                le_u32(&detail, 8)?,
                le_u32(&detail, 12)?
            );
        }
        Command::InterfaceProfileValidate { profile } => {
            let parsed = interface_profile::Profile::parse(&fs::read(&profile)?)?;
            println!(
                "profile_valid=true schema={} crc32=0x{:08x} tone_controls={}",
                parsed.schema,
                parsed.crc32,
                parsed.tone.len()
            );
        }
        Command::InterfaceProfileSeal { source, output } => {
            let profile: interface_profile::Profile = serde_json::from_slice(&fs::read(&source)?)?;
            let sealed = profile.seal()?;
            let encoded = serde_json::to_vec_pretty(&sealed)?;
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("refusing to overwrite {}", output.display()))?;
            file.write_all(&encoded)?;
            file.write_all(b"\n")?;
            file.sync_all()?;
            println!(
                "profile_sealed={} crc32=0x{:08x}",
                output.display(),
                sealed.crc32
            );
        }
        Command::InterfaceProfileApply {
            profile,
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "profile apply requires --confirm-volatile-write"
            );
            let parsed = interface_profile::Profile::parse(&fs::read(&profile)?)?;
            for command in parsed.commands()? {
                if let Err(error) = run_interface_mutation(command) {
                    let _ = run_interface_mutation(0x182);
                    let rollback = run_interface_mutation(0x1c0);
                    bail!(
                        "profile apply failed at command 0x{command:x}: {error}; rollback={rollback:?}"
                    );
                }
            }
            println!(
                "profile_applied={} crc32=0x{:08x} volatile=true",
                profile.display(),
                parsed.crc32
            );
        }
        Command::AgentInterfaceRestore {
            confirm_volatile_write,
        } => {
            ensure!(
                confirm_volatile_write,
                "interface restore requires --confirm-volatile-write"
            );
            let status = run_interface_mutation(0x1c0)?;
            ensure!(
                le_u32(&status, 48)? == 0,
                "interface journals remain live after restore"
            );
            println!("restored=true {}", format_interface_status(&status)?);
        }
        Command::AgentInterfaceStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let status = client.command(0x1d0, 64)?;
            println!("{}", format_interface_status(&status)?);
        }
        Command::AgentInterfaceJournalStatus => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x1d1, 64)?;
            ensure!(
                data.len() == 64 && &data[..4] == b"P10J",
                "Phase 10 journal status mismatch"
            );
            println!(
                "original_model={} original_ordinal={} effect_journal_mask=0x{:x} master_original={} master_applied={} main_left={}/{} main_right={}/{} amp_out={}/{} unresolved_headphone_property={}/{} guitar={}/{}",
                le_u32(&data, 4)?,
                le_u32(&data, 8)?,
                le_u32(&data, 12)?,
                le_u32(&data, 16)?,
                le_u32(&data, 20)?,
                le_u32(&data, 24)?,
                le_u32(&data, 28)?,
                le_u32(&data, 32)?,
                le_u32(&data, 36)?,
                le_u32(&data, 40)?,
                le_u32(&data, 44)?,
                le_u32(&data, 48)?,
                le_u32(&data, 52)?,
                le_u32(&data, 56)?,
                le_u32(&data, 60)?
            );
        }
        Command::AgentInterfaceRetire => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let data = client.command(0x1df, 8)?;
            ensure!(
                data.len() == 8 && &data[..4] == b"P10X",
                "Phase 10 retire response mismatch"
            );
            let task_id = le_u32(&data, 4)?;
            for _ in 0..100 {
                let status = client.command(0x1de, 12)?;
                ensure!(
                    status.len() == 12 && &status[..4] == b"P10T",
                    "Phase 10 task status mismatch"
                );
                ensure!(
                    le_u32(&status, 4)? == task_id,
                    "Phase 10 task id changed during retirement"
                );
                if le_u32(&status, 8)? == 1 {
                    println!("retirement_verified=true task_id={task_id}");
                    return Ok(());
                }
                thread::sleep(Duration::from_millis(20));
            }
            bail!("Phase 10 worker did not retire within two seconds");
        }
        Command::AgentFailureTest {
            image,
            confirm_sha256,
        } => {
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let status = client.run_failure_acceptance(&bytes)?;
            println!(
                "corrupt_upload_rejected=true partial_upload_recovered=true rejected_command_contained=true stopped=true generation={} last_fault={}",
                status.generation, status.last_fault
            );
        }
        Command::AgentDiscoverySnapshot {
            image,
            confirm_sha256,
        } => {
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let snapshot = client.run_readonly_discovery(&bytes)?;
            println!(
                "root_pointer=0x{:08x} effects_raw={} i2s={:08x?}",
                snapshot.root_pointer,
                hex(&snapshot.effects),
                snapshot.i2s
            );
            println!(
                "playback_ring={:08x?} capture_ring={:08x?}",
                snapshot.playback_ring, snapshot.capture_ring
            );
            println!("dsp_tx={:08x?} agent_stopped=true", snapshot.dsp_tx);
            println!("preset_state={:08x?}", snapshot.preset);
        }
        Command::AgentDiscoverySave {
            image,
            output,
            confirm_sha256,
        } => {
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let snapshot = client.run_readonly_discovery(&bytes)?;
            let encoded = snapshot.encode();
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)?;
            file.write_all(&encoded)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == encoded,
                "snapshot disk readback mismatch"
            );
            println!(
                "snapshot={} bytes={} sha256={}",
                output.display(),
                encoded.len(),
                hex(&Sha256::digest(&encoded))
            );
        }
        Command::AgentDiscoveryDiff { before, after } => {
            let a = agent::DiscoverySnapshot::decode(&fs::read(&before)?)?;
            let b = agent::DiscoverySnapshot::decode(&fs::read(&after)?)?;
            let differences = a.differences(&b);
            println!("differences={}", differences.len());
            for difference in differences {
                println!("{difference}");
            }
        }
        Command::AgentPulseFx1 {
            image,
            confirm_sha256,
            confirm_volatile_write,
        } => {
            ensure!(confirm_volatile_write, "requires --confirm-volatile-write");
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let result = client.run_fx1_pulse(&bytes)?;
            println!(
                "fx1_pulse=true original={} requested={} set_status={} set_shadow={} restore_status={} restored_shadow={} rollback_verified=true agent_stopped=true",
                result.original,
                result.requested,
                result.set_status,
                result.set_shadow,
                result.restore_status,
                result.restored_shadow
            );
        }
        Command::AgentPulseEffectGroup {
            image,
            confirm_sha256,
            confirm_volatile_write,
        } => {
            ensure!(confirm_volatile_write, "requires --confirm-volatile-write");
            let bytes =
                fs::read(&image).with_context(|| format!("read agent {}", image.display()))?;
            let expected = parse_sha256(&confirm_sha256)?;
            ensure!(
                Sha256::digest(&bytes).as_slice() == expected,
                "agent SHA-256 confirmation mismatch"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let result = client.run_effect_group_disable(&bytes)?;
            println!(
                "effect_group_pulse=true original_mask=0x{:02x} set_verified_mask=0x{:02x} restore_verified_mask=0x{:02x} set_error={} restore_error={} ticks={} rollback_verified=true agent_stopped=true",
                result.original_mask,
                result.set_verified_mask,
                result.restore_verified_mask,
                result.first_set_error,
                result.first_restore_error,
                result.ticks
            );
        }
        Command::AgentStop => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let interface = client.command(0x1d0, 64)?;
            let retired = if interface.len() == 64 && &interface[..4] == b"P10S" {
                Some(client.command(0x1de, 12)?)
            } else {
                None
            };
            ensure_interface_stop_safe(&interface, retired.as_deref())?;
            let status = client.stop()?;
            println!(
                "agent_stopped=true generation={} last_fault={}",
                status.generation, status.last_fault
            );
        }
        Command::BuildId => {
            let handle = open_tt()?;
            let identity = bridge::Client::new(&handle, Duration::from_secs(15)).build_id()?;
            println!("build_id={identity}");
        }
        Command::I2s0Snapshot => {
            let handle = open_tt()?;
            let snapshot = bridge::Client::new(&handle, Duration::from_secs(15)).i2s0_snapshot()?;
            println!(
                "i2s0_dao=0x{:08x} i2s0_dai=0x{:08x} state=0x{:08x}",
                snapshot.dao, snapshot.dai, snapshot.state
            );
            println!(
                "dma1=0x{:08x} dma2=0x{:08x} irq=0x{:08x}",
                snapshot.dma1, snapshot.dma2, snapshot.irq
            );
            println!(
                "txrate=0x{:08x} rxrate=0x{:08x} txbitrate=0x{:08x} rxbitrate=0x{:08x}",
                snapshot.txrate, snapshot.rxrate, snapshot.txbitrate, snapshot.rxbitrate
            );
            println!(
                "txmode=0x{:08x} rxmode=0x{:08x}",
                snapshot.txmode, snapshot.rxmode
            );
        }
        Command::AudioClockSnapshot => {
            let handle = open_tt()?;
            let snapshot =
                bridge::Client::new(&handle, Duration::from_secs(15)).audio_clock_snapshot()?;
            println!(
                "creg6=0x{:08x} base_audio_clk=0x{:08x}",
                snapshot.creg6, snapshot.base_audio_clk
            );
            println!(
                "ccu1_base_stat=0x{:08x} apb1_i2s_cfg=0x{:08x} apb1_i2s_stat=0x{:08x}",
                snapshot.ccu1_base_stat, snapshot.apb1_i2s_cfg, snapshot.apb1_i2s_stat
            );
            println!(
                "ccu2_base_stat=0x{:08x} audio_cfg=0x{:08x} audio_stat=0x{:08x}",
                snapshot.ccu2_base_stat, snapshot.audio_cfg, snapshot.audio_stat
            );
        }
        Command::SharcAudioSnapshot => {
            let handle = open_tt()?;
            let snapshot =
                bridge::Client::new(&handle, Duration::from_secs(15)).sharc_audio_snapshot()?;
            println!("pcg_ctla0[0x24c0]=0x{:08x}", snapshot.pcg_ctla0);
            println!("pcg_ctla1[0x24c1]=0x{:08x}", snapshot.pcg_ctla1);
            println!("pcg_sync1[0x24c5]=0x{:08x}", snapshot.pcg_sync1);
            println!("sru_clk4[0x2434]=0x{:08x}", snapshot.sru_clk4);
        }
        Command::CompanionSignature => {
            let handle = open_tt()?;
            let (signature, image) =
                bridge::Client::new(&handle, Duration::from_secs(15)).companion_signature()?;
            let digest = Sha256::digest(&signature);
            println!(
                "runtime=0x10080000 bytes=64 sha256={} classification={image}",
                hex(&digest)
            );
            println!("data={}", hex(&signature));
        }
        Command::Usb0Snapshot => {
            let handle = open_tt()?;
            let snapshot = bridge::Client::new(&handle, Duration::from_secs(15)).usb0_snapshot()?;
            const NAMES: [&str; 14] = [
                "usbcmd",
                "usbsts",
                "usbintr",
                "frindex",
                "deviceaddr",
                "endpointlistaddr",
                "portsc1",
                "usbmode",
                "endptsetupstat",
                "endptprime",
                "endptstat",
                "endptcomplete",
                "endptctrl1",
                "endptctrl2",
            ];
            for (name, value) in NAMES.iter().zip(snapshot.registers) {
                println!("{name}=0x{value:08x}");
            }
        }
        Command::AudioRings => {
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(15));
            for (page, name) in ["playback", "capture"].iter().enumerate() {
                let ring = client.audio_ring(page as u16)?;
                println!(
                    "ring={name} atomic=false raw={:08x?} plausible_occupancy_words={:?}",
                    ring.raw, ring.plausible_occupancy_words
                );
            }
        }
        Command::DspTxSnapshot => {
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            println!(
                "atomic=false submission_authorized=false raw={:08x?}",
                client.dsp_tx_snapshot()?
            );
        }
        Command::FlashDump {
            output,
            confirm_flash_page_firmware,
        } => {
            ensure!(
                confirm_flash_page_firmware,
                "requires --confirm-flash-page-firmware after verifying FRP1 firmware boot"
            );
            let mut file = OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&output)?;
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let bytes = client.flash_dump()?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == bytes,
                "flash dump disk readback mismatch"
            );
            println!(
                "bytes={} sha256={} atomic=false placement_authorized=false",
                bytes.len(),
                hex(&Sha256::digest(&bytes))
            );
        }
        Command::CallbackDump {
            output,
            confirm_callback_word_firmware,
        } => {
            ensure!(
                confirm_callback_word_firmware,
                "requires --confirm-callback-word-firmware after verifying CBR1 firmware boot"
            );
            let mut file = OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&output)?;
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let bytes = client.callback_dump()?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == bytes,
                "callback dump disk readback mismatch"
            );
            let count = u32::from_le_bytes(bytes[..4].try_into().unwrap());
            println!(
                "bytes={} sha256={} count={} count_within_capacity={} atomic=false binding_authorized=false pointers_followed=false",
                bytes.len(),
                hex(&Sha256::digest(&bytes)),
                count,
                count <= 8
            );
        }
        Command::ServiceDump {
            output,
            confirm_service_word_firmware,
        } => {
            ensure!(
                confirm_service_word_firmware,
                "requires --confirm-service-word-firmware after verifying SWV1 firmware boot"
            );
            let mut file = OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&output)?;
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let bytes = client.service_dump()?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == bytes,
                "service dump disk readback mismatch"
            );
            println!(
                "bytes={} sha256={} atomic=false binding_authorized=false pointers_followed=false",
                bytes.len(),
                hex(&Sha256::digest(&bytes))
            );
        }
        Command::AhbDump {
            output,
            confirm_ahb_word_firmware,
        } => {
            ensure!(
                confirm_ahb_word_firmware,
                "requires --confirm-ahb-word-firmware after verifying AHW1 firmware boot"
            );
            let mut file = OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&output)?;
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let bytes = client.ahb_dump()?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == bytes,
                "AHB dump disk readback mismatch"
            );
            println!(
                "bytes={} sha256={} base=0x200020a4 atomic=false placement_authorized=false",
                bytes.len(),
                hex(&Sha256::digest(&bytes))
            );
        }
        Command::FlashMetadataSnapshot {
            confirm_flash_metadata_firmware,
        } => {
            ensure!(
                confirm_flash_metadata_firmware,
                "requires --confirm-flash-metadata-firmware after verifying the diagnostic image has booted"
            );
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let bytes = client.flash_metadata_snapshot()?;
            println!("raw={}", hex(&bytes));
            println!("{}", flash_metadata::CachedFlashMetadata::decode(&bytes)?);
        }
        Command::TaskSnapshot => {
            let handle = open_tt()?;
            let client = bridge::Client::new(&handle, Duration::from_secs(2));
            let before = client.task_page(16)?;
            println!("atomic=false task_creation_authorized=false");
            println!("metadata_before_raw={before:08x?}");
            for page in 0..16 {
                println!("task={page} raw={:08x?}", client.task_page(page)?);
            }
            println!("metadata_after_raw={:08x?}", client.task_page(16)?);
        }
        Command::EffectShadows => {
            let handle = open_tt()?;
            let snapshot =
                bridge::Client::new(&handle, Duration::from_secs(15)).effect_shadows()?;
            println!("source=local_shadow atomic=false dsp_acknowledged=unknown bypass=unproven");
            for (name, value) in ["fx1", "fx2", "fx3", "fx4", "postcomp"]
                .iter()
                .zip(snapshot.fx1_fx2_fx3_fx4_postcomp_raw)
            {
                println!("{name}_raw=0x{value:02x}");
            }
            println!("wah_raw=0x{:08x}", snapshot.wah_raw);
        }
        Command::GpdmaSnapshot => {
            let handle = open_tt()?;
            let snapshot =
                bridge::Client::new(&handle, Duration::from_secs(15)).gpdma_snapshot()?;
            println!(
                "enabled_channels=0x{:08x} controller_config=0x{:08x}",
                snapshot.enabled_channels, snapshot.controller_config
            );
            for (index, channel) in snapshot.channels.iter().enumerate() {
                println!(
                    "channel{index}_observed_enable_mask=0x{:08x}",
                    snapshot.enabled_observations[index]
                );
                println!("channel{index}_src=0x{:08x}", channel[0]);
                println!("channel{index}_dest=0x{:08x}", channel[1]);
                println!("channel{index}_lli=0x{:08x}", channel[2]);
                println!("channel{index}_control=0x{:08x}", channel[3]);
                println!("channel{index}_config=0x{:08x}", channel[4]);
                let control = bridge::decode_gpdma_control(channel[3]);
                let config = bridge::decode_gpdma_config(channel[4]);
                println!(
                    "channel{index}_decoded=enabled:{} active:{} halted:{} src_peripheral:{} dest_peripheral:{} flow:{} remaining:{} src_width:{} dest_width:{} src_increment:{} dest_increment:{}",
                    config.enabled,
                    config.active,
                    config.halted,
                    config.source_peripheral,
                    config.destination_peripheral,
                    config.flow_control,
                    control.transfers_remaining,
                    control.source_width,
                    control.destination_width,
                    control.source_increment,
                    control.destination_increment
                );
            }
        }
        Command::BridgeBackup { output } => {
            use std::io::Write;
            let handle = open_tt()?;
            let envelope =
                bridge::Client::new(&handle, Duration::from_secs(30)).read_active_envelope()?;
            bridge::validate_backup(&envelope)?;
            let mut file = fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)?;
            file.write_all(&envelope)?;
            file.sync_all()?;
            ensure!(
                fs::read(&output)? == envelope,
                "backup disk readback mismatch"
            );
            println!(
                "backup_bytes={} envelope_sha256={}",
                envelope.len(),
                hex(&Sha256::digest(&envelope))
            );
        }
        Command::BridgeStage {
            image,
            confirm_active_sha256,
        } => {
            let payload = fs::read(&image)
                .with_context(|| format!("read decoded MainCode {}", image.display()))?;
            let envelope = bridge::envelope(&payload)?;
            let confirmation = parse_sha256(&confirm_active_sha256)?;
            let handle = open_tt()?;
            let digest = bridge::Client::new(&handle, Duration::from_secs(30))
                .stage(&envelope, &confirmation)?;
            println!(
                "staged_bytes={} staged_sha256={}",
                envelope.len(),
                hex(&digest)
            );
            println!("active_slot_changed=false");
        }
        Command::BridgeCommit {
            confirm_staged_sha256,
        } => {
            let confirmation = parse_sha256(&confirm_staged_sha256)?;
            let handle = open_tt()?;
            let digest =
                bridge::Client::new(&handle, Duration::from_secs(120)).commit(&confirmation)?;
            println!("commit=verified active_sha256={}", hex(&digest));
        }
        Command::EditorVersion => {
            let data = editor_transaction(&open_tt()?, 1, &[])?;
            ensure!(data.len() == 4, "editor version response is not four bytes");
            let raw = le_u32(&data, 0)?;
            println!(
                "editor_version={}.{:02x} raw=0x{raw:08x}",
                raw >> 24,
                (raw >> 16) & 0xff
            );
        }
        Command::LibrarianVersion => {
            let data = librarian_scalar_transaction(&open_tt()?, librarian::Command::Version, &[])?;
            let raw = librarian::scalar_response(&data, "librarian version")?;
            println!(
                "usb_accessed=true librarian_version={}.{:02x} raw=0x{raw:08x}",
                raw >> 24,
                (raw >> 16) & 0xff
            );
        }
        Command::LibrarianPresetCount => {
            let data =
                librarian_scalar_transaction(&open_tt()?, librarian::Command::PresetCount, &[])?;
            let count = librarian::scalar_response(&data, "preset count")?;
            ensure!(count <= 1024, "implausible preset count {count}");
            println!("usb_accessed=true preset_count={count}");
        }
        Command::LibrarianBackup { directory } => {
            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let count_data =
                librarian_scalar_transaction(&handle, librarian::Command::PresetCount, &[])?;
            let count = librarian::scalar_response(&count_data, "preset count")?;
            ensure!(
                count > 0 && count <= 1024,
                "implausible preset count {count}"
            );
            let mut infos = Vec::with_capacity(count as usize);
            let mut files = Vec::with_capacity(count as usize);
            for index in 0..count {
                let info = librarian_preset_info(&handle, index)
                    .with_context(|| format!("read preset {index} metadata"))?;
                let file = librarian_preset_file(&handle, index, info.file_size)
                    .with_context(|| format!("download preset {index}"))?;
                librarian::validate_preset(&file)
                    .with_context(|| format!("validate downloaded preset {index}"))?;
                infos.push(info);
                files.push(file);
            }
            let presets = infos
                .iter()
                .zip(&files)
                .map(|(info, data)| librarian::BankPreset { info, data })
                .collect::<Vec<_>>();
            librarian::create_bank_backup(&directory, firmware_raw, &presets)?;
            let verified = librarian::verify_bank_backup(&directory)?;
            println!("usb_accessed=true bank_backup_verified=true");
            println!("directory={}", directory.display());
            println!("firmware_raw=0x{:08x}", verified.firmware_raw);
            println!("preset_count={}", verified.preset_count);
            println!("total_bytes={}", verified.total_bytes);
        }
        Command::ToneList => {
            product::activate_library()?;
            print!("{}", product::run_librarian(&["list".into()])?);
        }
        Command::ToneSelect { slot } => {
            ensure!(slot < 100, "preset slot must be in 0..99");
            product::activate_library()?;
            print!(
                "{}",
                product::run_librarian(&["select".into(), slot.to_string()])?
            );
        }
        Command::ToneExport { slot, directory } => {
            ensure!(slot < 100, "preset slot must be in 0..99");
            product::activate_library()?;
            print!(
                "{}",
                product::run_librarian(&[
                    "export".into(),
                    slot.to_string(),
                    directory.display().to_string()
                ])?
            );
        }
        Command::ToneImport {
            slot,
            preset,
            operation_directory,
            confirm_persistent_write,
        } => {
            ensure!(slot < 100, "preset slot must be in 0..99");
            product::activate_library()?;
            ensure!(
                confirm_persistent_write,
                "refusing persistent preset import without --confirm-persistent-write"
            );
            print!(
                "{}",
                product::run_librarian(&[
                    "import-l6p".into(),
                    slot.to_string(),
                    preset.display().to_string(),
                    operation_directory.display().to_string(),
                    "--confirm-persistent-write".into()
                ])?
            );
        }
        Command::ToneApplyPatch {
            slot,
            patch,
            operation_directory,
            confirm_persistent_write,
        } => {
            ensure!(slot < 100, "preset slot must be in 0..99");
            product::activate_library()?;
            ensure!(
                confirm_persistent_write,
                "refusing persistent tone patch without --confirm-persistent-write"
            );
            print!(
                "{}",
                product::run_librarian(&[
                    "apply-patch".into(),
                    slot.to_string(),
                    patch.display().to_string(),
                    operation_directory.display().to_string(),
                    "--confirm-persistent-write".into()
                ])?
            );
        }
        Command::LibrarianEncode {
            operation,
            index,
            destination,
            input,
            output,
        } => {
            use librarian::Command as L;
            let no_body = |command| librarian::request(command, &[]);
            let require_index = || index.context("this operation requires --index");
            let frame = match operation.as_str() {
                "version" => no_body(L::Version)?,
                "symbol-table-size" => no_body(L::SymbolTableSize)?,
                "symbol-table" => no_body(L::SymbolTable)?,
                "handshake" => {
                    let path = input.as_ref().context("handshake requires --input")?;
                    librarian::request(L::Handshake, &fs::read(path)?)?
                }
                "preset-count" => no_body(L::PresetCount)?,
                "preset-name" => librarian::indexed(L::PresetName, require_index()?)?,
                "preset-uuid" => librarian::indexed(L::PresetUuid, require_index()?)?,
                "preset-checksum" => librarian::indexed(L::PresetChecksum, require_index()?)?,
                "move" => librarian::move_preset(
                    require_index()?,
                    destination.context("move requires --destination")?,
                )?,
                "preset-file-size" => librarian::indexed(L::PresetFileSize, require_index()?)?,
                "get-preset" => librarian::indexed(L::GetPresetFile, require_index()?)?,
                "set-preset" => {
                    let path = input.as_ref().context("preset upload requires --input")?;
                    let preset = fs::read(path)?;
                    let upload = librarian::set_preset(require_index()?, &preset)?;
                    println!("payload_bytes={}", upload.payload.len());
                    println!("payload_sha256={}", hex(&Sha256::digest(upload.payload)));
                    upload.request
                }
                "set-and-load" => bail!(
                    "TT 2.61 rejects generic-client command 15; use verified command 12 then command 13"
                ),
                "load-preset" => librarian::indexed(L::LoadHardwarePreset, require_index()?)?,
                "preset-info" => librarian::indexed(L::PresetInfo, require_index()?)?,
                _ => bail!("unknown librarian operation {operation}"),
            };
            if let Some(path) = output {
                let mut file = OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(&path)?;
                file.write_all(&frame)?;
                file.sync_all()?;
            }
            println!(
                "usb_accessed=false operation={operation} bytes={}",
                frame.len()
            );
            println!("frame_hex={}", hex(&frame));
        }
        Command::LibrarianDecode {
            kind,
            input,
            output,
        } => {
            let data = fs::read(&input)?;
            match kind.as_str() {
                "scalar" => println!(
                    "usb_accessed=false value={}",
                    librarian::scalar_response(&data, &kind)?
                ),
                "result-scalar" => println!(
                    "usb_accessed=false value={}",
                    librarian::result_scalar_response(&data, &kind)?
                ),
                "result" => {
                    librarian::result_response(&data, &kind)?;
                    println!("usb_accessed=false result=success");
                }
                "result-uuid" => println!(
                    "usb_accessed=false uuid=0x{:016x}",
                    librarian::result_uuid_response(&data, &kind)?
                ),
                "result-name" => {
                    let name = librarian::result_name_response(&data, &kind)?;
                    println!("usb_accessed=false name={}", String::from_utf8_lossy(name));
                    println!("name_hex={}", hex(name));
                }
                "result-info" => {
                    let info = librarian::result_info_response(&data, &kind)?;
                    println!("usb_accessed=false uuid=0x{:016x}", info.uuid);
                    println!("checksum=0x{:08x}", info.checksum);
                    println!("file_size={}", info.file_size);
                    println!("name={}", String::from_utf8_lossy(&info.name));
                    println!("name_hex={}", hex(&info.name));
                }
                "result-blob" => {
                    let blob = librarian::result_blob_response(&data, &kind)?;
                    if let Some(path) = output {
                        let mut file = OpenOptions::new()
                            .write(true)
                            .create_new(true)
                            .open(&path)?;
                        file.write_all(blob)?;
                        file.sync_all()?;
                    }
                    println!("usb_accessed=false blob_bytes={}", blob.len());
                    println!("blob_sha256={}", hex(&Sha256::digest(blob)));
                }
                _ => bail!("unknown librarian response kind {kind}"),
            }
        }
        Command::LibrarianValidatePreset { input } => {
            let data =
                fs::read(&input).with_context(|| format!("read preset {}", input.display()))?;
            let summary = librarian::validate_preset(&data)?;
            println!("usb_accessed=false valid=true bytes={}", data.len());
            println!("sha256={}", hex(&Sha256::digest(&data)));
            println!("format=L6Preset version={}", summary.format_version);
            println!("device=0x{:08x}", summary.device);
            println!("device_version=0x{:08x}", summary.device_version);
            println!("name={}", summary.name);
        }
        Command::LibrarianVerifyBank { directory } => {
            let verified = librarian::verify_bank_backup(&directory)?;
            println!("usb_accessed=false bank_valid=true");
            println!("firmware_raw=0x{:08x}", verified.firmware_raw);
            println!("preset_count={}", verified.preset_count);
            println!("total_bytes={}", verified.total_bytes);
        }
        Command::LibrarianAgentFrame {
            operation,
            index,
            transaction,
            offset,
            length,
            response,
        } => {
            let operation = match operation.as_str() {
                "info" => librarian::AgentReadOperation::PresetInfo,
                "file-chunk" => librarian::AgentReadOperation::PresetFileChunk,
                _ => bail!("unknown librarian-agent operation {operation}"),
            };
            let request = librarian::AgentReadRequest {
                transaction,
                operation,
                index,
                offset,
                length,
            };
            let encoded = request.encode()?;
            println!("usb_accessed=false request_hex={}", hex(&encoded));
            if let Some(path) = response {
                let reply = librarian::AgentReadResponse::decode(&fs::read(path)?, request)?;
                println!("transaction=0x{:08x}", reply.transaction);
                println!("result={}", reply.result);
                println!("total_length={}", reply.total_length);
                println!("offset={}", reply.offset);
                println!("payload_hex={}", hex(&reply.payload));
            }
        }
        Command::LibrarianAgentUploadBegin {
            index,
            transaction,
            input,
        } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let report = librarian::decode_raw_preset(&data)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == data,
                "raw preset is not lossless"
            );
            let frame = librarian::AgentUploadBegin {
                transaction,
                index,
                total_length: u32::try_from(data.len())?,
                payload_crc32: crc32fast::hash(&data),
            }
            .encode()?;
            println!("usb_accessed=false replay_authorized=false");
            println!("payload_sha256={}", hex(&Sha256::digest(&data)));
            println!("frame_hex={}", hex(&frame));
        }
        Command::LibrarianAgentUploadChunk {
            transaction,
            offset,
            input,
        } => {
            let data = fs::read(&input)
                .with_context(|| format!("read upload chunk {}", input.display()))?;
            let frame = librarian::AgentUploadChunk {
                transaction,
                offset,
                payload: &data,
            }
            .encode()?;
            println!("usb_accessed=false replay_authorized=false");
            println!("frame_hex={}", hex(&frame));
        }
        Command::LibrarianAgentInfo { index } => {
            ensure!(index < 100, "preset index exceeds TT bank");
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            librarian_agent_capabilities(&mut client)?;
            let info = librarian_agent_info_v16(&mut client, index)?;
            println!("usb_accessed=true agent=v16-readonly index={index}");
            println!("uuid=0x{:016x}", info.uuid);
            println!("checksum=0x{:08x}", info.checksum);
            println!("file_size={}", info.file_size);
            println!("name={}", String::from_utf8_lossy(&info.name));
        }
        Command::LibrarianAgentList => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            librarian_agent_capabilities(&mut client)?;
            println!("usb_accessed=true agent=v16-readonly preset_count=100");
            for index in 0..100 {
                let info = librarian_agent_info_v16(&mut client, index)?;
                let name = info.name.strip_suffix(&[0]).unwrap_or(&info.name);
                println!("{index:02}\t{}", String::from_utf8_lossy(name));
            }
        }
        Command::LibrarianAgentDownload { index, output } => {
            ensure!(index < 100, "preset index exceeds TT bank");
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            librarian_agent_capabilities(&mut client)?;
            let before = librarian_agent_info_v16(&mut client, index)?;
            let data = librarian_agent_file_v16(&mut client, index, before.file_size)?;
            let after = librarian_agent_info_v16(&mut client, index)?;
            ensure!(
                before == after,
                "preset metadata changed during acquisition"
            );
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create preset capture {}", output.display()))?;
            file.write_all(&data)?;
            file.sync_all()?;
            println!("usb_accessed=true agent=v16-readonly index={index}");
            println!("output={}", output.display());
            println!("bytes={}", data.len());
            println!("sha256={}", hex(&Sha256::digest(&data)));
            println!("firmware_checksum=0x{:08x}", before.checksum);
            println!("name={}", String::from_utf8_lossy(&before.name));
        }
        Command::LibrarianAgentBackup { directory } => {
            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            librarian_agent_capabilities(&mut client)?;
            let mut infos = Vec::with_capacity(100);
            let mut files = Vec::with_capacity(100);
            for index in 0..100 {
                let before = librarian_agent_info_v16(&mut client, index)?;
                let data = librarian_agent_file_v16(&mut client, index, before.file_size)?;
                let after = librarian_agent_info_v16(&mut client, index)?;
                ensure!(
                    before == after,
                    "preset {index} metadata changed during acquisition"
                );
                infos.push(before);
                files.push(data);
            }
            let presets = infos
                .iter()
                .zip(&files)
                .map(|(info, data)| librarian::RawBankPreset { info, data })
                .collect::<Vec<_>>();
            librarian::create_raw_bank_backup(&directory, firmware_raw, &presets)?;
            let verified = librarian::verify_raw_bank_backup(&directory)?;
            println!("usb_accessed=true agent=v16-readonly raw_bank_verified=true");
            println!("directory={}", directory.display());
            println!("firmware_raw=0x{:08x}", verified.firmware_raw);
            println!("preset_count={}", verified.preset_count);
            println!("total_bytes={}", verified.total_bytes);
        }
        Command::LibrarianAgentRetire => {
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            librarian_agent_capabilities(&mut client)?;
            let status = librarian_agent_retire(&mut client)?;
            println!(
                "usb_accessed=true librarian_worker_retired=true agent_stopped=true generation={} last_fault={}",
                status.generation, status.last_fault
            );
        }
        Command::LibrarianAgentIdentityUpload {
            index,
            input,
            backup,
            agent: agent_path,
            confirm_sha256,
            confirm_persistent_write,
        } => {
            const V17_SHA256: &str =
                "f7445723035754cdd9de5c87892da8716b0145fbf2725f768152cb0a9fc903b7";
            ensure!(index < 100, "preset index exceeds TT bank");
            ensure!(
                confirm_persistent_write,
                "identity upload requires --confirm-persistent-write"
            );
            ensure!(
                confirm_sha256 == V17_SHA256,
                "confirmation is not the accepted v17 image SHA-256"
            );
            let agent_bytes = fs::read(&agent_path)
                .with_context(|| format!("read agent {}", agent_path.display()))?;
            ensure!(
                hex(&Sha256::digest(&agent_bytes)) == V17_SHA256,
                "v17 agent file SHA-256 mismatch"
            );
            let candidate = fs::read(&input)
                .with_context(|| format!("read identity preset {}", input.display()))?;
            let report = librarian::decode_raw_preset(&candidate)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == candidate,
                "identity preset does not round-trip exactly"
            );
            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 0 && initial.error == 0 && initial.last_fault == 0,
                "loader is not clean and idle before v17"
            );
            client.upload(&agent_bytes)?;
            client.start()?;
            let operation = (|| -> Result<(u64, u32)> {
                let caps = librarian_agent_capabilities(&mut client)?;
                ensure!(
                    caps.protocol == 3 && caps.features == 15,
                    "active agent lacks the accepted v17 upload ABI"
                );
                let (infos, files) = librarian_agent_acquire_raw_bank(&mut client)?;
                let presets = infos
                    .iter()
                    .zip(&files)
                    .map(|(info, data)| librarian::RawBankPreset { info, data })
                    .collect::<Vec<_>>();
                librarian::create_raw_bank_backup(&backup, firmware_raw, &presets)?;
                librarian::verify_raw_bank_backup(&backup)?;
                let original = &files[index as usize];
                ensure!(
                    candidate == *original,
                    "identity-only gate requires input to equal the freshly backed-up slot"
                );
                librarian_agent_upload_once(&mut client, index, &candidate)?;
                let after_info = librarian_agent_info_v16(&mut client, index)?;
                let after = librarian_agent_file_v16(&mut client, index, after_info.file_size)?;
                if after != *original {
                    librarian_agent_upload_once(&mut client, index, original)
                        .context("identity readback mismatch and rollback upload failed")?;
                    let restored_info = librarian_agent_info_v16(&mut client, index)?;
                    let restored =
                        librarian_agent_file_v16(&mut client, index, restored_info.file_size)?;
                    ensure!(restored == *original, "identity rollback readback mismatch");
                    bail!("identity upload changed bytes; original was restored");
                }
                Ok((after_info.uuid, after_info.checksum))
            })();
            let retired = librarian_agent_retire(&mut client);
            let ((uuid, checksum), retired) = match (operation, retired) {
                (Ok(values), Ok(status)) => (values, status),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(_), Err(cleanup)) => {
                    return Err(cleanup)
                        .context("identity upload passed but v17 retirement failed");
                }
                (Err(primary), Err(cleanup)) => bail!(
                    "identity upload failed: {primary:#}; v17 retirement also failed: {cleanup:#}"
                ),
            };
            println!("usb_accessed=true identity_upload_verified=true index={index}");
            println!("backup={}", backup.display());
            println!("bytes={}", candidate.len());
            println!("sha256={}", hex(&Sha256::digest(&candidate)));
            println!("uuid=0x{uuid:016x} firmware_checksum=0x{checksum:08x}");
            println!(
                "agent_stopped=true generation={} last_fault={}",
                retired.generation, retired.last_fault
            );
        }
        Command::LibrarianAgentUploadPulse {
            index,
            input,
            backup,
            agent: agent_path,
            confirm_sha256,
            confirm_persistent_write,
        } => {
            const V17_SHA256: &str =
                "f7445723035754cdd9de5c87892da8716b0145fbf2725f768152cb0a9fc903b7";
            ensure!(index < 100, "preset index exceeds TT bank");
            ensure!(
                confirm_persistent_write,
                "upload pulse requires --confirm-persistent-write"
            );
            ensure!(
                confirm_sha256 == V17_SHA256,
                "confirmation is not the accepted v17 SHA-256"
            );
            let agent_bytes = fs::read(&agent_path)
                .with_context(|| format!("read agent {}", agent_path.display()))?;
            ensure!(
                hex(&Sha256::digest(&agent_bytes)) == V17_SHA256,
                "v17 agent file SHA-256 mismatch"
            );
            let candidate = fs::read(&input)
                .with_context(|| format!("read candidate preset {}", input.display()))?;
            let mut report = librarian::decode_raw_preset(&candidate)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == candidate,
                "candidate is not lossless"
            );

            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 0 && initial.error == 0 && initial.last_fault == 0,
                "loader is not clean and idle before v17"
            );
            client.upload(&agent_bytes)?;
            client.start()?;
            let operation = (|| -> Result<(String, String)> {
                let caps = librarian_agent_capabilities(&mut client)?;
                ensure!(
                    caps.protocol == 3 && caps.features == 15,
                    "active agent lacks v17 upload ABI"
                );
                let (infos, files) = librarian_agent_acquire_raw_bank(&mut client)?;
                let presets = infos
                    .iter()
                    .zip(&files)
                    .map(|(info, data)| librarian::RawBankPreset { info, data })
                    .collect::<Vec<_>>();
                librarian::create_raw_bank_backup(&backup, firmware_raw, &presets)?;
                librarian::verify_raw_bank_backup(&backup)?;
                let original = &files[index as usize];
                ensure!(
                    candidate != *original,
                    "upload-pulse candidate must differ from the target slot"
                );
                let candidate_sha = hex(&Sha256::digest(&candidate));
                let original_sha = hex(&Sha256::digest(original));

                let pulse = (|| -> Result<()> {
                    librarian_agent_upload_once(&mut client, index, &candidate)?;
                    let changed_info = librarian_agent_info_v16(&mut client, index)?;
                    let changed =
                        librarian_agent_file_v16(&mut client, index, changed_info.file_size)?;
                    ensure!(changed == candidate, "changed preset readback mismatch");
                    Ok(())
                })();

                let restore = (|| -> Result<()> {
                    librarian_agent_upload_once(&mut client, index, original)?;
                    let restored_info = librarian_agent_info_v16(&mut client, index)?;
                    let restored =
                        librarian_agent_file_v16(&mut client, index, restored_info.file_size)?;
                    ensure!(
                        restored == *original,
                        "original preset rollback readback mismatch"
                    );
                    ensure!(
                        restored_info == infos[index as usize],
                        "original preset metadata did not restore exactly"
                    );
                    Ok(())
                })();
                match (pulse, restore) {
                    (Ok(()), Ok(())) => Ok((candidate_sha, original_sha)),
                    (Err(primary), Ok(())) => {
                        Err(primary).context("candidate pulse failed; original restored")
                    }
                    (Ok(()), Err(rollback)) => {
                        Err(rollback).context("candidate verified but rollback failed")
                    }
                    (Err(primary), Err(rollback)) => bail!(
                        "candidate pulse failed: {primary:#}; rollback also failed: {rollback:#}"
                    ),
                }
            })();
            let retired = librarian_agent_retire(&mut client);
            let ((candidate_sha, original_sha), retired) = match (operation, retired) {
                (Ok(values), Ok(status)) => (values, status),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(_), Err(cleanup)) => {
                    return Err(cleanup).context("upload pulse passed but v17 retirement failed");
                }
                (Err(primary), Err(cleanup)) => bail!(
                    "upload pulse failed: {primary:#}; v17 retirement also failed: {cleanup:#}"
                ),
            };
            println!(
                "usb_accessed=true upload_pulse_verified=true rollback_verified=true index={index}"
            );
            println!("backup={}", backup.display());
            println!("candidate_sha256={candidate_sha}");
            println!("restored_sha256={original_sha}");
            println!(
                "agent_stopped=true generation={} last_fault={}",
                retired.generation, retired.last_fault
            );
        }
        Command::LibrarianAgentUploadPulseActive {
            index,
            input,
            backup,
            activate_hold_ms,
            confirm_persistent_write,
        } => {
            ensure!(index < 100, "preset index exceeds TT bank");
            ensure!(
                activate_hold_ms <= 30_000,
                "active preset hold exceeds the 30-second safety bound"
            );
            ensure!(
                confirm_persistent_write,
                "active upload pulse requires --confirm-persistent-write"
            );
            let candidate = fs::read(&input)
                .with_context(|| format!("read candidate preset {}", input.display()))?;
            let mut report = librarian::decode_raw_preset(&candidate)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == candidate,
                "candidate is not lossless"
            );
            let verified = librarian::verify_raw_bank_backup(&backup)?;
            let manifest = librarian::read_raw_bank_manifest(&backup)?;
            let entry = &manifest.entries[index as usize];
            let original_path = backup.join(&entry.file);
            let original = fs::read(&original_path)
                .with_context(|| format!("read original preset {}", original_path.display()))?;
            ensure!(
                candidate != original,
                "upload-pulse candidate must differ from target"
            );

            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            ensure!(
                firmware_raw == verified.firmware_raw,
                "live firmware does not match the verified backup"
            );
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 3 && initial.error == 0 && initial.last_fault == 0,
                "a clean active librarian agent is required"
            );
            let caps = librarian_agent_capabilities(&mut client)?;
            ensure!(
                matches!((caps.protocol, caps.features), (3, 15) | (4, 31)),
                "active agent lacks the upload ABI"
            );
            ensure!(
                activate_hold_ms == 0 || (caps.protocol, caps.features) == (4, 31),
                "candidate activation requires the v18 bank-operation ABI"
            );
            let original_selection = if activate_hold_ms == 0 {
                None
            } else {
                Some(librarian_agent_selection(&mut client)?)
            };
            let original_info = librarian_agent_info_v16(&mut client, index)?;
            let live_original =
                librarian_agent_file_v16(&mut client, index, original_info.file_size)?;
            ensure!(
                live_original == original,
                "live target differs from verified backup"
            );
            ensure!(
                original_info.uuid == entry.uuid
                    && original_info.checksum == entry.firmware_checksum
                    && original_info.file_size == entry.bytes
                    && original_info.name == entry.hardware_name.as_bytes(),
                "live target metadata differs from verified backup"
            );

            let pulse = (|| -> Result<()> {
                librarian_agent_upload_once(&mut client, index, &candidate)?;
                let changed_info = librarian_agent_info_v16(&mut client, index)?;
                let changed = librarian_agent_file_v16(&mut client, index, changed_info.file_size)?;
                ensure!(changed == candidate, "changed preset readback mismatch");
                if activate_hold_ms != 0 {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        index,
                        0,
                    )?;
                    ensure!(
                        response.selection == index
                            && librarian_agent_selection(&mut client)? == index,
                        "candidate activation did not select the target slot"
                    );
                    println!(
                        "audible_window_started=true index={index} hold_ms={activate_hold_ms}"
                    );
                    std::io::stdout().flush()?;
                    thread::sleep(Duration::from_millis(u64::from(activate_hold_ms)));
                }
                Ok(())
            })();
            let restore = (|| -> Result<()> {
                librarian_agent_upload_once(&mut client, index, &original)?;
                let restored_info = librarian_agent_info_v16(&mut client, index)?;
                let restored =
                    librarian_agent_file_v16(&mut client, index, restored_info.file_size)?;
                ensure!(
                    restored == original,
                    "original preset rollback readback mismatch"
                );
                ensure!(
                    restored_info == original_info,
                    "original metadata did not restore exactly"
                );
                if let Some(selection) = original_selection {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        selection,
                        0,
                    )?;
                    ensure!(
                        response.selection == selection
                            && librarian_agent_selection(&mut client)? == selection,
                        "original selection rollback did not verify"
                    );
                }
                Ok(())
            })();
            match (pulse, restore) {
                (Ok(()), Ok(())) => {}
                (Err(primary), Ok(())) => {
                    return Err(primary).context("candidate pulse failed; original restored");
                }
                (Ok(()), Err(rollback)) => {
                    return Err(rollback).context("candidate verified but rollback failed");
                }
                (Err(primary), Err(rollback)) => {
                    bail!("candidate pulse failed: {primary:#}; rollback also failed: {rollback:#}")
                }
            }
            let final_status = client.status()?;
            ensure!(
                final_status.state == 3 && final_status.error == 0 && final_status.last_fault == 0,
                "loader was not healthy after active upload pulse"
            );
            println!(
                "usb_accessed=true active_upload_pulse_verified=true rollback_verified=true index={index}"
            );
            println!("backup={}", backup.display());
            println!("candidate_sha256={}", hex(&Sha256::digest(&candidate)));
            println!("restored_sha256={}", hex(&Sha256::digest(&original)));
            println!("activation_rollback_verified={}", activate_hold_ms != 0);
            println!(
                "agent_active=true generation={} last_fault={}",
                final_status.generation, final_status.last_fault
            );
        }
        Command::LibrarianAgentUploadCommit {
            index,
            input,
            backup,
            journal,
            agent: agent_path,
            confirm_sha256,
            confirm_persistent_write,
        } => {
            ensure!(index < 100, "preset index exceeds TT bank");
            ensure!(
                confirm_persistent_write,
                "persistent upload requires --confirm-persistent-write"
            );
            ensure!(!journal.exists(), "upload journal already exists");
            let candidate = fs::read(&input)
                .with_context(|| format!("read candidate preset {}", input.display()))?;
            let mut report = librarian::decode_raw_preset(&candidate)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == candidate,
                "candidate is not lossless"
            );
            let candidate_sha = hex(&Sha256::digest(&candidate));

            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            load_exact_librarian_v17(&mut client, &agent_path, &confirm_sha256)?;
            let operation = (|| -> Result<librarian::UploadJournal> {
                let (infos, files) = librarian_agent_acquire_raw_bank(&mut client)?;
                let presets = infos
                    .iter()
                    .zip(&files)
                    .map(|(info, data)| librarian::RawBankPreset { info, data })
                    .collect::<Vec<_>>();
                let manifest = librarian::create_raw_bank_backup(&backup, firmware_raw, &presets)?;
                librarian::verify_raw_bank_backup(&backup)?;
                let original = &files[index as usize];
                ensure!(
                    candidate != *original,
                    "persistent upload candidate equals target slot"
                );
                let entry = &manifest.entries[index as usize];
                let mut record = librarian::UploadJournal {
                    format: "line6-tt-upload-journal-v1".to_owned(),
                    product: "AMPLIFi TT".to_owned(),
                    firmware_raw,
                    index,
                    backup_directory: backup.canonicalize()?.to_string_lossy().into_owned(),
                    original_file: entry.file.clone(),
                    original_sha256: entry.sha256.clone(),
                    original_uuid: entry.uuid,
                    original_firmware_checksum: entry.firmware_checksum,
                    candidate_sha256: candidate_sha.clone(),
                    state: librarian::UploadJournalState::Prepared,
                };
                librarian::create_upload_journal(&journal, &record)?;
                record.state = librarian::UploadJournalState::WriteStarted;
                librarian::update_upload_journal(&journal, &record)?;

                let write = (|| -> Result<()> {
                    librarian_agent_upload_once(&mut client, index, &candidate)?;
                    let info = librarian_agent_info_v16(&mut client, index)?;
                    let readback = librarian_agent_file_v16(&mut client, index, info.file_size)?;
                    ensure!(
                        readback == candidate,
                        "persistent candidate readback mismatch"
                    );
                    Ok(())
                })();
                if let Err(primary) = write {
                    record.state = librarian::UploadJournalState::RestoreStarted;
                    librarian::update_upload_journal(&journal, &record)?;
                    librarian_agent_upload_once(&mut client, index, original)
                        .with_context(|| format!("candidate write failed: {primary:#}; automatic restore upload failed"))?;
                    let restored_info = librarian_agent_info_v16(&mut client, index)?;
                    let restored =
                        librarian_agent_file_v16(&mut client, index, restored_info.file_size)?;
                    ensure!(
                        restored == *original && restored_info == infos[index as usize],
                        "automatic restore did not reproduce original bytes and metadata"
                    );
                    record.state = librarian::UploadJournalState::Restored;
                    librarian::update_upload_journal(&journal, &record)?;
                    return Err(primary)
                        .context("candidate write failed; original restored exactly");
                }
                record.state = librarian::UploadJournalState::CandidateVerified;
                librarian::update_upload_journal(&journal, &record)?;
                record.state = librarian::UploadJournalState::Committed;
                librarian::update_upload_journal(&journal, &record)?;
                Ok(record)
            })();
            let retired = librarian_agent_retire(&mut client);
            let (record, retired) = match (operation, retired) {
                (Ok(record), Ok(status)) => (record, status),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(_), Err(cleanup)) => {
                    return Err(cleanup).context(
                        "preset committed but v17 retirement failed; committed journal retained",
                    );
                }
                (Err(primary), Err(cleanup)) => bail!(
                    "persistent upload failed: {primary:#}; v17 retirement also failed: {cleanup:#}"
                ),
            };
            println!("usb_accessed=true persistent_upload_committed=true index={index}");
            println!("backup={}", record.backup_directory);
            println!("journal={} state=committed", journal.display());
            println!("candidate_sha256={candidate_sha}");
            println!(
                "agent_stopped=true generation={} last_fault={}",
                retired.generation, retired.last_fault
            );
        }
        Command::LibrarianAgentUploadCommitActive {
            index,
            input,
            backup,
            journal,
            activate,
            confirm_persistent_write,
        } => {
            ensure!(index < 100, "preset index exceeds TT bank");
            ensure!(
                confirm_persistent_write,
                "active persistent upload requires --confirm-persistent-write"
            );
            ensure!(!journal.exists(), "upload journal already exists");
            let candidate = fs::read(&input)
                .with_context(|| format!("read candidate preset {}", input.display()))?;
            let mut report = librarian::decode_raw_preset(&candidate)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            ensure!(
                librarian::encode_raw_preset(&report)? == candidate,
                "candidate is not lossless"
            );
            let candidate_sha = hex(&Sha256::digest(&candidate));
            let verified = librarian::verify_raw_bank_backup(&backup)?;
            let manifest = librarian::read_raw_bank_manifest(&backup)?;
            let entry = &manifest.entries[index as usize];
            let original_path = backup.join(&entry.file);
            let original = fs::read(&original_path)
                .with_context(|| format!("read original preset {}", original_path.display()))?;
            ensure!(
                candidate != original,
                "persistent upload candidate equals target slot"
            );

            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            ensure!(
                firmware_raw == verified.firmware_raw,
                "live firmware does not match the verified backup"
            );
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 3 && initial.error == 0 && initial.last_fault == 0,
                "a clean active librarian agent is required"
            );
            let caps = librarian_agent_capabilities(&mut client)?;
            ensure!(
                matches!((caps.protocol, caps.features), (3, 15) | (4, 31)),
                "active agent lacks the upload ABI"
            );
            ensure!(
                !activate || (caps.protocol, caps.features) == (4, 31),
                "preset activation requires the v18 bank-operation ABI"
            );
            let original_selection = if activate {
                Some(librarian_agent_selection(&mut client)?)
            } else {
                None
            };
            let original_info = librarian_agent_info_v16(&mut client, index)?;
            let live_original =
                librarian_agent_file_v16(&mut client, index, original_info.file_size)?;
            ensure!(
                live_original == original,
                "live target differs from verified backup"
            );
            ensure!(
                original_info.uuid == entry.uuid
                    && original_info.checksum == entry.firmware_checksum
                    && original_info.file_size == entry.bytes
                    && original_info.name == entry.hardware_name.as_bytes(),
                "live target metadata differs from verified backup"
            );

            let mut record = librarian::UploadJournal {
                format: "line6-tt-upload-journal-v1".to_owned(),
                product: "AMPLIFi TT".to_owned(),
                firmware_raw,
                index,
                backup_directory: backup.canonicalize()?.to_string_lossy().into_owned(),
                original_file: entry.file.clone(),
                original_sha256: entry.sha256.clone(),
                original_uuid: entry.uuid,
                original_firmware_checksum: entry.firmware_checksum,
                candidate_sha256: candidate_sha.clone(),
                state: librarian::UploadJournalState::Prepared,
            };
            librarian::create_upload_journal(&journal, &record)?;
            record.state = librarian::UploadJournalState::WriteStarted;
            librarian::update_upload_journal(&journal, &record)?;

            let write = (|| -> Result<()> {
                librarian_agent_upload_once(&mut client, index, &candidate)?;
                let info = librarian_agent_info_v16(&mut client, index)?;
                let readback = librarian_agent_file_v16(&mut client, index, info.file_size)?;
                ensure!(
                    readback == candidate,
                    "persistent candidate readback mismatch"
                );
                if activate {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        index,
                        0,
                    )?;
                    ensure!(
                        response.selection == index
                            && librarian_agent_selection(&mut client)? == index,
                        "committed preset activation did not verify"
                    );
                }
                Ok(())
            })();
            if let Err(primary) = write {
                record.state = librarian::UploadJournalState::RestoreStarted;
                librarian::update_upload_journal(&journal, &record)?;
                librarian_agent_upload_once(&mut client, index, &original).with_context(|| {
                    format!("candidate write failed: {primary:#}; automatic restore upload failed")
                })?;
                let restored_info = librarian_agent_info_v16(&mut client, index)?;
                let restored =
                    librarian_agent_file_v16(&mut client, index, restored_info.file_size)?;
                ensure!(
                    restored == original && restored_info == original_info,
                    "automatic restore did not reproduce original bytes and metadata"
                );
                if let Some(selection) = original_selection {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        selection,
                        0,
                    )?;
                    ensure!(
                        response.selection == selection
                            && librarian_agent_selection(&mut client)? == selection,
                        "automatic restore did not reproduce original selection"
                    );
                }
                record.state = librarian::UploadJournalState::Restored;
                librarian::update_upload_journal(&journal, &record)?;
                return Err(primary).context("candidate write failed; original restored exactly");
            }
            record.state = librarian::UploadJournalState::CandidateVerified;
            librarian::update_upload_journal(&journal, &record)?;
            record.state = librarian::UploadJournalState::Committed;
            librarian::update_upload_journal(&journal, &record)?;
            let final_status = client.status()?;
            ensure!(
                final_status.state == 3 && final_status.error == 0 && final_status.last_fault == 0,
                "loader was not healthy after active persistent upload"
            );
            println!("usb_accessed=true persistent_upload_committed=true index={index}");
            println!("backup={}", record.backup_directory);
            println!("journal={} state=committed", journal.display());
            println!("candidate_sha256={candidate_sha}");
            println!("activated={activate}");
            println!(
                "agent_active=true generation={} last_fault={}",
                final_status.generation, final_status.last_fault
            );
        }
        Command::LibrarianAgentSelectActive {
            index,
            confirm_volatile_activation,
        } => {
            ensure!(index < 100, "activation index exceeds TT bank");
            ensure!(
                confirm_volatile_activation,
                "preset selection requires --confirm-volatile-activation"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            let initial = client.status()?;
            ensure!(
                initial.state == 3 && initial.error == 0 && initial.last_fault == 0,
                "a clean active librarian agent is required"
            );
            let caps = librarian_agent_capabilities(&mut client)?;
            ensure!(
                (caps.protocol, caps.features) == (4, 31),
                "preset selection requires the v18 bank-operation ABI"
            );
            let previous = librarian_agent_selection(&mut client)?;
            if previous != index {
                let response = librarian_agent_bank_operation(
                    &mut client,
                    librarian::AgentBankOperation::Activate,
                    index,
                    0,
                )?;
                ensure!(
                    response.selection == index && librarian_agent_selection(&mut client)? == index,
                    "preset selection did not verify"
                );
            }
            let final_status = client.status()?;
            ensure!(
                final_status.state == 3 && final_status.error == 0 && final_status.last_fault == 0,
                "loader was not healthy after preset selection"
            );
            println!("usb_accessed=true preset_selected=true previous={previous} selected={index}");
            println!(
                "agent_active=true generation={} last_fault={}",
                final_status.generation, final_status.last_fault
            );
        }
        Command::LibrarianAgentUploadRecover {
            journal,
            agent: agent_path,
            confirm_sha256,
            confirm_persistent_write,
        } => {
            ensure!(
                confirm_persistent_write,
                "journal recovery requires --confirm-persistent-write"
            );
            let mut record = librarian::read_upload_journal(&journal)?;
            ensure!(
                !matches!(
                    record.state,
                    librarian::UploadJournalState::Committed
                        | librarian::UploadJournalState::Restored
                ),
                "journal is already terminal and must not be recovered"
            );
            let backup = Path::new(&record.backup_directory);
            let original = fs::read(backup.join(&record.original_file))?;
            ensure!(
                hex(&Sha256::digest(&original)) == record.original_sha256,
                "journal original hash mismatch"
            );
            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            ensure!(
                firmware_raw == record.firmware_raw,
                "device firmware differs from recovery journal"
            );
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            load_exact_librarian_v17(&mut client, &agent_path, &confirm_sha256)?;
            let operation = (|| -> Result<()> {
                record.state = librarian::UploadJournalState::RestoreStarted;
                librarian::update_upload_journal(&journal, &record)?;
                librarian_agent_upload_once(&mut client, record.index, &original)?;
                let info = librarian_agent_info_v16(&mut client, record.index)?;
                let readback = librarian_agent_file_v16(&mut client, record.index, info.file_size)?;
                ensure!(
                    readback == original,
                    "recovery readback differs from backed original"
                );
                ensure!(
                    info.uuid == record.original_uuid
                        && info.checksum == record.original_firmware_checksum,
                    "recovery metadata differs from backed original"
                );
                record.state = librarian::UploadJournalState::Restored;
                librarian::update_upload_journal(&journal, &record)?;
                Ok(())
            })();
            let retired = librarian_agent_retire(&mut client);
            match (operation, retired) {
                (Ok(()), Ok(status)) => println!(
                    "usb_accessed=true upload_recovered=true index={} journal={} state=restored agent_stopped=true generation={} last_fault={}",
                    record.index,
                    journal.display(),
                    status.generation,
                    status.last_fault
                ),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(()), Err(cleanup)) => {
                    return Err(cleanup).context("recovery passed but v17 retirement failed");
                }
                (Err(primary), Err(cleanup)) => {
                    bail!("recovery failed: {primary:#}; v17 retirement also failed: {cleanup:#}")
                }
            }
        }
        Command::LibrarianAgentMovePulse {
            source,
            destination,
            backup,
            agent: agent_path,
            confirm_sha256,
            confirm_persistent_write,
        } => {
            ensure!(
                source < 100 && destination < 100,
                "move indices exceed TT bank"
            );
            ensure!(
                source != destination,
                "move source and destination are identical"
            );
            ensure!(
                confirm_persistent_write,
                "move pulse requires --confirm-persistent-write"
            );
            let handle = open_tt()?;
            let (firmware_raw, _) = tone_version(&handle)?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            load_exact_librarian_v18(&mut client, &agent_path, &confirm_sha256)?;
            let operation = (|| -> Result<usize> {
                let (original_infos, original_files) =
                    librarian_agent_acquire_raw_bank(&mut client)?;
                let presets = original_infos
                    .iter()
                    .zip(&original_files)
                    .map(|(info, data)| librarian::RawBankPreset { info, data })
                    .collect::<Vec<_>>();
                librarian::create_raw_bank_backup(&backup, firmware_raw, &presets)?;
                librarian::verify_raw_bank_backup(&backup)?;
                let primary = (|| -> Result<usize> {
                    librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Move,
                        source,
                        destination,
                    )?;
                    let (moved_infos, moved_files) = librarian_agent_acquire_raw_bank(&mut client)?;
                    let changed = moved_infos
                        .iter()
                        .zip(&moved_files)
                        .zip(original_infos.iter().zip(&original_files))
                        .filter(|((after_info, after), (before_info, before))| {
                            after_info != before_info || after != before
                        })
                        .count();
                    ensure!(
                        changed > 0,
                        "stock move reported success but bank did not change"
                    );
                    Ok(changed)
                })();
                let restore = (|| -> Result<()> {
                    let (current_infos, current_files) =
                        librarian_agent_acquire_raw_bank(&mut client)?;
                    for index in 0..100 {
                        if current_infos[index] != original_infos[index]
                            || current_files[index] != original_files[index]
                        {
                            librarian_agent_upload_once(
                                &mut client,
                                index as u32,
                                &original_files[index],
                            )?;
                        }
                    }
                    let (restored_infos, restored_files) =
                        librarian_agent_acquire_raw_bank(&mut client)?;
                    ensure!(
                        restored_infos == original_infos && restored_files == original_files,
                        "move rollback did not restore the complete bank exactly"
                    );
                    Ok(())
                })();
                match (primary, restore) {
                    (Ok(changed), Ok(())) => Ok(changed),
                    (Err(primary), Ok(())) => {
                        Err(primary).context("move pulse failed; complete bank restored")
                    }
                    (Ok(_), Err(rollback)) => {
                        Err(rollback).context("move pulse passed but complete-bank rollback failed")
                    }
                    (Err(primary), Err(rollback)) => bail!(
                        "move pulse failed: {primary:#}; complete-bank rollback also failed: {rollback:#}"
                    ),
                }
            })();
            let retired = librarian_agent_retire(&mut client);
            let (changed, status) = match (operation, retired) {
                (Ok(changed), Ok(status)) => (changed, status),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(_), Err(cleanup)) => {
                    return Err(cleanup).context("move rollback passed but v18 retirement failed");
                }
                (Err(primary), Err(cleanup)) => {
                    bail!("move pulse failed: {primary:#}; v18 retirement also failed: {cleanup:#}")
                }
            };
            println!(
                "usb_accessed=true move_pulse_verified=true rollback_verified=true source={source} destination={destination}"
            );
            println!("changed_slots={changed} backup={}", backup.display());
            println!(
                "agent_stopped=true generation={} last_fault={}",
                status.generation, status.last_fault
            );
        }
        Command::LibrarianAgentActivatePulse {
            index,
            agent: agent_path,
            confirm_sha256,
            confirm_volatile_activation,
        } => {
            ensure!(index < 100, "activation index exceeds TT bank");
            ensure!(
                confirm_volatile_activation,
                "activation pulse requires --confirm-volatile-activation"
            );
            let handle = open_tt()?;
            let mut client =
                agent::Client::new(agent::UsbTransport::new(&handle, Duration::from_secs(5)));
            load_exact_librarian_v18(&mut client, &agent_path, &confirm_sha256)?;
            let operation = (|| -> Result<u32> {
                let original = librarian_agent_selection(&mut client)?;
                ensure!(index != original, "activation target is already selected");
                let primary = (|| -> Result<()> {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        index,
                        0,
                    )?;
                    ensure!(
                        response.selection == index
                            && librarian_agent_selection(&mut client)? == index,
                        "activation did not select requested slot"
                    );
                    Ok(())
                })();
                let restore = (|| -> Result<()> {
                    let response = librarian_agent_bank_operation(
                        &mut client,
                        librarian::AgentBankOperation::Activate,
                        original,
                        0,
                    )?;
                    ensure!(
                        response.selection == original
                            && librarian_agent_selection(&mut client)? == original,
                        "activation rollback did not restore original selection"
                    );
                    Ok(())
                })();
                match (primary, restore) {
                    (Ok(()), Ok(())) => Ok(original),
                    (Err(primary), Ok(())) => {
                        Err(primary).context("activation failed; original selection restored")
                    }
                    (Ok(()), Err(rollback)) => {
                        Err(rollback).context("activation passed but selection rollback failed")
                    }
                    (Err(primary), Err(rollback)) => bail!(
                        "activation failed: {primary:#}; selection rollback also failed: {rollback:#}"
                    ),
                }
            })();
            let retired = librarian_agent_retire(&mut client);
            let (original, status) = match (operation, retired) {
                (Ok(original), Ok(status)) => (original, status),
                (Err(primary), Ok(_)) => return Err(primary),
                (Ok(_), Err(cleanup)) => {
                    return Err(cleanup)
                        .context("activation rollback passed but v18 retirement failed");
                }
                (Err(primary), Err(cleanup)) => bail!(
                    "activation pulse failed: {primary:#}; v18 retirement also failed: {cleanup:#}"
                ),
            };
            println!(
                "usb_accessed=true activation_pulse_verified=true rollback_verified=true requested={index} restored={original}"
            );
            println!(
                "agent_stopped=true generation={} last_fault={}",
                status.generation, status.last_fault
            );
        }
        Command::LibrarianVerifyRawBank { directory } => {
            let verified = librarian::verify_raw_bank_backup(&directory)?;
            println!("usb_accessed=false raw_bank_valid=true");
            println!("firmware_raw=0x{:08x}", verified.firmware_raw);
            println!("preset_count={}", verified.preset_count);
            println!("total_bytes={}", verified.total_bytes);
        }
        Command::LibrarianVerifyRawRoundtrip { input } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let report = librarian::decode_raw_preset(&data)?;
            let encoded = librarian::encode_raw_preset(&report)?;
            ensure!(encoded == data, "raw-preset roundtrip changed bytes");
            println!("usb_accessed=false raw_roundtrip_identical=true");
            println!("bytes={}", data.len());
            println!("records={}", report.records.len());
            println!("sha256={}", hex(&Sha256::digest(&data)));
            println!("replay_authorized=false");
        }
        Command::LibrarianEditRawProperty {
            input,
            output,
            property,
            object,
            model,
            value_bits,
            symbol_map,
            firmware_catalog,
        } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let bits = parse_u32(&value_bits)?;
            let mut report = librarian::decode_raw_preset(&data)?;
            librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            let original = librarian::edit_raw_property_bits(
                &mut report,
                object.as_deref(),
                model.as_deref(),
                &property,
                bits,
            )?;
            let changed = librarian::encode_raw_preset(&report)?;
            ensure!(
                changed != data,
                "requested property value already matches preset"
            );
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create edited raw preset {}", output.display()))?;
            file.write_all(&changed)?;
            file.sync_all()?;
            println!("usb_accessed=false native_property_edited=true replay_authorized=false");
            println!(
                "property={property} type_preserved=true original_bits=0x{original:08x} value_bits=0x{bits:08x}"
            );
            println!(
                "output={} bytes={} sha256={}",
                output.display(),
                changed.len(),
                hex(&Sha256::digest(&changed))
            );
            if let Some(object) = object {
                println!("object={object}");
            }
            if let Some(model) = model {
                println!("model={model}");
            }
        }
        Command::LibrarianExportToneJson {
            input,
            output,
            symbol_map,
            firmware_catalog,
        } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let mut report = librarian::decode_raw_preset(&data)?;
            librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            let document = librarian::tone_document(&report, &data)?;
            let encoded = serde_json::to_vec_pretty(&document)?;
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create tone document {}", output.display()))?;
            file.write_all(&encoded)?;
            file.write_all(b"\n")?;
            file.sync_all()?;
            println!("usb_accessed=false tone_document_exported=true replay_authorized=false");
            println!(
                "output={} native_sha256={}",
                output.display(),
                document.native_sha256
            );
            println!("objects={}", document.objects.len());
        }
        Command::LibrarianApplyTonePatch {
            input,
            patch,
            output,
            symbol_map,
            firmware_catalog,
            semantic_catalog,
        } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let patch_data =
                fs::read(&patch).with_context(|| format!("read tone patch {}", patch.display()))?;
            let semantics = fs::read(&semantic_catalog)
                .with_context(|| format!("read semantic catalog {}", semantic_catalog.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let mut report = librarian::decode_raw_preset(&data)?;
            librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            let edit_count = librarian::apply_tone_patch(&mut report, &patch_data, &semantics)?;
            let changed = librarian::encode_raw_preset(&report)?;
            ensure!(changed != data, "tone patch did not change native preset");
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create patched preset {}", output.display()))?;
            file.write_all(&changed)?;
            file.sync_all()?;
            println!("usb_accessed=false tone_patch_applied=true replay_authorized=false");
            println!(
                "edits={edit_count} output={} sha256={}",
                output.display(),
                hex(&Sha256::digest(&changed))
            );
        }
        Command::LibrarianImportL6preset {
            template,
            input,
            output,
            symbol_map,
            firmware_catalog,
            semantic_catalog,
            import_name,
            import_metadata,
        } => {
            let template_data = fs::read(&template)
                .with_context(|| format!("read native template {}", template.display()))?;
            let preset_data =
                fs::read(&input).with_context(|| format!("read L6Preset {}", input.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let semantics = fs::read(&semantic_catalog)
                .with_context(|| format!("read semantic catalog {}", semantic_catalog.display()))?;
            let mut report = librarian::decode_raw_preset(&template_data)?;
            librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            let summary = librarian::import_l6preset_tone(
                &mut report,
                &preset_data,
                &map,
                &semantics,
                import_name,
                import_metadata,
            )?;
            let native = librarian::encode_raw_preset(&report)?;
            ensure!(
                hex(&Sha256::digest(&native)) == summary.native_sha256,
                "import summary hash mismatch"
            );
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create imported native preset {}", output.display()))?;
            file.write_all(&native)?;
            file.sync_all()?;
            println!("usb_accessed=false l6preset_imported=true replay_authorized=false");
            println!(
                "source_device=0x{:08x} source_name={:?} objects_rebuilt={}",
                summary.source_device, summary.source_name, summary.objects_rebuilt
            );
            println!(
                "metadata_name_imported={} metadata_tnid_imported={} metadata_tweak_imported={} output={} bytes={} sha256={}",
                summary.metadata_name_imported,
                summary.metadata_tnid_imported,
                summary.metadata_tweak_imported,
                output.display(),
                summary.native_bytes,
                summary.native_sha256
            );
        }
        Command::LibrarianTransplantModel {
            target,
            donor,
            output,
            object,
            donor_model,
            symbol_map,
            firmware_catalog,
        } => {
            let target_data = fs::read(&target)
                .with_context(|| format!("read target preset {}", target.display()))?;
            let donor_data = fs::read(&donor)
                .with_context(|| format!("read donor preset {}", donor.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let prepare = |data: &[u8]| -> Result<librarian::RawPresetReport> {
                let mut report = librarian::decode_raw_preset(data)?;
                librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
                librarian::validate_raw_preset_structure(&mut report)?;
                Ok(report)
            };
            let mut target_report = prepare(&target_data)?;
            let donor_report = prepare(&donor_data)?;
            let (old_model, properties) = librarian::transplant_known_model(
                &mut target_report,
                &donor_report,
                &object,
                &donor_model,
            )?;
            let changed = librarian::encode_raw_preset(&target_report)?;
            ensure!(
                changed != target_data,
                "model transplant did not change target"
            );
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create transplanted preset {}", output.display()))?;
            file.write_all(&changed)?;
            file.sync_all()?;
            println!("usb_accessed=false model_transplanted=true replay_authorized=false");
            println!(
                "object={object} old_model={old_model} new_model={donor_model} properties={properties}"
            );
            println!(
                "output={} sha256={}",
                output.display(),
                hex(&Sha256::digest(&changed))
            );
        }
        Command::LibrarianSelectCatalogModel {
            input,
            output,
            object,
            model,
            symbol_map,
            firmware_catalog,
            semantic_catalog,
        } => {
            let data = fs::read(&input)
                .with_context(|| format!("read native preset {}", input.display()))?;
            let map = fs::read(&symbol_map)
                .with_context(|| format!("read saved symbol map {}", symbol_map.display()))?;
            let catalog = fs::read(&firmware_catalog)
                .with_context(|| format!("read firmware catalog {}", firmware_catalog.display()))?;
            let semantics = fs::read(&semantic_catalog)
                .with_context(|| format!("read semantic catalog {}", semantic_catalog.display()))?;
            let mut report = librarian::decode_raw_preset(&data)?;
            librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            librarian::validate_raw_preset_structure(&mut report)?;
            let (old_model, removed_properties) =
                librarian::select_catalog_model_without_overrides(
                    &mut report,
                    &map,
                    &semantics,
                    &object,
                    &model,
                )?;
            let changed = librarian::encode_raw_preset(&report)?;
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&output)
                .with_context(|| format!("create catalog-model candidate {}", output.display()))?;
            file.write_all(&changed)?;
            file.sync_all()?;
            println!("usb_accessed=false catalog_model_candidate=true replay_authorized=false");
            println!(
                "object={object} old_model={old_model} new_model={model} removed_overrides={removed_properties}"
            );
            println!(
                "output={} sha256={}",
                output.display(),
                hex(&Sha256::digest(&changed))
            );
        }
        Command::LibrarianDecodeRaw {
            input,
            validate_structure,
            symbol_map,
            firmware_catalog,
            output,
        } => {
            let data =
                fs::read(&input).with_context(|| format!("read raw preset {}", input.display()))?;
            let mut report = librarian::decode_raw_preset(&data)?;
            if let (Some(map_path), Some(catalog_path)) = (symbol_map, firmware_catalog) {
                let map = fs::read(&map_path)
                    .with_context(|| format!("read saved symbol map {}", map_path.display()))?;
                let catalog = fs::read(&catalog_path).with_context(|| {
                    format!("read firmware symbol catalog {}", catalog_path.display())
                })?;
                librarian::apply_tt261_saved_symbol_map(&mut report, &map, &catalog)?;
            }
            if validate_structure {
                librarian::validate_raw_preset_structure(&mut report)?;
            }
            let encoded = serde_json::to_vec_pretty(&report)?;
            if let Some(path) = output {
                let mut file = OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(&path)
                    .with_context(|| format!("create raw-preset report {}", path.display()))?;
                file.write_all(&encoded)?;
                file.write_all(b"\n")?;
                file.sync_all()?;
                println!("output={}", path.display());
            } else {
                println!("{}", String::from_utf8(encoded)?);
            }
            println!("usb_accessed=false raw_preset_bytes={}", report.bytes);
            println!("record_count={}", report.records.len());
            println!("replay_authorized=false");
        }
        Command::EditorSlots => {
            let handle = open_tt()?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slots = editor_slots(&handle)?;
            println!("slot_count={}", slots.len());
            for (index, id) in slots.into_iter().enumerate() {
                println!("slot[{index}]=0x{id:08x} name={}", symbols.name(id));
            }
        }
        Command::EditorSnapshot => {
            let handle = open_tt()?;
            let (firmware_raw, firmware) = tone_version(&handle)?;
            let editor_data = editor_transaction(&handle, 1, &[])?;
            ensure!(
                editor_data.len() == 4,
                "editor version response is not four bytes"
            );
            let editor_raw = le_u32(&editor_data, 0)?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slots = editor_slots(&handle)?;
            println!("firmware_version={firmware} firmware_raw=0x{firmware_raw:08x}");
            println!(
                "editor_version={}.{:02x} editor_raw=0x{editor_raw:08x}",
                editor_raw >> 24,
                (editor_raw >> 16) & 0xff
            );
            println!("slot_count={}", slots.len());
            for (index, slot) in slots.into_iter().enumerate() {
                let model = editor_current_model(&handle, slot)
                    .with_context(|| format!("read current model for slot 0x{slot:08x}"))?;
                println!(
                    "slot[{index}]=0x{slot:08x} slot_name={} model=0x{model:08x} model_name={}",
                    symbols.name(slot),
                    symbols.name(model)
                );
            }
        }
        Command::EditorCurrentModel { slot } => {
            let handle = open_tt()?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slot = symbols.resolve(&slot)?;
            let model = editor_current_model(&handle, slot)?;
            println!(
                "slot=0x{slot:08x} slot_name={} model=0x{model:08x} model_name={}",
                symbols.name(slot),
                symbols.name(model)
            );
        }
        Command::EditorGetParam { slot, parameter } => {
            let handle = open_tt()?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slot = symbols.resolve(&slot)?;
            let parameter = symbols.resolve(&parameter)?;
            println!(
                "slot=0x{slot:08x} slot_name={} parameter=0x{parameter:08x} parameter_name={}",
                symbols.name(slot),
                symbols.name(parameter)
            );
            print_editor_value(editor_get_param(&handle, slot, parameter)?);
        }
        Command::EditorSetParam {
            slot,
            parameter,
            type_tag,
            value_bits,
            confirm_write,
        } => {
            ensure!(
                confirm_write,
                "refusing editor write without --confirm-write"
            );
            let handle = open_tt()?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slot = symbols.resolve(&slot)?;
            let parameter = symbols.resolve(&parameter)?;
            let value = EditorTypedValue {
                type_tag: parse_u32(&type_tag)?,
                value_bits: parse_u32(&value_bits)?,
            };
            editor_set_param(&handle, slot, parameter, value)?;
            println!("parameter write accepted");
        }
        Command::EditorChangeRestore {
            slot,
            parameter,
            value_bits,
            journal,
            confirm_write,
        } => {
            ensure!(
                confirm_write,
                "refusing editor write without --confirm-write"
            );
            let handle = open_tt()?;
            let symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            let slot = symbols.resolve(&slot)?;
            let parameter = symbols.resolve(&parameter)?;
            let original = editor_change_restore_with(
                &journal,
                slot,
                parameter,
                parse_u32(&value_bits)?,
                |slot, parameter| editor_get_param(&handle, slot, parameter),
                |slot, parameter, value| editor_set_param(&handle, slot, parameter, value),
            )?;
            println!(
                "change_verified=true restore_verified=true original_type={} original_bits=0x{:08x}",
                original.type_tag, original.value_bits
            );
        }
        Command::EditorRestoreJournal {
            journal,
            confirm_write,
        } => {
            ensure!(
                confirm_write,
                "refusing editor restore write without --confirm-write"
            );
            let restore_journal = EditorRestoreJournal::load(&journal)?;
            let handle = open_tt()?;
            let _symbols = EditorSymbolTable::load_and_handshake(&handle, &symbols_path)?;
            restore_editor_journal(&handle, &journal, restore_journal)?;
            println!("restore_verified=true journal_removed=true");
        }
        Command::MemoryRead {
            address,
            length,
            confirm_bridge_sha256,
        } => {
            ensure_v2_confirmation(&confirm_bridge_sha256)?;
            let address = parse_address(&address)?;
            let data = memory_read(&open_tt()?, address, length)?;
            println!(
                "address=0x{address:08x} bytes={} data={}",
                data.len(),
                hex(&data)
            );
        }
        Command::MonitorSelfTest {
            confirm_bridge_sha256,
        } => {
            ensure_v2_confirmation(&confirm_bridge_sha256)?;
            monitor_self_test(&open_tt()?)?;
            println!(
                "monitor_v2_self_test=passed entry=0x{USB_READ_V2_ENTRY_ADDRESS:08x} copy=0x{USB_READ_V2_COPY_ADDRESS:08x} writes=false"
            );
        }
        Command::UpdateStatus => {
            let data = read_update_stream(&open_tt()?)?;
            println!("bytes={} data={}", data.len(), hex(&data));
        }
        Command::UpdateProtocol => {
            let handle = open_tt()?;
            let data = query_update_protocol(&handle)?;
            let fields = parse_protocol_info(&data)?;
            println!(
                "protocol={} small_word={} large_word={} max_container_word={} raw={}",
                fields[0],
                fields[1],
                fields[2],
                fields[3],
                hex(&data)
            );
        }
        Command::UpdateImageInfo { image_id } => {
            let handle = open_tt()?;
            let fields = query_image_info(&handle, image_id)?;
            let data = fields
                .into_iter()
                .flat_map(u32::to_le_bytes)
                .collect::<Vec<_>>();
            println!(
                "image_id={} status={} version=0x{:08x} type={} device_id={} flag0={} flag1={} metadata_count={} bytes={} raw={}",
                image_id,
                le_u32(&data, 0)?,
                le_u32(&data, 4)?,
                le_u32(&data, 8)?,
                le_u32(&data, 12)?,
                le_u32(&data, 16)?,
                le_u32(&data, 20)?,
                le_u32(&data, 24)?,
                data.len(),
                hex(&data)
            );
        }
        Command::UpdateDeviceInfo => {
            let handle = open_tt()?;
            let data = query_device_info(&handle)?;
            let (product, capabilities, property_count) = parse_device_info(&data)?;
            let capabilities = capabilities
                .iter()
                .map(|(id, enabled)| format!("{id}={enabled}"))
                .collect::<Vec<_>>()
                .join(",");
            println!(
                "product={} capabilities={} properties={} bytes={} raw={}",
                product,
                capabilities,
                property_count,
                data.len(),
                hex(&data)
            );
        }
        Command::UpdateInventory => {
            let handle = open_tt()?;
            with_update_session(&handle, || {
                for image_id in 0..=5 {
                    let fields = query_image_info(&handle, image_id)?;
                    println!(
                        "image_id={image_id} status={} version=0x{:08x} type={} device_id={} flag0={} flag1={} metadata_count={}",
                        fields[0], fields[1], fields[2], fields[3], fields[4], fields[5], fields[6]
                    );
                }
                Ok(())
            })?;
        }
        Command::UpdateHandshake { firmware } => {
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let sha256 = Sha256::digest(&raw);
            ensure!(
                hex(sha256.as_slice())
                    == "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4",
                "handshake is gated to the verified stock 2.61 TMF"
            );
            let (decoded, _) = inspect_tmf(&raw)?;
            let fields = image_zero_update_fields(&decoded)?;
            let handle = open_tt()?;
            let data = with_update_session(&handle, || {
                write_update_segments(&handle, uue_handshake_segments(fields))?;
                read_handshake_response(&handle)
            })?;
            ensure!(data.len() >= 4, "truncated handshake response");
            let response_kind = le_u32(&data, 0)?;
            if response_kind == 1 {
                let (max_elements, constraints) = parse_update_constraints(&data)?;
                println!(
                    "fields={fields:08x?} response_kind=1 max_elements={max_elements} constraints={constraints:?} bytes={} raw={}",
                    data.len(),
                    hex(&data)
                );
            } else {
                println!(
                    "fields={fields:08x?} response_kind={} bytes={} raw={}",
                    response_kind,
                    data.len(),
                    hex(&data)
                );
            }
        }
        Command::UpdateAbort => {
            let handle = open_tt()?;
            write_update_transaction(&handle, &uue_command(8))?;
            let data = read_update_exact_with_timeout(&handle, 4, Duration::from_secs(5))?;
            println!("result=0x{:08x} raw={}", le_u32(&data, 0)?, hex(&data));
        }
        Command::UpdateSessionEnd => {
            end_update_session(&open_tt()?)?;
            println!("update_session=ended");
        }
        Command::StockBeginProbe {
            firmware,
            confirm_sha256,
        } => {
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_stock_tmf(&raw, &confirm_sha256)?;
            let fields = image_zero_update_fields(&decoded)?;
            perform_stock_begin_probe(&open_tt()?, fields)?;
            println!(
                "stock_begin_probe=accepted_and_aborted image_data_sent=false sha256={STOCK_TMF_SHA256}"
            );
        }
        Command::StockZeroChunkProbe {
            firmware,
            confirm_sha256,
        } => {
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_stock_tmf(&raw, &confirm_sha256)?;
            let fields = image_zero_update_fields(&decoded)?;
            perform_stock_zero_chunk_probe(&open_tt()?, fields)?;
            println!(
                "stock_zero_chunk_probe=accepted_and_aborted elements_sent=0 image_data_sent=false sha256={STOCK_TMF_SHA256}"
            );
        }
        Command::StockReflash {
            firmware,
            confirm_sha256,
        } => {
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_stock_tmf(&raw, &confirm_sha256)?;
            let images = official_stock_update_script(&decoded)?;
            let total_bytes = images
                .iter()
                .map(|image| image.payload.len())
                .sum::<usize>();
            eprintln!(
                "validated stock_sha256={} images=0,1,2,3,4,5 total_elements={} total_bytes={}",
                STOCK_TMF_SHA256,
                total_bytes / 4,
                total_bytes
            );
            perform_stock_reflash(&open_tt()?, &images, false)?;
            println!("stock_reflash=complete images=0,1,2,3,4,5 sha256={STOCK_TMF_SHA256}");
        }
        Command::CustomReflash {
            firmware,
            confirm_sha256,
            confirm_custom_firmware_risk,
        } => {
            ensure!(
                confirm_custom_firmware_risk,
                "refusing custom firmware without --confirm-custom-firmware-risk"
            );
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let (actual_sha256, images) = validate_custom_tmf(&raw, &confirm_sha256)?;
            let ids = images
                .iter()
                .map(|image| image.image_id)
                .collect::<Vec<_>>();
            eprintln!(
                "validated_custom_sha256={actual_sha256} images={ids:?} warning=custom_firmware_may_require_sd_card_recovery"
            );
            perform_stock_reflash(&open_tt()?, &images, true)?;
            println!("custom_reflash=complete images={ids:?} sha256={actual_sha256}");
        }
        Command::FlashUsbReadMonitor {
            firmware,
            confirm_sha256,
            accept_silent_begin,
        } => {
            ensure!(
                accept_silent_begin,
                "refusing the known silent-Begin protocol deviation without --accept-silent-begin"
            );
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_usb_read_tmf(&raw, &confirm_sha256)?;
            let image = archive_update_images(&decoded)?
                .into_iter()
                .next()
                .context("monitor archive contains no image 0")?;
            eprintln!(
                "validated monitor_sha256={} image=0 elements={} bytes={} writes_enabled=false",
                USB_READ_TMF_SHA256,
                image.payload.len() / 4,
                image.payload.len()
            );
            perform_stock_reflash(&open_tt()?, &[image], true)?;
            println!("usb_read_monitor_flash=complete image=0 sha256={USB_READ_TMF_SHA256}");
        }
        Command::FlashSharcPbenSnapshot {
            firmware,
            confirm_sha256,
            accept_silent_begin,
        } => {
            ensure!(
                accept_silent_begin,
                "refusing the known silent-Begin protocol deviation without --accept-silent-begin"
            );
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_sharc_pben_tmf(&raw, &confirm_sha256)?;
            let image = archive_update_images(&decoded)?
                .into_iter()
                .find(|image| image.image_id == 4)
                .context("SHARC PBEN-query TMF has no image 4")?;
            eprintln!(
                "validated sharc_pben_tmf_sha256={} image=4 elements={} bytes={} writes=exact-pinned-image4-only",
                SHARC_PBEN_TMF_SHA256,
                image.payload.len() / 4,
                image.payload.len()
            );
            perform_stock_reflash(&open_tt()?, &[image], true)?;
            println!("sharc_pben_snapshot_flash=complete image=4 sha256={SHARC_PBEN_IMAGE_SHA256}");
        }
        Command::InstallSharcPbenViaAgent {
            writer,
            firmware,
            backup_directory,
            confirm_writer_sha256,
            confirm_firmware_sha256,
            confirm_persistent_image4_write,
        } => {
            ensure!(
                confirm_persistent_image4_write,
                "requires --confirm-persistent-image4-write"
            );
            ensure!(
                confirm_writer_sha256 == IMAGE4_WRITER_SHA256,
                "writer confirmation does not match pinned hash"
            );
            let writer_bytes =
                fs::read(&writer).with_context(|| format!("read {}", writer.display()))?;
            ensure!(
                hex(Sha256::digest(&writer_bytes).as_slice()) == IMAGE4_WRITER_SHA256,
                "writer file does not match pinned hash"
            );
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let decoded = validate_sharc_pben_tmf(&raw, &confirm_firmware_sha256)?;
            let image = archive_update_images(&decoded)?
                .into_iter()
                .find(|v| v.image_id == 4)
                .context("SHARC PBEN-query TMF has no image 4")?;
            install_image4_via_agent(&writer_bytes, &image.payload, &backup_directory)?;
            println!(
                "sharc_pben_via_agent=committed image=4 readback=exact backup={} payload_sha256={SHARC_PBEN_IMAGE_SHA256}",
                backup_directory.display()
            );
        }
        Command::RestoreSharcPbenViaAgent {
            writer,
            stock_slot,
            backup_directory,
            confirm_writer_sha256,
            confirm_stock_slot_sha256,
            confirm_persistent_image4_write,
        } => {
            ensure!(
                confirm_persistent_image4_write,
                "requires --confirm-persistent-image4-write"
            );
            ensure!(
                confirm_writer_sha256 == IMAGE4_WRITER_SHA256,
                "writer confirmation does not match pinned hash"
            );
            ensure!(
                confirm_stock_slot_sha256 == IMAGE4_STOCK_SLOT_SHA256,
                "stock-slot confirmation does not match pinned hash"
            );
            let writer_bytes =
                fs::read(&writer).with_context(|| format!("read {}", writer.display()))?;
            ensure!(
                hex(Sha256::digest(&writer_bytes).as_slice()) == IMAGE4_WRITER_SHA256,
                "writer file does not match pinned hash"
            );
            let stock =
                fs::read(&stock_slot).with_context(|| format!("read {}", stock_slot.display()))?;
            ensure!(
                hex(Sha256::digest(&stock).as_slice()) == IMAGE4_STOCK_SLOT_SHA256,
                "stock slot file does not match pinned hash"
            );
            install_image4_via_agent(&writer_bytes, &stock, &backup_directory)?;
            println!(
                "sharc_pben_via_agent=restored-stock image=4 readback=exact backup={} slot_sha256={IMAGE4_STOCK_SLOT_SHA256}",
                backup_directory.display()
            );
        }
        Command::Inspect { firmware } => {
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let sha256 = Sha256::digest(&raw);
            let (decoded, images) = inspect_tmf(&raw)?;
            println!(
                "valid=true tmf_bytes={} l6ia_bytes={} images={} sha256={}",
                raw.len(),
                decoded.len(),
                images,
                hex(sha256.as_slice())
            );
        }
        Command::PlanUpdate {
            firmware,
            max_elements,
        } => {
            ensure!(max_elements != 0, "max-elements must be nonzero");
            let raw =
                fs::read(&firmware).with_context(|| format!("read {}", firmware.display()))?;
            let (decoded, _) = inspect_tmf(&raw)?;
            let payload = image_zero_payload(&decoded)?;
            let chunk_bytes = max_elements
                .checked_mul(4)
                .context("max-elements byte count overflow")?;
            let fields = image_zero_update_fields(&decoded)?;
            let handshake = uue_handshake(fields);
            let mut chunk_wire = Vec::new();
            let mut chunks = 0_usize;
            for (sequence, chunk) in payload.chunks(chunk_bytes).enumerate() {
                chunk_wire.extend_from_slice(&uue_update_chunk(sequence as u32, chunk)?);
                chunks += 1;
            }
            let mut successful_image_wire = handshake.clone();
            successful_image_wire.extend_from_slice(&uue_command(6));
            successful_image_wire.extend_from_slice(&chunk_wire);
            successful_image_wire.extend_from_slice(&uue_command(9));
            println!(
                "image=0 elements={} payload_bytes={} max_elements={} chunks={} wire_bytes={} writes_enabled=false",
                payload.len() / 4,
                payload.len(),
                max_elements,
                chunks,
                chunk_wire.len()
            );
            println!(
                "handshake_sha256={} stream_sha256={} chunk_wire_sha256={} successful_image_wire_sha256={}",
                hex(Sha256::digest(&handshake).as_slice()),
                hex(Sha256::digest(&payload).as_slice()),
                hex(Sha256::digest(&chunk_wire).as_slice()),
                hex(Sha256::digest(&successful_image_wire).as_slice())
            );
        }
        Command::RecoveryProtocol => {
            println!("handshake_header={}", hex(&uue_command(5)));
            println!("start={}", hex(&uue_command(6)));
            println!("data_header={}", hex(&uue_command(7)));
            println!("end={}", hex(&uue_command(9)));
            println!(
                "writes_enabled=false handshake_bytes={}",
                uue_handshake([0; 5]).len()
            );
        }
    }
    Ok(())
}

fn hex(data: &[u8]) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut result = String::with_capacity(data.len() * 2);
    for &byte in data {
        result.push(DIGITS[(byte >> 4) as usize] as char);
        result.push(DIGITS[(byte & 0xf) as usize] as char);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::{Cell, RefCell};

    fn test_journal_path(label: &str) -> PathBuf {
        std::env::temp_dir().join(format!(
            "line6-tt-{label}-{}-{}.bin",
            std::process::id(),
            std::thread::current().name().unwrap_or("test")
        ))
    }

    fn boundary_sha256(segments: &[Vec<u8>]) -> String {
        let framed = segments
            .iter()
            .flat_map(|segment| {
                u32::try_from(segment.len())
                    .unwrap()
                    .to_le_bytes()
                    .into_iter()
                    .chain(segment.iter().copied())
            })
            .collect::<Vec<_>>();
        hex(Sha256::digest(framed).as_slice())
    }

    #[test]
    fn reverse_words_is_an_involution() {
        let input = b"abcdefgh";
        assert_eq!(
            reverse_words(&reverse_words(input).unwrap()).unwrap(),
            input
        );
    }

    #[test]
    fn hex_encoding() {
        assert_eq!(hex(&[0, 0x61, 0xff]), "0061ff");
    }

    #[test]
    fn control_transfers_are_bounded_to_one_ep0_packet() {
        assert!(validate_control_transfer_len(64).is_ok());
        assert!(validate_control_transfer_len(65).is_err());
    }

    #[test]
    fn uue_commands_match_the_official_updater() {
        assert_eq!(uue_command(1), [0xaa, 0, 0, 1]);
        assert_eq!(uue_command(5), [0xaa, 0, 0, 5]);
        assert_eq!(uue_command(6), [0xaa, 0, 0, 6]);
        assert_eq!(uue_command(7), [0xaa, 0, 0, 7]);
        assert_eq!(uue_command(9), [0xaa, 0, 0, 9]);
        assert_eq!(uue_end_session(), [0xaa, 0, 0, 10, 1, 0, 0, 0, 0, 0, 0, 0]);
        assert_eq!(uue_handshake([1, 2, 3, 4, 5]).len(), 36);
        assert_eq!(&uue_handshake([1, 2, 3, 4, 5])[4..8], &1_u32.to_le_bytes());
        assert_eq!(
            &uue_handshake([1, 2, 3, 4, 5])[24..36],
            &[1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        );
    }

    #[test]
    fn uue_out_boundaries_match_the_windows_serializer() {
        let image_info = uue_image_info_segments(5);
        assert_eq!(image_info.iter().map(Vec::len).collect::<Vec<_>>(), [4, 4]);

        let fields = [1, 2, 3, 4, 5];
        let handshake = uue_handshake_segments(fields);
        assert_eq!(handshake.iter().map(Vec::len).collect::<Vec<_>>(), [4; 9]);
        assert_eq!(handshake.concat(), uue_handshake(fields));

        let payload = vec![0x5a; 512];
        let chunk = uue_update_chunk_segments(7, &payload).unwrap();
        assert_eq!(
            chunk.iter().map(Vec::len).collect::<Vec<_>>(),
            [4, 4, 4, 4, 4, 64, 64, 64, 64, 64, 64, 64, 64]
        );
        assert_eq!(chunk.concat(), uue_update_chunk(7, &payload).unwrap());

        let end_session = uue_end_session_segments();
        assert_eq!(
            end_session.iter().map(Vec::len).collect::<Vec<_>>(),
            [4, 4, 4]
        );
        assert_eq!(end_session.concat(), uue_end_session());
    }

    #[test]
    fn editor_rpc_uses_message_type_not_request_length() {
        assert_eq!(
            editor_request(9, &[0xaa; 8]).unwrap(),
            [
                9, 0, 0, 0, 1, 0, 0, 0, 0xaa, 0xaa, 0xaa, 0xaa, 0xaa, 0xaa, 0xaa, 0xaa
            ]
        );
        assert_eq!(
            parse_editor_response_header(&[1, 0, 0, 0, 12, 0, 0, 0]).unwrap(),
            12
        );
        assert!(parse_editor_response_header(&[9, 0, 0, 0, 12, 0, 0, 0]).is_err());
    }

    #[test]
    fn editor_handshake_crc_matches_the_pinned_tt_symbol_table() {
        let data = include_bytes!("../evidence/incoming/defaultSymbolTable_TT.bin");
        assert_eq!(crc32fast::hash(data), 0x47a1_c673);
        assert_eq!(
            editor_request(4, &crc32fast::hash(data).to_le_bytes()).unwrap(),
            [4, 0, 0, 0, 1, 0, 0, 0, 0x73, 0xc6, 0xa1, 0x47]
        );
    }

    #[test]
    fn editor_restore_journal_is_crc_checked_and_exact() {
        let journal = EditorRestoreJournal {
            slot: 0x1122_3344,
            parameter: 0x5566_7788,
            original: EditorTypedValue {
                type_tag: 3,
                value_bits: 0x3f00_0000,
            },
        };
        let encoded = journal.encode();
        assert_eq!(encoded.len(), 28);
        assert_eq!(EditorRestoreJournal::decode(&encoded).unwrap(), journal);
        let mut corrupt = encoded;
        corrupt[20] ^= 1;
        assert!(EditorRestoreJournal::decode(&corrupt).is_err());
    }

    #[test]
    fn editor_restore_requires_the_explicit_write_gate() {
        let cli = Cli::try_parse_from(["line6-tt", "editor-restore-journal"]).unwrap();
        match cli.command {
            Command::EditorRestoreJournal { confirm_write, .. } => assert!(!confirm_write),
            _ => panic!("wrong command parsed"),
        }
        let cli =
            Cli::try_parse_from(["line6-tt", "editor-restore-journal", "--confirm-write"]).unwrap();
        match cli.command {
            Command::EditorRestoreJournal { confirm_write, .. } => assert!(confirm_write),
            _ => panic!("wrong command parsed"),
        }
    }

    #[test]
    fn change_restore_removes_journal_only_after_verified_restore() {
        let path = test_journal_path("verified-restore");
        let _ = fs::remove_file(&path);
        let original = EditorTypedValue {
            type_tag: 3,
            value_bits: 10,
        };
        let state = RefCell::new(original);
        let returned = editor_change_restore_with(
            &path,
            1,
            2,
            11,
            |_, _| Ok(*state.borrow()),
            |_, _, value| {
                *state.borrow_mut() = value;
                Ok(())
            },
        )
        .unwrap();
        assert_eq!(returned, original);
        assert_eq!(*state.borrow(), original);
        assert!(!path.exists());
    }

    #[test]
    fn change_readback_failure_still_restores_and_clears_journal() {
        let path = test_journal_path("readback-failure");
        let _ = fs::remove_file(&path);
        let original = EditorTypedValue {
            type_tag: 3,
            value_bits: 10,
        };
        let state = RefCell::new(original);
        let reads = Cell::new(0_u32);
        let result = editor_change_restore_with(
            &path,
            1,
            2,
            11,
            |_, _| {
                let read = reads.get();
                reads.set(read + 1);
                if read == 1 {
                    anyhow::bail!("simulated disconnect")
                }
                Ok(*state.borrow())
            },
            |_, _, value| {
                *state.borrow_mut() = value;
                Ok(())
            },
        );
        assert!(result.is_err());
        assert_eq!(*state.borrow(), original);
        assert!(!path.exists());
    }

    #[test]
    fn failed_restore_retains_recoverable_journal() {
        let path = test_journal_path("failed-restore");
        let _ = fs::remove_file(&path);
        let original = EditorTypedValue {
            type_tag: 3,
            value_bits: 10,
        };
        let state = RefCell::new(original);
        let writes = Cell::new(0_u32);
        let result = editor_change_restore_with(
            &path,
            1,
            2,
            11,
            |_, _| Ok(*state.borrow()),
            |_, _, value| {
                let write = writes.get();
                writes.set(write + 1);
                if write == 1 {
                    anyhow::bail!("simulated restore failure")
                }
                *state.borrow_mut() = value;
                Ok(())
            },
        );
        assert!(result.is_err());
        assert_eq!(
            EditorRestoreJournal::load(&path).unwrap().original,
            original
        );
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn stock_begin_probe_requires_the_explicit_hash_gate() {
        assert!(Cli::try_parse_from(["line6-tt", "stock-begin-probe", "stock.tmf"]).is_err());
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "stock-begin-probe",
                "stock.tmf",
                "--confirm-sha256",
                STOCK_TMF_SHA256,
            ])
            .is_ok()
        );
        let pulse = Cli::try_parse_from([
            "line6-tt",
            "librarian-agent-upload-pulse-active",
            "0",
            "candidate.bin",
            "backup",
            "--activate-hold-ms",
            "10000",
            "--confirm-persistent-write",
        ])
        .unwrap();
        match pulse.command {
            Command::LibrarianAgentUploadPulseActive {
                index,
                activate_hold_ms,
                confirm_persistent_write,
                ..
            } => {
                assert_eq!(index, 0);
                assert_eq!(activate_hold_ms, 10_000);
                assert!(confirm_persistent_write);
            }
            _ => panic!("wrong active upload-pulse command parsed"),
        }
        let commit = Cli::try_parse_from([
            "line6-tt",
            "librarian-agent-upload-commit-active",
            "7",
            "candidate.bin",
            "backup",
            "journal.json",
            "--activate",
            "--confirm-persistent-write",
        ])
        .unwrap();
        match commit.command {
            Command::LibrarianAgentUploadCommitActive {
                index,
                activate,
                confirm_persistent_write,
                ..
            } => {
                assert_eq!(index, 7);
                assert!(activate);
                assert!(confirm_persistent_write);
            }
            _ => panic!("wrong active upload-commit command parsed"),
        }
        let select = Cli::try_parse_from([
            "line6-tt",
            "librarian-agent-select-active",
            "99",
            "--confirm-volatile-activation",
        ])
        .unwrap();
        match select.command {
            Command::LibrarianAgentSelectActive {
                index,
                confirm_volatile_activation,
            } => {
                assert_eq!(index, 99);
                assert!(confirm_volatile_activation);
            }
            _ => panic!("wrong active preset-select command parsed"),
        }
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "stock-zero-chunk-probe",
                "stock.tmf",
                "--confirm-sha256",
                STOCK_TMF_SHA256,
            ])
            .is_ok()
        );
    }

    #[test]
    fn recovery_state_changes_have_a_second_global_gate() {
        let cli = Cli::try_parse_from([
            "line6-tt",
            "stock-reflash",
            "stock.tmf",
            "--confirm-sha256",
            STOCK_TMF_SHA256,
        ])
        .unwrap();
        assert!(changes_recovery_state(&cli.command));
        assert!(!cli.allow_recovery_state_change);

        let cli = Cli::try_parse_from([
            "line6-tt",
            "--allow-recovery-state-change",
            "stock-reflash",
            "stock.tmf",
            "--confirm-sha256",
            STOCK_TMF_SHA256,
        ])
        .unwrap();
        assert!(cli.allow_recovery_state_change);

        let cli = Cli::try_parse_from([
            "line6-tt",
            "--allow-recovery-state-change",
            "flash-usb-read-monitor",
            "monitor.tmf",
            "--confirm-sha256",
            USB_READ_TMF_SHA256,
            "--accept-silent-begin",
        ])
        .unwrap();
        assert!(changes_recovery_state(&cli.command));
        match cli.command {
            Command::FlashUsbReadMonitor {
                accept_silent_begin,
                confirm_sha256,
                ..
            } => {
                assert!(accept_silent_begin);
                assert_eq!(confirm_sha256, USB_READ_TMF_SHA256);
            }
            _ => panic!("wrong monitor flash command parsed"),
        }

        let cli = Cli::try_parse_from([
            "line6-tt",
            "--allow-recovery-state-change",
            "flash-sharc-pben-snapshot",
            "pben.tmf",
            "--confirm-sha256",
            SHARC_PBEN_TMF_SHA256,
            "--accept-silent-begin",
        ])
        .unwrap();
        assert!(changes_recovery_state(&cli.command));
        match cli.command {
            Command::FlashSharcPbenSnapshot {
                accept_silent_begin,
                confirm_sha256,
                ..
            } => {
                assert!(accept_silent_begin);
                assert_eq!(confirm_sha256, SHARC_PBEN_TMF_SHA256);
            }
            _ => panic!("wrong SHARC PBEN flash command parsed"),
        }
    }

    #[test]
    fn parses_uue_protocol_info() {
        assert_eq!(parse_protocol_info(&[1, 4, 4, 4]).unwrap(), [1, 4, 4, 4]);
        assert!(parse_protocol_info(&[1, 4, 4]).is_err());
    }

    #[test]
    fn memory_read_requires_the_corrected_v2_confirmation() {
        assert!(Cli::try_parse_from(["line6-tt", "memory-read", "0x10000000", "16"]).is_err());
        let cli = Cli::try_parse_from([
            "line6-tt",
            "memory-read",
            "0x10000000",
            "16",
            "--confirm-bridge-sha256",
            USB_READ_V2_TMF_SHA256,
        ])
        .unwrap();
        match cli.command {
            Command::MemoryRead {
                confirm_bridge_sha256,
                ..
            } => assert_eq!(confirm_bridge_sha256, USB_READ_V2_TMF_SHA256),
            _ => panic!("wrong memory-read command parsed"),
        }
    }

    #[test]
    fn monitor_self_test_requires_the_corrected_v2_confirmation() {
        assert!(Cli::try_parse_from(["line6-tt", "monitor-self-test"]).is_err());
        let cli = Cli::try_parse_from([
            "line6-tt",
            "monitor-self-test",
            "--confirm-bridge-sha256",
            USB_READ_V2_TMF_SHA256,
        ])
        .unwrap();
        match cli.command {
            Command::MonitorSelfTest {
                confirm_bridge_sha256,
            } => assert_eq!(confirm_bridge_sha256, USB_READ_V2_TMF_SHA256),
            _ => panic!("wrong monitor-self-test command parsed"),
        }
    }

    #[test]
    fn corrected_v2_confirmation_is_retired_even_when_hash_matches() {
        let error = ensure_v2_confirmation(USB_READ_V2_TMF_SHA256).unwrap_err();
        assert!(error.to_string().contains("live-disproven and disabled"));
    }

    #[test]
    fn parses_live_recovery_device_info() {
        let data = [
            10, 0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0, 1,
            0, 0, 0, 0, 0, 0, 0,
        ];
        assert_eq!(
            parse_device_info(&data).unwrap(),
            (10, vec![(1, false), (2, false), (3, true)], 0)
        );
    }

    #[test]
    fn installed_image_gate_accepts_observed_stock_versions_only() {
        let stock_260 = [1, 0x0260_0000, 2, 4, 0, 0, 0];
        let stock_261 = [1, 0x0261_0000, 2, 4, 0, 0, 0];
        assert!(validate_installed_image(0, stock_260, 2).is_ok());
        assert!(validate_installed_image(0, stock_261, 2).is_ok());

        let mut unknown_version = stock_261;
        unknown_version[1] = 0x0262_0000;
        assert!(validate_installed_image(0, unknown_version, 2).is_err());

        let mut wrong_type = stock_261;
        wrong_type[2] = 3;
        assert!(validate_installed_image(0, wrong_type, 2).is_err());

        let mut wrong_target = stock_261;
        wrong_target[3] = 5;
        assert!(validate_installed_image(0, wrong_target, 2).is_err());
    }

    #[test]
    fn parses_memory_addresses_and_rejects_oversized_reads() {
        assert_eq!(parse_address("0x14010000").unwrap(), 0x1401_0000);
        assert_eq!(parse_address("100155fc").unwrap(), 0x1001_55fc);
        assert!(parse_address("not-hex").is_err());
        assert!(validate_control_transfer_len(65).is_err());
    }

    #[test]
    fn parses_editor_numeric_ids_and_write_gates() {
        assert_eq!(parse_u32("42").unwrap(), 42);
        assert_eq!(parse_u32("0x1234abcd").unwrap(), 0x1234_abcd);
        assert!(parse_u32("-1").is_err());
        assert!(Cli::try_parse_from(["line6-tt", "editor-set-param", "1", "2", "3", "4"]).is_ok());
    }

    #[test]
    fn parses_editor_result_first_responses() {
        assert!(editor_result(&[0, 0, 0, 0], 4, "test").is_ok());
        assert!(editor_result(&[1, 0, 0, 0], 4, "test").is_err());
        assert!(editor_result(&[0, 0, 0, 0], 8, "test").is_err());
    }

    #[test]
    fn parses_phase10_status_and_rejects_inconsistent_state() {
        let mut wire = vec![0_u8; 64];
        wire[..4].copy_from_slice(b"P10S");
        let values = [
            9_u32, 4, 13, 0x10004368, 0x191, 2, 2, 0, 0x191, 0, 0, 1, 1, 1, 0,
        ];
        for (index, value) in values.iter().enumerate() {
            wire[4 + index * 4..8 + index * 4].copy_from_slice(&value.to_le_bytes());
        }
        assert_eq!(parse_interface_status(&wire).unwrap(), values);
        wire[28..32].copy_from_slice(&3_u32.to_le_bytes());
        assert!(parse_interface_status(&wire).is_err());
        wire[..4].copy_from_slice(b"FAIL");
        assert!(parse_interface_status(&wire).is_err());
    }

    #[test]
    fn parses_typed_phase10_cli_controls() {
        assert!(Cli::try_parse_from(["line6-tt", "agent-interface-prepare"]).is_ok());
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-route-guitar",
                "main",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-override-jack-state",
                "main-left",
                "true",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-set-guitar",
                "false",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-restore",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-set-master",
                "12",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "agent-interface-set-tone",
                "fx1-mix",
                "37",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(Cli::try_parse_from(["line6-tt", "agent-interface-tone-status"]).is_ok());
        assert!(
            Cli::try_parse_from(["line6-tt", "interface-profile-validate", "profile.json"]).is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "interface-profile-apply",
                "profile.json",
                "--confirm-volatile-write"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "route-direct-monitor",
                "--capture",
                "FL",
                "--destination",
                "stereo",
                "--confirm-feedback-risk"
            ])
            .is_ok()
        );
        assert!(
            Cli::try_parse_from([
                "line6-tt",
                "unroute-direct-monitor",
                "--capture",
                "FR",
                "--destination",
                "right"
            ])
            .is_ok()
        );
        assert!(Cli::try_parse_from(["line6-tt", "playback-loopback", "start"]).is_ok());
        assert!(Cli::try_parse_from(["line6-tt", "playback-loopback", "status"]).is_ok());
        assert!(Cli::try_parse_from(["line6-tt", "playback-loopback", "stop"]).is_ok());
    }

    #[test]
    fn direct_monitor_uses_only_unique_fixed_tt_ports() {
        let ports = [
            "AMPLIFi TT Analog Stereo:capture_FL",
            "AMPLIFi TT Analog Stereo:capture_FR",
            "AMPLIFi TT Analog Stereo:playback_FL",
            "AMPLIFi TT Analog Stereo:playback_FR",
            "unrelated:playback_FL",
        ]
        .map(str::to_owned);
        assert_eq!(
            direct_monitor_pairs(&ports, "FL", "stereo").unwrap(),
            vec![
                (ports[0].clone(), ports[2].clone(),),
                (ports[0].clone(), ports[3].clone(),),
            ]
        );
        assert_eq!(
            direct_monitor_pairs(&ports, "FR", "right").unwrap(),
            vec![(ports[1].clone(), ports[3].clone())]
        );
        assert!(direct_monitor_pairs(&ports, "center", "stereo").is_err());
        assert!(direct_monitor_pairs(&ports, "FL", "headphones").is_err());

        let mut ambiguous = ports.to_vec();
        ambiguous.push(ports[0].clone());
        assert!(direct_monitor_pairs(&ambiguous, "FL", "left").is_err());
    }

    #[test]
    fn parses_snapshot_slot_and_model_responses() {
        assert_eq!(
            parse_editor_slots(
                &2_u32.to_le_bytes(),
                &[0x11_u32.to_le_bytes(), 0x22_u32.to_le_bytes()].concat(),
            )
            .unwrap(),
            vec![0x11, 0x22]
        );
        assert!(parse_editor_slots(&2_u32.to_le_bytes(), &0x11_u32.to_le_bytes()).is_err());
        assert_eq!(
            parse_editor_current_model(&[0_u32.to_le_bytes(), 0x1234_u32.to_le_bytes()].concat())
                .unwrap(),
            0x1234
        );
        assert!(
            parse_editor_current_model(&[1_u32.to_le_bytes(), 0x1234_u32.to_le_bytes()].concat())
                .is_err()
        );
    }

    #[test]
    fn parses_crc_checked_tt_symbol_table_and_resolves_names() {
        let data = include_bytes!("../evidence/incoming/defaultSymbolTable_TT.bin");
        let symbols = EditorSymbolTable::parse(data).unwrap();
        assert_eq!(symbols.names.len(), 629);
        assert_eq!(symbols.resolve("Amp").unwrap(), 529);
        assert_eq!(symbols.name(89), "Bypass");
        assert!(symbols.resolve("DefinitelyNotATTsymbol").is_err());
    }

    #[test]
    fn encodes_update_chunks_with_u32_fletcher() {
        let payload = [1_u32, 2, 3]
            .into_iter()
            .flat_map(u32::to_le_bytes)
            .collect::<Vec<_>>();
        assert_eq!(fletcher_u32(&payload).unwrap(), [6, 10]);
        assert_eq!(
            uue_update_chunk(9, &payload).unwrap(),
            [
                0xaa, 0, 0, 7, 9, 0, 0, 0, 6, 0, 0, 0, 10, 0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0, 2, 0,
                0, 0, 3, 0, 0, 0,
            ]
        );
        assert_eq!(
            uue_zero_element_chunk_probe_segments(),
            vec![
                vec![0xaa, 0, 0, 7],
                vec![0, 0, 0, 0],
                vec![0, 0, 0, 0],
                vec![0, 0, 0, 0],
                vec![0, 0, 0, 0],
            ]
        );
    }

    #[test]
    fn stock_wire_matches_independent_windows_serializer_manifest() {
        let raw = fs::read("evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").unwrap();
        let (decoded, _) = inspect_tmf(&raw).unwrap();
        let payload = image_zero_payload(&decoded).unwrap();
        let handshake = uue_handshake(image_zero_update_fields(&decoded).unwrap());
        let mut chunk_wire = Vec::new();
        for (sequence, chunk) in payload.chunks(1024 * 4).enumerate() {
            chunk_wire.extend_from_slice(&uue_update_chunk(sequence as u32, chunk).unwrap());
        }
        let successful = [
            handshake.as_slice(),
            uue_command(6).as_slice(),
            chunk_wire.as_slice(),
            uue_command(9).as_slice(),
        ]
        .concat();

        assert_eq!(payload.len(), 217_100);
        assert_eq!(chunk_wire.len(), 218_180);
        assert_eq!(
            hex(Sha256::digest(&handshake).as_slice()),
            "c8bef738d1198b2d66fae31f52d4f431a459c6e7ef5a337d012374c073b19a55"
        );
        assert_eq!(
            hex(Sha256::digest(&payload).as_slice()),
            "0776ef4fb0e10145e1713e0e5327f2b8e3e936884a9dba2bded02124f8b325b8"
        );
        assert_eq!(
            hex(Sha256::digest(&chunk_wire).as_slice()),
            "c0a81dfe1b711adb4b44f9bbab5eb0c62349ab9f2a5a3343eb1b7f61c4a7f207"
        );
        assert_eq!(
            hex(Sha256::digest(&successful).as_slice()),
            "21df36ca3674db394ec527f3b81cd17279d9963d39d7d19bb009a16a97795936"
        );
    }

    #[test]
    fn complete_stock_script_matches_independent_windows_serializer_manifest() {
        let raw = fs::read("evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").unwrap();
        let (decoded, _) = inspect_tmf(&raw).unwrap();
        let images = official_stock_update_script(&decoded).unwrap();
        assert_eq!(
            images
                .iter()
                .map(|image| image.image_id)
                .collect::<Vec<_>>(),
            vec![0, 1, 2, 3, 4, 5]
        );

        let mut complete = Vec::new();
        for image in &images {
            complete.extend_from_slice(&uue_handshake(image.fields));
            complete.extend_from_slice(&uue_command(6));
            for (sequence, chunk) in image
                .payload
                .chunks(WINDOWS_UPDATE_BUFFER_BYTES)
                .enumerate()
            {
                complete.extend_from_slice(&uue_update_chunk(sequence as u32, chunk).unwrap());
            }
            complete.extend_from_slice(&uue_command(9));
        }
        assert_eq!(complete.len(), 902_536);
        assert_eq!(
            hex(Sha256::digest(&complete).as_slice()),
            "5da0bbdd15570db391107b3d3ea0674f6d4a7f1c7579aa266c54643479682e81"
        );

        let mut segments = Vec::new();
        for image in &images {
            segments.extend(uue_handshake_segments(image.fields));
            segments.push(uue_command(6).to_vec());
            for (sequence, chunk) in image
                .payload
                .chunks(WINDOWS_UPDATE_BUFFER_BYTES)
                .enumerate()
            {
                segments.extend(uue_update_chunk_segments(sequence as u32, chunk).unwrap());
            }
            segments.push(uue_command(9).to_vec());
        }
        assert_eq!(
            boundary_sha256(&segments),
            "2f1658950527d3b8f70aac370d66d97689b1ea0e60338623d546dba40c740a46"
        );
    }

    #[test]
    fn parses_constraint_dictionary() {
        let wire = [
            1, 0, 0, 0, 0x00, 0x01, 0, 0, 2, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 50, 0, 0, 0, 3, 0, 0,
            0, 1, 0, 0, 0, 70, 0, 0, 0,
        ];
        assert_eq!(
            parse_update_constraints(&wire).unwrap(),
            (256, vec![(1, 1, 50), (3, 1, 70)])
        );
    }

    #[test]
    fn stock_reflash_requires_the_pinned_confirmation() {
        let error = validate_stock_tmf(b"not firmware", "deadbeef")
            .unwrap_err()
            .to_string();
        assert!(error.contains("confirmation does not match"));
        assert!(ensure_device_result(&0_u32.to_le_bytes(), "test").is_ok());
        assert!(ensure_device_result(&1_u32.to_le_bytes(), "test").is_err());
    }

    #[test]
    fn custom_reflash_requires_exact_hash_and_valid_nonstock_archive() {
        let candidate_path =
            "evidence/derived/firmware/phase10/agent-loader-v2-candidate/candidate.tmf";
        let candidate = fs::read(candidate_path).unwrap();
        let digest = hex(Sha256::digest(&candidate).as_slice());
        let (accepted, images) = validate_custom_tmf(&candidate, &digest).unwrap();
        assert_eq!(accepted, digest);
        assert_eq!(
            images
                .iter()
                .map(|image| image.image_id)
                .collect::<Vec<_>>(),
            vec![0, 1, 2, 3, 4, 5]
        );
        assert!(validate_custom_tmf(&candidate, "deadbeef").is_err());

        let stock = fs::read("evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").unwrap();
        assert!(
            validate_custom_tmf(&stock, STOCK_TMF_SHA256)
                .unwrap_err()
                .to_string()
                .contains("use stock-reflash")
        );

        let parsed = Cli::try_parse_from([
            "line6-tt",
            "custom-reflash",
            candidate_path,
            "--confirm-sha256",
            &digest,
        ])
        .unwrap();
        assert!(matches!(
            parsed.command,
            Command::CustomReflash {
                confirm_custom_firmware_risk: false,
                ..
            }
        ));
    }

    #[test]
    fn sharc_pben_flash_requires_the_pinned_confirmation() {
        let error = validate_sharc_pben_tmf(b"not firmware", "deadbeef")
            .unwrap_err()
            .to_string();
        assert!(error.contains("confirmation does not match"));
        assert!(
            Cli::try_parse_from(["line6-tt", "flash-sharc-pben-snapshot", "pben.tmf"]).is_err()
        );
        let candidate =
            fs::read("evidence/derived/firmware/phase10/sharc-pben-query-tmf-v1/candidate.tmf")
                .unwrap();
        assert!(validate_sharc_pben_tmf(&candidate, SHARC_PBEN_TMF_SHA256).is_ok());
        let parsed = Cli::try_parse_from([
            "line6-tt",
            "install-sharc-pben-via-agent",
            "writer.bin",
            "pben.tmf",
            "new-backup",
            "--confirm-writer-sha256",
            IMAGE4_WRITER_SHA256,
            "--confirm-firmware-sha256",
            SHARC_PBEN_TMF_SHA256,
        ])
        .unwrap();
        assert!(matches!(
            parsed.command,
            Command::InstallSharcPbenViaAgent {
                confirm_persistent_image4_write: false,
                ..
            }
        ));
        let parsed = Cli::try_parse_from([
            "line6-tt",
            "restore-sharc-pben-via-agent",
            "writer.bin",
            "stock-slot.bin",
            "new-rollback-backup",
            "--confirm-writer-sha256",
            IMAGE4_WRITER_SHA256,
            "--confirm-stock-slot-sha256",
            IMAGE4_STOCK_SLOT_SHA256,
        ])
        .unwrap();
        assert!(matches!(
            parsed.command,
            Command::RestoreSharcPbenViaAgent {
                confirm_persistent_image4_write: false,
                ..
            }
        ));
    }

    #[test]
    fn generic_stop_refuses_live_interface_journal_and_worker() {
        let mut status = vec![0; 64];
        status[..4].copy_from_slice(b"P10S");
        status[24..28].copy_from_slice(&1_u32.to_le_bytes());
        status[28..32].copy_from_slice(&1_u32.to_le_bytes());
        status[56..60].copy_from_slice(&1_u32.to_le_bytes());
        assert!(
            ensure_interface_stop_safe(&status, None)
                .unwrap_err()
                .to_string()
                .contains("rollback journal")
        );

        status[56..60].copy_from_slice(&0_u32.to_le_bytes());
        status[12..16].copy_from_slice(&13_u32.to_le_bytes());
        assert!(
            ensure_interface_stop_safe(&status, None)
                .unwrap_err()
                .to_string()
                .contains("before retire")
        );

        status[32..36].copy_from_slice(&1_u32.to_le_bytes());
        let mut retired = vec![0; 12];
        retired[..4].copy_from_slice(b"P10T");
        retired[4..8].copy_from_slice(&13_u32.to_le_bytes());
        retired[8..12].copy_from_slice(&1_u32.to_le_bytes());
        assert!(ensure_interface_stop_safe(&status, Some(&retired)).is_ok());
        assert!(ensure_interface_stop_safe(b"not-interface", None).is_ok());
    }
}
