//! Build Python components from wheels using componentize-py's Wasmtime guest.
include!(concat!(env!("OUT_DIR"), "/python_inputs.rs"));

use anyhow::{Context, Result, bail, ensure};
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{
    fs,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Config {
    registries: std::collections::BTreeMap<String, Registry>,
}
#[derive(Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Registry {
    index_url: Option<String>,
    index_url_env: Option<String>,
    #[serde(default)]
    extra_index_urls: Vec<String>,
}
struct Scratch(PathBuf);
impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn scratch() -> Result<Scratch> {
    let base = std::env::var_os("SAT_BUILD_TMP")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir);
    fs::create_dir_all(&base)?;
    for n in 0..20 {
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos();
        let dir = base.join(format!("sat-python-{}-{now}-{n}", std::process::id()));
        match fs::create_dir(&dir) {
            Ok(()) => {
                #[cfg(unix)]
                {
                    use std::os::unix::fs::PermissionsExt;
                    fs::set_permissions(&dir, fs::Permissions::from_mode(0o700))?;
                }
                return Ok(Scratch(dir));
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(e.into()),
        }
    }
    bail!("could not allocate a unique Python build directory")
}

const DEFAULT_INDEX: &str = "https://wasiwheels.org/cp314-wasip2-sdk34/simple/";

#[derive(Default, Deserialize)]
struct SatSettings {
    python: Option<Registry>,
}

fn default_registry(home: &Path) -> Result<Registry> {
    let path = home.join("sat.toml");
    let settings = match fs::read_to_string(path) {
        Ok(text) => toml::from_str::<SatSettings>(&text).context("invalid SAT_HOME/sat.toml")?,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => SatSettings::default(),
        Err(e) => return Err(e.into()),
    };
    resolve_registry(settings.python.unwrap_or_else(|| Registry {
        index_url: Some(DEFAULT_INDEX.to_owned()),
        index_url_env: None,
        extra_index_urls: vec![],
    }))
}

fn registry(name: &str, local_catalog: bool) -> Result<Registry> {
    let path = crate::config::home()?.join("python-registries.toml");
    if local_catalog && name == "pypi" && !path.try_exists()? {
        return Ok(Registry {
            index_url: Some("https://pypi.org/simple".into()),
            index_url_env: None,
            extra_index_urls: vec![],
        });
    }
    let text = fs::read_to_string(&path).with_context(|| {
        format!(
            "read {}; configure Python registries in SAT_HOME/python-registries.toml",
            path.display()
        )
    })?;
    let config: Config = toml::from_str(&text).context("invalid python-registries.toml")?;
    let item = config
        .registries
        .get(name)
        .context("Python registry is not configured")?
        .clone();
    resolve_registry(item)
}

fn resolve_registry(mut item: Registry) -> Result<Registry> {
    if let Some(env) = &item.index_url_env {
        item.index_url =
            Some(std::env::var(env).with_context(|| format!("set {env} for the Python registry"))?);
    }
    for url in item.index_url.iter().chain(item.extra_index_urls.iter()) {
        ensure!(
            url::Url::parse(url).is_ok_and(|url| url.scheme() == "https" && url.has_host()),
            "Python registry URLs must use HTTPS"
        );
    }
    ensure!(
        item.index_url.is_some(),
        "registry needs index_url or index_url_env"
    );
    Ok(item)
}

const PIP_TARGET: &[&str] = &[
    "--platform",
    "wasip2_sdk34_wasm32",
    "--python-version",
    "3.14",
    "--implementation",
    "cp",
    "--abi",
    "cp314",
];
pub(crate) const DESCRIPTION: &str = "Python environment built for WASI.";

/// Read the installed snapshot, including transitive dependencies. Do not
/// consult the index or import any Python code to discover versions.
pub fn freeze(home: &Path, name: &str) -> Result<Vec<String>> {
    let component = crate::registry::python_venv_component(home, name)?;
    frozen_packages(&component).with_context(|| format!("reading packages in {name}"))
}

