//! Tool registry; archives are data and are never executed at registration.

use crate::{
    config::{self, Configuration, ToolSettings},
    metadata::{self, ToolMetadata},
    runtime,
};
use anyhow::{Context, Result, ensure};
use std::{
    collections::BTreeMap,
    fs,
    io::{BufRead, Read, Write},
    path::{Path, PathBuf},
};

const REQUIRED_PACKAGE_FILES: [&str; 3] = ["tool.wasm", "tool.toml", "defaults.toml"];
const OPTIONAL_PACKAGE_FILES: [&str; 1] = ["THIRD_PARTY_NOTICES.txt"];

pub fn registered_tool_names(home: &Path) -> Result<Vec<String>> {
    let root = home.join("tools");
    if !root.exists() {
        return Ok(vec![]);
    }
    let mut names = vec![];
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        if entry.file_type()?.is_dir() && entry.path().join("tool.toml").is_file() {
            let name = entry.file_name().to_string_lossy().into_owned();
            ensure!(metadata::valid_name(&name), "invalid registered tool name");
            names.push(name);
        }
    }
    names.sort();
    Ok(names)
}

pub fn registered_tool_directory(home: &Path, name: &str) -> Result<PathBuf> {
    ensure!(
        metadata::valid_name(name) && !metadata::RESERVED.contains(&name),
        "invalid tool name"
    );
    let root = home.join("tools");
    let dir = root.join(name);
    let canonical =
        fs::canonicalize(&dir).with_context(|| format!("tool {name} is not registered"))?;
    ensure!(
        canonical.parent() == Some(fs::canonicalize(root)?.as_path())
            && !fs::symlink_metadata(&dir)?.file_type().is_symlink(),
        "invalid tool directory"
    );
    Ok(dir)
}

const IDENTITY_FILE: &str = "installed.sha256";

fn identity(manifest: &[u8], wasm: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    let mut hash = Sha256::new();
    hash.update(b"SAT installed tool v1\0");
    hash.update((manifest.len() as u64).to_le_bytes());
    hash.update(manifest);
    hash.update(wasm);
    format!("{:x}", hash.finalize())
}

fn check_identity(dir: &Path, manifest: &[u8], wasm: &[u8], saved: &ToolSettings) -> Result<()> {
    let installed = match fs::read_to_string(dir.join(IDENTITY_FILE)) {
        Ok(value) => value,
        // Existing installations predate the receipt. Preserve their current configuration.
        Err(err)
            if err.kind() == std::io::ErrorKind::NotFound
                && saved.approved_tool_sha256.is_none() =>
        {
            return Ok(());
        }
        Err(err) => return Err(err.into()),
    };
    let id = identity(manifest, wasm);
    ensure!(
        installed == id,
        "installed tool has changed; reinstall it before running"
    );
    let grants = !saved.file_permissions.read.is_empty()
        || !saved.file_permissions.write.is_empty()
        || saved.http_permissions.deny_http.is_some()
        || saved
            .http_permissions
            .allow_http
            .as_ref()
            .is_some_and(|hosts| !hosts.is_empty())
        || saved.cdp_endpoint.is_some();
    ensure!(
        !grants || saved.approved_tool_sha256.as_ref() == Some(&id),
        "saved permissions were not reviewed for this installed tool; review its settings and installed.sha256 before granting access"
    );
    Ok(())
}

pub fn load(home: &Path, name: &str) -> Result<runtime::LoadedTool> {
    load_for_run(home, name, &ToolSettings::default())
}

pub fn load_for_run(home: &Path, name: &str, saved: &ToolSettings) -> Result<runtime::LoadedTool> {
    let dir = registered_tool_directory(home, name)?;
    let (manifest, metadata) = read_manifest(&dir, name)?;
    let wasm = verified_component(&dir, &manifest, saved)?;
    runtime::LoadedTool::load_with_cache(&wasm, metadata, Some(&home.join(".cache")))
}

fn read_manifest(dir: &Path, name: &str) -> Result<(String, ToolMetadata)> {
    let manifest = fs::read_to_string(dir.join("tool.toml"))?;
    let metadata = ToolMetadata::parse(&manifest)?;
    ensure!(metadata.name == name, "registered tool name mismatch");
    Ok((manifest, metadata))
}

fn verified_component(dir: &Path, manifest: &str, saved: &ToolSettings) -> Result<Vec<u8>> {
    let wasm = fs::read(dir.join("tool.wasm"))?;
    check_identity(dir, manifest.as_bytes(), &wasm, saved)?;
    Ok(wasm)
}

