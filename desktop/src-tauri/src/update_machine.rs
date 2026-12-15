//! The update state machine: pure, no I/O, so every transition is unit-tested.
//!
//! Rules it enforces:
//! * single flight: a check or download that is already running is never started twice (a second click, a second
//!   window and the periodic timer all end up on the same run);
//! * stale results are ignored: every run carries a generation number, and a result whose generation is no longer
//!   current (the run was replaced) changes nothing;
//! * installing is only possible from `Ready`, i.e. after a complete, signature-verified download.

use serde::Serialize;

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct UpdateInfo {
    pub version: String,
    pub notes: String,
    pub date: Option<String>,
}

/// Where a failure happened, so the UI can stay quiet for background checks and still offer "retry" for a download.
#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Stage {
    Check,
    Download,
    Install,
}

/// Why it failed, in terms the UI can explain without parsing messages.
#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum FailKind {
    Offline,
    Signature,
    Other,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Failure {
    pub stage: Stage,
    pub kind: FailKind,
    pub message: String,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "phase", rename_all = "snake_case")]
pub enum Phase {
    Idle,
    Checking,
    UpToDate,
    Available {
        info: UpdateInfo,
    },
    Downloading {
        info: UpdateInfo,
        received: u64,
        total: Option<u64>,
    },
    Ready {
        info: UpdateInfo,
    },
    Installing {
        info: UpdateInfo,
    },
    /// `info` is kept when the update is known, so a failed download or install can be retried.
    Failed {
        failure: Failure,
        info: Option<UpdateInfo>,
    },
}

/// What the UI reads. `seq` grows with every change: a reader keeps the highest one it has seen.
#[derive(Clone, Debug, Serialize)]
pub struct Snapshot {
    pub seq: u64,
    #[serde(flatten)]
    pub phase: Phase,
}

pub struct Machine {
    seq: u64,
    /// Identifies the current check or download; results of older runs are dropped.
    generation: u64,
    phase: Phase,
}

impl Default for Machine {
    fn default() -> Self {
        Self {
            seq: 0,
            generation: 0,
            phase: Phase::Idle,
        }
    }
}

impl Machine {
    pub fn snapshot(&self) -> Snapshot {
        Snapshot {
            seq: self.seq,
            phase: self.phase.clone(),
        }
    }

    fn set(&mut self, phase: Phase) {
        self.phase = phase;
        self.seq += 1;
    }

    fn known_info(&self) -> Option<&UpdateInfo> {
        match &self.phase {
            Phase::Available { info }
            | Phase::Downloading { info, .. }
            | Phase::Ready { info }
            | Phase::Installing { info } => Some(info),
            Phase::Failed { info, .. } => info.as_ref(),
            _ => None,
        }
    }

    /// Start a check. `None` means one is already running or the machine is busy with a download or install.
    pub fn begin_check(&mut self) -> Option<u64> {
        match self.phase {
            Phase::Checking
            | Phase::Downloading { .. }
            | Phase::Installing { .. }
            | Phase::Ready { .. } => None,
            _ => {
                self.generation += 1;
                self.set(Phase::Checking);
                Some(self.generation)
            }
        }
    }

    /// Apply the result of a check; returns false when it was stale.
    pub fn finish_check(
        &mut self,
        generation: u64,
        result: Result<Option<UpdateInfo>, Failure>,
    ) -> bool {
        if generation != self.generation || self.phase != Phase::Checking {
            return false;
        }
        self.set(match result {
            Ok(Some(info)) => Phase::Available { info },
            Ok(None) => Phase::UpToDate,
            Err(failure) => Phase::Failed {
                failure,
                info: None,
            },
        });
        true
    }

    /// Start the download of the known update (from `Available`, or retrying a failed download).
    pub fn begin_download(&mut self) -> Option<(u64, UpdateInfo)> {
        let retry = matches!(&self.phase, Phase::Failed { failure, info: Some(_) } if failure.stage == Stage::Download);
        if !retry && !matches!(self.phase, Phase::Available { .. }) {
            return None;
        }
        let info = self.known_info()?.clone();
        self.generation += 1;
        self.set(Phase::Downloading {
            info: info.clone(),
            received: 0,
            total: None,
        });
        Some((self.generation, info))
    }

    pub fn progress(&mut self, generation: u64, received: u64, total: Option<u64>) -> bool {
        match &self.phase {
            Phase::Downloading { info, .. } if generation == self.generation => {
                let info = info.clone();
                self.set(Phase::Downloading {
                    info,
                    received,
                    total,
                });
                true
            }
            _ => false,
        }
    }

    pub fn finish_download(&mut self, generation: u64, result: Result<(), Failure>) -> bool {
        let Phase::Downloading { info, .. } = &self.phase else {
            return false;
        };
        if generation != self.generation {
            return false;
        }
        let info = info.clone();
        self.set(match result {
            Ok(()) => Phase::Ready { info },
            Err(failure) => Phase::Failed {
                failure,
                info: Some(info),
            },
        });
        true
    }

