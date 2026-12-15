//! Tauri commands of the "local network" status in Settings. Every command answers only the page of the engine this app started.

use super::{CheckOutcome, FirewallService, FixOutcome, FixPlan, Target};
use crate::app;
use std::sync::Arc;
use tauri::{AppHandle, Manager, Webview};

/// Ports below this are never the engine's LAN port (settings allow 1024 and up); rejecting them keeps a hostile page from
/// asking for a rule on a well-known port.
const MIN_PORT: u16 = 1024;

fn target(app: &AppHandle, port: u16) -> Result<Target, String> {
    if port < MIN_PORT {
        return Err("invalid_port".into());
    }
    let program = app::backend_exe(app).ok_or("engine_not_found")?;
    Ok(Target { program, port })
}

fn service(app: &AppHandle) -> Arc<FirewallService> {
    Arc::clone(app.state::<Arc<FirewallService>>().inner())
}

#[tauri::command]
pub async fn lan_firewall_check(
    app: AppHandle,
    webview: Webview,
    port: u16,
) -> Result<CheckOutcome, String> {
    app::require_engine_page(&app, &webview)?;
    let target = target(&app, port)?;
    let svc = service(&app);
    tauri::async_runtime::spawn_blocking(move || svc.check(&target))
        .await
        .map_err(|e| e.to_string())
}

/// Allow the engine on the local network (one administrator prompt). `allow_public` is the user's explicit second choice.
#[tauri::command]
pub async fn lan_firewall_fix(
    app: AppHandle,
    webview: Webview,
    port: u16,
    allow_public: bool,
) -> Result<FixOutcome, String> {
    app::require_engine_page(&app, &webview)?;
    let Target { program, port } = target(&app, port)?;
    let svc = service(&app);
    let plan = FixPlan {
        program,
        port,
        allow_public,
    };
    tauri::async_runtime::spawn_blocking(move || svc.fix(&plan))
        .await
        .map_err(|e| e.to_string())
}

/// Open the operating system's network settings, where a Public network can be switched to Private.
#[tauri::command]
pub fn open_network_settings(app: AppHandle, webview: Webview) -> Result<(), String> {
    app::require_engine_page(&app, &webview)?;
    let mut command = if cfg!(windows) {
        let mut c = std::process::Command::new("explorer");
        c.arg("ms-settings:network-status");
        c
    } else if cfg!(target_os = "macos") {
        let mut c = std::process::Command::new("open");
        c.arg("x-apple.systempreferences:com.apple.Network-Settings.extension");
        c
    } else {
        return Err("unsupported".into());
    };
    command.spawn().map(|_| ()).map_err(|e| e.to_string())
}
