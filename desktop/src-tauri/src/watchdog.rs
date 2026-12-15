//! Restart and health policy of the engine watchdog, as pure functions (no clock, no I/O) so every decision is unit tested.
//! `app.rs` owns the threads and the engine; this module only answers "restart now?" and "is the engine hung?".

use std::time::{Duration, Instant};

/// At most this many automatic restarts inside `WINDOW`; one more exit inside it shows the error screen.
pub const MAX_RESTARTS: usize = 3;
pub const WINDOW: Duration = Duration::from_secs(10 * 60);
/// Pause before restart number 1, 2, 3 (a crash loop must not spin, an isolated kill should recover fast).
const BACKOFF: [Duration; MAX_RESTARTS] = [
    Duration::from_secs(1),
    Duration::from_secs(3),
    Duration::from_secs(8),
];

/// How often the supervisor checks the process, and how often it asks the engine itself.
pub const POLL: Duration = Duration::from_millis(500);
pub const PROBE_EVERY: Duration = Duration::from_secs(15);
/// An engine that is alive but has answered nothing for this long is treated as hung. Generous on purpose: heavy jobs
/// (transcription, ffmpeg) can starve the engine's loop for a while, and killing a busy engine loses work.
pub const HUNG_AFTER: Duration = Duration::from_secs(5 * 60);
/// A supervisor loop that slept this much longer than planned means the computer was suspended (or the thread starved).
pub const SUSPEND_GAP: Duration = Duration::from_secs(30);

#[derive(Debug, PartialEq, Eq)]
pub enum Decision {
    /// Start the engine again after this pause.
    Restart(Duration),
    /// The budget is used up: show the start-up screen in the failed state.
    GiveUp,
}

/// Restarts made so far, kept by the supervisor.
#[derive(Default)]
pub struct RestartLog {
    at: Vec<Instant>,
}

impl RestartLog {
    /// Decide what to do about an engine failure seen at `now`, and count it when a restart is granted.
    pub fn on_failure(&mut self, now: Instant) -> Decision {
        self.at
            .retain(|t| now.saturating_duration_since(*t) < WINDOW);
        match BACKOFF.get(self.at.len()) {
            Some(delay) => {
                self.at.push(now);
                Decision::Restart(*delay)
            }
            None => Decision::GiveUp,
        }
    }
}

/// The engine process is alive; has it answered recently enough? `last_ok` is the last successful probe (or the start).
pub fn is_hung(last_ok: Instant, now: Instant) -> bool {
    now.saturating_duration_since(last_ok) >= HUNG_AFTER
}

/// True when the loop was away much longer than its sleep: after a suspend the engine's answers are late through no fault
/// of its own, so the caller resets its "last answer" clock instead of judging the engine.
pub fn was_suspended(planned: Duration, actual: Duration) -> bool {
    actual > planned + SUSPEND_GAP
}

/// Web view reloads after a renderer failure: at most `RELOADS` per `RELOAD_WINDOW`, so a page that crashes the
/// renderer every time cannot make a reload loop. Only the Windows web view guard uses it (WebView2 failure events).
#[cfg(any(windows, test))]
const RELOADS: usize = 5;
#[cfg(any(windows, test))]
const RELOAD_WINDOW: Duration = Duration::from_secs(60);

#[cfg(any(windows, test))]
#[derive(Default)]
pub struct ReloadLimiter {
    at: Vec<Instant>,
}

#[cfg(any(windows, test))]
impl ReloadLimiter {
    pub fn allow(&mut self, now: Instant) -> bool {
        self.at
            .retain(|t| now.saturating_duration_since(*t) < RELOAD_WINDOW);
        if self.at.len() >= RELOADS {
            return false;
        }
        self.at.push(now);
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn t(secs: u64, base: Instant) -> Instant {
        base + Duration::from_secs(secs)
    }

    #[test]
    fn three_restarts_with_growing_pauses_then_give_up() {
        let base = Instant::now();
        let mut log = RestartLog::default();
        assert_eq!(
            log.on_failure(t(0, base)),
            Decision::Restart(Duration::from_secs(1))
        );
        assert_eq!(
            log.on_failure(t(10, base)),
            Decision::Restart(Duration::from_secs(3))
        );
        assert_eq!(
            log.on_failure(t(20, base)),
            Decision::Restart(Duration::from_secs(8))
        );
        assert_eq!(log.on_failure(t(30, base)), Decision::GiveUp);
        assert_eq!(log.on_failure(t(31, base)), Decision::GiveUp); // a give-up does not consume anything
    }

    #[test]
    fn old_restarts_leave_the_window() {
        let base = Instant::now();
        let mut log = RestartLog::default();
        for s in [0, 1, 2] {
            log.on_failure(t(s, base));
        }
        assert_eq!(log.on_failure(t(100, base)), Decision::GiveUp);
        // ten minutes after the first three, the budget is whole again
        assert_eq!(
            log.on_failure(t(WINDOW.as_secs() + 3, base)),
            Decision::Restart(Duration::from_secs(1))
        );
    }

    #[test]
    fn a_stable_engine_is_never_judged_hung() {
        let base = Instant::now();
        assert!(!is_hung(base, t(HUNG_AFTER.as_secs() - 1, base)));
        assert!(is_hung(base, t(HUNG_AFTER.as_secs(), base)));
        assert!(!is_hung(t(10, base), base)); // clock went "backwards": no panic, no verdict
    }

    #[test]
    fn a_long_loop_gap_means_suspend() {
        assert!(!was_suspended(POLL, POLL + Duration::from_secs(5)));
        assert!(was_suspended(POLL, Duration::from_secs(120)));
    }

    #[test]
    fn reloads_are_rate_limited() {
        let base = Instant::now();
        let mut limiter = ReloadLimiter::default();
        assert!((0..RELOADS as u64).all(|i| limiter.allow(t(i, base))));
        assert!(!limiter.allow(t(10, base)));
        assert!(limiter.allow(t(RELOAD_WINDOW.as_secs() + 1, base)));
    }
}
