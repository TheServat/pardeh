//! Tray icon with Open and Quit (and "Check for updates" when the updater is built in).

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::AppHandle;

use crate::app;

const OPEN_ID: &str = "open";
const QUIT_ID: &str = "quit";
#[cfg(feature = "updater")]
const UPDATE_ID: &str = "update";

pub fn create(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, OPEN_ID, "Open Oly", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, QUIT_ID, "Quit", true, None::<&str>)?;
    let separator = PredefinedMenuItem::separator(app)?;
    #[cfg(feature = "updater")]
    let update = MenuItem::with_id(app, UPDATE_ID, "Check for updates", true, None::<&str>)?;

    #[cfg(feature = "updater")]
    let menu = Menu::with_items(app, &[&open, &update, &separator, &quit])?;
    #[cfg(not(feature = "updater"))]
    let menu = Menu::with_items(app, &[&open, &separator, &quit])?;

    let mut tray = TrayIconBuilder::with_id("oly")
        .tooltip("Oly")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id().as_ref() {
            OPEN_ID => app::show_main(app),
            QUIT_ID => app::quit(app),
            #[cfg(feature = "updater")]
            UPDATE_ID => crate::updater::check(app.clone()),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                app::show_main(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    Ok(())
}
