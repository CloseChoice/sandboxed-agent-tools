/// Code to parse cli inputs
///
/// The sat cli has the following concepts:
/// Basic sat commands
/// sat <command> (e.g. list, config, register, etc.)
/// And tool calling
/// sat <toolname> <toolarg1> <toolarg2> --<toolkwarg1> <toolkwargvalue1> ... --
/// --<read/write/allow-http/deny-http/allow-tcp/allow-listen> <path or endpoint>
use crate::config::ToolSettings;
use anyhow::Result;
use clap::{ArgAction, Parser, Subcommand};

#[derive(Parser)]
#[command(
    name = "sat",
    version,
    about = "Run tools with explicit sandbox permissions"
)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Action,
}

#[derive(Subcommand)]
pub enum Action {
    /// Run dedicated Chrome with a fresh temporary profile and a bounded optional duration.
    ChromeSession {
        /// Path to Chrome; otherwise search standard installation locations.
        #[arg(long)]
        chrome: Option<std::path::PathBuf>,
        /// Display the browser window (headless by default).
        #[arg(long)]
        headed: bool,
        /// Keep the session alive for this many seconds, even if stdin closes (for agents).
        #[arg(long, value_parser = clap::value_parser!(u64).range(1..=3600))]
        duration: Option<u64>,
    },
    /// Snapshot effective permissions for all registered tools into project configuration.
    Init {
        #[arg(short = 'f', long)]
        force: bool,
    },
    /// List registered tools.
    List,
    /// Register a local or remote .tar/.zip archive, reviewing its permissions.
    Register {
        source: String,
        /// Verify the archive against a trusted SHA-256 digest before extraction.
        #[arg(long, value_name = "HEX")]
        sha256: Option<String>,
        #[arg(short = 'f', long)]
        force: bool,
    },
    /// Delete installed files and settings in global and current-project config.
    #[command(alias = "remove")]
    Unregister { tool: String },
    /// Show effective settings.
    Config { tool: Option<String> },
    /// Manage isolated WASI Python environments.
    PythonVenv {
        #[command(subcommand)]
        command: PythonVenvAction,
    },
    /// Open the local execution dashboard or manage opt-in history.
    Dashboard {
        #[command(subcommand)]
        command: Option<DashboardAction>,
        #[arg(long, default_value_t = 7331)]
        port: u16,
        #[arg(long)]
        no_open: bool,
    },
    #[command(external_subcommand)]
    Run(Vec<String>),
}

#[derive(Subcommand)]
pub enum PythonVenvAction {
    /// List installed WASI Python environments.
    List,
    /// Print installed distributions as name==version, including dependencies.
    Freeze { name: String },
    /// Build a WASI Python environment. Omit packages for the standalone profile.
    Install {
        requirements: Vec<String>,
        /// Probe this optional top-level module without failing installation. Repeat per module.
        #[arg(long, value_name = "MODULE")]
        defer_import: Vec<String>,
        #[arg(long)]
        name: String,
        /// Named index from python-registries.toml. Defaults to sat.toml or wasiwheels.org with a pure-Python PyPI fallback.
        #[arg(long)]
        registry: Option<String>,
        /// Resolve exact pins and dependencies only from local .whl files.
        #[arg(long, conflicts_with_all = ["registry", "packages_dir"])]
        wheels_dir: Option<std::path::PathBuf>,
        #[arg(long)]
        packages_dir: Option<std::path::PathBuf>,
        #[arg(long)]
        replace: bool,
    },
    /// Remove an installed WASI Python environment.
    Remove {
        #[arg(long)]
        name: String,
    },
}

#[derive(Subcommand)]
pub enum DashboardAction {
    /// Start recording tool invocations.
    Enable,
    /// Stop recording tool invocations.
    Disable,
    /// Delete recorded tool invocations.
    Reset,
}

