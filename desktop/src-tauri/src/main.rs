// Hide the console window in release builds on Windows.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod backend;
mod data_dir;
mod job;
mod tray;
#[cfg(feature = "updater")]
mod updater;

fn main() {
    app::run();
}