pub fn python_venv_names(home: &Path) -> Result<Vec<String>> {
    let mut names = Vec::new();
    for name in registered_tool_names(home)? {
        let dir = registered_tool_directory(home, &name)?;
        let (_, metadata) =
            read_manifest(&dir, &name).with_context(|| format!("reading manifest for {name}"))?;
        if metadata.description == crate::python_venv::DESCRIPTION {
            names.push(name);
        }
    }
    Ok(names)
}

fn python_venv_manifest(dir: &Path, name: &str) -> Result<String> {
    let (manifest, metadata) = read_manifest(dir, name)?;
    ensure!(
        metadata.description == crate::python_venv::DESCRIPTION,
        "{name} is not a SAT Python environment"
    );
    Ok(manifest)
}

pub(crate) fn python_venv_component(home: &Path, name: &str) -> Result<Vec<u8>> {
    let dir = registered_tool_directory(home, name)?;
    let manifest = python_venv_manifest(&dir, name)?;
    verified_component(&dir, &manifest, &ToolSettings::default())
}

const MIB: u64 = 1024 * 1024;
const MAX_ARCHIVE: u64 = 512 * MIB;
const MAX_ENTRIES: usize = 128;

fn entry_limit(name: &str) -> u64 {
    match name {
        "tool.wasm" => MAX_ARCHIVE,
        "THIRD_PARTY_NOTICES.txt" => 16 * MIB,
        _ => 256 * 1024,
    }
}

fn read_archive_entry(
    files: &mut BTreeMap<String, Vec<u8>>,
    name: &str,
    declared: u64,
    entry: impl Read,
) -> Result<()> {
    ensure!(!files.contains_key(name), "duplicate archive entry {name}");
    ensure!(
        declared <= entry_limit(name),
        "oversized archive entry {name}"
    );
    let mut bytes = vec![];
    entry.take(declared + 1).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 == declared,
        "archive size mismatch for {name}"
    );
    files.insert(name.into(), bytes);
    Ok(())
}

pub fn extract(path: &Path, zip: bool, destination: &Path) -> Result<()> {
    let source = fs::File::open(path)?;
    let info = source.metadata()?;
    ensure!(
        info.is_file() && info.len() <= MAX_ARCHIVE,
        "expected a regular archive of at most 512 MiB"
    );
    let mut files = BTreeMap::new();
    if zip {
        // Iterate the directory without building an unbounded index or merging duplicate names.
        let mut archive = zip::unstable::read::ZipIterable::try_new(source, Default::default())?;
        ensure!(archive.len() <= MAX_ENTRIES, "too many ZIP entries");
        let mut entries = archive.files_with_reader(
            fs::File::open(path)?,
            zip::ZipReadOptions::new().enforce_header_consistency(true),
        )?;
        while let Some(entry) = entries.next() {
            let entry = entry?;
            let name = entry.name()?;
            if let Some(expected) = REQUIRED_PACKAGE_FILES
                .iter()
                .chain(OPTIONAL_PACKAGE_FILES.iter())
                .find(|expected| **expected == name.as_ref())
            {
                let mode = entry.unix_mode().unwrap_or(0o100644) & 0o170000;
                ensure!(
                    !entry.is_dir() && (mode == 0 || mode == 0o100000),
                    "required archive entries must be regular files"
                );
                read_archive_entry(&mut files, expected, entry.size(), entry)?;
            }
        }
    } else {
        let mut archive = tar::Archive::new(source);
        // All supported names fit in a plain header. Avoid allocating extension records.
        for (index, entry) in archive.entries()?.raw(true).enumerate() {
            ensure!(index < MAX_ENTRIES, "too many TAR entries");
            let entry = entry?;
            let name = entry.path_bytes();
            if let Some(expected) = REQUIRED_PACKAGE_FILES
                .iter()
                .chain(OPTIONAL_PACKAGE_FILES.iter())
                .find(|n| n.as_bytes() == name.as_ref())
            {
                ensure!(
                    entry.header().entry_type().is_file(),
                    "required archive entries must be regular files"
                );
                read_archive_entry(&mut files, expected, entry.size(), entry)?;
            }
        }
    }
    for name in REQUIRED_PACKAGE_FILES {
        ensure!(
            files.contains_key(name),
            "archive missing root-level {name}"
        );
    }
    for (name, bytes) in files {
        fs::File::create_new(destination.join(name))?.write_all(&bytes)?;
    }
    Ok(())
}

fn valid_install_name(name: &str) -> bool {
    if !metadata::valid_name(name) || name.len() > 128 || name.starts_with('-') {
        return false;
    }
    let lower = name.to_ascii_lowercase();
    !metadata::RESERVED.contains(&lower.as_str())
        && !matches!(lower.as_str(), "con" | "aux" | "prn" | "nul")
        && !(lower.len() == 4
            && (lower.starts_with("com") || lower.starts_with("lpt"))
            && lower.as_bytes()[3].is_ascii_digit())
}