fn frozen_packages(component: &[u8]) -> Result<Vec<String>> {
    use std::io::Read;
    let Some(mut archive) = crate::package_fs::wheel_archive(component)? else {
        return Ok(Vec::new());
    };
    let mut pins = std::collections::BTreeMap::new();
    let mut expanded = 0u64;
    for index in 0..archive.len() {
        let file = archive.by_index(index)?;
        expanded = expanded.saturating_add(file.size());
        ensure!(
            expanded <= crate::package_fs::MAX_ARCHIVE as u64,
            "expanded package archive too large"
        );
        let path = std::str::from_utf8(file.name_raw())?;
        let Some(root) = path.strip_suffix(".dist-info/METADATA") else {
            continue;
        };
        if root.contains('/') {
            continue; // Vendored distributions are not installed at the site root.
        }
        let size = file.size();
        ensure!(size <= 8 * 1024 * 1024, "wheel metadata too large");
        let mut metadata = String::new();
        file.take(size + 1).read_to_string(&mut metadata)?;
        ensure!(
            metadata.len() as u64 == size,
            "incorrect wheel metadata size"
        );
        let (name, version) = distribution_identity(&metadata)?;
        let key = name
            .split(['-', '_', '.'])
            .filter(|s| !s.is_empty())
            .collect::<Vec<_>>()
            .join("-")
            .to_ascii_lowercase();
        ensure!(
            pins.insert(key, format!("{name}=={version}")).is_none(),
            "duplicate distribution {name}"
        );
    }
    ensure!(
        !pins.is_empty(),
        "package archive contains no distribution metadata"
    );
    Ok(pins.into_values().collect())
}

fn distribution_identity(metadata: &str) -> Result<(&str, &str)> {
    let mut name = None;
    let mut version = None;
    for line in metadata.lines().take_while(|line| !line.is_empty()) {
        let Some((header, value)) = line.split_once(':') else {
            continue;
        };
        if header.eq_ignore_ascii_case("Name") {
            ensure!(
                name.replace(value.trim()).is_none(),
                "duplicate distribution name"
            );
        } else if header.eq_ignore_ascii_case("Version") {
            ensure!(
                version.replace(value.trim()).is_none(),
                "duplicate distribution version"
            );
        }
    }
    let name = name.context("missing distribution name")?;
    let version = version.context("missing distribution version")?;
    // The output may be used directly as a requirements file. Never emit
    // options, URLs, markers, comments or terminal escapes from a wheel.
    ensure!(
        name.as_bytes()
            .first()
            .is_some_and(u8::is_ascii_alphanumeric)
            && name
                .as_bytes()
                .last()
                .is_some_and(u8::is_ascii_alphanumeric)
            && name
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b)),
        "invalid distribution name"
    );
    ensure!(
        !version.is_empty()
            && version
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b".+!-_".contains(&b)),
        "invalid distribution version"
    );
    Ok((name, version))
}

fn python() -> &'static str {
    if cfg!(windows) { "python" } else { "python3" }
}

fn clean_bootstrap_env(command: &mut Command) {
    command
        .env_clear()
        .env("PATH", std::env::var_os("PATH").unwrap_or_default());
    #[cfg(windows)]
    for key in ["SYSTEMROOT", "WINDIR", "TEMP", "TMP"] {
        if let Some(value) = std::env::var_os(key) {
            command.env(key, value);
        }
    }
}

fn builder_metadata(root: &Path) -> Option<PathBuf> {
    let mut sites = Vec::new();
    if let Ok(entries) = fs::read_dir(root.join("lib")) {
        for entry in entries.flatten() {
            if entry.file_name().to_string_lossy().starts_with("python3.") {
                sites.push(entry.path().join("site-packages"));
            }
        }
    }
    sites.push(root.join("Lib/site-packages"));
    sites
        .into_iter()
        .map(|site| {
            site.join(format!(
                "componentize_py-{COMPONENTIZE_PY_VERSION}.dist-info/METADATA"
            ))
        })
        .find(|path| path.is_file())
}

fn builder_python_version(root: &Path, metadata: &Path) -> Result<std::ffi::OsString> {
    if let Some(version) = metadata
        .parent()
        .and_then(Path::parent)
        .and_then(Path::parent)
        .and_then(Path::file_name)
        .filter(|name| name.to_string_lossy().starts_with("python3."))
    {
        return Ok(version.to_os_string());
    }
    #[cfg(windows)]
    let python_exe = root.join("Scripts/python.exe");
    #[cfg(not(windows))]
    let python_exe = root.join("bin/python");
    let mut command = Command::new(python_exe);
    clean_bootstrap_env(&mut command);
    let output = command
        .args([
            "-c",
            "import sys; print(f'python{sys.version_info.major}.{sys.version_info.minor}')",
        ])
        .output()
        .context("read componentize-py builder Python version")?;
    ensure!(
        output.status.success(),
        "could not read builder Python version"
    );
    Ok(String::from_utf8(output.stdout)?.trim().into())
}

