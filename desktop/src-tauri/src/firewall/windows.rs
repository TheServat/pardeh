//! Windows Firewall through its COM API (`INetFwPolicy2`): reading is fast (no PowerShell), and the fix runs in an elevated
//! copy of this program so that a single UAC prompt covers it.

use super::plan::{apply_plan, command_line, fix_args, parse_fix_args, NewRule, RuleStore};
use super::{FirewallBackend, FixError, FixPlan, Probe, RuleFacts, Snapshot, Target};
use windows::core::{w, Interface, BSTR, HSTRING, PCWSTR};
use windows::Win32::Foundation::{CloseHandle, ERROR_CANCELLED, VARIANT_BOOL, WAIT_OBJECT_0};
use windows::Win32::NetworkManagement::WindowsFirewall::{
    INetFwPolicy2, INetFwRule, INetFwRules, NetFwPolicy2, NetFwRule, NET_FW_ACTION_ALLOW,
    NET_FW_PROFILE2_DOMAIN, NET_FW_PROFILE2_PRIVATE, NET_FW_PROFILE2_PUBLIC, NET_FW_RULE_DIR_IN,
};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, IDispatch, CLSCTX_INPROC_SERVER,
    COINIT_MULTITHREADED,
};
use windows::Win32::System::Ole::IEnumVARIANT;
use windows::Win32::System::Threading::{GetExitCodeProcess, WaitForSingleObject};
use windows::Win32::System::Variant::VARIANT;
use windows::Win32::UI::Shell::{ShellExecuteExW, SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW};
use windows::Win32::UI::WindowsAndMessaging::SW_HIDE;

/// The elevated copy may take a while on a slow machine; the UAC prompt itself has no timeout of ours.
const FIX_WAIT_MS: u32 = 120_000;
const PROTOCOL_TCP: i32 = 6;
const PROTOCOL_ANY: i32 = 256;
/// Exit codes of the elevated copy.
pub const EXIT_OK: i32 = 0;
pub const EXIT_BAD_ARGS: i32 = 2;
pub const EXIT_FAILED: i32 = 3;

/// COM must be initialised on every thread that uses it; this balances the call even on early returns.
struct ComScope;
impl ComScope {
    fn enter() -> Result<Self, String> {
        // S_FALSE (already initialised on this thread) is fine and still needs the matching CoUninitialize.
        unsafe { CoInitializeEx(None, COINIT_MULTITHREADED).ok() }.map_err(|e| e.message())?;
        Ok(Self)
    }
}
impl Drop for ComScope {
    fn drop(&mut self) {
        unsafe { CoUninitialize() };
    }
}

fn err(e: windows::core::Error) -> String {
    format!("{} (0x{:08X})", e.message(), e.code().0 as u32)
}

pub struct WindowsFirewall;

impl FirewallBackend for WindowsFirewall {
    fn probe(&self, _target: &Target) -> Result<Probe, String> {
        let _com = ComScope::enter()?;
        read_snapshot().map(Probe::Windows).map_err(err)
    }

    fn apply(&self, plan: &FixPlan) -> Result<(), FixError> {
        run_elevated(plan)
    }
}

fn read_snapshot() -> windows::core::Result<Snapshot> {
    unsafe {
        let policy: INetFwPolicy2 = CoCreateInstance(&NetFwPolicy2, None, CLSCTX_INPROC_SERVER)?;
        let active = policy.CurrentProfileTypes()?;
        let mut firewall_on = false;
        let mut default_inbound_allow = false;
        for profile in [
            NET_FW_PROFILE2_DOMAIN,
            NET_FW_PROFILE2_PRIVATE,
            NET_FW_PROFILE2_PUBLIC,
        ] {
            if active & profile.0 == 0 {
                continue;
            }
            if policy.get_FirewallEnabled(profile)?.as_bool() {
                firewall_on = true;
                if policy.get_DefaultInboundAction(profile)? == NET_FW_ACTION_ALLOW {
                    default_inbound_allow = true;
                }
            }
        }
        let rules = list_rules(&policy.Rules()?)?;
        Ok(Snapshot {
            firewall_on,
            default_inbound_allow,
            active_profiles: active,
            rules,
        })
    }
}