fn parse_suggested_permissions(text: &str) -> Result<ToolSettings> {
    let mut value: toml::Value = toml::from_str(text)?;
    let root = value
        .as_table_mut()
        .context("defaults must be a TOML table")?;
    ensure!(
        root.keys()
            .all(|k| ["file_permissions", "http_permissions"].contains(&k.as_str())),
        "defaults only support permission tables"
    );
    let file = root
        .entry("file_permissions")
        .or_insert_with(|| toml::Value::Table(Default::default()))
        .as_table_mut()
        .context("file_permissions must be a table")?;
    for name in ["read", "write", "deny-read", "deny-write"] {
        file.entry(name)
            .or_insert_with(|| toml::Value::Array(vec![]));
    }
    root.entry("http_permissions").or_insert_with(|| {
        toml::Value::Table(toml::map::Map::from_iter([(
            "allow-http".into(),
            toml::Value::Array(vec![]),
        )]))
    });
    let settings: ToolSettings = value.try_into()?;
    let files = &settings.file_permissions;
    for rule in files
        .read
        .iter()
        .chain(&files.write)
        .chain(&files.deny_read)
        .chain(&files.deny_write)
        .chain(settings.http_permissions.allow_http.iter().flatten())
        .chain(settings.http_permissions.deny_http.iter().flatten())
    {
        check_display_text(rule)?;
    }
    settings.http_permissions.validate()?;
    Ok(settings)
}

fn check_display_text(text: &str) -> Result<()> {
    ensure!(
        !text.chars().any(|c| c.is_control()
            || matches!(c,
            '\u{061c}' | '\u{200b}'..='\u{200f}' | '\u{2028}'..='\u{202e}' |
            '\u{2060}'..='\u{206f}' | '\u{feff}')),
        "control or directional formatting character in permission suggestion"
    );
    Ok(())
}

fn format_permission_list(value: &Option<Vec<String>>) -> String {
    value
        .as_ref()
        .map(|v| serde_json::to_string(v).unwrap())
        .unwrap_or_else(|| "unset".into())
}

fn prompt_permission_list(
    input: &mut impl BufRead,
    output: &mut impl Write,
    name: &str,
    suggestion: &Option<Vec<String>>,
    http: bool,
) -> Result<Option<Vec<String>>> {
    loop {
        write!(
            output,
            "{name} = {} [Y to accept, array to replace{}]: ",
            format_permission_list(suggestion),
            if http {
                ", unset to disable this list"
            } else {
                ""
            }
        )?;
        output.flush()?;
        let mut line = String::new();
        ensure!(
            input.read_line(&mut line)? != 0,
            "registration cancelled: input ended"
        );
        let line = line.trim();
        if line.eq_ignore_ascii_case("y") {
            return Ok(suggestion.clone());
        }
        if http && line == "unset" {
            return Ok(None);
        }
        if let Ok(table) = toml::from_str::<toml::Table>(&format!("value = {line}")) {
            if let Some(toml::Value::Array(array)) = table.get("value") {
                if array.iter().all(|v| v.is_str()) && table.len() == 1 {
                    return Ok(Some(
                        array
                            .iter()
                            .map(|v| v.as_str().unwrap().to_owned())
                            .collect(),
                    ));
                }
            }
        }
        writeln!(
            output,
            "Enter Y, a TOML array of strings{}, or cancel with Ctrl-C.",
            if http { ", or unset" } else { "" }
        )?;
    }
}

fn review_suggested_permissions(
    mut settings: ToolSettings,
    home: &Path,
    cwd: &Path,
    input: &mut impl BufRead,
    output: &mut impl Write,
) -> Result<ToolSettings> {
    if settings.http_permissions.deny_http.is_some() {
        writeln!(
            output,
            "WARNING: deny-http allows every HTTP host except those listed. An empty deny list allows ALL hosts."
        )?;
    }
    writeln!(
        output,
        "Suggested permissions:\nread = {}\nwrite = {}\ndeny-read = {}\ndeny-write = {}\nallow-http = {}\ndeny-http = {}",
        format_permission_list(&Some(settings.file_permissions.read.clone())),
        format_permission_list(&Some(settings.file_permissions.write.clone())),
        format_permission_list(&Some(settings.file_permissions.deny_read.clone())),
        format_permission_list(&Some(settings.file_permissions.deny_write.clone())),
        format_permission_list(&settings.http_permissions.allow_http),
        format_permission_list(&settings.http_permissions.deny_http)
    )?;
    for (name, value, deny) in [
        ("read", &mut settings.file_permissions.read, false),
        ("write", &mut settings.file_permissions.write, false),
        ("deny-read", &mut settings.file_permissions.deny_read, true),
        (
            "deny-write",
            &mut settings.file_permissions.deny_write,
            true,
        ),
    ] {
        loop {
            let chosen =
                prompt_permission_list(input, output, name, &Some(value.clone()), false)?.unwrap();
            let valid = if deny {
                crate::access::match_patterns(&chosen).map(|_| ())
            } else {
                chosen.iter().try_for_each(|p| {
                    let host = p.split_once("::").map_or(p.as_str(), |(host, _)| host);
                    let path = crate::access::expand_path(host, home, cwd)?;
                    ensure!(path.exists(), "grant path must exist");
                    Ok(())
                })
            };
            match valid {
                Ok(()) => {
                    *value = chosen;
                    break;
                }
                Err(e) => writeln!(output, "Invalid {name}: {e}")?,
            }
        }
    }
    loop {
        settings.http_permissions.allow_http = prompt_permission_list(
            input,
            output,
            "allow-http",
            &settings.http_permissions.allow_http,
            true,
        )?;
        settings.http_permissions.deny_http = prompt_permission_list(
            input,
            output,
            "deny-http",
            &settings.http_permissions.deny_http,
            true,
        )?;
        match settings.http_permissions.validate() {
            Ok(()) => break,
            Err(e) => writeln!(
                output,
                "Invalid HTTP permissions: {e}; revise both HTTP entries."
            )?,
        }
    }
    settings.validate(home, cwd)?;
    Ok(settings)
}

