use std::{
    env,
    path::PathBuf,
    process::{Command, Stdio},
    sync::mpsc::{self, Receiver},
    thread,
};

use eframe::egui;
use serde::{Deserialize, Serialize};

const PREFS_KEY: &str = "line6-tt-control-preferences-v1";
const PROJECT_ROOT: &str = env!("CARGO_MANIFEST_DIR");

fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("AMPLIFi TT USB Control")
            .with_inner_size([980.0, 720.0])
            .with_min_inner_size([760.0, 560.0])
            .with_decorations(false),
        ..Default::default()
    };
    eframe::run_native(
        "AMPLIFi TT USB Control",
        options,
        Box::new(|cc| Ok(Box::new(ControlPanel::new(cc)))),
    )
}

#[derive(Clone, Copy, Default, PartialEq, Serialize, Deserialize)]
enum Page {
    #[default]
    Tone,
    Library,
    Designer,
    Cloud,
    Audio,
    Firmware,
    Diagnostics,
}

#[derive(Default, Serialize, Deserialize)]
struct Preferences {
    page: Page,
    dark: bool,
    export_directory: String,
    operation_directory: String,
    preset_file: String,
    patch_file: String,
    firmware_file: String,
    library_directory: String,
}

struct ControlPanel {
    preferences: Preferences,
    running: Option<Receiver<Result<JobResult, String>>>,
    pending_command: String,
    result: String,
    show_activity: bool,
    tone_slots: Vec<(u8, String)>,
    library_tones: Vec<LibraryTone>,
    library_selected: usize,
    tone_filter: String,
    slot: u8,
    front_preset: usize,
    master: u8,
    guitar_enabled: bool,
    tone_control: String,
    tone_value: u8,
    firmware_sha256: String,
    firmware_probe: Option<FirmwareProbe>,
    persistent_confirm: bool,
    recovery_confirm: bool,
    custom_risk_confirm: bool,
    designer_name: String,
    designer_live: bool,
    amp_models: Vec<String>,
    cab_models: Vec<String>,
    amp_model: usize,
    cab_model: usize,
    microphone: usize,
    drive: f32,
    bass: f32,
    mid: f32,
    treble: f32,
    presence: f32,
    channel_volume: f32,
    cab_level: f32,
    fx_models: [Vec<String>; 4],
    fx_model: [usize; 4],
    fx_enabled: [bool; 4],
    fx_mix: [f32; 4],
    cloud_username: String,
    cloud_password: String,
    cloud_token: Option<String>,
    cloud_query: String,
    cloud_genre: String,
    cloud_tones: Vec<CloudTone>,
    cloud_sort: CloudSort,
    cloud_scope: CloudSearchScope,
}

enum JobResult {
    Text(String),
    CloudLogin(String),
    CloudSearch(Vec<CloudTone>),
    CloudDownload(PathBuf),
    FirmwareProbe(FirmwareProbe),
}

struct FirmwareProbe {
    connected: bool,
    version: String,
    raw_version: String,
    custom: bool,
    build_id: Option<String>,
    agent_abi: Option<String>,
    agent_generation: Option<String>,
    agent_state: Option<String>,
}

#[derive(Clone, Debug, Deserialize)]
struct CloudTone {
    id: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    author: String,
    #[serde(
        default,
        alias = "amp_name",
        alias = "ampName",
        alias = "amp_model",
        alias = "ampModel",
        alias = "model"
    )]
    amp: String,
    #[serde(default)]
    song: String,
    #[serde(default)]
    rating: String,
    #[serde(default)]
    downloads: String,
    #[serde(default)]
    guitarist: String,
    #[serde(default)]
    band: String,
    #[serde(default)]
    style: String,
    #[serde(default)]
    sub_style: String,
    #[serde(default)]
    hardware: String,
}

#[derive(Clone)]
struct LibraryTone {
    name: String,
    path: PathBuf,
}

#[derive(Clone, Copy, Default, PartialEq)]
enum CloudSort {
    TopRated,
    #[default]
    MostDownloaded,
}

#[derive(Clone, Copy, Default, PartialEq)]
enum CloudSearchScope {
    #[default]
    Everything,
    Artist,
    Song,
}

