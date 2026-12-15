//! Is the local-network port of the Pisheyar engine reachable from a phone, and can we make it so?
//!
//! The decision logic here is plain data in, plain data out, so it is tested without a real firewall. A platform backend
//! (`windows.rs`: the Windows Firewall COM API; `other.rs`: macOS and Linux, best effort) only reads facts or applies a plan.
//!
//! Concurrency: one fix runs at a time (single flight), and a check result that was overtaken by a newer check or by a fix is
//! dropped (`CheckOutcome::Stale`) so a slow, old answer never overwrites a newer one in the UI.

// Part of the fix path is Windows-only; the rest stays compiled (and tested) everywhere.
#![cfg_attr(not(windows), allow(dead_code))]

#[cfg(not(windows))]
mod other;
mod plan;
mod service;
#[cfg(windows)]
mod windows;

pub mod commands;

use serde::Serialize;
use std::path::PathBuf;

pub use plan::FixPlan;
pub use service::{CheckOutcome, FirewallService, FixOutcome};

/// Windows profile bit flags (`NET_FW_PROFILE_TYPE2`).
pub const PROFILE_DOMAIN: i32 = 1;
pub const PROFILE_PRIVATE: i32 = 2;
pub const PROFILE_PUBLIC: i32 = 4;

/// What to check: the engine program and the TCP port a phone connects to.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Target {
    pub program: PathBuf,
    pub port: u16,
}

/// One firewall rule, reduced to what the decision needs.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RuleFacts {
    /// Position in the enumeration (used to disable one specific rule).
    pub ordinal: usize,
    pub name: String,
    pub enabled: bool,
    pub inbound: bool,
    pub allow: bool,
    /// `None` = any program.
    pub program: Option<String>,
    /// TCP or "any protocol".
    pub tcp: bool,
    /// Local ports as the firewall reports them: `*`, `8765`, `9000-9100`, comma separated.
    pub local_ports: String,
    pub profiles: i32,
}

/// Everything read from the Windows Firewall.
#[derive(Clone, Debug)]
pub struct Snapshot {
    /// The firewall is on for at least one active profile.
    pub firewall_on: bool,
    /// The default inbound action of an active profile is "allow".
    pub default_inbound_allow: bool,
    /// Bit flags of the profiles of the networks the computer is connected to.
    pub active_profiles: i32,
    pub rules: Vec<RuleFacts>,
}

/// What a backend could learn.
#[derive(Clone, Debug)]
pub enum Probe {
    Windows(Snapshot),
    #[cfg_attr(windows, allow(dead_code))]
    /// macOS / Linux: a firewall seems to be active but its rules cannot be read cheaply.
    OtherFirewall {
        enabled: bool,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Issue {
    /// The connected network is classed Public: inbound connections are blocked by design.
    PublicNetwork,
    /// An enabled block rule for the Pisheyar engine exists (what clicking Cancel on the Windows prompt creates).
    BlockRule,
    /// A block rule for this port that is not Pisheyar's own: it cannot be removed automatically.
    ForeignBlock,
    /// The firewall is on and no enabled inbound allow rule covers the engine or the port.
    NoAllowRule,
    /// macOS or Linux: a firewall is active; the user may need to allow the connection by hand.
    ManualFirewall,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Status {
    Ok,
    /// Something likely blocks phones; see `issues`.
    Blocked,
    /// macOS or Linux: a firewall is active and we cannot read its rules; the UI shows what to do by hand.
    Guidance,
    /// The check itself failed (the reason is in `Report::error`).
    Unknown,
}

#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct Report {
    pub status: Status,
    pub issues: Vec<Issue>,
    pub platform: &'static str,
    /// One click can repair it (Windows only).
    pub can_fix: bool,
    pub port: u16,
    pub error: Option<String>,
}

impl Report {
    pub fn unknown(target: &Target, error: String) -> Self {
        Self {
            status: Status::Unknown,
            issues: vec![],
            platform: platform(),
            can_fix: false,
            port: target.port,
            error: Some(error),
        }
    }
}

pub fn platform() -> &'static str {
    if cfg!(windows) {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "linux"
    }
}

/// Backend seam: read the facts, apply a fix. Implemented per platform and by a fake in the tests.
pub trait FirewallBackend: Send + Sync {
    fn probe(&self, target: &Target) -> Result<Probe, String>;
    /// Run the fix (elevated on Windows).
    fn apply(&self, plan: &FixPlan) -> Result<(), FixError>;
}

#[derive(Debug, PartialEq, Eq)]
pub enum FixError {
    /// The user declined the administrator prompt.
    Declined,
    Failed(String),
    #[cfg_attr(windows, allow(dead_code))] // only the non-Windows backend reports it
    Unsupported,
}

/// `Some(exit code)` when this process is the elevated copy of the firewall fix; `None` for a normal start.
pub fn run_fix_mode_if_requested() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) != Some(plan::FIX_FLAG) {
        return None;
    }
    #[cfg(windows)]
    return Some(windows::run_fix_mode(&args));
    #[cfg(not(windows))]
    return Some(2);
}

