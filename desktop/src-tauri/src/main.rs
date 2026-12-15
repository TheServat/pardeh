// Hide the console window in release builds on Windows.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod applog;
mod backend;
mod data_dir;
mod firewall;
mod job;
mod speech;
mod tray;
mod update_machine;
mod updater;
mod watchdog;
#[cfg(windows)]
mod webview_guard;

fn main() {
    // The elevated copy started by the "allow Pisheyar on my network" button: change the firewall, show no window, exit.
    if let Some(code) = firewall::run_fix_mode_if_requested() {
        std::process::exit(code);
    }
    app::run();
}