impl ControlPanel {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        egui_extras::install_image_loaders(&cc.egui_ctx);
        let mut preferences: Preferences = cc
            .storage
            .and_then(|storage| eframe::get_value(storage, PREFS_KEY))
            .unwrap_or_else(|| Preferences {
                dark: true,
                ..Default::default()
            });
        if preferences.library_directory.is_empty() {
            preferences.library_directory = env::var_os("HOME")
                .map(PathBuf::from)
                .unwrap_or_default()
                .join(".local/share/line6-tt/tones")
                .display()
                .to_string();
        }
        let (amp_models, cab_models) = designer_models();
        let fx_models = designer_effect_models();
        if preferences.dark {
            cc.egui_ctx.set_theme(egui::Theme::Dark);
        }
        for theme in [egui::Theme::Dark, egui::Theme::Light] {
            cc.egui_ctx.style_mut_of(theme, |style| {
                style.spacing.item_spacing = egui::vec2(10.0, 10.0);
                style.spacing.button_padding = egui::vec2(12.0, 7.0);
                style.visuals.widgets.active.corner_radius = 6.0.into();
                style.visuals.widgets.hovered.corner_radius = 6.0.into();
                style.visuals.widgets.inactive.corner_radius = 6.0.into();
            });
        }
        let library_tones = scan_tone_library(&preferences.library_directory);
        Self {
            preferences,
            running: None,
            pending_command: String::new(),
            result: "Ready. Refresh diagnostics to check the attached TT.".into(),
            show_activity: false,
            tone_slots: Vec::new(),
            library_tones,
            library_selected: 0,
            tone_filter: String::new(),
            slot: 0,
            front_preset: 0,
            master: 4,
            guitar_enabled: true,
            tone_control: "Drive".into(),
            tone_value: 50,
            firmware_sha256: String::new(),
            firmware_probe: None,
            persistent_confirm: false,
            recovery_confirm: false,
            custom_risk_confirm: false,
            designer_name: "My TT Tone".into(),
            designer_live: false,
            amp_models,
            cab_models,
            amp_model: 0,
            cab_model: 0,
            microphone: 0,
            drive: 0.5,
            bass: 0.5,
            mid: 0.5,
            treble: 0.5,
            presence: 0.5,
            channel_volume: 0.65,
            cab_level: 0.5,
            fx_models,
            fx_model: [0; 4],
            fx_enabled: [false, false, false, true],
            fx_mix: [1.0, 0.25, 0.4, 0.22],
            cloud_username: String::new(),
            cloud_password: String::new(),
            cloud_token: None,
            cloud_query: String::new(),
            cloud_genre: String::new(),
            cloud_tones: Vec::new(),
            cloud_sort: CloudSort::MostDownloaded,
            cloud_scope: CloudSearchScope::Everything,
        }
    }

    fn cli_path() -> PathBuf {
        env::var_os("LINE6_TT_BIN")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                env::current_exe()
                    .unwrap_or_default()
                    .with_file_name("line6-tt")
            })
    }

    fn start(&mut self, arguments: Vec<String>) {
        if self.running.is_some() {
            return;
        }
        self.result = format!("Running: line6-tt {}", arguments.join(" "));
        self.pending_command = arguments.first().cloned().unwrap_or_default();
        let (sender, receiver) = mpsc::channel();
        self.running = Some(receiver);
        thread::spawn(move || {
            let output = Command::new(Self::cli_path())
                .args(&arguments)
                .current_dir(PROJECT_ROOT)
                .stdin(Stdio::null())
                .output();
            let result = match output {
                Ok(output) => {
                    let stdout = String::from_utf8_lossy(&output.stdout);
                    let stderr = String::from_utf8_lossy(&output.stderr);
                    let text = format!(
                        "{}{}{}",
                        stdout,
                        if stdout.is_empty() || stderr.is_empty() {
                            ""
                        } else {
                            "\n"
                        },
                        stderr
                    );
                    if output.status.success() {
                        Ok(JobResult::Text(text))
                    } else {
                        Err(text)
                    }
                }
                Err(error) => Err(format!("Could not launch CLI: {error}")),
            };
            let _ = sender.send(result);
        });
    }

    fn poll(&mut self, context: &egui::Context) {
        let Some(receiver) = &self.running else {
            return;
        };
        match receiver.try_recv() {
            Ok(Ok(JobResult::Text(output))) => {
                if self.pending_command == "tone-list" {
                    self.tone_slots = parse_tone_slots(&output);
                }
                self.result = output;
                self.pending_command.clear();
                self.running = None;
            }
            Ok(Ok(JobResult::CloudLogin(token))) => {
                self.cloud_token = Some(token);
                self.cloud_password.clear();
                self.result =
                    "Signed in to Line 6. The session token is held in memory only.".into();
                self.running = None;
            }
            Ok(Ok(JobResult::CloudSearch(tones))) => {
                self.result = format!("Found {} Line 6 cloud tones.", tones.len());
                self.cloud_tones = tones;
                sort_cloud_tones(&mut self.cloud_tones, self.cloud_sort);
                self.running = None;
            }
            Ok(Ok(JobResult::CloudDownload(path))) => {
                self.preferences.preset_file = path.display().to_string();
                self.library_tones = scan_tone_library(&self.preferences.library_directory);
                self.result = format!(
                    "Downloaded to {} and selected it for Library deployment.",
                    path.display()
                );
                self.running = None;
            }
            Ok(Ok(JobResult::FirmwareProbe(probe))) => {
                self.result = if probe.connected {
                    format!(
                        "Read firmware {} directly from the attached TT.",
                        probe.version
                    )
                } else {
                    "No AMPLIFi TT was found over USB.".into()
                };
                self.firmware_probe = Some(probe);
                self.running = None;
            }
            Ok(Err(error)) => {
                self.result = friendly_error(&error);
                self.pending_command.clear();
                self.running = None;
            }
            Err(mpsc::TryRecvError::Disconnected) => {
                self.result = "ERROR\nBackground operation stopped unexpectedly.".into();
                self.running = None;
            }
            Err(mpsc::TryRecvError::Empty) => {
                context.request_repaint_after(std::time::Duration::from_millis(100))
            }
        }
    }

    fn button(&mut self, ui: &mut egui::Ui, label: &str, arguments: Vec<String>) {
        if ui
            .add_enabled(self.running.is_none(), egui::Button::new(label))
            .clicked()
        {
            self.start(arguments);
        }
    }

    fn start_firmware_probe(&mut self) {
        if self.running.is_some() {
            return;
        }
        self.result = "Reading firmware identity from the TT…".into();
        let (sender, receiver) = mpsc::channel();
        self.running = Some(receiver);
        thread::spawn(move || {
            let probe = probe_firmware_identity();
            let _ = sender.send(Ok(JobResult::FirmwareProbe(probe)));
        });
    }

    fn draw_tone(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Your sound",
            "Shape the guitar path and switch presets in real time.",
        );
        if ui
            .add_enabled(
                self.running.is_none(),
                egui::Button::new("Connect controls"),
            )
            .clicked()
        {
            self.start(vec!["mode-interface".into()]);
        }
        ui.separator();
        ui.strong("Preset");
        ui.horizontal(|ui| {
            for (index, name) in ["A", "B", "C", "D"].iter().enumerate() {
                if ui
                    .add_sized(
                        [70.0, 46.0],
                        egui::Button::new(egui::RichText::new(*name).size(20.0))
                            .selected(self.front_preset == index),
                    )
                    .clicked()
                {
                    self.front_preset = index;
                    self.start(vec![
                        "agent-interface-set-preset".into(),
                        (*name).into(),
                        "--confirm-volatile-write".into(),
                    ]);
                }
            }
        });
        if ui
            .add(egui::Slider::new(&mut self.master, 0..=24).text("Master index"))
            .drag_stopped()
        {
            self.start(vec![
                "agent-interface-set-master".into(),
                self.master.to_string(),
                "--confirm-volatile-write".into(),
            ]);
        }
        if ui
            .checkbox(&mut self.guitar_enabled, "Guitar input enabled")
            .changed()
        {
            self.start(vec![
                "agent-interface-set-guitar".into(),
                "--enabled".into(),
                self.guitar_enabled.to_string(),
                "--confirm-volatile-write".into(),
            ]);
        }
        ui.horizontal(|ui| {
            self.button(
                ui,
                "Enable measured clean path",
                vec![
                    "agent-interface-clean-enable".into(),
                    "--confirm-volatile-write".into(),
                ],
            );
            self.button(
                ui,
                "Restore amp/effects",
                vec![
                    "agent-interface-clean-restore".into(),
                    "--confirm-volatile-write".into(),
                ],
            );
        });
        ui.separator();
        ui.strong("Amp control");
        ui.horizontal(|ui| {
            egui::ComboBox::from_id_salt("tone-control")
                .selected_text(&self.tone_control)
                .show_ui(ui, |ui| {
                    for name in [
                        "Drive",
                        "Bass",
                        "Mid",
                        "Treble",
                        "Presence",
                        "Channel Volume",
                        "Reverb",
                        "Delay Mix",
                        "Mod Mix",
                    ] {
                        ui.selectable_value(&mut self.tone_control, name.into(), name);
                    }
                });
            ui.add(egui::Slider::new(&mut self.tone_value, 0..=100).suffix("%"));
            if ui
                .add_enabled(self.running.is_none(), egui::Button::new("Apply"))
                .clicked()
            {
                self.start(vec![
                    "agent-interface-set-tone".into(),
                    self.tone_control.clone(),
                    self.tone_value.to_string(),
                    "--confirm-volatile-write".into(),
                ]);
            }
        });
        ui.add_space(8.0);
        ui.collapsing("Advanced controls", |ui| {
            ui.horizontal_wrapped(|ui| {
                self.button(ui, "Disconnect safely", vec!["mode-retire".into()]);
                self.button(ui, "Read tone", vec!["agent-interface-tone-status".into()]);
                self.button(
                    ui,
                    "Read preset",
                    vec!["agent-interface-preset-status".into()],
                );
                self.button(
                    ui,
                    "Restore original values",
                    vec![
                        "agent-interface-restore".into(),
                        "--confirm-volatile-write".into(),
                    ],
                );
            });
        });
    }

    fn draw_library(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Tone library",
            "Keep an unlimited collection here and choose what lives on your TT.",
        );
        ui.horizontal(|ui| {
            ui.label("Computer library");
            ui.text_edit_singleline(&mut self.preferences.library_directory);
            if ui.button("Refresh").clicked() {
                self.library_tones = scan_tone_library(&self.preferences.library_directory);
                self.library_selected = self
                    .library_selected
                    .min(self.library_tones.len().saturating_sub(1));
            }
        });
        if self.library_tones.is_empty() {
            ui.label(egui::RichText::new("No tones found in this folder yet.").weak());
        } else {
            let selected = &self.library_tones[self.library_selected];
            egui::ComboBox::from_label("Saved tone")
                .selected_text(&selected.name)
                .width(360.0)
                .show_ui(ui, |ui| {
                    for (index, tone) in self.library_tones.iter().enumerate() {
                        ui.selectable_value(&mut self.library_selected, index, &tone.name);
                    }
                });
            ui.horizontal(|ui| {
                if ui.button("Choose for TT slot").clicked() {
                    self.preferences.preset_file = self.library_tones[self.library_selected]
                        .path
                        .display()
                        .to_string();
                    self.result = format!(
                        "Selected “{}”. Choose a destination slot below, then install it.",
                        self.library_tones[self.library_selected].name
                    );
                }
                ui.small(format!(
                    "{} tones on this computer",
                    self.library_tones.len()
                ));
            });
        }
        ui.separator();
        ui.strong("Onboard TT bank — 100 slots");
        ui.horizontal(|ui| {
            ui.label("Find");
            ui.text_edit_singleline(&mut self.tone_filter);
        });
        let selected_name = self
            .tone_slots
            .iter()
            .find(|(slot, _)| *slot == self.slot)
            .map(|(_, name)| name.as_str())
            .unwrap_or("Refresh the bank to load names");
        egui::ComboBox::from_label("Tone")
            .selected_text(format!("{:02}  {selected_name}", self.slot))
            .width(360.0)
            .show_ui(ui, |ui| {
                let filter = self.tone_filter.to_lowercase();
                for (slot, name) in &self.tone_slots {
                    if filter.is_empty() || name.to_lowercase().contains(&filter) {
                        ui.selectable_value(&mut self.slot, *slot, format!("{slot:02}  {name}"));
                    }
                }
            });
        ui.horizontal(|ui| {
            self.button(ui, "Refresh from TT", vec!["tone-list".into()]);
            self.button(
                ui,
                "Use this tone",
                vec!["tone-select".into(), self.slot.to_string()],
            );
        });
        ui.collapsing("Connection options", |ui| {
            ui.horizontal(|ui| {
                self.button(ui, "Connect library", vec!["mode-library".into()]);
                self.button(ui, "Disconnect safely", vec!["mode-retire".into()]);
            });
        });
        ui.separator();
        ui.label("Export creates a new directory containing native bytes and named tone.json.");
        ui.text_edit_singleline(&mut self.preferences.export_directory);
        self.button(
            ui,
            "Export selected slot",
            vec![
                "tone-export".into(),
                self.slot.to_string(),
                self.preferences.export_directory.clone(),
            ],
        );
        ui.separator();
        ui.label("Deploy an official or Designer-created .l6p. Before replacing the selected slot, the app captures the complete bank and keeps a durable recovery journal.");
        ui.horizontal(|ui| {
            ui.label("Preset .l6p");
            ui.text_edit_singleline(&mut self.preferences.preset_file);
        });
        ui.horizontal(|ui| {
            ui.label("Patch JSON");
            ui.text_edit_singleline(&mut self.preferences.patch_file);
        });
        ui.horizontal(|ui| {
            ui.label("New operation directory");
            ui.text_edit_singleline(&mut self.preferences.operation_directory);
        });
        ui.checkbox(
            &mut self.persistent_confirm,
            "I understand this persistently changes one preset slot",
        );
        ui.horizontal(|ui| {
            let ready = self.running.is_none() && self.persistent_confirm;
            if ui
                .add_enabled(ready, egui::Button::new("Deploy .l6p to selected slot"))
                .clicked()
            {
                self.start(vec![
                    "tone-import".into(),
                    self.slot.to_string(),
                    self.preferences.preset_file.clone(),
                    self.preferences.operation_directory.clone(),
                    "--confirm-persistent-write".into(),
                ]);
            }
            if ui
                .add_enabled(ready, egui::Button::new("Apply named patch"))
                .clicked()
            {
                self.start(vec![
                    "tone-apply-patch".into(),
                    self.slot.to_string(),
                    self.preferences.patch_file.clone(),
                    self.preferences.operation_directory.clone(),
                    "--confirm-persistent-write".into(),
                ]);
            }
        });
    }

    fn draw_designer(&mut self, ui: &mut egui::Ui) {
        let mut live_update: Option<(String, u8)> = None;
        page_title(
            ui,
            "Tone designer",
            "Build a sound with amps, cabinets, microphones and effects.",
        );
        ui.label("Visual amp, cabinet, microphone, effect-chain, and parameter editing is being wired to the recovered 351-model catalog.");
        ui.horizontal(|ui| {
            if ui
                .checkbox(&mut self.designer_live, "Live preview")
                .on_hover_text("Preview supported mix, enable, and channel-volume changes over USB")
                .changed()
            {
                if self.designer_live {
                    self.start(vec!["mode-interface".into()]);
                } else {
                    self.start(vec![
                        "agent-interface-restore".into(),
                        "--confirm-volatile-write".into(),
                    ]);
                }
            }
            ui.small("Amp, cab, and microphone model changes preview after installing the complete tone.");
        });
        ui.horizontal_wrapped(|ui| {
            catalog_badge(ui, "84", "AMP MODELS", egui::Color32::from_rgb(211, 91, 73));
            catalog_badge(
                ui,
                "100",
                "STUDIO CABS",
                egui::Color32::from_rgb(76, 139, 214),
            );
            catalog_badge(ui, "74", "FX MODELS", egui::Color32::from_rgb(125, 92, 196));
            catalog_badge(ui, "4", "FX SLOTS", egui::Color32::from_rgb(56, 168, 123));
        });
        ui.add_space(12.0);
        egui::Frame::group(ui.style())
            .inner_margin(14)
            .show(ui, |ui| {
                ui.strong("Signal chain");
                ui.horizontal_wrapped(|ui| {
                    signal_text_block(ui, "IN", "Guitar");
                    signal_text_block(ui, "NG", "Gate");
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_stomp.png"),
                        "Stomp",
                    );
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_amp.png"),
                        "Amp",
                    );
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_cab.png"),
                        "Cab + Mic",
                    );
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_mod.png"),
                        "Mod",
                    );
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_delay.png"),
                        "Delay",
                    );
                    signal_image_block(
                        ui,
                        egui::include_image!("../../assets/line6-app/block_reverb.png"),
                        "Reverb",
                    );
                    signal_text_block(ui, "OUT", "Output");
                });
            });
        ui.add_space(10.0);
        egui::Frame::group(ui.style()).inner_margin(14).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label("Tone name");
                ui.text_edit_singleline(&mut self.designer_name);
            });
            ui.columns(2, |columns| {
                columns[0].strong("Amplifier");
                egui::ComboBox::from_id_salt("designer-amp")
                    .selected_text(&self.amp_models[self.amp_model])
                    .width(260.0)
                    .show_ui(&mut columns[0], |ui| {
                        for (index, model) in self.amp_models.iter().enumerate() {
                            ui.selectable_value(&mut self.amp_model, index, pretty_model(model));
                        }
                    });
                columns[0].add(egui::Slider::new(&mut self.drive, 0.0..=1.0).text("Drive"));
                columns[0].add(egui::Slider::new(&mut self.bass, 0.0..=1.0).text("Bass"));
                columns[0].add(egui::Slider::new(&mut self.mid, 0.0..=1.0).text("Mid"));
                columns[0].add(egui::Slider::new(&mut self.treble, 0.0..=1.0).text("Treble"));
                columns[0]
                    .add(egui::Slider::new(&mut self.presence, 0.0..=1.0).text("Presence"));
                if columns[0].add(
                    egui::Slider::new(&mut self.channel_volume, 0.0..=1.0)
                        .text("Channel volume"),
                ).drag_stopped() {
                    live_update = Some(("channel-volume".into(), (self.channel_volume * 100.0).round() as u8));
                }

                columns[1].strong("Cabinet and microphone");
                egui::ComboBox::from_id_salt("designer-cab")
                    .selected_text(pretty_model(&self.cab_models[self.cab_model]))
                    .width(260.0)
                    .show_ui(&mut columns[1], |ui| {
                        for (index, model) in self.cab_models.iter().enumerate() {
                            ui.selectable_value(&mut self.cab_model, index, pretty_model(model));
                        }
                    });
                egui::ComboBox::from_label("Microphone")
                    .selected_text(
                        ["57 on-axis", "57 off-axis", "Dynamic 421", "U67 condenser"]
                            [self.microphone],
                    )
                    .show_ui(&mut columns[1], |ui| {
                        for (index, name) in [
                            "57 on-axis",
                            "57 off-axis",
                            "Dynamic 421",
                            "U67 condenser",
                        ]
                        .iter()
                        .enumerate()
                        {
                            ui.selectable_value(&mut self.microphone, index, *name);
                        }
                    });
                columns[1]
                    .add(egui::Slider::new(&mut self.cab_level, 0.0..=1.0).text("Cab level"));
            });
            ui.separator();
            ui.strong("Effects");
            ui.columns(2, |columns| {
                for index in 0..4 {
                    let column = &mut columns[index % 2];
                    column.group(|ui| {
                        ui.horizontal(|ui| {
                            ui.strong(format!("FX {}", index + 1));
                            if ui.checkbox(&mut self.fx_enabled[index], "Enabled").changed() {
                                live_update = Some((
                                    format!("fx{}-enable", index + 1),
                                    if self.fx_enabled[index] { 100 } else { 0 },
                                ));
                            }
                        });
                        egui::ComboBox::from_id_salt(("designer-fx", index))
                            .selected_text(pretty_model(
                                &self.fx_models[index][self.fx_model[index]],
                            ))
                            .width(250.0)
                            .show_ui(ui, |ui| {
                                for (model_index, model) in
                                    self.fx_models[index].iter().enumerate()
                                {
                                    ui.selectable_value(
                                        &mut self.fx_model[index],
                                        model_index,
                                        pretty_model(model),
                                    );
                                }
                            });
                        if ui.add(
                            egui::Slider::new(&mut self.fx_mix[index], 0.0..=1.0).text("Mix"),
                        ).drag_stopped() {
                            live_update = Some((
                                format!("fx{}-mix", index + 1),
                                (self.fx_mix[index] * 100.0).round() as u8,
                            ));
                        }
                    });
                }
            });
            ui.add_space(8.0);
            if ui.button("Save custom tone to computer library").clicked() {
                match self.save_designer_tone() {
                    Ok(path) => {
                        self.preferences.preset_file = path.display().to_string();
                        self.library_tones =
                            scan_tone_library(&self.preferences.library_directory);
                        let operation_id = std::time::SystemTime::now()
                            .duration_since(std::time::UNIX_EPOCH)
                            .map_or(0, |duration| duration.as_secs());
                        self.preferences.operation_directory = PathBuf::from(
                            &self.preferences.library_directory,
                        )
                        .join("operations")
                        .join(format!("deploy-{operation_id}"))
                        .display()
                        .to_string();
                        self.result = format!(
                            "Custom tone saved and selected for deployment:\n{}\n\nOpen Library, choose a TT destination slot, and deploy it.",
                            path.display()
                        );
                    }
                    Err(error) => self.result = format!("Could not save custom tone\n\n{error}"),
                }
            }
        });
        if self.designer_live
            && let Some((control, value)) = live_update
        {
            self.start(vec![
                "agent-interface-set-tone".into(),
                control,
                value.to_string(),
                "--confirm-volatile-write".into(),
            ]);
        }
        ui.small("Custom tones live on the computer without a count limit. Deploying one uses the same full-bank backup, native conversion, persistent journal, and exact readback verification as official .l6p imports.");
    }

    fn save_designer_tone(&self) -> Result<PathBuf, String> {
        build_designer_preset(self).and_then(|preset| {
            let directory = PathBuf::from(&self.preferences.library_directory);
            std::fs::create_dir_all(&directory).map_err(|error| error.to_string())?;
            let stem = safe_tone_filename(&self.designer_name);
            let path = directory.join(format!("{stem}.l6p"));
            if path.exists() {
                return Err(format!(
                    "{} already exists; choose another tone name",
                    path.display()
                ));
            }
            let bytes = serde_json::to_vec_pretty(&preset).map_err(|error| error.to_string())?;
            std::fs::write(&path, bytes).map_err(|error| error.to_string())?;
            Ok(path)
        })
    }

    fn start_cloud_login(&mut self) {
        if self.running.is_some() {
            return;
        }
        let username = self.cloud_username.clone();
        let password = self.cloud_password.clone();
        if username.trim().is_empty() || password.is_empty() {
            self.result = "Enter your Line 6 username and password first.".into();
            return;
        }
        self.result = "Signing in to Line 6…".into();
        let (sender, receiver) = mpsc::channel();
        self.running = Some(receiver);
        thread::spawn(move || {
            let result = cloud_login(&username, &password).map(JobResult::CloudLogin);
            let _ = sender.send(result);
        });
    }

    fn start_cloud_search(&mut self) {
        if self.running.is_some() {
            return;
        }
        let Some(token) = self.cloud_token.clone() else {
            self.result = "Sign in to Line 6 before searching its tone library.".into();
            return;
        };
        let query = self.cloud_query.clone();
        let genre = self.cloud_genre.clone();
        let scope = self.cloud_scope;
        self.result = if query.trim().is_empty() {
            "Loading popular Line 6 tones…".into()
        } else {
            format!("Searching Line 6 for “{query}”…")
        };
        let (sender, receiver) = mpsc::channel();
        self.running = Some(receiver);
        thread::spawn(move || {
            let result = cloud_search(&token, &query, &genre, scope).map(JobResult::CloudSearch);
            let _ = sender.send(result);
        });
    }

    fn start_cloud_download(&mut self, tone: CloudTone) {
        if self.running.is_some() {
            return;
        }
        let Some(token) = self.cloud_token.clone() else {
            self.result = "The Line 6 session has ended; sign in again.".into();
            return;
        };
        let directory = PathBuf::from(&self.preferences.library_directory);
        self.result = format!("Downloading “{}”…", tone.name);
        let (sender, receiver) = mpsc::channel();
        self.running = Some(receiver);
        thread::spawn(move || {
            let result = cloud_download(&token, &tone, &directory).map(JobResult::CloudDownload);
            let _ = sender.send(result);
        });
    }

    fn draw_cloud(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Line 6 Cloud",
            "Discover sounds made by the Line 6 community.",
        );
        ui.label("Browse the official CustomTone library and download tones into your unlimited computer library.");
        if self.cloud_token.is_none() {
            ui.horizontal(|ui| {
                ui.label("Username");
                ui.text_edit_singleline(&mut self.cloud_username);
            });
            ui.horizontal(|ui| {
                ui.label("Password");
                ui.add(egui::TextEdit::singleline(&mut self.cloud_password).password(true));
            });
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(
                        self.running.is_none(),
                        egui::Button::new("Sign in to Line 6"),
                    )
                    .clicked()
                {
                    self.start_cloud_login();
                }
                ui.small("Password and session token are never saved to preferences.");
            });
        } else {
            ui.horizontal(|ui| {
                ui.colored_label(egui::Color32::from_rgb(65, 180, 105), "● Signed in");
                if ui.button("Sign out").clicked() {
                    self.cloud_token = None;
                    self.cloud_tones.clear();
                    self.result = "Line 6 session removed from memory.".into();
                }
            });
            ui.horizontal(|ui| {
                egui::ComboBox::from_id_salt("cloud-search-scope")
                    .selected_text(match self.cloud_scope {
                        CloudSearchScope::Everything => "Everything",
                        CloudSearchScope::Artist => "Artist",
                        CloudSearchScope::Song => "Song",
                    })
                    .show_ui(ui, |ui| {
                        ui.selectable_value(
                            &mut self.cloud_scope,
                            CloudSearchScope::Everything,
                            "Everything",
                        );
                        ui.selectable_value(
                            &mut self.cloud_scope,
                            CloudSearchScope::Artist,
                            "Artist",
                        );
                        ui.selectable_value(&mut self.cloud_scope, CloudSearchScope::Song, "Song");
                    });
                ui.add(
                    egui::TextEdit::singleline(&mut self.cloud_query)
                        .hint_text("Artist, song, amp, or tone name")
                        .desired_width(420.0),
                );
                if ui
                    .add_enabled(self.running.is_none(), egui::Button::new("Search tones"))
                    .clicked()
                {
                    self.start_cloud_search();
                }
                if ui
                    .add_enabled(
                        self.running.is_none(),
                        egui::Button::new("Browse top tones"),
                    )
                    .clicked()
                {
                    self.cloud_query.clear();
                    self.cloud_genre.clear();
                    self.start_cloud_search();
                }
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("Explore");
                for genre in [
                    "Rock",
                    "Blues",
                    "Metal",
                    "Alternative",
                    "Pop",
                    "Country",
                    "Jazz",
                ] {
                    if ui
                        .selectable_label(self.cloud_genre == genre, genre)
                        .clicked()
                    {
                        self.cloud_genre = if self.cloud_genre == genre {
                            String::new()
                        } else {
                            genre.into()
                        };
                        self.cloud_query.clear();
                        self.start_cloud_search();
                    }
                }
                if !self.cloud_genre.is_empty() && ui.button("Clear genre").clicked() {
                    self.cloud_genre.clear();
                    self.start_cloud_search();
                }
            });
            ui.horizontal(|ui| {
                ui.label("Sort by");
                let old_sort = self.cloud_sort;
                ui.selectable_value(
                    &mut self.cloud_sort,
                    CloudSort::MostDownloaded,
                    "Most popular",
                );
                ui.selectable_value(&mut self.cloud_sort, CloudSort::TopRated, "Highest rated");
                if old_sort != self.cloud_sort {
                    sort_cloud_tones(&mut self.cloud_tones, self.cloud_sort);
                }
            });
            ui.separator();
            let mut download = None;
            for tone in &self.cloud_tones {
                egui::Frame::group(ui.style())
                    .inner_margin(10)
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.strong(&tone.name);
                                ui.label(format!(
                                    "by {}",
                                    empty_as(&tone.author, "Unknown author")
                                ));
                                let details = [tone.amp.as_str(), tone.song.as_str()]
                                    .into_iter()
                                    .filter(|value| !value.is_empty())
                                    .collect::<Vec<_>>()
                                    .join("  /  ");
                                if !details.is_empty() {
                                    ui.small(details);
                                }
                                let context = [
                                    tone.guitarist.as_str(),
                                    tone.band.as_str(),
                                    tone.style.as_str(),
                                    tone.sub_style.as_str(),
                                    tone.hardware.as_str(),
                                ]
                                .into_iter()
                                .filter(|value| !value.is_empty())
                                .collect::<Vec<_>>()
                                .join("  /  ");
                                if !context.is_empty() {
                                    ui.small(egui::RichText::new(context).weak());
                                }
                                ui.horizontal(|ui| {
                                    ui.colored_label(
                                        egui::Color32::from_rgb(239, 181, 62),
                                        format!("Rating  {}", empty_as(&tone.rating, "--")),
                                    );
                                    ui.separator();
                                    ui.label(format!(
                                        "Downloads  {}",
                                        empty_as(&tone.downloads, "--")
                                    ));
                                });
                            });
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| {
                                    if ui
                                        .add_enabled(
                                            self.running.is_none(),
                                            egui::Button::new("Download to library"),
                                        )
                                        .clicked()
                                    {
                                        download = Some(tone.clone());
                                    }
                                },
                            );
                        });
                    });
                ui.add_space(6.0);
            }
            if let Some(tone) = download {
                self.start_cloud_download(tone);
            }
        }
    }

    fn draw_audio(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Audio routing",
            "Choose what you hear and where it goes.",
        );
        ui.label("The supported hardware profile is stereo 24-bit/48 kHz capture and playback. Clean Hi-Z, JACK/PipeWire monitoring, external effects hosting, and playback loopback are proven.");
        self.button(ui, "Show USB/JACK ports", vec!["audio-info".into()]);
        ui.horizontal(|ui| {
            self.button(
                ui,
                "Start playback loopback",
                vec!["playback-loopback".into(), "start".into()],
            );
            self.button(
                ui,
                "Loopback status",
                vec!["playback-loopback".into(), "status".into()],
            );
            self.button(
                ui,
                "Stop playback loopback",
                vec!["playback-loopback".into(), "stop".into()],
            );
        });
    }

    fn draw_firmware(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Firmware",
            "Inspect, update, or restore your TT safely.",
        );
        if self.firmware_probe.is_none() && self.running.is_none() {
            self.start_firmware_probe();
        }
        egui::Frame::group(ui.style())
            .inner_margin(14)
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.strong("Installed on this TT");
                    if ui
                        .add_enabled(self.running.is_none(), egui::Button::new("Read again"))
                        .clicked()
                    {
                        self.start_firmware_probe();
                    }
                });
                match &self.firmware_probe {
                    None => {
                        ui.spinner();
                        ui.label("Reading directly over USB…");
                    }
                    Some(probe) if !probe.connected => {
                        ui.colored_label(egui::Color32::from_rgb(230, 91, 91), "TT not connected");
                    }
                    Some(probe) => {
                        let color = if probe.custom {
                            egui::Color32::from_rgb(82, 160, 230)
                        } else {
                            egui::Color32::from_rgb(65, 180, 105)
                        };
                        ui.colored_label(
                            color,
                            egui::RichText::new(if probe.custom {
                                "CUSTOM FIRMWARE"
                            } else {
                                "STOCK FIRMWARE"
                            })
                            .size(20.0)
                            .strong(),
                        );
                        egui::Grid::new("firmware-live-identity")
                            .num_columns(2)
                            .show(ui, |ui| {
                                ui.label("Firmware type");
                                ui.strong(if probe.custom { "Custom" } else { "Stock" });
                                ui.end_row();
                                ui.label("Stock Line 6 version");
                                ui.strong(&probe.version);
                                ui.end_row();
                                if !probe.raw_version.is_empty() {
                                    ui.label("Device version word");
                                    ui.monospace(&probe.raw_version);
                                    ui.end_row();
                                }
                                if let Some(build_id) = &probe.build_id {
                                    ui.label("Custom firmware version");
                                    ui.strong(build_id);
                                    ui.end_row();
                                }
                                if let Some(abi) = &probe.agent_abi {
                                    ui.label(if probe.build_id.is_some() {
                                        "USB control ABI"
                                    } else {
                                        "Custom firmware version"
                                    });
                                    ui.strong(format!("USB extension ABI {abi}"));
                                    ui.end_row();
                                }
                                if let Some(generation) = &probe.agent_generation {
                                    ui.label("Control session");
                                    ui.label(format!(
                                        "generation {generation}, state {}",
                                        probe.agent_state.as_deref().unwrap_or("unknown")
                                    ));
                                    ui.end_row();
                                }
                            });
                    }
                }
            });
        ui.add_space(12.0);
        ui.colored_label(egui::Color32::YELLOW, "Inspect is offline. Flash only while the TT is in physical Tone+Tap recovery mode (B+D lit).");
        ui.label("Stock flashing accepts only the exact verified official 2.61 TMF. Custom flashing validates the container, every embedded image CRC, and your exact SHA-256, but a bad image can require restoring the SD card.");
        ui.horizontal(|ui| {
            ui.label("TMF file");
            ui.text_edit_singleline(&mut self.preferences.firmware_file);
        });
        ui.horizontal(|ui| {
            ui.label("SHA-256");
            ui.text_edit_singleline(&mut self.firmware_sha256);
        });
        self.button(
            ui,
            "Inspect archive only",
            vec!["inspect".into(), self.preferences.firmware_file.clone()],
        );
        ui.separator();
        ui.checkbox(
            &mut self.recovery_confirm,
            "TT is in Tone+Tap recovery mode and I have a stock backup",
        );
        ui.checkbox(
            &mut self.custom_risk_confirm,
            "For custom firmware: I accept possible SD-card recovery",
        );
        ui.horizontal(|ui| {
            if ui
                .add_enabled(
                    self.running.is_none() && self.recovery_confirm,
                    egui::Button::new("Flash pinned stock 2.61"),
                )
                .clicked()
            {
                self.start(vec![
                    "--allow-recovery-state-change".into(),
                    "stock-reflash".into(),
                    self.preferences.firmware_file.clone(),
                    "--confirm-sha256".into(),
                    self.firmware_sha256.clone(),
                ]);
            }
            if ui
                .add_enabled(
                    self.running.is_none() && self.recovery_confirm && self.custom_risk_confirm,
                    egui::Button::new("Flash validated custom TMF"),
                )
                .clicked()
            {
                self.start(vec![
                    "--allow-recovery-state-change".into(),
                    "custom-reflash".into(),
                    self.preferences.firmware_file.clone(),
                    "--confirm-sha256".into(),
                    self.firmware_sha256.clone(),
                    "--confirm-custom-firmware-risk".into(),
                ]);
            }
        });
    }

    fn draw_diagnostics(&mut self, ui: &mut egui::Ui) {
        page_title(
            ui,
            "Device health",
            "Check the USB connection and installed software.",
        );
        ui.horizontal(|ui| {
            self.button(ui, "USB identity", vec!["info".into()]);
            self.button(ui, "Firmware version", vec!["version".into()]);
            self.button(ui, "Agent status", vec!["agent-info".into()]);
            self.button(
                ui,
                "Control journals",
                vec!["agent-interface-journal-status".into()],
            );
        });
        ui.label("Errors are shown verbatim below; no firmware write is attempted from this page.");
    }
}

