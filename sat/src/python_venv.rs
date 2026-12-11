//! Build Python components from wheels using componentize-py's Wasmtime guest.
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
    let mut item = config
        .registries
        .get(name)
        .context("Python registry is not configured")?
        .clone();
    if let Some(env) = &item.index_url_env {
        item.index_url = Some(
            std::env::var(env).with_context(|| format!("set {env} for Python registry {name}"))?,
        );
    }
    for url in item.index_url.iter().chain(item.extra_index_urls.iter()) {
        ensure!(
            url.starts_with("https://"),
            "Python registry URLs must use HTTPS"
        );
    }
    ensure!(
        item.index_url.is_some(),
        "registry needs index_url or index_url_env"
    );
    Ok(item)
}

const COMPONENTIZE_PY_VERSION: &str = "0.25.0";
pub(crate) const DESCRIPTION: &str = "Python environment built for WASI.";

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
        let root = ancestor.join("python-example/target/builder");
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
    let root = crate::config::home()?.join(".cache/python-build-tools/componentize-py-0.25.0");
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
            "componentize-py==0.25.0",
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
    for entry in fs::read_dir(site)? {
        let entry = entry?;
        let path = entry.path();
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.ends_with(".dist-info") {
            if let Ok(contents) = fs::read_to_string(path.join("top_level.txt")) {
                for n in contents.lines().map(str::trim).filter(|n| !n.is_empty()) {
                    if valid_module(n) {
                        names.insert(n.to_string());
                    }
                }
            }
        } else if (path.is_dir() && path.join("__init__.py").is_file()) || name.ends_with(".py") {
            let n = name.strip_suffix(".py").unwrap_or(&name);
            if valid_module(n) {
                names.insert(n.to_string());
            }
        }
    }
    Ok(names.into_iter().collect())
}
fn has_python_startup_hook(site: &Path) -> Result<bool> {
    for entry in fs::read_dir(site)? {
        let entry = entry?;
        let name = entry.file_name();
        if name.to_string_lossy().ends_with(".pth") {
            return Ok(true);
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
    hash.update(b"sat-python-venv-v2;python=3.14;componentize-py=0.25.0;");
    hash.update(builder_digest);
    hash.update(name.as_bytes());
    hash.update(registry_name.as_bytes());
    hash.update(Sha256::digest(index.as_bytes()));
    for req in normalized {
        hash.update(req.as_bytes());
        hash.update([0]);
    }
    hash.update(wheels.as_bytes());
    hash.update(include_bytes!("../../python-example/app.py"));
    hash.update(include_bytes!("../../python-example/wit/world.wit"));
    hash.update(include_bytes!("../../python-example/policy.toml"));
    hash.update(include_bytes!("python_package_resources.py"));
    hash.update(include_bytes!("local_wheels.py"));
    if local_packages {
        hash.update(b"local-python-packages-v1");
    }
    format!("{:x}", hash.finalize())
}

pub fn build(
    requirements: &[String],
    name: &str,
    registry_name: &str,
    packages_dir: Option<&Path>,
) -> Result<(Vec<u8>, crate::metadata::ToolMetadata)> {
    ensure!(
        crate::metadata::valid_name(name) && !crate::metadata::RESERVED.contains(&name),
        "invalid Python environment name"
    );
    ensure!(!requirements.is_empty(), "provide at least one requirement");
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
    let packages = packages_dir
        .map(Path::to_owned)
        .or_else(|| std::env::var_os("SAT_PYTHON_PACKAGES").map(PathBuf::from));
    let registry = registry(registry_name, packages.is_some())?;
    let (componentizer, builder_root) = builder()?;
    let builder_metadata = builder_metadata(&builder_root)
        .context("Python environment builds require the pinned componentize-py 0.25.0 builder")?;
    let pyver = builder_python_version(&builder_root, &builder_metadata)?;
    let root = scratch()?;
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
        download
            .args(["-I", "-c", include_str!("local_wheels.py")])
            .arg(folder)
            .arg(&wheels)
            .arg(work.join("sources.zip"))
            .args(requirements)
            .env("SAT_WHEEL_INDEX", registry.index_url.as_deref().unwrap())
            .env("SAT_WHEEL_EXTRA", registry.extra_index_urls.join("\n"));
        run(&mut download, "local Python package resolution")?;
        // The resolved filenames normalize both separate and comma-separated pins.
        normalized_requirements = fs::read_dir(&wheels)?
            .map(|e| e.map(|e| e.file_name().to_string_lossy().into_owned()))
            .collect::<std::io::Result<_>>()?;
    } else {
        download
            .args([
                "-m",
                "pip",
                "--isolated",
                "download",
                "--only-binary=:all:",
                "--platform",
                "any",
                "--python-version",
                "3.14",
                "--implementation",
                "py",
                "--abi",
                "none",
                "--dest",
            ])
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
    let builder_digest = Sha256::digest(
        fs::read(&componentizer)
            .with_context(|| format!("read componentizer {}", componentizer.display()))?,
    );
    let cache = crate::config::home()?.join(".cache/python-venv");
    fs::create_dir_all(&cache)?;
    let key = cache_key(
        &normalized_requirements,
        registry_name,
        registry.index_url.as_deref().unwrap(),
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

    let mut install = Command::new(if cfg!(windows) { "python" } else { "python3" });
    install
        .args([
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--no-compile",
            "--target",
        ])
        .arg(&site)
        .arg("--find-links")
        .arg(&wheels);
    if packages.is_some() {
        install.args([
            "--no-deps",
            "--platform",
            "wasm32_wasi",
            "--python-version",
            "3.14",
            "--implementation",
            "cp",
            "--abi",
            "cp314",
        ]);
        for filename in &normalized_requirements {
            install.arg(wheels.join(filename));
        }
    } else {
        install.args(&normalized_requirements);
    }
    run(&mut install, "Python wheel installation")?;

    let modules = import_names(&site)?;
    ensure!(
        !modules.is_empty() || has_python_startup_hook(&site)?,
        "downloaded wheels expose no importable modules or Python startup hooks"
    );
    let app = include_str!("../../python-example/app.py");
    let imports = modules
        .iter()
        .map(|m| format!("import {m}"))
        .collect::<Vec<_>>()
        .join("\n");
    let app = app.replace("import wit_world", "# Process Python startup hooks from mounted package paths inside the WASI guest.\nimport site\nfor _sat_path in list(sys.path):\n    if _sat_path and __import__('os').path.isdir(_sat_path):\n        site.addsitedir(_sat_path)\n\nimport wit_world");
    if packages.is_none() {
        let mut bundle = Command::new(python());
        bundle
            .args(["-I", "-c", include_str!("local_wheels.py"), "--bundle-only"])
            .arg(&wheels)
            .arg(work.join("sources.zip"));
        run(&mut bundle, "bundle Python module sources")?;
    }
    fs::write(
        work.join("sat_package_resources.py"),
        include_str!("python_package_resources.py"),
    )?;
    let resources = "import sat_package_resources\nsat_package_resources.install()\n";
    fs::write(
        work.join("app.py"),
        format!(
            "{app}\n# Installed package imports are initialized inside the WASI guest.\n{imports}\n{resources}"
        ),
    )?;
    fs::create_dir_all(work.join("wit"))?;
    fs::write(
        work.join("wit/world.wit"),
        include_str!("../../python-example/wit/world.wit"),
    )?;
    let raw = root.0.join("python.raw.wasm");
    let mut command = Command::new(componentizer);
    command
        .env_clear()
        .env("PATH", std::env::var_os("PATH").unwrap_or_default())
        .env("VIRTUAL_ENV", &venv)
        .current_dir(&work)
        .args([
            "-d",
            "wit",
            "-w",
            "python-tool",
            "componentize",
            "-p",
            ".",
            "app",
            "-o",
        ])
        .arg(&raw);
    run(&mut command, "WASI Python componentization")?;
    let bytes = fs::read(raw)?;
    crate::runtime::LoadedTool::load_with_cache(&bytes, metadata.clone(), Some(&compilation_cache))
        .context("generated Python component failed SAT validation")?;
    let mut output = tempfile::NamedTempFile::new_in(&cache)?;
    std::io::Write::write_all(&mut output, &bytes)?;
    output.persist(cached)?;
    Ok((bytes, metadata))
}