fn verify_archive(path: &Path, expected: &str) -> Result<()> {
    use sha2::{Digest, Sha256};
    let mut hash = Sha256::new();
    let mut file = fs::File::open(path)?.take(MAX_ARCHIVE + 1);
    ensure!(
        std::io::copy(&mut file, &mut hash)? <= MAX_ARCHIVE,
        "archive exceeds 512 MiB"
    );
    let actual = format!("{:x}", hash.finalize());
    ensure!(
        actual.eq_ignore_ascii_case(expected),
        "archive SHA-256 mismatch"
    );
    Ok(())
}

pub async fn register(
    source: &str,
    force: bool,
    home: &Path,
    cwd: &Path,
    input: &mut impl BufRead,
    output: &mut impl Write,
) -> Result<()> {
    register_checked(source, force, None, home, cwd, input, output).await
}

pub async fn register_checked(
    source: &str,
    force: bool,
    expected: Option<&str>,
    home: &Path,
    cwd: &Path,
    input: &mut impl BufRead,
    output: &mut impl Write,
) -> Result<()> {
    if let Some(expected) = expected {
        ensure!(
            expected.len() == 64 && expected.bytes().all(|b| b.is_ascii_hexdigit()),
            "expected a 64-digit SHA-256 value"
        );
    }
    let temporary = tempfile::tempdir()?;
    let url = reqwest::Url::parse(source)
        .ok()
        .filter(|u| matches!(u.scheme(), "http" | "https"));
    let (archive, extension) = if let Some(url) = url {
        let extension = Path::new(url.path())
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("")
            .to_owned();
        ensure!(
            ["tar", "zip"].contains(&extension.as_str()),
            "archive must be .tar or .zip"
        );
        let path = temporary.path().join("download");
        let loopback = match url.host() {
            Some(url::Host::Ipv4(ip)) => ip.is_loopback(),
            Some(url::Host::Ipv6(ip)) => ip.is_loopback(),
            _ => false,
        };
        ensure!(
            url.scheme() == "https" || loopback,
            "remote archives require HTTPS"
        );
        let mut client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(300));
        if url.scheme() == "https" {
            client = client.https_only(true);
        } else {
            client = client
                .no_proxy()
                .redirect(reqwest::redirect::Policy::none());
        }
        let mut response = client.build()?.get(url).send().await?.error_for_status()?;
        ensure!(response.status().is_success(), "archive download failed");
        ensure!(
            response.content_length().unwrap_or(0) <= MAX_ARCHIVE,
            "archive exceeds 512 MiB"
        );
        let mut remaining = MAX_ARCHIVE;
        let mut file = fs::File::create_new(&path)?;
        while let Some(chunk) = response.chunk().await? {
            remaining = remaining
                .checked_sub(chunk.len() as u64)
                .context("archive exceeds 512 MiB")?;
            file.write_all(&chunk)?;
        }
        (path, extension)
    } else {
        let path = PathBuf::from(source);
        ensure!(
            path.is_file(),
            "archive must be a local regular file or HTTP(S) URL"
        );
        let extension = path
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("")
            .to_owned();
        // When pinning local input, extract the private copy we actually hashed.
        let path = if expected.is_some() {
            let staged = temporary.path().join("archive");
            let mut input = fs::File::open(&path)?.take(MAX_ARCHIVE + 1);
            let mut output = fs::File::create_new(&staged)?;
            ensure!(
                std::io::copy(&mut input, &mut output)? <= MAX_ARCHIVE,
                "archive exceeds 512 MiB"
            );
            staged
        } else {
            path
        };
        (path, extension)
    };
    ensure!(
        ["tar", "zip"].contains(&extension.as_str()),
        "archive must be .tar or .zip"
    );
    if let Some(expected) = expected {
        verify_archive(&archive, expected)?;
    }
    extract(&archive, extension == "zip", temporary.path())?;
    let manifest = fs::read_to_string(temporary.path().join("tool.toml"))?;
    let meta = ToolMetadata::parse(&manifest)?;
    let name = meta.name.clone();
    ensure!(valid_install_name(&name), "invalid installation name");
    let tools = home.join("tools");
    let destination = tools.join(&name);
    ensure!(
        !destination.try_exists()? || force,
        "tool {name} already exists; use --force (-f) to overwrite"
    );
    writeln!(output, "Compiling and validating {name} for this host...")?;
    output.flush()?;
    let wasm = fs::read(temporary.path().join("tool.wasm"))?;
    let id = identity(manifest.as_bytes(), &wasm);
    runtime::LoadedTool::load_with_cache(&wasm, meta, Some(&home.join(".cache")))?;
    let suggested =
        parse_suggested_permissions(&fs::read_to_string(temporary.path().join("defaults.toml"))?)?;
    // Validate configuration before prompting or changing any installed state.
    let mut local = Configuration::read(&config::project_config(cwd))?;
    let mut effective = Configuration::effective(home, cwd)?;
    writeln!(
        output,
        "Review permissions for {name} (installed SHA-256 {id})"
    )?;
    let mut chosen = review_suggested_permissions(suggested, home, cwd, input, output)?;
    chosen.approved_tool_sha256 = Some(id.clone());
    effective.tools.insert(name.clone(), chosen.clone());
    let mut installed = registered_tool_names(home)?;
    if !installed.contains(&name) {
        installed.push(name.clone());
    }
    effective.check_aliases(&installed)?;
    local.tools.insert(name.clone(), chosen);
    publish_tool(temporary.path(), &destination, &id, force, || {
        config::save(&config::project_config(cwd), &local)
    })?;
    writeln!(output, "Registered {name} (compiled and ready to run)")?;
    Ok(())
}