impl eframe::App for ControlPanel {
    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        eframe::set_value(storage, PREFS_KEY, &self.preferences);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.poll(ui.ctx());
        egui::Panel::top("header").show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.add_space(4.0);
                ui.label(
                    egui::RichText::new("LINE 6")
                        .strong()
                        .color(egui::Color32::from_rgb(239, 87, 63)),
                );
                ui.heading("AMPLIFi TT");
                let status_color = if self.running.is_some() {
                    egui::Color32::from_rgb(242, 184, 75)
                } else {
                    egui::Color32::from_rgb(65, 180, 105)
                };
                ui.colored_label(
                    status_color,
                    if self.running.is_some() {
                        "● Working"
                    } else {
                        "● Ready"
                    },
                );

                let control_width = 112.0;
                let drag_width = (ui.available_width() - control_width).max(8.0);
                let drag = ui.allocate_response(
                    egui::vec2(drag_width, ui.spacing().interact_size.y),
                    egui::Sense::click_and_drag(),
                );
                if drag.drag_started() {
                    ui.ctx().send_viewport_cmd(egui::ViewportCommand::StartDrag);
                }
                let maximized = ui.input(|input| input.viewport().maximized.unwrap_or(false));
                if drag.double_clicked() {
                    ui.ctx()
                        .send_viewport_cmd(egui::ViewportCommand::Maximized(!maximized));
                }
                if titlebar_button(ui, WindowControl::Minimize, "Minimize").clicked() {
                    ui.ctx()
                        .send_viewport_cmd(egui::ViewportCommand::Minimized(true));
                }
                if titlebar_button(
                    ui,
                    if maximized {
                        WindowControl::Restore
                    } else {
                        WindowControl::Maximize
                    },
                    if maximized { "Restore" } else { "Maximize" },
                )
                .clicked()
                {
                    ui.ctx()
                        .send_viewport_cmd(egui::ViewportCommand::Maximized(!maximized));
                }
                if titlebar_button(ui, WindowControl::Close, "Close").clicked() {
                    ui.ctx().send_viewport_cmd(egui::ViewportCommand::Close);
                }
            });
        });
        egui::Panel::left("navigation")
            .resizable(false)
            .default_size(205.0)
            .show(ui, |ui| {
                ui.add_space(12.0);
                ui.label(egui::RichText::new("SOUND").small().strong().weak());
                ui.add_space(6.0);
                for (page, label) in [
                    (Page::Tone, "My Sound"),
                    (Page::Library, "Tone Library"),
                    (Page::Designer, "Tone Designer"),
                    (Page::Cloud, "Line 6 Cloud"),
                    (Page::Audio, "Audio Routing"),
                ] {
                    let selected = self.preferences.page == page;
                    if ui
                        .add_sized(
                            [185.0, 40.0],
                            egui::Button::image_and_text(egui::Image::new(nav_image(page)), label)
                                .selected(selected),
                        )
                        .clicked()
                    {
                        self.preferences.page = page;
                    }
                }
                ui.add_space(18.0);
                ui.label(egui::RichText::new("DEVICE").small().strong().weak());
                ui.add_space(6.0);
                for (page, label) in [
                    (Page::Firmware, "Firmware"),
                    (Page::Diagnostics, "Device Health"),
                ] {
                    let selected = self.preferences.page == page;
                    if ui
                        .add_sized(
                            [185.0, 40.0],
                            egui::Button::image_and_text(egui::Image::new(nav_image(page)), label)
                                .selected(selected),
                        )
                        .clicked()
                    {
                        self.preferences.page = page;
                    }
                }
                ui.with_layout(egui::Layout::bottom_up(egui::Align::LEFT), |ui| {
                    if ui
                        .checkbox(&mut self.preferences.dark, "Dark theme")
                        .changed()
                    {
                        ui.ctx().set_theme(if self.preferences.dark {
                            egui::Theme::Dark
                        } else {
                            egui::Theme::Light
                        });
                    }
                    ui.small("Direct USB connection");
                });
            });
        egui::Panel::bottom("status").show(ui, |ui| {
            ui.horizontal(|ui| {
                let failed =
                    self.result.starts_with("ERROR") || self.result.starts_with("Could not");
                let (color, label) = if self.running.is_some() {
                    (egui::Color32::from_rgb(242, 184, 75), "Working")
                } else if failed {
                    (egui::Color32::from_rgb(230, 91, 91), "Needs attention")
                } else {
                    (egui::Color32::from_rgb(65, 180, 105), "Ready")
                };
                ui.colored_label(color, "●");
                ui.strong(label);
                ui.separator();
                ui.label(result_summary(&self.result));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui
                        .selectable_label(self.show_activity, "Activity")
                        .clicked()
                    {
                        self.show_activity = !self.show_activity;
                    }
                });
            });
            if self.show_activity {
                ui.separator();
                egui::ScrollArea::vertical()
                    .max_height(180.0)
                    .show(ui, |ui| {
                        ui.add(
                            egui::TextEdit::multiline(&mut self.result)
                                .desired_rows(7)
                                .interactive(false)
                                .desired_width(f32::INFINITY),
                        );
                    });
            }
        });
        egui::CentralPanel::default().show(ui, |ui| {
            ui.add_space(14.0);
            egui::ScrollArea::vertical().show(ui, |ui| {
                egui::Frame::group(ui.style())
                    .inner_margin(16)
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        match self.preferences.page {
                            Page::Tone => self.draw_tone(ui),
                            Page::Library => self.draw_library(ui),
                            Page::Designer => self.draw_designer(ui),
                            Page::Cloud => self.draw_cloud(ui),
                            Page::Audio => self.draw_audio(ui),
                            Page::Firmware => self.draw_firmware(ui),
                            Page::Diagnostics => self.draw_diagnostics(ui),
                        }
                    });
            });
        });
    }
}