/// The default backend of this platform.
pub fn system_backend() -> Box<dyn FirewallBackend> {
    #[cfg(windows)]
    return Box::new(windows::WindowsFirewall);
    #[cfg(not(windows))]
    return Box::new(other::OtherFirewall);
}

/// Windows paths compare case-insensitively and accept both separators.
pub fn same_program(a: &str, b: &str) -> bool {
    let norm = |s: &str| s.trim().replace('/', "\\").to_ascii_lowercase();
    norm(a) == norm(b)
}

/// Does the firewall's port list ("*", "80, 8000-8100") include `port`? Names such as "RPC" cover no plain port.
pub fn ports_include(spec: &str, port: u16) -> bool {
    let spec = spec.trim();
    if spec.is_empty() || spec == "*" {
        return true;
    }
    spec.split(',').map(str::trim).any(|part| match part.split_once('-') {
        Some((lo, hi)) => matches!((lo.trim().parse::<u16>(), hi.trim().parse::<u16>()), (Ok(lo), Ok(hi)) if lo <= port && port <= hi),
        None => part.parse::<u16>().is_ok_and(|p| p == port),
    })
}

/// An enabled inbound TCP rule that applies to this program and port on one of the active profiles.
fn rule_applies(rule: &RuleFacts, target: &Target, active: i32) -> bool {
    rule.enabled
        && rule.inbound
        && rule.tcp
        && rule.profiles & active != 0
        && match rule.program.as_deref() {
            None => true,
            Some(p) => same_program(p, &target.program.to_string_lossy()),
        }
        && ports_include(&rule.local_ports, target.port)
}

/// The decision. Block rules win over allow rules in Windows Firewall, so they are looked at first.
pub fn analyze(probe: &Probe, target: &Target) -> Report {
    let mut report = Report {
        status: Status::Ok,
        issues: vec![],
        platform: platform(),
        can_fix: false,
        port: target.port,
        error: None,
    };
    match probe {
        Probe::OtherFirewall { enabled } => {
            if *enabled {
                report.issues.push(Issue::ManualFirewall);
            }
        }
        Probe::Windows(snap) if !snap.firewall_on => {}
        Probe::Windows(snap) => {
            let program = target.program.to_string_lossy();
            let applying: Vec<&RuleFacts> = snap
                .rules
                .iter()
                .filter(|r| rule_applies(r, target, snap.active_profiles))
                .collect();
            let own_block = |r: &&&RuleFacts| {
                !r.allow
                    && r.program
                        .as_deref()
                        .is_some_and(|p| same_program(p, &program))
            };
            if applying.iter().any(|r| own_block(&r)) {
                report.issues.push(Issue::BlockRule);
            }
            if applying.iter().any(|r| !r.allow && r.program.is_none()) {
                report.issues.push(Issue::ForeignBlock);
            }
            let public_only = snap.active_profiles & PROFILE_PUBLIC != 0
                && snap.active_profiles & (PROFILE_PRIVATE | PROFILE_DOMAIN) == 0;
            if public_only {
                report.issues.push(Issue::PublicNetwork);
            }
            if !snap.default_inbound_allow && !applying.iter().any(|r| r.allow) {
                report.issues.push(Issue::NoAllowRule);
            }
            // A rule of another program is not ours to remove, so on its own it is not fixable here.
            report.can_fix =
                cfg!(windows) && report.issues.iter().any(|i| *i != Issue::ForeignBlock);
        }
    }
    if report.issues == [Issue::ManualFirewall] {
        report.status = Status::Guidance;
    } else if !report.issues.is_empty() {
        report.status = Status::Blocked;
    }
    report
}