fn destination_exists(destination: &Path) -> Result<bool> {
    let existed = match fs::symlink_metadata(destination) {
        Ok(info) => {
            ensure!(info.is_dir(), "refusing to replace a non-directory tool");
            true
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => false,
        Err(e) => return Err(e.into()),
    };
    Ok(existed)
}

/// Fail before resolving or compiling. Publication repeats the check because
/// the registry may change while the environment builds.
pub fn check_environment_install(home: &Path, cwd: &Path, name: &str, replace: bool) -> Result<()> {
    ensure!(valid_install_name(name), "invalid installation name");
    let tools = home.join("tools");
    match fs::symlink_metadata(&tools) {
        Ok(info) => ensure!(info.is_dir(), "expected a real tools directory"),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
        Err(e) => return Err(e.into()),
    }
    let destination = tools.join(name);
    if destination_exists(&destination)? && !replace {
        anyhow::bail!(
            "tool '{name}' already exists. Use --replace to overwrite it or choose another --name"
        );
    }
    check_generated_aliases(home, cwd, name)
}

fn check_generated_aliases(home: &Path, cwd: &Path, name: &str) -> Result<()> {
    let mut installed = registered_tool_names(home)?;
    if !installed.iter().any(|tool| tool == name) {
        installed.push(name.to_owned());
    }
    Configuration::effective(home, cwd)?.check_aliases(&installed)
}

/// Register a locally built and validated environment without granting permissions.
pub fn register_generated(
    bytes: &[u8],
    metadata: &ToolMetadata,
    replace: bool,
    home: &Path,
    cwd: &Path,
) -> Result<()> {
    let manifest = toml::to_string(metadata)?;
    let metadata = ToolMetadata::parse(&manifest)?;
    ensure!(
        valid_install_name(&metadata.name),
        "invalid installation name"
    );
    let id = identity(manifest.as_bytes(), bytes);
    let source = tempfile::tempdir()?;
    fs::write(source.path().join("tool.wasm"), bytes)?;
    fs::write(source.path().join("tool.toml"), manifest)?;
    fs::write(source.path().join("defaults.toml"), "")?;
    check_generated_aliases(home, cwd, &metadata.name)?;
    let destination = home.join("tools").join(&metadata.name);
    publish_tool(source.path(), &destination, &id, replace, || Ok(()))
}

fn publish_tool(
    source: &Path,
    destination: &Path,
    id: &str,
    replace: bool,
    finish: impl FnOnce() -> Result<()>,
) -> Result<()> {
    let tools = destination.parent().context("missing tools directory")?;
    fs::create_dir_all(tools)?;
    ensure!(
        fs::symlink_metadata(tools)?.is_dir(),
        "expected a real tools directory"
    );
    let stage = tempfile::tempdir_in(tools)?;
    let staged_tool = stage.path().join("new");
    fs::create_dir(&staged_tool)?;
    fs::write(staged_tool.join(IDENTITY_FILE), id)?;
    for file in REQUIRED_PACKAGE_FILES {
        fs::copy(source.join(file), staged_tool.join(file))?;
    }
    for file in OPTIONAL_PACKAGE_FILES {
        let path = source.join(file);
        if path.try_exists()? {
            fs::copy(path, staged_tool.join(file))?;
        }
    }
    let backup = stage.path().join("old");
    let existed = destination_exists(destination)?;
    ensure!(!existed || replace, "tool already exists");
    if existed {
        fs::rename(destination, &backup)?;
    }
    if let Err(error) = fs::rename(&staged_tool, destination) {
        if existed {
            fs::rename(&backup, destination)?;
        }
        return Err(error.into());
    }
    if let Err(error) = finish() {
        fs::remove_dir_all(destination)?;
        if existed {
            fs::rename(&backup, destination)?;
        }
        return Err(error);
    }
    Ok(())
}

pub fn unregister(name: &str, home: &Path, cwd: &Path) -> Result<()> {
    unregister_tool(name, home, cwd, false)
}

pub fn unregister_python_venv(name: &str, home: &Path, cwd: &Path) -> Result<()> {
    unregister_tool(name, home, cwd, true)
}

fn unregister_tool(name: &str, home: &Path, cwd: &Path, python_venv_only: bool) -> Result<()> {
    let dir = registered_tool_directory(home, name)?;
    let paths = [home.join("config.toml"), config::project_config(cwd)];
    let mut changes = vec![];
    for path in &paths {
        let mut c = Configuration::read(path)?;
        if c.tools.remove(name).is_some() {
            changes.push((path.clone(), fs::read(path)?, c));
        }
    }
    let temporary = tempfile::tempdir_in(home.join("tools"))?;
    let backup = temporary.path().join("tool");
    fs::rename(&dir, &backup)?;
    if python_venv_only {
        // Earlier Python environments used the same description in their manifests.
        if let Err(error) = python_venv_manifest(&backup, name) {
            fs::rename(&backup, &dir)?;
            return Err(error);
        }
    }
    for (i, (path, _, c)) in changes.iter().enumerate() {
        if let Err(e) = config::save(path, c) {
            for (path, bytes, _) in changes.iter().take(i) {
                fs::write(path, bytes)?;
            }
            fs::rename(&backup, &dir)?;
            return Err(e);
        }
    }
    Ok(())
}

#[cfg(test)]
mod compilation_tests {
    use super::*;

    #[tokio::test]
    async fn registration_compiles_before_first_execution() {
        let temporary = tempfile::tempdir().unwrap();
        let home = temporary.path().join("registry");
        let cwd = temporary.path().join("project");
        fs::create_dir(&cwd).unwrap();
        let archive = temporary.path().join("probe.tar");
        let wasm = wat::parse_str(
            r#"(component
            (core module $m (func (export "run") (result i32) i32.const 0))
            (core instance $i (instantiate $m))
            (func (export "run") (result s32) (canon lift (core func $i "run")))
        )"#,
        )
        .unwrap();
        let mut builder = tar::Builder::new(fs::File::create(&archive).unwrap());
        for (name, bytes) in [
            ("tool.wasm", wasm.as_slice()),
            (
                "tool.toml",
                b"name='probe'\nversion='1'\ndescription='probe'\nentrypoint='run'".as_slice(),
            ),
            ("defaults.toml", b"".as_slice()),
        ] {
            let mut header = tar::Header::new_gnu();
            header.set_size(bytes.len() as u64);
            header.set_mode(0o644);
            header.set_cksum();
            builder.append_data(&mut header, name, bytes).unwrap();
        }
        builder.finish().unwrap();
        let mut output = Vec::new();
        register(
            archive.to_str().unwrap(),
            false,
            &home,
            &cwd,
            &mut std::io::Cursor::new(b"y\ny\ny\ny\ny\ny\n"),
            &mut output,
        )
        .await
        .unwrap();
        assert!(
            String::from_utf8(output)
                .unwrap()
                .contains("compiled and ready to run")
        );
        // A fresh engine loads from the on-disk cache populated by registration.
        let tool = load(&home, "probe").unwrap();
        let cache = tool.compilation_cache.as_ref().unwrap();
        assert!(cache.cache_hits() > 0);
        assert_eq!(cache.cache_misses(), 0);
        tool.run(&[], &ToolSettings::default(), &home, &cwd)
            .await
            .unwrap();
    }
}