fn page_title(ui: &mut egui::Ui, title: &str, subtitle: &str) {
    ui.label(egui::RichText::new(title).size(26.0).strong());
    ui.label(egui::RichText::new(subtitle).size(14.0).weak());
    ui.add_space(10.0);
}

fn result_summary(result: &str) -> String {
    result
        .lines()
        .find(|line| !line.trim().is_empty() && *line != "ERROR")
        .unwrap_or("Ready")
        .chars()
        .take(90)
        .collect()
}

fn run_cli_read(arguments: &[&str]) -> (bool, String) {
    match Command::new(ControlPanel::cli_path())
        .args(arguments)
        .current_dir(PROJECT_ROOT)
        .stdin(Stdio::null())
        .output()
    {
        Ok(output) => (
            output.status.success(),
            String::from_utf8_lossy(&output.stdout).trim().to_owned(),
        ),
        Err(_) => (false, String::new()),
    }
}

fn output_value<'a>(output: &'a str, key: &str) -> Option<&'a str> {
    output
        .split_whitespace()
        .find_map(|field| field.strip_prefix(&format!("{key}=")))
}

fn probe_firmware_identity() -> FirmwareProbe {
    let (connected, _) = run_cli_read(&["info"]);
    if !connected {
        return FirmwareProbe {
            connected: false,
            version: "Unknown".into(),
            raw_version: String::new(),
            custom: false,
            build_id: None,
            agent_abi: None,
            agent_generation: None,
            agent_state: None,
        };
    }
    let (version_ok, version_output) = run_cli_read(&["version"]);
    let (build_ok, build_output) = run_cli_read(&["build-id"]);
    let (agent_ok, agent_output) = run_cli_read(&["agent-info"]);
    FirmwareProbe {
        connected: true,
        version: version_ok
            .then(|| output_value(&version_output, "version").map(str::to_owned))
            .flatten()
            .unwrap_or_else(|| "Unknown".into()),
        raw_version: output_value(&version_output, "raw")
            .unwrap_or("")
            .to_owned(),
        custom: build_ok || (agent_ok && agent_output.contains("agent_abi=")),
        build_id: build_ok
            .then(|| output_value(&build_output, "build_id").map(str::to_owned))
            .flatten(),
        agent_abi: agent_ok
            .then(|| output_value(&agent_output, "agent_abi").map(str::to_owned))
            .flatten(),
        agent_generation: agent_ok
            .then(|| output_value(&agent_output, "generation").map(str::to_owned))
            .flatten(),
        agent_state: agent_ok
            .then(|| output_value(&agent_output, "state").map(str::to_owned))
            .flatten(),
    }
}