#[cfg(test)]
mod tests {
    use super::*;

    pub(crate) const EXE: &str =
        r"C:\Users\me\AppData\Local\Pisheyar\pardeh-backend\pardeh-backend.exe";

    pub(crate) fn target() -> Target {
        Target {
            program: PathBuf::from(EXE),
            port: 47865,
        }
    }

    pub(crate) fn rule(
        name: &str,
        allow: bool,
        program: Option<&str>,
        ports: &str,
        profiles: i32,
    ) -> RuleFacts {
        RuleFacts {
            ordinal: 0,
            name: name.into(),
            enabled: true,
            inbound: true,
            allow,
            program: program.map(str::to_owned),
            tcp: true,
            local_ports: ports.into(),
            profiles,
        }
    }

    fn snap(active: i32, rules: Vec<RuleFacts>) -> Probe {
        Probe::Windows(Snapshot {
            firewall_on: true,
            default_inbound_allow: false,
            active_profiles: active,
            rules,
        })
    }

    #[test]
    fn port_lists_are_read_like_the_firewall_writes_them() {
        assert!(ports_include("*", 1) && ports_include("", 1));
        assert!(ports_include("80, 47865", 47865) && !ports_include("80, 47866", 47865));
        assert!(ports_include("47000-48000", 47865) && !ports_include("1-1000", 47865));
        assert!(!ports_include("RPC", 47865) && !ports_include("RPC-EPMap, 135", 47865));
    }

    #[test]
    fn program_paths_compare_case_insensitively() {
        assert!(same_program(EXE, &EXE.to_uppercase().replace('\\', "/")));
        assert!(!same_program(EXE, r"C:\other\pardeh-backend.exe"));
    }

    #[test]
    fn firewall_off_means_nothing_is_blocked() {
        let probe = Probe::Windows(Snapshot {
            firewall_on: false,
            default_inbound_allow: false,
            active_profiles: PROFILE_PUBLIC,
            rules: vec![],
        });
        let r = analyze(&probe, &target());
        assert_eq!(
            (r.status, r.issues.len(), r.can_fix),
            (Status::Ok, 0, false)
        );
    }

    #[test]
    fn private_network_without_a_rule_needs_an_allow_rule() {
        let r = analyze(&snap(PROFILE_PRIVATE, vec![]), &target());
        assert_eq!(r.issues, vec![Issue::NoAllowRule]);
        assert_eq!(r.status, Status::Blocked);
        assert_eq!(r.can_fix, cfg!(windows));
    }

    #[test]
    fn an_allow_rule_for_the_program_makes_it_ok() {
        let r = analyze(
            &snap(
                PROFILE_PRIVATE,
                vec![rule(
                    "Pisheyar",
                    true,
                    Some(EXE),
                    "47865",
                    PROFILE_PRIVATE | PROFILE_DOMAIN,
                )],
            ),
            &target(),
        );
        assert_eq!(r.status, Status::Ok);
        // a rule for any program on that port counts too, one for another program or port does not
        assert_eq!(
            analyze(
                &snap(
                    PROFILE_PRIVATE,
                    vec![rule("p", true, None, "47865", PROFILE_PRIVATE)]
                ),
                &target()
            )
            .status,
            Status::Ok
        );
        assert_eq!(
            analyze(
                &snap(
                    PROFILE_PRIVATE,
                    vec![rule("p", true, Some(r"C:\x.exe"), "*", PROFILE_PRIVATE)]
                ),
                &target()
            )
            .status,
            Status::Blocked
        );
        assert_eq!(
            analyze(
                &snap(
                    PROFILE_PRIVATE,
                    vec![rule("p", true, Some(EXE), "9000", PROFILE_PRIVATE)]
                ),
                &target()
            )
            .status,
            Status::Blocked
        );
    }

