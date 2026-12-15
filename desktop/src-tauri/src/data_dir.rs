//! Where Pisheyar keeps its library. The engine decides the default (the OS application-data folder `Oly`, kept on purpose, never the install
//! directory, migrating an old `Pardeh` folder once); the shell only forwards an explicit override.

use std::ffi::OsString;
use std::path::PathBuf;

use serde::Deserialize;
use tauri::{AppHandle, Manager};

/// Environment overrides, newest name first; the engine honours the same variables.
const ENV_OVERRIDES: [&str; 2] = ["OLY_DATA", "PARDEH_DATA"];
/// `desktop.json` in the app config folder, e.g. `{ "data_dir": "D:\\Pisheyar" }`.
const SETTINGS_FILE: &str = "desktop.json";

#[derive(Deserialize, Default)]
struct DesktopSettings {
    data_dir: Option<PathBuf>,
}

/// The user's explicit data folder: `OLY_DATA` / `PARDEH_DATA`, then `desktop.json`; `None` means "use the default".
pub fn override_dir(app: &AppHandle) -> Option<PathBuf> {
    ENV_OVERRIDES
        .iter()
        .filter_map(std::env::var_os)
        .find(|v: &OsString| !v.is_empty())
        .map(PathBuf::from)
        .or_else(|| from_settings(app))
}

fn from_settings(app: &AppHandle) -> Option<PathBuf> {
    let file = app.path().app_config_dir().ok()?.join(SETTINGS_FILE);
    let text = std::fs::read_to_string(file).ok()?;
    let settings: DesktopSettings = serde_json::from_str(&text).ok()?;
    settings.data_dir.filter(|d| d.is_absolute())
}