fn cloud_number(value: &str) -> f64 {
    value
        .chars()
        .filter(|character| character.is_ascii_digit() || *character == '.')
        .collect::<String>()
        .parse()
        .unwrap_or(0.0)
}

fn sort_cloud_tones(tones: &mut [CloudTone], sort: CloudSort) {
    tones.sort_by(|left, right| {
        let primary = match sort {
            CloudSort::TopRated => {
                cloud_number(&right.rating).total_cmp(&cloud_number(&left.rating))
            }
            CloudSort::MostDownloaded => {
                cloud_number(&right.downloads).total_cmp(&cloud_number(&left.downloads))
            }
        };
        primary
            .then_with(|| cloud_number(&right.downloads).total_cmp(&cloud_number(&left.downloads)))
    });
}

fn parse_tone_slots(output: &str) -> Vec<(u8, String)> {
    output
        .lines()
        .filter_map(|line| {
            let (index, name) = line.split_once('\t')?;
            let slot = index.parse::<u8>().ok()?;
            (slot < 100 && !name.trim().is_empty()).then(|| (slot, name.trim().to_owned()))
        })
        .collect()
}

fn scan_tone_library(directory: &str) -> Vec<LibraryTone> {
    let Ok(entries) = std::fs::read_dir(directory) else {
        return Vec::new();
    };
    let mut tones = entries
        .filter_map(Result::ok)
        .filter_map(|entry| {
            let path = entry.path();
            let extension = path.extension()?.to_str()?.to_ascii_lowercase();
            if !matches!(extension.as_str(), "l6p" | "json") {
                return None;
            }
            let preset = std::fs::read(&path)
                .ok()
                .and_then(|bytes| serde_json::from_slice::<serde_json::Value>(&bytes).ok());
            let name = preset
                .as_ref()
                .and_then(|value| {
                    value
                        .pointer("/data/meta/name")
                        .or_else(|| value.pointer("/meta/name"))
                        .or_else(|| value.get("name"))
                })
                .and_then(serde_json::Value::as_str)
                .filter(|name| !name.trim().is_empty())
                .map(str::to_owned)
                .or_else(|| path.file_stem()?.to_str().map(str::to_owned))?;
            Some(LibraryTone { name, path })
        })
        .collect::<Vec<_>>();
    tones.sort_by_key(|tone| tone.name.to_lowercase());
    tones
}

