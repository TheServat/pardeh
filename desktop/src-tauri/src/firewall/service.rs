//! Single-flight fix and stale-result protection around a `FirewallBackend`.

use super::{analyze, FirewallBackend, FixError, FixPlan, Report, Target};
use serde::Serialize;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

pub struct FirewallService {
    backend: Box<dyn FirewallBackend>,
    /// Bumped by every check and every fix; a check whose ticket is no longer the latest is stale.
    ticket: AtomicU64,
    fixing: AtomicBool,
}

#[derive(Debug, Serialize, PartialEq, Eq)]
#[serde(tag = "result", rename_all = "snake_case")]
pub enum CheckOutcome {
    Report {
        report: Report,
    },
    /// A newer check or a fix started meanwhile: the caller keeps what it has and waits for the newer answer.
    Stale,
}

#[derive(Debug, Serialize, PartialEq, Eq)]
#[serde(tag = "result", rename_all = "snake_case")]
pub enum FixOutcome {
    /// The fix ran; `report` is the re-check afterwards.
    Applied {
        report: Report,
    },
    /// The user declined the administrator prompt; `report` is the unchanged state.
    Declined {
        report: Report,
    },
    Failed {
        message: String,
        report: Report,
    },
    /// Another fix is already running.
    Busy,
    Unsupported,
}

/// Clears the in-flight flag on every exit path, including a panic in the backend.
struct FlightGuard<'a>(&'a AtomicBool);
impl Drop for FlightGuard<'_> {
    fn drop(&mut self) {
        self.0.store(false, Ordering::SeqCst);
    }
}

impl FirewallService {
    pub fn new(backend: Box<dyn FirewallBackend>) -> Self {
        Self {
            backend,
            ticket: AtomicU64::new(0),
            fixing: AtomicBool::new(false),
        }
    }

    pub fn check(&self, target: &Target) -> CheckOutcome {
        let mine = self.ticket.fetch_add(1, Ordering::SeqCst) + 1;
        let report = self.report(target);
        if self.ticket.load(Ordering::SeqCst) == mine {
            CheckOutcome::Report { report }
        } else {
            CheckOutcome::Stale
        }
    }

    fn report(&self, target: &Target) -> Report {
        match self.backend.probe(target) {
            Ok(probe) => analyze(&probe, target),
            Err(error) => Report::unknown(target, error),
        }
    }

