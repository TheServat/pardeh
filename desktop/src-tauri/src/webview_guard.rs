//! Windows only: reload the page when the WebView2 renderer process fails (crash, GPU or driver reset after the computer
//! was locked or resumed). Without this the window stays a flat blank page: the engine is fine, the page process is gone.
//! WebView2 raises `ProcessFailed` on the UI thread; for a renderer exit it expects the host to reload.

use std::sync::{Arc, Mutex, PoisonError};
use std::time::Instant;

use tauri::WebviewWindow;
use webview2_com::Microsoft::Web::WebView2::Win32::{
    COREWEBVIEW2_PROCESS_FAILED_KIND, COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED,
    COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED,
};
use webview2_com::ProcessFailedEventHandler;

use crate::dlog;
use crate::watchdog::ReloadLimiter;

/// What the host does about a failed WebView2 process.
#[derive(Debug, PartialEq, Eq)]
enum Reaction {
    Reload,
    /// WebView2 recovers by itself (GPU) or the page is only slow (unresponsive): record it, do nothing.
    LogOnly,
}

fn react(kind: COREWEBVIEW2_PROCESS_FAILED_KIND) -> Reaction {
    // A new renderer is only started by a navigation, so the exit needs a reload. A browser-process exit kills the whole
    // web view; the reload is attempted too, and the failure is logged.
    if kind == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED
        || kind == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED
    {
        Reaction::Reload
    } else {
        Reaction::LogOnly
    }
}

/// Subscribe to `ProcessFailed` of the window's web view. Call once, after the window exists.
pub fn install(window: &WebviewWindow) {
    let limiter = Arc::new(Mutex::new(ReloadLimiter::default()));
    let result = window.with_webview(move |platform| {
        // SAFETY: runs on the UI thread that owns the controller; the handler is released by WebView2 when the view goes away.
        unsafe {
            let core = match platform.controller().CoreWebView2() {
                Ok(core) => core,
                Err(err) => return dlog!("webview guard: no CoreWebView2 ({err})"),
            };
            let handler = ProcessFailedEventHandler::create(Box::new(move |sender, args| {
                let Some(args) = args else { return Ok(()) };
                let mut kind = COREWEBVIEW2_PROCESS_FAILED_KIND::default();
                let _ = args.ProcessFailedKind(&mut kind);
                let action = react(kind);
                dlog!("webview process failed (kind {}): {action:?}", kind.0);
                if action == Reaction::Reload {
                    let allowed = limiter
                        .lock()
                        .unwrap_or_else(PoisonError::into_inner)
                        .allow(Instant::now());
                    match (allowed, sender) {
                        (true, Some(view)) => {
                            if let Err(err) = view.Reload() {
                                dlog!("webview reload failed: {err}");
                            }
                        }
                        (false, _) => {
                            dlog!("webview reload skipped: too many failures in a minute")
                        }
                        _ => {}
                    }
                }
                Ok(())
            }));
            let mut token = 0i64;
            if let Err(err) = core.add_ProcessFailed(&handler, &mut token) {
                dlog!("webview guard: subscribing failed ({err})");
            }
        }
    });
    if let Err(err) = result {
        dlog!("webview guard unavailable: {err}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        COREWEBVIEW2_PROCESS_FAILED_KIND_GPU_PROCESS_EXITED,
        COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_UNRESPONSIVE,
    };

    #[test]
    fn only_process_exits_are_reloaded() {
        assert_eq!(
            react(COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED),
            Reaction::Reload
        );
        assert_eq!(
            react(COREWEBVIEW2_PROCESS_FAILED_KIND_GPU_PROCESS_EXITED),
            Reaction::LogOnly
        );
        assert_eq!(
            react(COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_UNRESPONSIVE),
            Reaction::LogOnly
        );
    }
}