#[derive(Parser, Default)]
#[command(name = "sat permissions", about = "Tool permissions")]
struct Permissions {
    /// Exact loopback CDP WebSocket endpoint; grants control of its Chrome instance.
    #[arg(long, value_name = "WEBSOCKET_URL")]
    allow_cdp: Option<String>,
    #[arg(long, action=ArgAction::Append, num_args=0..=1, default_missing_value="", value_name="PATH")]
    read: Option<Vec<String>>,
    #[arg(long, alias = "read-write", action=ArgAction::Append, num_args=0..=1, default_missing_value="", value_name="PATH")]
    write: Option<Vec<String>>,
    #[arg(long, action=ArgAction::Append, num_args=0..=1, default_missing_value="", conflicts_with="deny_http",value_name="HOSTNAME")]
    allow_http: Option<Vec<String>>,
    #[arg(long, action=ArgAction::Append, num_args=0..=1, default_missing_value="", conflicts_with="allow_http",value_name="HOSTNAME")]
    deny_http: Option<Vec<String>>,
    /// Allow an outbound TCP connection to one numeric IP and port.
    #[arg(long, action = ArgAction::Append, value_name = "IP:PORT")]
    allow_tcp: Vec<std::net::SocketAddr>,
    /// Allow a TCP listener on an exact numeric loopback address and nonzero port.
    #[arg(long, action = ArgAction::Append, value_name = "IP:PORT")]
    allow_listen: Vec<std::net::SocketAddr>,
}