const LINE6_API: &str = "https://line6.com/api/rest/v1";
const LINE6_API_KEY: &str = "f27e98cd2e605249b9bece6cb92d641f";

#[derive(Deserialize)]
struct CloudEnvelope<T> {
    result: CloudResult<T>,
}

#[derive(Deserialize)]
struct CloudResult<T> {
    status: String,
    #[serde(default)]
    string: String,
    data: Option<T>,
}

#[derive(Deserialize)]
struct LoginData {
    token: String,
}

#[derive(Deserialize)]
struct CloudTonesData {
    #[serde(default)]
    tones: Vec<CloudTone>,
}

fn cloud_client() -> Result<reqwest::blocking::Client, String> {
    reqwest::blocking::Client::builder()
        .user_agent("AMPLIFi Remote/2.61 (Linux USB Control)")
        .timeout(std::time::Duration::from_secs(20))
        .build()
        .map_err(|error| error.to_string())
}

fn cloud_login(username: &str, password: &str) -> Result<String, String> {
    let response = cloud_client()?
        .post(format!("{LINE6_API}/login"))
        .query(&[("appname", "AMPLIFi Remote"), ("appver", "2.61")])
        .form(&[
            ("apikey", LINE6_API_KEY),
            ("user", username),
            ("pass", password),
        ])
        .send()
        .and_then(reqwest::blocking::Response::error_for_status)
        .map_err(|error| format!("Line 6 sign-in request failed: {error}"))?
        .json::<CloudEnvelope<LoginData>>()
        .map_err(|error| format!("Line 6 sign-in response was invalid: {error}"))?;
    if response.result.status != "OK" {
        return Err(format!("Line 6 sign-in failed: {}", response.result.string));
    }
    response
        .result
        .data
        .map(|data| data.token)
        .filter(|token| !token.is_empty())
        .ok_or_else(|| "Line 6 accepted sign-in but returned no session token".into())
}