/// Every inbound rule (outbound and disabled rules cannot block or allow an incoming phone, so they are skipped early to
/// save COM calls on machines with thousands of rules).
fn list_rules(rules: &INetFwRules) -> windows::core::Result<Vec<RuleFacts>> {
    let mut out = Vec::new();
    unsafe {
        let enumerator: IEnumVARIANT = rules._NewEnum()?.cast()?;
        let mut ordinal = 0usize;
        loop {
            let mut item = [VARIANT::default()];
            let mut fetched = 0u32;
            if enumerator.Next(&mut item, &mut fetched).0 != 0 || fetched == 0 {
                break;
            }
            let this = ordinal;
            ordinal += 1;
            let Ok(dispatch) = IDispatch::try_from(&item[0]) else {
                continue;
            };
            let Ok(rule) = dispatch.cast::<INetFwRule>() else {
                continue;
            };
            if let Some(facts) = read_rule(&rule, this) {
                out.push(facts);
            }
        }
    }
    Ok(out)
}

fn read_rule(rule: &INetFwRule, ordinal: usize) -> Option<RuleFacts> {
    unsafe {
        let enabled = rule.Enabled().ok()?.as_bool();
        let inbound = rule.Direction().ok()? == NET_FW_RULE_DIR_IN;
        if !enabled || !inbound {
            return Some(RuleFacts {
                ordinal,
                name: rule.Name().ok()?.to_string(),
                enabled,
                inbound,
                allow: false,
                program: None,
                tcp: false,
                local_ports: String::new(),
                profiles: 0,
            });
        }
        let protocol = rule.Protocol().ok()?;
        let program = rule
            .ApplicationName()
            .ok()
            .map(|b| b.to_string())
            .filter(|s| !s.is_empty());
        Some(RuleFacts {
            ordinal,
            name: rule.Name().ok()?.to_string(),
            enabled,
            inbound,
            allow: rule.Action().ok()? == NET_FW_ACTION_ALLOW,
            program,
            tcp: protocol == PROTOCOL_TCP || protocol == PROTOCOL_ANY,
            local_ports: rule
                .LocalPorts()
                .ok()
                .map(|b| b.to_string())
                .unwrap_or_default(),
            profiles: rule.Profiles().ok()?,
        })
    }
}

/// The rules of the Windows Firewall, for the elevated process.
struct ComRules {
    rules: INetFwRules,
}

impl ComRules {
    fn open() -> Result<Self, String> {
        unsafe {
            let policy: INetFwPolicy2 =
                CoCreateInstance(&NetFwPolicy2, None, CLSCTX_INPROC_SERVER).map_err(err)?;
            Ok(Self {
                rules: policy.Rules().map_err(err)?,
            })
        }
    }
}

impl RuleStore for ComRules {
    fn rules(&self) -> Result<Vec<RuleFacts>, String> {
        list_rules(&self.rules).map_err(err)
    }

    fn remove(&self, name: &str) -> Result<(), String> {
        unsafe { self.rules.Remove(&BSTR::from(name)) }.map_err(err)
    }

    fn disable(&self, ordinal: usize, name: &str) -> Result<(), String> {
        unsafe {
            let enumerator: IEnumVARIANT =
                self.rules._NewEnum().map_err(err)?.cast().map_err(err)?;
            let mut index = 0usize;
            loop {
                let mut item = [VARIANT::default()];
                let mut fetched = 0u32;
                if enumerator.Next(&mut item, &mut fetched).0 != 0 || fetched == 0 {
                    return Err("the rule disappeared".into());
                }
                if index == ordinal {
                    let rule: INetFwRule = IDispatch::try_from(&item[0])
                        .map_err(err)?
                        .cast()
                        .map_err(err)?;
                    if rule.Name().map_err(err)? != name {
                        return Err("the rule list changed".into()); // never disable a different rule than the one chosen
                    }
                    return rule.SetEnabled(VARIANT_BOOL::from(false)).map_err(err);
                }
                index += 1;
            }
        }
    }

