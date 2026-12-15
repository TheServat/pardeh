//! macOS and Linux, best effort: notice that a firewall is active (cheaply, without privileges) so the UI can show what to do by
//! hand. The rules themselves cannot be read or changed without administrator rights, so there is no automatic fix.

use super::{FirewallBackend, FixError, FixPlan, Probe, Target};
#[cfg(target_os = "macos")]
use std::process::Command;

pub struct OtherFirewall;

impl FirewallBackend for OtherFirewall {
    fn probe(&self, _target: &Target) -> Result<Probe, String> {
        Ok(Probe::OtherFirewall {
            enabled: detect_enabled(),
        })
    }

    fn apply(&self, _plan: &FixPlan) -> Result<(), FixError> {
        Err(FixError::Unsupported)
    }
}

#[cfg(target_os = "macos")]
fn detect_enabled() -> bool {
    Command::new("/usr/libexec/ApplicationFirewall/socketfilterfw")
        .arg("--getglobalstate")
        .output()
        .map(|out| mac_firewall_on(&String::from_utf8_lossy(&out.stdout)))
        .unwrap_or(false)
}

#[cfg(not(target_os = "macos"))]
fn detect_enabled() -> bool {
    // ufw's switch is readable by everyone; firewalld publishes a runtime folder while it runs.
    let ufw = std::fs::read_to_string("/etc/ufw/ufw.conf")
        .map(|text| ufw_enabled(&text))
        .unwrap_or(false);
    ufw || std::path::Path::new("/run/firewalld").is_dir()
}

/// `socketfilterfw --getglobalstate`: "Firewall is enabled. (State = 1)" or "... disabled. (State = 0)".
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn mac_firewall_on(output: &str) -> bool {
    let text = output.to_ascii_lowercase();
    text.contains("state = 1")
        || text.contains("state = 2")
        || (text.contains("enabled") && !text.contains("disabled"))
}

/// `/etc/ufw/ufw.conf`: a line `ENABLED=yes`.
#[cfg_attr(target_os = "macos", allow(dead_code))]
fn ufw_enabled(conf: &str) -> bool {
    conf.lines().any(|l| {
        l.trim()
            .replace(' ', "")
            .eq_ignore_ascii_case("enabled=yes")
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn macos_application_firewall_output_is_understood() {
        assert!(mac_firewall_on("Firewall is enabled. (State = 1)"));
        assert!(mac_firewall_on("Firewall is enabled. (State = 2)"));
        assert!(!mac_firewall_on("Firewall is disabled. (State = 0)"));
        assert!(!mac_firewall_on(""));
    }

    #[test]
    fn ufw_conf_is_understood() {
        assert!(ufw_enabled("# comment\nENABLED=yes\nIPV6=yes\n"));
        assert!(!ufw_enabled("ENABLED=no\n"));
        assert!(!ufw_enabled(""));
    }
}