fn builder() -> Result<(PathBuf, PathBuf)> {
    if let Some(path) = std::env::var_os("SAT_COMPONENTIZE_PY") {
        let exe = PathBuf::from(path);
        ensure!(exe.is_file(), "SAT_COMPONENTIZE_PY is not a file");
        let root = exe
            .parent()
            .and_then(Path::parent)
            .context("componentize-py must be under a builder bin directory")?
            .to_path_buf();
        ensure!(
            builder_metadata(&root).is_some(),
            "SAT_COMPONENTIZE_PY must point to componentize-py {COMPONENTIZE_PY_VERSION}"
        );
        return Ok((exe, root));
    }
    for ancestor in std::env::current_exe()?.ancestors() {
        let root = ancestor.join("external_tools/python/target/builder");
        #[cfg(windows)]
        let exe = root.join("Scripts/componentize-py.exe");
        #[cfg(not(windows))]
        let exe = root.join("bin/componentize-py");
        if exe.is_file() && builder_metadata(&root).is_some() {
            return Ok((exe, root));
        }
    }

    // Provision the pinned host-side builder as part of the SAT command.
    // This bootstrap uses public PyPI only and does not read package registry credentials.
    let root = crate::config::home()?.join(format!(
        ".cache/python-build-tools/componentize-py-{COMPONENTIZE_PY_VERSION}"
    ));
    #[cfg(windows)]
    let exe = root.join("Scripts/componentize-py.exe");
    #[cfg(not(windows))]
    let exe = root.join("bin/componentize-py");
    if !exe.is_file() || builder_metadata(&root).is_none() {
        if root.exists() {
            fs::remove_dir_all(&root).context("remove incomplete componentize-py builder")?;
        }
        if let Some(parent) = root.parent() {
            fs::create_dir_all(parent)?;
        }
        let mut create = Command::new(python());
        clean_bootstrap_env(&mut create);
        create.args(["-m", "venv"]).arg(&root);
        run(&mut create, "componentize-py builder environment setup")?;
        #[cfg(windows)]
        let python_exe = root.join("Scripts/python.exe");
        #[cfg(not(windows))]
        let python_exe = root.join("bin/python");
        let mut install = Command::new(python_exe);
        clean_bootstrap_env(&mut install);
        install.args([
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "--no-input",
            "install",
            "--only-binary=:all:",
            "--index-url",
            "https://pypi.org/simple",
            &format!("componentize-py=={COMPONENTIZE_PY_VERSION}"),
        ]);
        run(&mut install, "pinned componentize-py builder installation")?;
    }
    ensure!(
        exe.is_file() && builder_metadata(&root).is_some(),
        "failed to provision componentize-py {COMPONENTIZE_PY_VERSION}"
    );
    Ok((exe, root))
}

fn run(command: &mut Command, label: &str) -> Result<()> {
    let timeout = std::env::var("SAT_PYTHON_BUILD_TIMEOUT_SECS")
        .ok()
        .and_then(|s| s.parse::<u64>().ok())
        .unwrap_or(600);
    let mut child = command
        .stdin(Stdio::null())
        .spawn()
        .with_context(|| format!("start {label}"))?;
    let started = Instant::now();
    loop {
        if let Some(status) = child.try_wait()? {
            ensure!(status.success(), "{label} failed with {status}");
            return Ok(());
        }
        if started.elapsed() >= Duration::from_secs(timeout) {
            let _ = child.kill();
            let _ = child.wait();
            bail!("{label} exceeded the {timeout}s build timeout");
        }
        thread::sleep(Duration::from_millis(100));
    }
}