    #[test]
    fn disabled_outbound_udp_and_other_profile_rules_do_not_count() {
        let mut disabled = rule("a", true, Some(EXE), "*", PROFILE_PRIVATE);
        disabled.enabled = false;
        let mut outbound = rule("b", true, Some(EXE), "*", PROFILE_PRIVATE);
        outbound.inbound = false;
        let mut udp = rule("c", true, Some(EXE), "*", PROFILE_PRIVATE);
        udp.tcp = false;
        let wrong_profile = rule("d", true, Some(EXE), "*", PROFILE_PUBLIC);
        let r = analyze(
            &snap(
                PROFILE_PRIVATE,
                vec![disabled, outbound, udp, wrong_profile],
            ),
            &target(),
        );
        assert_eq!(r.issues, vec![Issue::NoAllowRule]);
    }

    #[test]
    fn a_dismissed_windows_prompt_leaves_block_rules_that_win_over_allow_rules() {
        let rules = vec![
            rule(
                "pardeh-backend.exe",
                false,
                Some(EXE),
                "*",
                PROFILE_PRIVATE | PROFILE_PUBLIC,
            ),
            rule("Pisheyar", true, Some(EXE), "47865", PROFILE_PRIVATE),
        ];
        let r = analyze(&snap(PROFILE_PRIVATE, rules), &target());
        assert_eq!(r.issues, vec![Issue::BlockRule]);
        assert!(r.can_fix == cfg!(windows));
    }

    #[test]
    fn a_block_rule_that_is_not_ours_is_reported_but_not_ours_to_remove() {
        let r = analyze(
            &snap(
                PROFILE_PRIVATE,
                vec![
                    rule("x", false, None, "47865", PROFILE_PRIVATE),
                    rule("Pisheyar", true, Some(EXE), "47865", PROFILE_PRIVATE),
                ],
            ),
            &target(),
        );
        assert_eq!(r.issues, vec![Issue::ForeignBlock]);
    }

    #[test]
    fn public_network_is_its_own_issue_and_a_mixed_connection_is_not() {
        let r = analyze(
            &snap(
                PROFILE_PUBLIC,
                vec![rule(
                    "Pisheyar",
                    true,
                    Some(EXE),
                    "47865",
                    PROFILE_PRIVATE | PROFILE_DOMAIN,
                )],
            ),
            &target(),
        );
        assert_eq!(r.issues, vec![Issue::PublicNetwork, Issue::NoAllowRule]);
        let mixed = analyze(
            &snap(
                PROFILE_PUBLIC | PROFILE_PRIVATE,
                vec![rule("Pisheyar", true, Some(EXE), "47865", PROFILE_PRIVATE)],
            ),
            &target(),
        );
        assert_eq!(mixed.status, Status::Ok);
    }

    #[test]
    fn a_permissive_default_inbound_action_needs_no_rule() {
        let probe = Probe::Windows(Snapshot {
            firewall_on: true,
            default_inbound_allow: true,
            active_profiles: PROFILE_PRIVATE,
            rules: vec![],
        });
        assert_eq!(analyze(&probe, &target()).status, Status::Ok);
    }

    #[test]
    fn other_platforms_get_guidance_only() {
        let r = analyze(&Probe::OtherFirewall { enabled: true }, &target());
        assert_eq!(
            (r.status, r.issues, r.can_fix),
            (Status::Guidance, vec![Issue::ManualFirewall], false)
        );
        assert_eq!(
            analyze(&Probe::OtherFirewall { enabled: false }, &target()).status,
            Status::Ok
        );
    }
}