pub fn apply_permission_overrides(
    args: &[String],
    settings: &mut ToolSettings,
) -> Result<Vec<String>> {
    //
    // check if we have non-tool-specific parameters (e.g. read/write, etc.) after '--'
    let Some(separator) = args.iter().rposition(|a| a == "--").filter(|i| {
        args.get(i + 1).is_some_and(|next| {
            [
                "--read",
                "--write",
                "--read-write",
                // Reserve the retired flags so clap rejects them even in first position.
                "--deny-read",
                "--deny-write",
                "--allow-http",
                "--deny-http",
                "--allow-tcp",
                "--allow-listen",
                "--allow-cdp",
            ]
            .iter()
            .any(|flag| next == flag || next.starts_with(&format!("{flag}=")))
        })
    }) else {
        return Ok(args.to_vec());
    };
    let permissions = Permissions::try_parse_from(
        std::iter::once("permissions".into()).chain(args[separator + 1..].iter().cloned()),
    )?;
    for endpoint in &permissions.allow_tcp {
        anyhow::ensure!(
            !endpoint.ip().is_unspecified() && endpoint.port() != 0,
            "--allow-tcp requires a destination IP and a nonzero port"
        );
    }
    for endpoint in &permissions.allow_listen {
        anyhow::ensure!(
            endpoint.ip().is_loopback() && endpoint.port() != 0,
            "--allow-listen requires a loopback IP and a nonzero port"
        );
    }
    settings.tcp_endpoints = permissions.allow_tcp;
    settings.tcp_listeners = permissions.allow_listen;
    if let Some(endpoint) = permissions.allow_cdp {
        crate::browser::validate_endpoint(&endpoint)?;
        settings.cdp_endpoint = Some(endpoint);
    }

    fn remove_empty_permission_values(v: Vec<String>) -> Vec<String> {
        v.into_iter().filter(|s| !s.is_empty()).collect()
    }
    let override_read = permissions.read.is_some();
    for (override_, target) in [
        (permissions.read, &mut settings.file_permissions.read),
        (permissions.write, &mut settings.file_permissions.write),
    ] {
        if let Some(v) = override_ {
            settings.replaced_grants.append(target);
            *target = remove_empty_permission_values(v);
        }
    }
    if override_read {
        let (patterns, paths) = std::mem::take(&mut settings.file_permissions.read)
            .into_iter()
            .partition(|value| crate::access::is_read_glob(std::path::Path::new(value)));
        settings.read_globs = patterns;
        settings.file_permissions.read = paths;
    }
    if let Some(v) = permissions.allow_http {
        settings.http_permissions.allow_http = Some(remove_empty_permission_values(v));
        settings.http_permissions.deny_http = None;
    }
    if let Some(v) = permissions.deny_http {
        settings.http_permissions.deny_http = Some(remove_empty_permission_values(v));
        settings.http_permissions.allow_http = None;
    }
    settings.http_permissions.validate()?;
    Ok(args[..separator].to_vec())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tcp_permissions_require_exact_numeric_destinations() {
        let mut settings = ToolSettings::default();
        let args = [
            "-m",
            "pytest",
            "--",
            "--allow-tcp",
            "127.0.0.1:443",
            "--allow-tcp=[::1]:8443",
        ]
        .map(String::from);
        assert_eq!(
            apply_permission_overrides(&args, &mut settings).unwrap(),
            ["-m", "pytest"]
        );
        assert_eq!(
            settings.tcp_endpoints,
            [
                "127.0.0.1:443".parse().unwrap(),
                "[::1]:8443".parse().unwrap(),
            ]
        );
        for endpoint in ["localhost:443", "127.0.0.1:0", "0.0.0.0:443", "*:443"] {
            let args = ["--", "--allow-tcp", endpoint].map(String::from);
            assert!(apply_permission_overrides(&args, &mut settings).is_err());
        }
    }

    #[test]
    fn listener_grants_are_explicit_and_never_saved() {
        let mut settings = ToolSettings::default();
        let args = [
            "app.py",
            "--",
            "--allow-listen=127.0.0.1:8080",
            "--allow-listen",
            "[::1]:8000",
        ]
        .map(String::from);
        assert_eq!(
            apply_permission_overrides(&args, &mut settings).unwrap(),
            ["app.py"]
        );
        assert_eq!(
            settings.tcp_listeners,
            [
                "127.0.0.1:8080".parse().unwrap(),
                "[::1]:8000".parse().unwrap()
            ]
        );
        assert!(settings.tcp_endpoints.is_empty());
        let serialized = toml::to_string(&settings).unwrap();
        assert!(!serialized.contains("8080"));
        assert!(
            toml::from_str::<ToolSettings>(&serialized)
                .unwrap()
                .tcp_listeners
                .is_empty()
        );
        for endpoint in [
            "localhost:80",
            "127.0.0.1:0",
            "0.0.0.0:80",
            "[::]:80",
            "192.0.2.1:80",
            "[::ffff:127.0.0.1]:80",
            "*:80",
        ] {
            let args = ["--", "--allow-listen", endpoint].map(String::from);
            assert!(apply_permission_overrides(&args, &mut ToolSettings::default()).is_err());
        }
    }

    #[test]
    fn filesystem_exclusions_are_configuration_only() {
        let mut settings = ToolSettings::default();
        settings.file_permissions.deny_read.push("**/.env".into());
        settings
            .file_permissions
            .deny_write
            .push("**/*.lock".into());
        for flag in ["--deny-read", "--deny-write"] {
            for args in [vec!["--", flag], vec!["--", "--read", "/file", flag, "*"]] {
                let args = args.into_iter().map(String::from).collect::<Vec<_>>();
                assert!(apply_permission_overrides(&args, &mut settings).is_err());
            }
        }
        assert_eq!(settings.file_permissions.deny_read, ["**/.env"]);
        assert_eq!(settings.file_permissions.deny_write, ["**/*.lock"]);
    }

    #[test]
    fn preserves_upstream_separator_and_extracts_only_host_permissions() {
        let args: Vec<String> = ["-r", ".name", "--", "-input.json"]
            .map(str::to_owned)
            .into();
        let mut settings = ToolSettings::default();
        assert_eq!(
            apply_permission_overrides(&args, &mut settings).unwrap(),
            args
        );
        let with_grants: Vec<String> = args
            .iter()
            .cloned()
            .chain(["--", "--read", "/tmp/input.json"].map(str::to_owned))
            .collect();
        assert_eq!(
            apply_permission_overrides(&with_grants, &mut settings).unwrap(),
            args
        );
        assert_eq!(settings.file_permissions.read, ["/tmp/input.json"]);
    }
}