#[cfg(test)]
mod archive_tests {
    use super::*;

    #[test]
    fn retains_notices_from_tar_and_zip() -> Result<()> {
        let temp = tempfile::tempdir()?;
        let files = [
            ("tool.wasm", b"component".as_slice()),
            ("tool.toml", b"metadata".as_slice()),
            ("defaults.toml", b"defaults".as_slice()),
            (
                "THIRD_PARTY_NOTICES.txt",
                b"upstream copyright and license".as_slice(),
            ),
        ];
        let tar_path = temp.path().join("tool.tar");
        let mut tar = tar::Builder::new(fs::File::create(&tar_path)?);
        for (name, data) in files {
            let mut header = tar::Header::new_gnu();
            header.set_size(data.len() as u64);
            header.set_mode(0o644);
            header.set_cksum();
            tar.append_data(&mut header, name, data)?;
        }
        tar.finish()?;
        let zip_path = temp.path().join("tool.zip");
        let mut zip = zip::ZipWriter::new(fs::File::create(&zip_path)?);
        for (name, data) in files {
            zip.start_file(name, zip::write::SimpleFileOptions::default())?;
            zip.write_all(data)?;
        }
        zip.finish()?;
        for (path, is_zip) in [(tar_path, false), (zip_path, true)] {
            let destination = tempfile::tempdir()?;
            extract(&path, is_zip, destination.path())?;
            for (name, data) in files {
                assert_eq!(fs::read(destination.path().join(name))?, data);
            }
        }
        Ok(())
    }