    fn add(&self, new: &NewRule) -> Result<(), String> {
        unsafe {
            let rule: INetFwRule =
                CoCreateInstance(&NetFwRule, None, CLSCTX_INPROC_SERVER).map_err(err)?;
            rule.SetName(&BSTR::from(new.name)).map_err(err)?;
            rule.SetDescription(&BSTR::from("Lets phones on your local network open Pisheyar. Created by Pisheyar; remove it in Pisheyar settings or Windows Firewall.")).map_err(err)?;
            rule.SetApplicationName(&BSTR::from(new.program.to_string_lossy().as_ref()))
                .map_err(err)?;
            rule.SetProtocol(PROTOCOL_TCP).map_err(err)?;
            rule.SetLocalPorts(&BSTR::from(new.port.to_string()))
                .map_err(err)?;
            rule.SetRemoteAddresses(&BSTR::from("LocalSubnet"))
                .map_err(err)?; // phones on the same network only
            rule.SetDirection(NET_FW_RULE_DIR_IN).map_err(err)?;
            rule.SetAction(NET_FW_ACTION_ALLOW).map_err(err)?;
            rule.SetProfiles(new.profiles).map_err(err)?;
            rule.SetEnabled(VARIANT_BOOL::from(true)).map_err(err)?;
            self.rules.Add(&rule).map_err(err)
        }
    }
}

/// Run `plan` here and now (the process must be elevated). Returns the process exit code.
fn apply_here(plan: &FixPlan) -> i32 {
    let outcome = ComScope::enter()
        .and_then(|_com| ComRules::open().and_then(|store| apply_plan(&store, plan)));
    match outcome {
        Ok(()) => EXIT_OK,
        Err(message) => {
            eprintln!("firewall fix failed: {message}");
            EXIT_FAILED
        }
    }
}

/// Entry point of the elevated copy (`oly-desktop.exe --firewall-fix <program> <port> [--public]`).
pub fn run_fix_mode(args: &[String]) -> i32 {
    match parse_fix_args(args) {
        Ok(plan) => apply_here(&plan),
        Err(message) => {
            eprintln!("rejected: {message}");
            EXIT_BAD_ARGS
        }
    }
}

/// Start this program again with administrator rights (one UAC prompt) and wait for it.
fn run_elevated(plan: &FixPlan) -> Result<(), FixError> {
    let exe = std::env::current_exe().map_err(|e| FixError::Failed(e.to_string()))?;
    let file = HSTRING::from(exe.as_os_str());
    let params = HSTRING::from(command_line(&fix_args(plan)));
    let mut info = SHELLEXECUTEINFOW {
        cbSize: std::mem::size_of::<SHELLEXECUTEINFOW>() as u32,
        fMask: SEE_MASK_NOCLOSEPROCESS,
        lpVerb: w!("runas"),
        lpFile: PCWSTR(file.as_ptr()),
        lpParameters: PCWSTR(params.as_ptr()),
        nShow: SW_HIDE.0,
        ..Default::default()
    };
    unsafe {
        if let Err(e) = ShellExecuteExW(&mut info) {
            return Err(if e.code() == ERROR_CANCELLED.to_hresult() {
                FixError::Declined
            } else {
                FixError::Failed(err(e))
            });
        }
        let process = info.hProcess;
        let waited = WaitForSingleObject(process, FIX_WAIT_MS);
        let mut code = 0u32;
        let got = GetExitCodeProcess(process, &mut code);
        let _ = CloseHandle(process);
        if waited != WAIT_OBJECT_0 {
            return Err(FixError::Failed(
                "the firewall change did not finish in time".into(),
            ));
        }
        got.map_err(|e| FixError::Failed(err(e)))?;
        if code as i32 == EXIT_OK {
            Ok(())
        } else {
            Err(FixError::Failed(format!("exit code {code}")))
        }
    }
}
