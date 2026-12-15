//! The fix: one narrowly scoped inbound allow rule for the engine, and removal of Pisheyar's own block rules.
//!
//! On Windows the fix runs in an elevated copy of this very program (`oly-desktop.exe --firewall-fix ...`), so there is one
//! UAC prompt, no shell quoting and no PowerShell. `apply_plan` works on a `RuleStore`, which COM implements and the tests fake.

use super::{same_program, RuleFacts, PROFILE_DOMAIN, PROFILE_PRIVATE, PROFILE_PUBLIC};
use std::path::PathBuf;

pub const OLY_RULE_NAME: &str = "Pisheyar (local network)";
/// The name rules carried before the product was renamed; they are removed on the next fix so no stale rule is left behind.
const LEGACY_RULE_NAME: &str = "Oly (local network)";
pub const FIX_FLAG: &str = "--firewall-fix";
/// The only program the elevated mode will open a port for.
const ENGINE_FILE: &str = "pardeh-backend.exe";
/// Unprivileged ports only: the engine never needs a well-known port.
const MIN_PORT: u16 = 1024;
/// A rule list this long is enough for any real duplicate set; the bound only stops a misbehaving store.
const MAX_REMOVALS: usize = 20;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct FixPlan {
    pub program: PathBuf,
    pub port: u16,
    /// Also allow on Public networks (explicit user choice; off by default).
    pub allow_public: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct NewRule {
    pub name: &'static str,
    pub program: PathBuf,
    pub port: u16,
    pub profiles: i32,
}

pub trait RuleStore {
    fn rules(&self) -> Result<Vec<RuleFacts>, String>;
    /// Remove the rule(s) with this name.
    fn remove(&self, name: &str) -> Result<(), String>;
    /// Turn one specific rule off (it shares its name with a rule that must stay).
    fn disable(&self, ordinal: usize, name: &str) -> Result<(), String>;
    fn add(&self, rule: &NewRule) -> Result<(), String>;
}

/// Idempotent: afterwards there is exactly one "Pisheyar (local network)" rule for this program and port, and no block rule of
/// Pisheyar's own. Running it twice changes nothing.
pub fn apply_plan(store: &dyn RuleStore, plan: &FixPlan) -> Result<(), String> {
    let program = plan.program.to_string_lossy().into_owned();
    let all = store.rules()?;
    let is_own_block = |r: &RuleFacts| {
        !r.allow
            && r.program
                .as_deref()
                .is_some_and(|p| same_program(p, &program))
    };

    let mut removed: Vec<&str> = Vec::new();
    for rule in all.iter().filter(|r| is_own_block(r)) {
        let shared = all.iter().any(|o| o.name == rule.name && !is_own_block(o));
        if shared {
            store.disable(rule.ordinal, &rule.name)?; // the name also belongs to a rule that must stay: switch only this one off
        } else if !removed.contains(&rule.name.as_str()) {
            store.remove(&rule.name)?;
            removed.push(&rule.name);
        }
    }
    // Replace our own rule instead of adding a second one.
    for name in [OLY_RULE_NAME, LEGACY_RULE_NAME] {
        for _ in 0..MAX_REMOVALS {
            if !store.rules()?.iter().any(|r| r.name == name) {
                break;
            }
            store.remove(name)?;
        }
    }
    let profiles =
        PROFILE_PRIVATE | PROFILE_DOMAIN | if plan.allow_public { PROFILE_PUBLIC } else { 0 };
    store.add(&NewRule {
        name: OLY_RULE_NAME,
        program: plan.program.clone(),
        port: plan.port,
        profiles,
    })
}

/// Command-line arguments of the elevated copy.
pub fn fix_args(plan: &FixPlan) -> Vec<String> {
    let mut args = vec![
        FIX_FLAG.to_owned(),
        plan.program.to_string_lossy().into_owned(),
        plan.port.to_string(),
    ];
    if plan.allow_public {
        args.push("--public".to_owned());
    }
    args
}

/// Validate what an elevated process was asked to do: it must never open arbitrary programs or well-known ports.
pub fn parse_fix_args(args: &[String]) -> Result<FixPlan, String> {
    let [flag, program, port, rest @ ..] = args else {
        return Err("missing arguments".into());
    };
    if flag != FIX_FLAG {
        return Err("not a firewall fix request".into());
    }
    let program = PathBuf::from(program);
    let file_ok = program
        .file_name()
        .is_some_and(|n| n.to_string_lossy().eq_ignore_ascii_case(ENGINE_FILE));
    if !file_ok || !program.is_absolute() {
        return Err(format!("only {ENGINE_FILE} can be allowed"));
    }
    let port: u16 = port.parse().map_err(|_| "invalid port".to_owned())?;
    if port < MIN_PORT {
        return Err("invalid port".into());
    }
    let allow_public = match rest {
        [] => false,
        [flag] if flag == "--public" => true,
        _ => return Err("unexpected arguments".into()),
    };
    Ok(FixPlan {
        program,
        port,
        allow_public,
    })
}

/// Command-line text for ShellExecute: each argument quoted, quotes inside escaped.
pub fn command_line(args: &[String]) -> String {
    args.iter()
        .map(|a| format!("\"{}\"", a.replace('"', "\\\"")))
        .collect::<Vec<_>>()
        .join(" ")
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use crate::firewall::tests::{rule, EXE};
    use std::cell::RefCell;

    /// An in-memory rule list that behaves like the firewall: removing by name removes every rule of that name.
    pub struct FakeStore {
        pub rules: RefCell<Vec<RuleFacts>>,
        pub added: RefCell<Vec<NewRule>>,
    }

    impl FakeStore {
        pub fn new(rules: Vec<RuleFacts>) -> Self {
            let mut rules = rules;
            for (i, r) in rules.iter_mut().enumerate() {
                r.ordinal = i;
            }
            Self {
                rules: RefCell::new(rules),
                added: RefCell::new(vec![]),
            }
        }
        fn named(&self, name: &str) -> usize {
            self.rules
                .borrow()
                .iter()
                .filter(|r| r.name == name)
                .count()
        }
    }

    impl RuleStore for FakeStore {
        fn rules(&self) -> Result<Vec<RuleFacts>, String> {
            Ok(self.rules.borrow().clone())
        }
        fn remove(&self, name: &str) -> Result<(), String> {
            self.rules.borrow_mut().retain(|r| r.name != name);
            Ok(())
        }
        fn disable(&self, ordinal: usize, _name: &str) -> Result<(), String> {
            self.rules
                .borrow_mut()
                .iter_mut()
                .filter(|r| r.ordinal == ordinal)
                .for_each(|r| r.enabled = false);
            Ok(())
        }
        fn add(&self, new: &NewRule) -> Result<(), String> {
            let mut rules = self.rules.borrow_mut();
            let ordinal = rules.len();
            let mut r = rule(
                new.name,
                true,
                Some(&new.program.to_string_lossy()),
                &new.port.to_string(),
                new.profiles,
            );
            r.ordinal = ordinal;
            rules.push(r);
            self.added.borrow_mut().push(new.clone());
            Ok(())
        }
    }

    fn plan(public: bool) -> FixPlan {
        FixPlan {
            program: PathBuf::from(EXE),
            port: 47865,
            allow_public: public,
        }
    }

    #[test]
    fn the_new_rule_is_scoped_to_program_port_and_private_domain() {
        let store = FakeStore::new(vec![]);
        apply_plan(&store, &plan(false)).unwrap();
        let added = store.added.borrow();
        assert_eq!(added.len(), 1);
        assert_eq!(
            (added[0].name, added[0].port, added[0].profiles),
            (OLY_RULE_NAME, 47865, PROFILE_PRIVATE | PROFILE_DOMAIN)
        );
    }

    #[test]
    fn public_is_added_only_on_explicit_request() {
        let store = FakeStore::new(vec![]);
        apply_plan(&store, &plan(true)).unwrap();
        assert_eq!(
            store.added.borrow()[0].profiles,
            PROFILE_PRIVATE | PROFILE_DOMAIN | PROFILE_PUBLIC
        );
    }

    #[test]
    fn running_the_fix_twice_leaves_exactly_one_rule() {
        let store = FakeStore::new(vec![rule("unrelated", true, None, "80", PROFILE_PRIVATE)]);
        apply_plan(&store, &plan(false)).unwrap();
        apply_plan(&store, &plan(false)).unwrap();
        assert_eq!(store.named(OLY_RULE_NAME), 1);
        assert_eq!(store.named("unrelated"), 1);
    }

    #[test]
    fn own_block_rules_are_removed_but_other_programs_block_rules_stay() {
        let store = FakeStore::new(vec![
            rule("pardeh-backend.exe", false, Some(EXE), "*", PROFILE_PUBLIC),
            rule("pardeh-backend.exe", false, Some(EXE), "*", PROFILE_PUBLIC),
            rule(
                "other.exe",
                false,
                Some(r"C:\other.exe"),
                "*",
                PROFILE_PUBLIC,
            ),
            rule("any-port-block", false, None, "47865", PROFILE_PUBLIC),
        ]);
        apply_plan(&store, &plan(false)).unwrap();
        assert_eq!(store.named("pardeh-backend.exe"), 0);
        assert_eq!(
            (store.named("other.exe"), store.named("any-port-block")),
            (1, 1)
        );
    }

    #[test]
    fn a_name_shared_with_an_allow_rule_is_disabled_not_deleted() {
        let store = FakeStore::new(vec![
            rule("pardeh-backend.exe", false, Some(EXE), "*", PROFILE_PUBLIC),
            rule("pardeh-backend.exe", true, Some(EXE), "*", PROFILE_PRIVATE),
        ]);
        apply_plan(&store, &plan(false)).unwrap();
        let rules = store.rules.borrow();
        let kept: Vec<_> = rules
            .iter()
            .filter(|r| r.name == "pardeh-backend.exe")
            .collect();
        assert_eq!(kept.len(), 2);
        assert!(
            !kept.iter().find(|r| !r.allow).unwrap().enabled
                && kept.iter().find(|r| r.allow).unwrap().enabled
        );
    }

    #[test]
    fn a_failing_store_stops_the_fix_with_its_reason() {
        struct Broken;
        impl RuleStore for Broken {
            fn rules(&self) -> Result<Vec<RuleFacts>, String> {
                Err("access denied".into())
            }
            fn remove(&self, _: &str) -> Result<(), String> {
                Ok(())
            }
            fn disable(&self, _: usize, _: &str) -> Result<(), String> {
                Ok(())
            }
            fn add(&self, _: &NewRule) -> Result<(), String> {
                Ok(())
            }
        }
        assert_eq!(
            apply_plan(&Broken, &plan(false)).unwrap_err(),
            "access denied"
        );
    }

    #[cfg(windows)] // the path rules (drive letters, file names) are Windows rules
    #[test]
    fn the_elevated_arguments_round_trip_and_reject_anything_else() {
        for public in [false, true] {
            let p = plan(public);
            assert_eq!(parse_fix_args(&fix_args(&p)).unwrap(), p);
        }
        let ok = fix_args(&plan(false));
        let with = |i: usize, v: &str| {
            let mut a = ok.clone();
            a[i] = v.into();
            a
        };
        assert!(parse_fix_args(&with(0, "--other")).is_err());
        assert!(parse_fix_args(&with(1, r"C:\Windows\System32\cmd.exe")).is_err()); // never another program
        assert!(parse_fix_args(&with(1, "pardeh-backend.exe")).is_err()); // never a relative path
        assert!(parse_fix_args(&with(2, "80")).is_err()); // never a well-known port
        assert!(parse_fix_args(&with(2, "99999")).is_err());
        assert!(
            parse_fix_args(&[ok.clone(), vec!["--public".into(), "--x".into()]].concat()).is_err()
        );
        assert!(parse_fix_args(&[]).is_err());
    }

    #[test]
    fn command_line_quotes_every_argument() {
        assert_eq!(
            command_line(&["--a".into(), r"C:\Program Files\x.exe".into()]),
            "\"--a\" \"C:\\Program Files\\x.exe\""
        );
    }
}