    #[test]
    fn rejects_linked_notice_file() -> Result<()> {
        let temp = tempfile::tempdir()?;
        let path = temp.path().join("tool.tar");
        let mut tar = tar::Builder::new(fs::File::create(&path)?);
        let mut header = tar::Header::new_gnu();
        header.set_entry_type(tar::EntryType::Symlink);
        header.set_size(0);
        header.set_mode(0o777);
        header.set_link_name("/outside")?;
        header.set_cksum();
        tar.append_data(&mut header, "THIRD_PARTY_NOTICES.txt", std::io::empty())?;
        tar.finish()?;
        let destination = tempfile::tempdir()?;
        assert!(extract(&path, false, destination.path()).is_err());
        assert!(!destination.path().join("THIRD_PARTY_NOTICES.txt").exists());
        Ok(())
    }
}

#[cfg(test)]
mod installation_tests {
    use super::*;

    #[test]
    fn python_environment_inspection_checks_name_type_and_receipt() -> Result<()> {
        let home = tempfile::tempdir()?;
        let home = home.path();
        assert!(python_venv_names(home)?.is_empty());
        for (name, description) in [
            ("z-tests", crate::python_venv::DESCRIPTION),
            ("python", "Standalone Python"),
            ("a-tests", crate::python_venv::DESCRIPTION),
        ] {
            let dir = home.join("tools").join(name);
            fs::create_dir_all(&dir)?;
            let manifest = format!(
                "name = '{name}'\nversion = '0.1.0'\nentrypoint = 'run'\ndescription = '{description}'\n"
            );
            fs::write(dir.join("tool.toml"), &manifest)?;
            fs::write(dir.join("tool.wasm"), b"component")?;
            fs::write(
                dir.join(IDENTITY_FILE),
                identity(manifest.as_bytes(), b"component"),
            )?;
        }
        assert_eq!(python_venv_names(home)?, ["a-tests", "z-tests"]);
        assert!(python_venv_component(home, "python").is_err());
        assert!(python_venv_component(home, "missing").is_err());
        assert!(python_venv_component(home, "../outside").is_err());
        assert_eq!(python_venv_component(home, "a-tests")?, b"component");
        fs::write(home.join("tools/a-tests/tool.wasm"), b"changed")?;
        assert!(python_venv_component(home, "a-tests").is_err());
        Ok(())
    }