fn cloud_search(
    token: &str,
    search: &str,
    genre: &str,
    scope: CloudSearchScope,
) -> Result<Vec<CloudTone>, String> {
    let client = cloud_client()?;
    let (generic_search, artist, song) = match scope {
        CloudSearchScope::Everything => (search, "", ""),
        CloudSearchScope::Artist => ("", search, ""),
        CloudSearchScope::Song => ("", "", search),
    };
    // Blank search is not browse in this legacy API. `*` is its working wildcard.
    let browse = search.trim().is_empty() && genre.trim().is_empty();
    let generic_search = if browse { "*" } else { generic_search };
    // The TT endpoint currently ignores `page`, but accepts up to 100 records.
    let response = client
        .get(format!("{LINE6_API}/customtone/tones"))
        .query(&[
            ("format", "json"),
            ("records", if browse { "1000" } else { "100" }),
            ("token", token),
            ("search", generic_search),
            ("artist", artist),
            ("song", song),
            ("genre", genre),
            ("midi_id", "2097157"),
            ("compatible", "yes"),
            ("appname", "AMPLIFi Remote"),
            ("appver", "2.61.0"),
        ])
        .send()
        .and_then(reqwest::blocking::Response::error_for_status)
        .map_err(|error| format!("Line 6 tone search failed: {error}"))?
        .json::<CloudEnvelope<CloudTonesData>>()
        .map_err(|error| format!("Line 6 tone-search response was invalid: {error}"))?;
    if response.result.status != "OK" {
        return Err(format!(
            "Line 6 tone search failed: {}",
            response.result.string
        ));
    }
    Ok(response
        .result
        .data
        .map_or_else(Vec::new, |data| data.tones))
}

fn cloud_download(token: &str, tone: &CloudTone, directory: &PathBuf) -> Result<PathBuf, String> {
    let bytes = cloud_client()?
        .get(format!("{LINE6_API}/customtone/tone"))
        .query(&[
            ("token", token),
            ("id", tone.id.as_str()),
            ("appname", "AMPLIFi Remote"),
            ("appver", "2.61"),
        ])
        .send()
        .and_then(reqwest::blocking::Response::error_for_status)
        .map_err(|error| format!("Line 6 tone download failed: {error}"))?
        .bytes()
        .map_err(|error| format!("Line 6 tone body could not be read: {error}"))?;
    let preset: serde_json::Value = serde_json::from_slice(&bytes)
        .map_err(|error| format!("downloaded tone is not valid JSON: {error}"))?;
    if preset["schema"] != "L6Preset" || preset["version"] != 5 {
        return Err("downloaded tone is not an official L6Preset v5 document".into());
    }
    std::fs::create_dir_all(directory).map_err(|error| error.to_string())?;
    let path = directory.join(format!(
        "{}-{}.l6p",
        safe_tone_filename(&tone.name),
        tone.id
    ));
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&path)
        .map_err(|error| format!("create {}: {error}", path.display()))?;
    use std::io::Write;
    file.write_all(&bytes)
        .and_then(|_| file.sync_all())
        .map_err(|error| format!("write {}: {error}", path.display()))?;
    Ok(path)
}

fn empty_as<'a>(value: &'a str, fallback: &'a str) -> &'a str {
    if value.is_empty() { fallback } else { value }
}

fn signal_image_block(ui: &mut egui::Ui, source: egui::ImageSource<'static>, label: &str) {
    ui.allocate_ui_with_layout(
        egui::vec2(76.0, 76.0),
        egui::Layout::top_down(egui::Align::Center),
        |ui| {
            ui.add(egui::Image::new(source).fit_to_exact_size(egui::vec2(58.0, 48.0)));
            ui.small(label);
        },
    );
}

fn signal_text_block(ui: &mut egui::Ui, icon: &str, label: &str) {
    ui.allocate_ui_with_layout(
        egui::vec2(76.0, 76.0),
        egui::Layout::top_down(egui::Align::Center),
        |ui| {
            let (rect, _) = ui.allocate_exact_size(egui::vec2(58.0, 48.0), egui::Sense::hover());
            ui.painter()
                .rect_filled(rect, 9.0, egui::Color32::from_rgb(46, 111, 139));
            ui.painter().text(
                rect.center(),
                egui::Align2::CENTER_CENTER,
                icon,
                egui::FontId::proportional(if icon.len() > 2 { 13.0 } else { 18.0 }),
                egui::Color32::WHITE,
            );
            ui.small(label);
        },
    );
}

fn nav_image(page: Page) -> egui::ImageSource<'static> {
    match page {
        Page::Tone => egui::include_image!("../../assets/line6-app/block_amp.png"),
        Page::Library => egui::include_image!("../../assets/line6-app/block_cab.png"),
        Page::Designer => egui::include_image!("../../assets/line6-app/block_stomp.png"),
        Page::Cloud => egui::include_image!("../../assets/line6-app/block_reverb.png"),
        Page::Audio => egui::include_image!("../../assets/line6-app/block_delay.png"),
        Page::Firmware => egui::include_image!("../../assets/line6-app/block_mod.png"),
        Page::Diagnostics => egui::include_image!("../../assets/line6-app/block_amp.png"),
    }
}

fn designer_catalog() -> serde_json::Value {
    serde_json::from_str(include_str!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/evidence/derived/firmware/phase10/property-semantics-v5.json"
    )))
    .expect("the hash-pinned designer catalog is valid JSON")
}

fn designer_models() -> (Vec<String>, Vec<String>) {
    let catalog = designer_catalog();
    let models = catalog["models"].as_array().expect("catalog models");
    let names = |group_name: &str| {
        let group = catalog["groups"]
            .as_array()
            .expect("catalog groups")
            .iter()
            .find(|group| group["name"] == group_name)
            .expect("designer catalog group");
        group["members"]
            .as_array()
            .expect("group members")
            .iter()
            .filter_map(|index| {
                models[index.as_u64()? as usize]["name"]
                    .as_str()
                    .map(ToOwned::to_owned)
            })
            .collect::<Vec<_>>()
    };
    let amps = names("Amp");
    let mut cabs = vec!["@NoCabinet".to_owned()];
    for full in names("StudioCab") {
        let base = ["421", "57OffAxis", "57OnAxis", "U67"]
            .iter()
            .find_map(|suffix| full.strip_suffix(suffix))
            .unwrap_or(&full)
            .to_owned();
        if !cabs.contains(&base) {
            cabs.push(base);
        }
    }
    (amps, cabs)
}

fn designer_effect_models() -> [Vec<String>; 4] {
    let catalog = designer_catalog();
    let models = catalog["models"].as_array().expect("catalog models");
    std::array::from_fn(|index| {
        let group_name = format!("FX{}", index + 1);
        let group = catalog["groups"]
            .as_array()
            .expect("catalog groups")
            .iter()
            .find(|group| group["name"] == group_name)
            .expect("effect catalog group");
        group["members"]
            .as_array()
            .expect("effect group members")
            .iter()
            .filter_map(|member| {
                models[member.as_u64()? as usize]["name"]
                    .as_str()
                    .map(ToOwned::to_owned)
            })
            .collect()
    })
}

fn pretty_model(model: &str) -> String {
    let mut pretty = String::new();
    let mut previous_lower = false;
    for character in model.replace('_', " ").chars() {
        if character.is_uppercase() && previous_lower {
            pretty.push(' ');
        }
        previous_lower = character.is_lowercase() || character.is_ascii_digit();
        pretty.push(character);
    }
    pretty
}

fn safe_tone_filename(name: &str) -> String {
    let value = name
        .chars()
        .map(|character| {
            if character.is_ascii_alphanumeric() || matches!(character, '-' | '_') {
                character
            } else {
                '-'
            }
        })
        .collect::<String>();
    let value = value.trim_matches('-');
    if value.is_empty() {
        "custom-tone".into()
    } else {
        value.into()
    }
}

