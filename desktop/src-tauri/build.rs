/// Every app command is declared here so that access is granted per command (capabilities/*.json), never implicitly.
const COMMANDS: &[&str] = &[
    "backend_status",
    "retry_backend",
    "open_logs",
    "app_version",
    "update_state",
    "update_check",
    "update_download",
    "update_install",
    "tts_status",
    "tts_voices",
    "tts_speak",
    "tts_stop",
    "lan_firewall_check",
    "lan_firewall_fix",
    "open_network_settings",
];

fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(COMMANDS)),
    )
    .expect("failed to run the Tauri build script");
}