    #[test]
    fn permission_review_binds_both_installed_files() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let root = dir.path();
        let id = identity(b"manifest", b"component");
        fs::write(root.join(IDENTITY_FILE), &id)?;
        let mut saved = ToolSettings::default();
        saved.file_permissions.read.push("/data".into());
        assert!(check_identity(root, b"manifest", b"component", &saved).is_err());
        saved.approved_tool_sha256 = Some(id);
        check_identity(root, b"manifest", b"component", &saved)?;
        assert!(check_identity(root, b"changed", b"component", &saved).is_err());
        assert!(check_identity(root, b"manifest", b"changed", &saved).is_err());
        fs::write(
            root.join(IDENTITY_FILE),
            identity(b"manifest", b"replacement"),
        )?;
        assert!(check_identity(root, b"manifest", b"replacement", &saved).is_err());
        check_identity(root, b"manifest", b"replacement", &ToolSettings::default())?;
        fs::remove_file(root.join(IDENTITY_FILE))?;
        assert!(check_identity(root, b"manifest", b"component", &saved).is_err());
        Ok(())
    }

    #[test]
    fn stale_network_settings_are_not_implicitly_approved() -> Result<()> {
        let dir = tempfile::tempdir()?;
        fs::write(dir.path().join(IDENTITY_FILE), identity(b"a", b"b"))?;
        for defaults in ["allow-http=['example.org']", "deny-http=[]"] {
            let saved = parse_suggested_permissions(&format!("[http_permissions]\n{defaults}"))?;
            assert!(check_identity(dir.path(), b"a", b"b", &saved).is_err());
        }
        let mut saved = ToolSettings::default();
        saved.cdp_endpoint = Some("ws://127.0.0.1:1234".into());
        assert!(check_identity(dir.path(), b"a", b"b", &saved).is_err());
        Ok(())
    }

    #[test]
    fn package_cannot_approve_itself_or_obscure_the_review() {
        for defaults in [
            "approved-tool-sha256='invalid'",
            "cdp-endpoint='invalid'",
            "[file_permissions]\nread=[\"path\\u202e\"]",
            "[file_permissions]\nwrite=[\"path\\n\"]",
        ] {
            assert!(parse_suggested_permissions(defaults).is_err());
        }
        assert!(parse_suggested_permissions("[file_permissions]\nread=['$PWD/files']").is_ok());
    }

    #[test]
    fn failed_configuration_commit_restores_previous_installation() -> Result<()> {
        let root = tempfile::tempdir()?;
        let destination = root.path().join("tools/fixture");
        let source = tempfile::tempdir()?;
        for name in REQUIRED_PACKAGE_FILES {
            fs::write(source.path().join(name), b"original")?;
        }
        publish_tool(source.path(), &destination, "original-id", false, || Ok(()))?;
        fs::write(source.path().join("tool.wasm"), b"new")?;
        let result = publish_tool(source.path(), &destination, "new-id", true, || {
            anyhow::bail!("configuration save failed")
        });
        assert!(result.is_err());
        assert_eq!(fs::read(destination.join("tool.wasm"))?, b"original");
        assert_eq!(fs::read(destination.join(IDENTITY_FILE))?, b"original-id");
        Ok(())
    }

    #[test]
    fn entry_limits_enforce_real_and_declared_sizes() -> Result<()> {
        let mut files = BTreeMap::new();
        let name = "tool.toml";
        for size in [0, 2, entry_limit(name) + 1, u64::MAX] {
            assert!(read_archive_entry(&mut files, name, size, b"a".as_slice()).is_err());
            assert!(files.is_empty());
        }
        read_archive_entry(&mut files, name, 1, b"a".as_slice())?;
        assert!(read_archive_entry(&mut files, name, 1, b"a".as_slice()).is_err());
        Ok(())
    }

    #[test]
    fn excessive_zip_entries_are_rejected_before_extraction() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("tool.zip");
        let mut writer = zip::ZipWriter::new(fs::File::create(&path)?);
        for index in 0..=MAX_ENTRIES {
            writer.start_file(index.to_string(), zip::write::SimpleFileOptions::default())?;
        }
        writer.finish()?;
        let err = extract(&path, true, dir.path()).unwrap_err();
        assert!(err.to_string().contains("too many ZIP entries"));
        Ok(())
    }

    #[test]
    fn archive_pin_is_checked_before_extraction() -> Result<()> {
        let temp = tempfile::tempdir()?;
        let path = temp.path().join("fixture.tar");
        fs::write(&path, "abc")?;
        let expected = "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD";
        verify_archive(&path, expected)?;
        fs::write(&path, "other")?;
        assert!(verify_archive(&path, expected).is_err());
        Ok(())
    }

    #[test]
    fn environment_preflight_checks_destination_before_building() -> Result<()> {
        let home = tempfile::tempdir()?;
        let check = |replace| check_environment_install(home.path(), home.path(), "py3", replace);
        check(false)?;
        let tools = home.path().join("tools");
        assert!(!tools.exists());
        fs::create_dir_all(tools.join("py3"))?;
        let error = check(false).unwrap_err().to_string();
        assert!(error.contains("py3") && error.contains("--replace"));
        check(true)?;
        fs::write(tools.join("occupied"), "keep")?;
        assert!(check_environment_install(home.path(), home.path(), "occupied", true).is_err());
        Ok(())
    }

    #[test]
    fn install_names_are_portable() {
        for name in ["CON", "lpt1", "aux", "NuL", "-flag", "Config", ""] {
            assert!(!valid_install_name(name));
        }
        assert!(valid_install_name("python-314"));
    }
}