fn valid_module(s: &str) -> bool {
    !s.is_empty()
        && s.chars()
            .next()
            .is_some_and(|c| c == '_' || c.is_ascii_alphabetic())
        && s.chars().all(|c| c == '_' || c.is_ascii_alphanumeric())
}
fn import_names(site: &Path) -> Result<Vec<String>> {
    let mut names = std::collections::BTreeSet::new();
    let mut hints = std::collections::BTreeSet::new();
    let mut installed = std::collections::BTreeSet::new();
    for entry in fs::read_dir(site)? {
        let entry = entry?;
        let path = entry.path();
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.ends_with(".dist-info") {
            if let Ok(contents) = fs::read_to_string(path.join("top_level.txt")) {
                for n in contents.lines().map(str::trim).filter(|n| !n.is_empty()) {
                    if valid_module(n) {
                        hints.insert(n.to_string());
                    }
                }
            }
        } else if path.is_dir() && valid_module(&name) {
            // A namespace directory may be named by top_level.txt as well.
            if path.join("__init__.py").is_file() {
                names.insert(name.clone());
            }
            installed.insert(name);
        } else if let Some(n) = name.strip_suffix(".py").filter(|n| valid_module(n)) {
            names.insert(n.to_string());
        } else if name.ends_with(".so") || name.ends_with(".pyd") {
            let n = name.split('.').next().unwrap();
            if valid_module(n) {
                installed.insert(n.to_string());
            }
        }
    }
    names.extend(hints.intersection(&installed).cloned());
    Ok(names.into_iter().collect())
}
// A PEP 420 wheel may contain only nested .py files and no top_level.txt.
// Leave these imports lazy. Do not execute arbitrary namespace names as hooks.
fn has_lazy_python(site: &Path) -> Result<bool> {
    let mut pending = vec![site.to_owned()];
    while let Some(dir) = pending.pop() {
        for entry in fs::read_dir(&dir)? {
            let entry = entry?;
            let ty = entry.file_type()?;
            let name = entry.file_name();
            let name = name.to_string_lossy();
            if ty.is_dir() && valid_module(&name) {
                pending.push(entry.path());
            } else if ty.is_file()
                && ((dir == site && name.ends_with(".pth"))
                    || name.strip_suffix(".py").is_some_and(valid_module))
            {
                return Ok(true);
            }
        }
    }
    Ok(false)
}

fn wheel_fingerprint(dir: &Path) -> Result<String> {
    let mut entries = fs::read_dir(dir)?.collect::<std::result::Result<Vec<_>, _>>()?;
    entries.sort_by_key(|entry| entry.file_name());
    let mut hash = Sha256::new();
    for entry in entries {
        ensure!(
            entry.path().is_file(),
            "unexpected directory in wheel download output"
        );
        hash.update(entry.file_name().to_string_lossy().as_bytes());
        hash.update(Sha256::digest(fs::read(entry.path())?));
    }
    Ok(format!("{:x}", hash.finalize()))
}

fn cache_key(
    requirements: &[String],
    registry_name: &str,
    index: &str,
    wheels: &str,
    name: &str,
    local_packages: bool,
    builder_digest: &[u8],
) -> String {
    let mut normalized = requirements.to_vec();
    normalized.sort();
    let mut hash = Sha256::new();
    hash.update(b"sat-python-venv-v7;python=3.14;");
    hash.update(builder_digest);
    hash.update(name.as_bytes());
    hash.update(registry_name.as_bytes());
    hash.update(Sha256::digest(index.as_bytes()));
    for req in normalized {
        hash.update(req.as_bytes());
        hash.update([0]);
    }
    hash.update(wheels.as_bytes());
    for (path, contents) in PYTHON_INPUTS {
        hash.update(path.as_bytes());
        hash.update([0]);
        hash.update(Sha256::digest(contents));
    }
    hash.update(include_bytes!("python_package_resources.py"));
    hash.update(include_bytes!("local_wheels.py"));
    hash.update(include_bytes!("extension_scope.rs"));
    hash.update(include_bytes!(concat!(
        env!("OUT_DIR"),
        "/python_runtime_exports.txt"
    )));
    if local_packages {
        hash.update(b"local-python-packages-v1");
    }
    format!("{:x}", hash.finalize())
}

const IMPORT_WARNINGS: &str = "sat.python.import-warnings.v1";
const REPORT_LIMIT: usize = 1024 * 1024;
type ImportErrors = std::collections::BTreeMap<String, String>;

// Keep diagnostics with the exact cached component. The guest can replace
// paths inside /0, so only read the original descriptor held by the host.
fn save_import_warnings(bytes: &mut Vec<u8>, report: fs::File, owners: &Path) -> Result<()> {
    use std::io::Read;
    use wasm_encoder::Encode;

    let mut data = Vec::new();
    report
        .take(REPORT_LIMIT as u64 + 1)
        .read_to_end(&mut data)?;
    let errors = serde_json::from_slice::<ImportErrors>(&data).ok();
    let mut messages = Vec::new();
    if let Some(errors) = errors.filter(|_| data.len() <= REPORT_LIMIT) {
        if errors.is_empty() {
            return Ok(());
        }
        let owners: ImportErrors = serde_json::from_slice(&fs::read(owners)?)?;
        for (module, reason) in errors {
            let label = match owners.get(&module) {
                Some(dist) => format!("{module} ({dist})"),
                None => module,
            };
            messages.push(format!("could not import {label}: {reason}"));
        }
    } else {
        messages.push("dependency import report was invalid or too large".to_owned());
    }
    let encoded = serde_json::to_vec(&messages)?;
    bytes.push(0);
    wasm_encoder::CustomSection {
        name: IMPORT_WARNINGS.into(),
        data: encoded.as_slice().into(),
    }
    .encode(bytes);
    Ok(())
}