    pub fn fix(&self, plan: &FixPlan) -> FixOutcome {
        if self
            .fixing
            .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .is_err()
        {
            return FixOutcome::Busy;
        }
        let _flight = FlightGuard(&self.fixing);
        self.ticket.fetch_add(1, Ordering::SeqCst); // checks that started before the fix describe the old state
        let result = self.backend.apply(plan);
        self.ticket.fetch_add(1, Ordering::SeqCst);
        let target = Target {
            program: plan.program.clone(),
            port: plan.port,
        };
        let report = self.report(&target); // always re-read: the outcome is what the firewall says now
        match result {
            Ok(()) => FixOutcome::Applied { report },
            Err(FixError::Declined) => FixOutcome::Declined { report },
            Err(FixError::Failed(message)) => FixOutcome::Failed { message, report },
            Err(FixError::Unsupported) => FixOutcome::Unsupported,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::firewall::{Issue, Probe, Snapshot, Status, PROFILE_PRIVATE};
    use std::path::PathBuf;
    use std::sync::atomic::AtomicUsize;
    use std::sync::{mpsc, Arc, Mutex};

    /// A firewall whose state changes when the fix runs; `gate` lets a test hold a probe or a fix open.
    struct Fake {
        allowed: AtomicBool,
        applies: AtomicUsize,
        fix_result: Mutex<Option<FixError>>,
        gate: Mutex<Option<mpsc::Receiver<()>>>,
        entered: Mutex<Option<mpsc::Sender<()>>>,
        probe_error: bool,
    }

    impl Fake {
        fn new() -> Self {
            Self {
                allowed: AtomicBool::new(false),
                applies: AtomicUsize::new(0),
                fix_result: Mutex::new(None),
                gate: Mutex::new(None),
                entered: Mutex::new(None),
                probe_error: false,
            }
        }
    }

    impl FirewallBackend for Arc<Fake> {
        fn probe(&self, _: &Target) -> Result<Probe, String> {
            if self.probe_error {
                return Err("com failed".into());
            }
            let allowed = self.allowed.load(Ordering::SeqCst); // the state at probe time, like a real read
            let entered = self.entered.lock().unwrap().take();
            if let Some(tx) = entered {
                tx.send(()).unwrap();
                let gate = self.gate.lock().unwrap().take(); // guard dropped before waiting
                if let Some(rx) = gate {
                    rx.recv().unwrap(); // held open by the test
                }
            }
            let rules = if allowed {
                vec![crate::firewall::tests::rule(
                    "Pisheyar",
                    true,
                    None,
                    "*",
                    PROFILE_PRIVATE,
                )]
            } else {
                vec![]
            };
            Ok(Probe::Windows(Snapshot {
                firewall_on: true,
                default_inbound_allow: false,
                active_profiles: PROFILE_PRIVATE,
                rules,
            }))
        }
        fn apply(&self, _: &FixPlan) -> Result<(), FixError> {
            self.applies.fetch_add(1, Ordering::SeqCst);
            let entered = self.entered.lock().unwrap().take();
            if let Some(tx) = entered {
                tx.send(()).unwrap();
                let gate = self.gate.lock().unwrap().take(); // guard dropped before waiting
                if let Some(rx) = gate {
                    rx.recv().unwrap();
                }
            }
            match self.fix_result.lock().unwrap().take() {
                Some(e) => Err(e),
                None => {
                    self.allowed.store(true, Ordering::SeqCst);
                    Ok(())
                }
            }
        }
    }

    fn target() -> Target {
        Target {
            program: PathBuf::from("pardeh-backend.exe"),
            port: 47865,
        }
    }
    fn plan() -> FixPlan {
        FixPlan {
            program: PathBuf::from("pardeh-backend.exe"),
            port: 47865,
            allow_public: false,
        }
    }

    #[test]
    fn a_fix_rechecks_and_reports_the_new_state() {
        let svc = FirewallService::new(Box::new(Arc::new(Fake::new())));
        assert!(
            matches!(svc.check(&target()), CheckOutcome::Report { report } if report.issues == vec![Issue::NoAllowRule])
        );
        match svc.fix(&plan()) {
            FixOutcome::Applied { report } => assert_eq!(report.status, Status::Ok),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn declining_the_prompt_keeps_the_blocked_state_and_says_so() {
        let fake = Arc::new(Fake::new());
        *fake.fix_result.lock().unwrap() = Some(FixError::Declined);
        let svc = FirewallService::new(Box::new(fake));
        assert!(
            matches!(svc.fix(&plan()), FixOutcome::Declined { report } if report.status == Status::Blocked)
        );
        let fake = Arc::new(Fake::new());
        *fake.fix_result.lock().unwrap() = Some(FixError::Failed("0x5".into()));
        assert!(
            matches!(FirewallService::new(Box::new(fake)).fix(&plan()), FixOutcome::Failed { message, .. } if message == "0x5")
        );
    }

    #[test]
    fn a_probe_error_is_an_unknown_report_not_a_panic() {
        let mut fake = Fake::new();
        fake.probe_error = true;
        let svc = FirewallService::new(Box::new(Arc::new(fake)));
        assert!(
            matches!(svc.check(&target()), CheckOutcome::Report { report } if report.status == Status::Unknown && report.error.is_some())
        );
    }

    #[test]
    fn only_one_fix_runs_at_a_time_and_the_flag_is_released_afterwards() {
        let fake = Arc::new(Fake::new());
        let (enter_tx, enter_rx) = mpsc::channel();
        let (go_tx, go_rx) = mpsc::channel();
        *fake.entered.lock().unwrap() = Some(enter_tx);
        *fake.gate.lock().unwrap() = Some(go_rx);
        let svc = Arc::new(FirewallService::new(Box::new(Arc::clone(&fake))));
        let first = {
            let svc = Arc::clone(&svc);
            std::thread::spawn(move || svc.fix(&plan()))
        };
        enter_rx.recv().unwrap(); // the first fix is inside the backend
        assert_eq!(svc.fix(&plan()), FixOutcome::Busy);
        go_tx.send(()).unwrap();
        assert!(matches!(first.join().unwrap(), FixOutcome::Applied { .. }));
        assert_eq!(fake.applies.load(Ordering::SeqCst), 1);
        assert!(matches!(svc.fix(&plan()), FixOutcome::Applied { .. })); // not stuck busy
    }

    #[test]
    fn a_slow_old_check_is_dropped_when_a_newer_one_finished() {
        let fake = Arc::new(Fake::new());
        let (enter_tx, enter_rx) = mpsc::channel();
        let (go_tx, go_rx) = mpsc::channel();
        *fake.entered.lock().unwrap() = Some(enter_tx);
        *fake.gate.lock().unwrap() = Some(go_rx);
        let svc = Arc::new(FirewallService::new(Box::new(Arc::clone(&fake))));
        let slow = {
            let svc = Arc::clone(&svc);
            std::thread::spawn(move || svc.check(&target()))
        };
        enter_rx.recv().unwrap(); // the old check is reading
        assert!(matches!(svc.check(&target()), CheckOutcome::Report { .. })); // a newer check completes first
        go_tx.send(()).unwrap();
        assert_eq!(slow.join().unwrap(), CheckOutcome::Stale);
    }

    #[test]
    fn a_check_that_overlaps_a_fix_is_stale() {
        let fake = Arc::new(Fake::new());
        let (enter_tx, enter_rx) = mpsc::channel();
        let (go_tx, go_rx) = mpsc::channel();
        *fake.entered.lock().unwrap() = Some(enter_tx);
        *fake.gate.lock().unwrap() = Some(go_rx);
        let svc = Arc::new(FirewallService::new(Box::new(Arc::clone(&fake))));
        let slow = {
            let svc = Arc::clone(&svc);
            std::thread::spawn(move || svc.check(&target()))
        };
        enter_rx.recv().unwrap();
        assert!(matches!(svc.fix(&plan()), FixOutcome::Applied { .. }));
        go_tx.send(()).unwrap();
        assert_eq!(slow.join().unwrap(), CheckOutcome::Stale);
    }
}