    /// Start installing (from `Ready`, or retrying a failed install whose download is still held).
    pub fn begin_install(&mut self) -> Option<UpdateInfo> {
        let retry = matches!(&self.phase, Phase::Failed { failure, info: Some(_) } if failure.stage == Stage::Install);
        if !retry && !matches!(self.phase, Phase::Ready { .. }) {
            return None;
        }
        let info = self.known_info()?.clone();
        self.set(Phase::Installing { info: info.clone() });
        Some(info)
    }

    pub fn fail_install(&mut self, failure: Failure) {
        if let Phase::Installing { info } = &self.phase {
            let info = Some(info.clone());
            self.set(Phase::Failed { failure, info });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn info(version: &str) -> UpdateInfo {
        UpdateInfo {
            version: version.into(),
            notes: "notes".into(),
            date: None,
        }
    }

    fn failure(stage: Stage) -> Failure {
        Failure {
            stage,
            kind: FailKind::Other,
            message: "boom".into(),
        }
    }

    fn available() -> Machine {
        let mut m = Machine::default();
        let g = m.begin_check().unwrap();
        assert!(m.finish_check(g, Ok(Some(info("0.2.0")))));
        m
    }

    #[test]
    fn check_is_single_flight() {
        let mut m = Machine::default();
        assert!(m.begin_check().is_some());
        assert!(
            m.begin_check().is_none(),
            "a second check while one runs must not start"
        );
    }

    #[test]
    fn stale_check_result_is_ignored() {
        let mut m = Machine::default();
        let old = m.begin_check().unwrap();
        // The first run fails; a new check starts; the late result of the first run must not overwrite it.
        assert!(m.finish_check(old, Err(failure(Stage::Check))));
        let new = m.begin_check().unwrap();
        assert!(!m.finish_check(old, Ok(Some(info("9.9.9")))));
        assert_eq!(m.snapshot().phase, Phase::Checking);
        assert!(m.finish_check(new, Ok(None)));
        assert_eq!(m.snapshot().phase, Phase::UpToDate);
    }

    #[test]
    fn download_is_single_flight_and_needs_a_found_update() {
        let mut m = Machine::default();
        assert!(m.begin_download().is_none(), "nothing to download yet");
        let mut m = available();
        let (g, found) = m.begin_download().unwrap();
        assert_eq!(found.version, "0.2.0");
        assert!(
            m.begin_download().is_none(),
            "two windows or clicks never start two downloads"
        );
        assert!(m.begin_check().is_none(), "no check while downloading");
        assert!(m.progress(g, 10, Some(100)));
        assert!(m.finish_download(g, Ok(())));
        assert!(matches!(m.snapshot().phase, Phase::Ready { .. }));
    }

    #[test]
    fn failed_download_keeps_the_update_and_can_be_retried() {
        let mut m = available();
        let (g, _) = m.begin_download().unwrap();
        assert!(m.finish_download(g, Err(failure(Stage::Download))));
        assert!(matches!(
            m.snapshot().phase,
            Phase::Failed { info: Some(_), .. }
        ));
        let (g2, _) = m.begin_download().expect("retry after a failed download");
        assert_ne!(g, g2);
        // The first (dead) run reporting late changes nothing.
        assert!(!m.progress(g, 1, None));
        assert!(!m.finish_download(g, Err(failure(Stage::Download))));
        assert!(matches!(m.snapshot().phase, Phase::Downloading { .. }));
    }

    #[test]
    fn failed_check_does_not_allow_a_download() {
        let mut m = Machine::default();
        let g = m.begin_check().unwrap();
        m.finish_check(g, Err(failure(Stage::Check)));
        assert!(m.begin_download().is_none());
        assert!(
            m.begin_check().is_some(),
            "a failed check can simply be run again"
        );
    }

    #[test]
    fn install_only_after_a_complete_download() {
        let mut m = available();
        assert!(m.begin_install().is_none(), "not downloaded yet");
        let (g, _) = m.begin_download().unwrap();
        assert!(m.begin_install().is_none(), "still downloading");
        m.finish_download(g, Ok(()));
        assert!(m.begin_install().is_some());
        assert!(m.begin_install().is_none(), "a double click installs once");
    }

    #[test]
    fn failed_install_can_be_retried() {
        let mut m = available();
        let (g, _) = m.begin_download().unwrap();
        m.finish_download(g, Ok(()));
        m.begin_install().unwrap();
        m.fail_install(failure(Stage::Install));
        assert!(m.begin_install().is_some());
    }

    #[test]
    fn sequence_number_grows_on_every_change() {
        let mut m = Machine::default();
        let a = m.snapshot().seq;
        let g = m.begin_check().unwrap();
        let b = m.snapshot().seq;
        m.finish_check(g, Ok(None));
        assert!(a < b && b < m.snapshot().seq);
    }

    #[test]
    fn snapshot_serialises_flat_with_a_phase_tag() {
        let m = available();
        let v = serde_json::to_value(m.snapshot()).unwrap();
        assert_eq!(v["phase"], "available");
        assert_eq!(v["info"]["version"], "0.2.0");
        assert!(v["seq"].is_u64());
    }
}