fn warning_lines(bytes: &[u8]) -> Result<Vec<String>> {
    let Some(data) = crate::package_fs::custom_section(bytes, IMPORT_WARNINGS)? else {
        return Ok(Vec::new());
    };
    ensure!(data.len() <= 2 * REPORT_LIMIT, "import report too large");
    let messages: Vec<String> = serde_json::from_slice(data)?;
    let mut lines = Vec::new();
    for message in messages.iter().take(100) {
        // Exception text is guest-controlled. Do not emit terminal commands,
        // new log lines or bidirectional formatting controls.
        let mut line = String::new();
        for ch in message.chars().take(1200) {
            match ch {
                '\'' | '"' | '\\' => line.push(ch),
                _ => line.extend(ch.escape_debug()),
            }
        }
        lines.push(line);
    }
    if messages.len() > lines.len() {
        lines.push(format!(
            "{} more import warnings omitted",
            messages.len() - lines.len()
        ));
    }
    Ok(lines)
}

pub fn warn_deferred_imports(bytes: &[u8]) {
    match warning_lines(bytes) {
        Ok(lines) => {
            for line in lines {
                eprintln!("warning: {line}");
            }
        }
        Err(_) => eprintln!("warning: could not read dependency import diagnostics"),
    }
}

pub fn build(
    requirements: &[String],
    name: &str,
    registry_name: Option<&str>,
    packages_dir: Option<&Path>,
    wheels_dir: Option<&Path>,
    defer_import: &[String],
) -> Result<(Vec<u8>, crate::metadata::ToolMetadata)> {
    ensure!(
        crate::metadata::valid_name(name) && !crate::metadata::RESERVED.contains(&name),
        "invalid Python environment name"
    );
    let standalone = requirements.is_empty();
    ensure!(
        !standalone || defer_import.is_empty(),
        "--defer-import requires a requested wheel"
    );
    ensure!(
        !standalone || (registry_name.is_none() && packages_dir.is_none() && wheels_dir.is_none()),
        "package sources require at least one requirement"
    );
    for requirement in requirements {
        ensure!(
            !requirement.starts_with('-'),
            "requirements must be package specifiers, not pip options"
        );
        ensure!(
            !requirement.contains("://") && !requirement.contains(" @ "),
            "direct package URLs are not allowed; use a configured registry"
        );
        ensure!(
            !requirement.contains(['\n', '\r']),
            "each requirement must be a single line"
        );
    }
    let packages = if standalone {
        None
    } else if let Some(dir) = wheels_dir {
        ensure!(dir.is_dir(), "--wheels-dir must be a directory");
        Some(dir.canonicalize()?)
    } else {
        packages_dir
            .map(Path::to_owned)
            .or_else(|| std::env::var_os("SAT_PYTHON_PACKAGES").map(PathBuf::from))
    };
    let registry = match (
        registry_name,
        packages.is_some(),
        standalone || wheels_dir.is_some(),
    ) {
        (_, _, true) => Registry {
            index_url: None,
            index_url_env: None,
            extra_index_urls: vec![],
        },
        (Some(id), local, _) => registry(id, local)?,
        (None, true, _) => registry("pypi", true)?,
        (None, false, _) => default_registry(&crate::config::home()?)?,
    };
    let root = scratch()?;
    // Explicit overrides take priority, including in offline workers.
    let embedded = SDK_BUILDER.filter(|_| std::env::var_os("SAT_COMPONENTIZE_PY").is_none());
    let (componentizer, pyver) = if embedded.is_some() {
        (root.0.join("componentize-py"), "python3.14".into())
    } else {
        let (exe, builder_root) = builder()?;
        let info = builder_metadata(&builder_root)
            .context("Python environment builds require the pinned componentize-py builder")?;
        (exe, builder_python_version(&builder_root, &info)?)
    };
    let wheels = root.0.join("wheels");
    let venv = root.0.join("venv");
    let site = venv.join("lib").join(pyver).join("site-packages");
    let work = root.0.join("work");
    fs::create_dir_all(&wheels)?;
    fs::create_dir_all(&site)?;
    fs::create_dir_all(&work)?;

    let mut normalized_requirements = requirements.to_vec();
    normalized_requirements.sort();
    let mut download = Command::new(python());
    if let Some(folder) = &packages {
        download.args(["-I", "-c", include_str!("local_wheels.py")]);
        if wheels_dir.is_some() {
            download.arg("--wheels-dir");
        }
        download
            .arg(folder)
            .arg(&wheels)
            .arg(root.0.join("sources.zip"))
            .args(requirements)
            .env(
                "SAT_WHEEL_INDEX",
                registry.index_url.as_deref().unwrap_or_default(),
            )
            .env("SAT_WHEEL_EXTRA", registry.extra_index_urls.join("\n"));
        run(&mut download, "local Python package resolution")?;
        // The wheel fingerprint already covers the resolved files. The same
        // wheels can require different strict imports depending on the roots.
        normalized_requirements = vec![fs::read_to_string(root.0.join("sources.json"))?];
    } else if !standalone {
        download
            .args([
                "-I",
                "-m",
                "pip",
                "--isolated",
                "download",
                "--only-binary=:all:",
            ])
            .args(PIP_TARGET)
            .arg("--dest")
            .arg(&wheels)
            .arg("--index-url")
            .arg(registry.index_url.as_deref().unwrap());
        for url in registry.extra_index_urls {
            download.arg("--extra-index-url").arg(url);
        }
        download.args(&normalized_requirements);
        run(&mut download, "wheel-only Python dependency download")?;
    }

    let wheels_hash = wheel_fingerprint(&wheels)?;
    let builder_digest = match embedded {
        Some(bytes) => Sha256::digest(bytes),
        None => Sha256::digest(
            fs::read(&componentizer)
                .with_context(|| format!("read componentizer {}", componentizer.display()))?,
        ),
    };
    let cache = crate::config::home()?.join(".cache/python-venv");
    fs::create_dir_all(&cache)?;
    // Validate before the cache lookup. A lenient build must never satisfy
    // a later strict request for the same wheels, or vice versa.
    let mut required = std::collections::BTreeSet::<String>::new();
    if !standalone {
        required = serde_json::from_slice(&fs::read(root.0.join("sources.json"))?)?;
        for name in defer_import
            .iter()
            .collect::<std::collections::BTreeSet<_>>()
        {
            ensure!(
                required.remove(name),
                "--defer-import {name} is not a top-level module of a requested wheel"
            );
        }
        normalized_requirements.push(format!("required:{}", serde_json::to_string(&required)?));
    }
    let key = cache_key(
        &normalized_requirements,
        registry_name.unwrap_or("default"),
        registry.index_url.as_deref().unwrap_or("local-wheels"),
        &wheels_hash,
        name,
        packages.is_some(),
        &builder_digest,
    );
    let cached = cache.join(format!("{key}.wasm"));
    let metadata = crate::metadata::ToolMetadata::parse(&format!(
        "name = \"{name}\"\nversion = \"0.1.0\"\ndescription = \"{DESCRIPTION}\"\nentrypoint = \"run\"\nexactly_one_of = [\"code\", \"script\", \"module\"]\n\n[[arguments]]\nname = \"script\"\nhelp = \"Python file to execute (requires a read grant).\"\n\n[options.code]\nshort = \"c\"\nhelp = \"Python code to execute.\"\n\n[options.module]\nshort = \"m\"\nhelp = \"Run a Python module and pass it the remaining arguments.\"\ntake_remaining = true\n"
    ))?;
    let compilation_cache = crate::config::home()?.join(".cache");
    if let Ok(bytes) = fs::read(&cached)
        && crate::runtime::LoadedTool::load_with_cache(
            &bytes,
            metadata.clone(),
            Some(&compilation_cache),
        )
        .is_ok()
    {
        return Ok((bytes, metadata));
    }

    if !standalone && packages.is_none() {
        let mut bundle = Command::new(python());
        bundle
            .args(["-I", "-c", include_str!("local_wheels.py"), "--registry"])
            .arg(&wheels)
            .arg(root.0.join("sources.zip"))
            .args(requirements);
        run(&mut bundle, "validate and bundle registry wheels")?;
    }

    let modules = if standalone {
        None
    } else {
        let mut install = Command::new(python());
        install
            .args([
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--no-index",
                "--only-binary=:all:",
                "--no-compile",
                "--no-deps",
                "--target",
            ])
            .arg(&site)
            .args(PIP_TARGET);
        if packages.is_some() {
            // Only local catalogs can contain the SDK 27 NumPy port or legacy artifacts.
            install.args([
                "--platform",
                "wasip2_sdk27_wasm32",
                "--platform",
                "wasm32_wasi",
            ]);
        }
        // Both resolvers already selected dependencies. Install only the validated files.
        for entry in fs::read_dir(&wheels)? {
            install.arg(entry?.path());
        }
        run(&mut install, "Python wheel installation")?;
        crate::extension_scope::isolate(&site)?;
        let modules = import_names(&site)?;
        ensure!(
            !modules.is_empty() || has_lazy_python(&site)?,
            "downloaded wheels expose no importable modules or Python startup hooks"
        );
        fs::write(
            work.join("sat_package_resources.py"),
            include_str!("python_package_resources.py"),
        )?;
        let (direct, dependencies): (Vec<_>, Vec<_>) = modules
            .into_iter()
            .partition(|name| required.contains(name));
        Some((direct, dependencies))
    };

    // Keep host Python isolated from wheel .pth hooks, modules, and native
    // libraries. Only the guest builder receives the site as its virtualenv.
    let template = root.0.join("template");
    for (name, bytes) in PYTHON_INPUTS {
        let file = template.join(name);
        fs::create_dir_all(file.parent().unwrap())?;
        fs::write(file, bytes)?;
    }
    fs::write(template.join("modules.json"), serde_json::to_vec(&modules)?)?;
    let report = if standalone {
        None
    } else {
        Some(fs::File::create_new(work.join(".sat-imports.json"))?)
    };
    let stdlib = fs::File::create_new(work.join(".sat-stdlib.zip"))?;
    if let Some(bytes) = embedded {
        // Only on cache miss, in private scratch outside the guest import roots.
        // Never reuse an executable from a writable cache.
        fs::write(&componentizer, bytes)?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&componentizer, fs::Permissions::from_mode(0o700))?;
        }
    }
    let raw = root.0.join("python.raw.wasm");
    let mut command = Command::new(python());
    clean_bootstrap_env(&mut command);
    command
        .current_dir(&work)
        .arg("-I")
        .arg(template.join("build.py"))
        .arg("--componentize")
        .arg(componentizer.canonicalize()?)
        .arg(&venv)
        .arg(&site)
        .arg(&raw);
    run(&mut command, "WASI Python componentization")?;
    let mut bytes = fs::read(raw)?;
    crate::package_fs::append_stdlib(&mut bytes, stdlib)?;
    if let Some(report) = report {
        save_import_warnings(&mut bytes, report, &root.0.join("owners.json"))?;
        crate::package_fs::append(&mut bytes, &fs::read(root.0.join("sources.zip"))?)?;
    }
    crate::runtime::LoadedTool::load_with_cache(&bytes, metadata.clone(), Some(&compilation_cache))
        .context("generated Python component failed SAT validation")?;
    let mut output = tempfile::NamedTempFile::new_in(&cache)?;
    std::io::Write::write_all(&mut output, &bytes)?;
    output.persist(cached)?;
    Ok((bytes, metadata))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn component_with_metadata(entries: &[(&str, &str)]) -> Result<Vec<u8>> {
        use std::io::{Cursor, Write};
        let mut zip = zip::ZipWriter::new(Cursor::new(Vec::new()));
        for &(name, contents) in entries {
            zip.start_file(name, zip::write::SimpleFileOptions::default())?;
            zip.write_all(contents.as_bytes())?;
        }
        let mut component = wat::parse_str("(component)")?;
        crate::package_fs::append(&mut component, &zip.finish()?.into_inner())?;
        Ok(component)
    }

    #[test]
    fn freeze_reads_only_top_level_metadata_and_sorts_by_project() -> Result<()> {
        let component = component_with_metadata(&[
            (
                "Zebra-2.dist-info/METADATA",
                "Name: Zebra\r\nVersion: 2\r\n",
            ),
            (
                "alpha_pkg-1.dist-info/METADATA",
                "name: alpha.pkg\nVersion: 1!1.0rc1+sdk.34\n\nName: ignored",
            ),
            (
                "alpha/vendor/other.dist-info/METADATA",
                "Name: other\nVersion: 99",
            ),
            ("startup.pth", "import bad_module"),
        ])?;
        assert_eq!(
            frozen_packages(&component)?,
            ["alpha.pkg==1!1.0rc1+sdk.34", "Zebra==2"]
        );
        Ok(())
    }

    #[test]
    fn freeze_rejects_bad_metadata_and_duplicate_projects() -> Result<()> {
        for metadata in [
            "Name: demo\n\nVersion: 1",
            "Name: --index-url\nVersion: 2",
            "Name: demo\nVersion: 1 --extra-index-url",
            "Name: demo\nVersion: 1\nVersion: 2",
        ] {
            let bytes = component_with_metadata(&[("demo-1.dist-info/METADATA", metadata)])?;
            assert!(frozen_packages(&bytes).is_err());
        }
        let bytes = component_with_metadata(&[
            ("a_b-1.dist-info/METADATA", "Name: a-b\nVersion: 1"),
            ("a_b-2.dist-info/METADATA", "Name: A_B\nVersion: 2"),
        ])?;
        assert!(frozen_packages(&bytes).is_err());
        assert!(frozen_packages(b"bad").is_err());
        assert!(frozen_packages(&wat::parse_str("(component)")?).is_err());
        Ok(())
    }

    #[test]
    fn standalone_environment_has_no_pins() -> Result<()> {
        use std::io::Write;
        let mut component = wat::parse_str("(component)")?;
        let mut stdlib = tempfile::NamedTempFile::new()?;
        stdlib.write_all(b"stdlib")?;
        crate::package_fs::append_stdlib(&mut component, stdlib.reopen()?)?;
        assert!(frozen_packages(&component)?.is_empty());
        Ok(())
    }

    #[test]
    fn cached_import_warnings_are_single_line_and_use_the_original_file() -> Result<()> {
        let home = tempfile::tempdir()?;
        let path = home.path().join("report");
        let owners = home.path().join("owners");
        fs::write(&owners, r#"{"gui":"helper==1.0"}"#)?;
        fs::write(&path, r#"{"gui":"ModuleNotFoundError: 'tk'\n\u001b[31m"}"#)?;
        let report = fs::File::open(&path)?;
        fs::rename(&path, home.path().join("old"))?;
        fs::write(&path, r#"{"replaced":"bad"}"#)?;
        let mut bytes = b"\0asm\x0d\0\x01\0".to_vec();
        assert!(warning_lines(&bytes)?.is_empty());
        save_import_warnings(&mut bytes, report, &owners)?;
        let lines = warning_lines(&bytes)?;
        assert_eq!(lines.len(), 1);
        assert!(lines[0].contains("gui (helper==1.0): ModuleNotFoundError: 'tk'"));
        assert!(!lines[0].chars().any(char::is_control));
        Ok(())
    }

    #[test]
    fn namespace_only_wheels_do_not_need_preload_hints() -> Result<()> {
        let root = tempfile::tempdir()?;
        let site = root.path();
        fs::create_dir_all(site.join("demo/nested"))?;
        fs::write(site.join("demo/nested/data.txt"), "")?;
        assert!(!has_lazy_python(site)?);
        fs::write(site.join("demo/nested/tool.py"), "")?;
        assert!(import_names(site)?.is_empty());
        assert!(has_lazy_python(site)?);
        Ok(())
    }

    #[test]
    fn only_preload_present_modules() -> Result<()> {
        let root = tempfile::tempdir()?;
        let site = root.path();
        let info = site.join("demo-1.dist-info");
        fs::create_dir(&info)?;
        fs::write(
            info.join("top_level.txt"),
            "gone\nnative\nnamespace\n../bad\n",
        )?;
        fs::write(site.join("native.cpython-314-wasm32-wasi.so"), "")?;
        fs::create_dir(site.join("namespace"))?;
        fs::create_dir(site.join("regular"))?;
        fs::write(site.join("regular/__init__.py"), "")?;
        fs::write(site.join("helper.py"), "")?;
        assert_eq!(
            import_names(site)?,
            ["helper", "namespace", "native", "regular"]
        );
        Ok(())
    }

    #[test]
    fn default_index_and_override() {
        let home = tempfile::tempdir().unwrap();
        let index = || default_registry(home.path()).map(|r| r.index_url.unwrap());
        assert_eq!(index().unwrap(), DEFAULT_INDEX);
        let path = home.path().join("sat.toml");
        fs::write(&path, "[python]\nindex_url = 'https://example.org/simple/'").unwrap();
        assert_eq!(index().unwrap(), "https://example.org/simple/");
        fs::write(&path, "[python]\nindex_url = 'http://example.org/'").unwrap();
        assert!(index().is_err());
    }
}
