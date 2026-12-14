//! Manual "Check for updates" (tray). Built only with the `updater` feature, i.e. when the release was signed.

use tauri::AppHandle;
use tauri_plugin_updater::UpdaterExt;

use crate::app;

pub fn check(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        if let Err(err) = download_and_install(&app).await {
            eprintln!("update check failed: {err}");
        }
    });
}

async fn download_and_install(app: &AppHandle) -> tauri_plugin_updater::Result<()> {
    let Some(update) = app.updater()?.check().await? else {
        return Ok(());
    };
    let bytes = update.download(|_, _| {}, || {}).await?;
    // The engine's files must not be in use while the installer replaces them.
    app::stop_backend(app);
    update.install(bytes)?;
    app.restart()
}