fn build_designer_preset(panel: &ControlPanel) -> Result<serde_json::Value, String> {
    let mut preset: serde_json::Value = serde_json::from_str(include_str!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/tests/fixtures/amplifi-demo-noamp-medium-hall.l6p"
    )))
    .map_err(|error| error.to_string())?;
    preset["data"]["meta"]["name"] = panel.designer_name.clone().into();
    preset["data"]["meta"]["author"] = "Line6 TT Linux Control".into();

    let model_name = &panel.amp_models[panel.amp_model];
    let catalog = designer_catalog();
    let model = catalog["models"]
        .as_array()
        .and_then(|models| models.iter().find(|model| model["name"] == *model_name))
        .ok_or_else(|| format!("amp model {model_name} is absent from the pinned catalog"))?;
    let mut amp = serde_json::Map::new();
    amp.insert("@model".into(), model_name.clone().into());
    amp.insert("@volume".into(), panel.channel_volume.into());
    for property in model["properties"]
        .as_array()
        .ok_or_else(|| "amp model has no property catalog".to_owned())?
    {
        let name = property["name"]
            .as_str()
            .ok_or_else(|| "amp property has no name".to_owned())?;
        let tag = property["value_tag"]
            .as_u64()
            .ok_or_else(|| format!("amp property {name} has no type"))?;
        let default_bits = property["raw_words"][7]
            .as_u64()
            .ok_or_else(|| format!("amp property {name} has no default"))?
            as u32;
        let override_value = match name {
            "Gain" | "Drive" => Some(panel.drive),
            "Bass" => Some(panel.bass),
            "Mid" => Some(panel.mid),
            "Treble" => Some(panel.treble),
            "Presence" => Some(panel.presence),
            _ => None,
        };
        let value = match tag {
            1 => serde_json::Value::Bool(default_bits != 0),
            2 => default_bits.into(),
            3 => serde_json::Value::from(f64::from(
                override_value.unwrap_or_else(|| f32::from_bits(default_bits)),
            )),
            _ => return Err(format!("amp property {name} has unsupported type {tag}")),
        };
        amp.insert(name.into(), value);
    }
    preset["data"]["tone"]["amp"] = amp.into();

    let cab_name = &panel.cab_models[panel.cab_model];
    preset["data"]["tone"]["cab"] = if cab_name == "@NoCabinet" {
        serde_json::json!({"@model": "@NoCabinet", "Level": panel.cab_level})
    } else {
        serde_json::json!({
            "@model": cab_name,
            "@mic": panel.microphone,
            "Level": panel.cab_level,
        })
    };
    for index in 0..4 {
        let model_name = &panel.fx_models[index][panel.fx_model[index]];
        let mut effect = catalog_model_defaults(&catalog, model_name)?;
        effect.insert("@model".into(), model_name.clone().into());
        effect.insert("@enabled".into(), panel.fx_enabled[index].into());
        effect.insert("@post".into(), true.into());
        effect.insert("@mix".into(), panel.fx_mix[index].into());
        effect.insert("@mixtype".into(), 0.into());
        effect.insert("@temposync".into(), false.into());
        let group_name = ["fx1", "fx2", "fx3", "reverb"][index];
        preset["data"]["tone"][group_name] = effect.into();
    }
    Ok(preset)
}

fn catalog_model_defaults(
    catalog: &serde_json::Value,
    model_name: &str,
) -> Result<serde_json::Map<String, serde_json::Value>, String> {
    let model = catalog["models"]
        .as_array()
        .and_then(|models| models.iter().find(|model| model["name"] == model_name))
        .ok_or_else(|| format!("model {model_name} is absent from the pinned catalog"))?;
    let mut values = serde_json::Map::new();
    for property in model["properties"]
        .as_array()
        .ok_or_else(|| format!("model {model_name} has no property catalog"))?
    {
        let name = property["name"]
            .as_str()
            .ok_or_else(|| format!("model {model_name} has an unnamed property"))?;
        let tag = property["value_tag"]
            .as_u64()
            .ok_or_else(|| format!("property {model_name}.{name} has no type"))?;
        let bits = property["raw_words"][7]
            .as_u64()
            .ok_or_else(|| format!("property {model_name}.{name} has no default"))?
            as u32;
        let value = match tag {
            1 => serde_json::Value::Bool(bits != 0),
            2 => bits.into(),
            3 => serde_json::Value::from(f64::from(f32::from_bits(bits))),
            _ => {
                return Err(format!(
                    "property {model_name}.{name} has unsupported type {tag}"
                ));
            }
        };
        values.insert(name.into(), value);
    }
    Ok(values)
}

fn friendly_error(error: &str) -> String {
    let guidance = if error.contains("state=3 error=6") {
        "The active USB agent rejected a command and is latched in its safe error state. Restart the TT once, then activate only the mode for the page you want to use."
    } else if error.contains("restart the TT") || error.contains("restart_required") {
        "The previous control agent retired safely. Restart the TT once before activating the other mode."
    } else if error.contains("No such device")
        || error.contains("not found")
        || error.contains("attached AMPLIFi")
    {
        "The TT is not available over USB. Check that it is powered on in normal mode and connected directly."
    } else {
        "The operation was rejected without making an unverified firmware or preset change."
    };
    format!("Could not complete that action\n\n{guidance}\n\nTechnical details\n{error}")
}

fn catalog_badge(ui: &mut egui::Ui, count: &str, label: &str, color: egui::Color32) {
    ui.allocate_ui(egui::vec2(150.0, 72.0), |ui| {
        egui::Frame::new()
            .fill(color.gamma_multiply(0.18))
            .stroke(egui::Stroke::new(1.0, color.gamma_multiply(0.8)))
            .corner_radius(8.0)
            .inner_margin(10)
            .show(ui, |ui| {
                ui.set_min_width(128.0);
                ui.vertical_centered(|ui| {
                    ui.colored_label(color, egui::RichText::new(count).size(24.0).strong());
                    ui.small(label);
                });
            });
    });
}

#[derive(Clone, Copy)]
enum WindowControl {
    Minimize,
    Maximize,
    Restore,
    Close,
}

fn titlebar_button(ui: &mut egui::Ui, control: WindowControl, tooltip: &str) -> egui::Response {
    let (rect, response) = ui.allocate_exact_size(egui::vec2(30.0, 26.0), egui::Sense::click());
    if response.hovered() {
        let fill = if matches!(control, WindowControl::Close) {
            egui::Color32::from_rgb(190, 55, 65)
        } else {
            ui.visuals().widgets.hovered.bg_fill
        };
        ui.painter().rect_filled(rect, 5.0, fill);
    }
    let center = rect.center();
    let stroke = egui::Stroke::new(1.5, ui.visuals().widgets.inactive.fg_stroke.color);
    match control {
        WindowControl::Minimize => {
            ui.painter().line_segment(
                [
                    center + egui::vec2(-5.0, 3.5),
                    center + egui::vec2(5.0, 3.5),
                ],
                stroke,
            );
        }
        WindowControl::Maximize => {
            ui.painter().rect_stroke(
                egui::Rect::from_center_size(center, egui::vec2(10.0, 9.0)),
                1.0,
                stroke,
                egui::StrokeKind::Inside,
            );
        }
        WindowControl::Restore => {
            let back =
                egui::Rect::from_min_size(center + egui::vec2(-3.0, -5.0), egui::vec2(8.0, 7.0));
            let front =
                egui::Rect::from_min_size(center + egui::vec2(-5.0, -2.0), egui::vec2(8.0, 7.0));
            ui.painter()
                .rect_stroke(back, 1.0, stroke, egui::StrokeKind::Inside);
            ui.painter()
                .rect_filled(front, 1.0, ui.visuals().panel_fill);
            ui.painter()
                .rect_stroke(front, 1.0, stroke, egui::StrokeKind::Inside);
        }
        WindowControl::Close => {
            ui.painter().line_segment(
                [
                    center + egui::vec2(-4.5, -4.5),
                    center + egui::vec2(4.5, 4.5),
                ],
                stroke,
            );
            ui.painter().line_segment(
                [
                    center + egui::vec2(-4.5, 4.5),
                    center + egui::vec2(4.5, -4.5),
                ],
                stroke,
            );
        }
    }
    response.on_hover_text(tooltip)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_named_hardware_slots_only() {
        let slots = parse_tone_slots(
            "usb_accessed=true agent=v16-readonly preset_count=100\n00\tMetal Rhythm\n99\tClean: No Amp\n",
        );
        assert_eq!(
            slots,
            vec![
                (0, "Metal Rhythm".to_owned()),
                (99, "Clean: No Amp".to_owned())
            ]
        );
    }

    #[test]
    fn catalog_exposes_full_amp_and_cab_choices() {
        let (amps, cabs) = designer_models();
        let effects = designer_effect_models();
        assert_eq!(amps.len(), 84);
        assert_eq!(cabs.len(), 26); // 25 physical cabinets plus No Cabinet.
        assert_eq!(
            effects.iter().map(Vec::len).collect::<Vec<_>>(),
            [74, 74, 74, 16]
        );
        assert!(amps.iter().any(|model| model == "ZenMaster"));
        assert!(cabs.iter().any(|model| model == "4x12BritV30Studio"));
    }
}
