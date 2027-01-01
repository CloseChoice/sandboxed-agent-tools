//! Treat wheels as untrusted data. The site and source archive share one
//! validated path mapping. Native extensions are linked, never bundled as sources.
use anyhow::{Context, Result, bail, ensure};
use pep508_rs::{
    PackageName, Requirement,
    pep440_rs::{Version, VersionSpecifiers},
};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, File},
    io::{Read, Seek, Write},
    path::{Path, PathBuf},
};
use url::Url;
use zip::{ZipArchive, ZipWriter, write::SimpleFileOptions};

const MIB: u64 = 1024 * 1024;
pub const MAX_WHEEL: u64 = 512 * MIB;
const TARGET: &str = "cp314-cp314-wasip2_sdk34_wasm32";
const LEGACY: &str = "cp314-cp314-wasm32_wasi";
const SDK27: &str = "cp314-cp314-wasip2_sdk27_wasm32";

#[derive(Clone)]
pub enum Source {
    Remote(Url, String),
    File(PathBuf),
    Package(PathBuf),
}
#[derive(Clone)]
pub struct Wheel {
    pub name: String,
    pub version: Version,
    // Catalog wrappers carry their tags inside the wheel.
    pub tag: Option<String>,
    pub source: Source,
}
fn pure(tag: &str) -> bool {
    tag.strip_suffix("-none-any").is_some_and(|p| {
        p.split('.').any(|i| {
            matches!(i, "py3" | "cp314" | "py314")
                || i.strip_prefix("py3")
                    .and_then(|v| v.parse::<u8>().ok())
                    .is_some_and(|v| v <= 14)
        })
    })
}
impl Wheel {
    pub fn parse(file: &str, source: Source) -> Option<Self> {
        let mut fields = file.strip_suffix(".whl")?.splitn(3, '-');
        let name = fields.next()?.parse::<PackageName>().ok()?.to_string();
        let version = fields.next()?.parse().ok()?;
        let mut tag = fields.next()?;
        if tag.starts_with(|c: char| c.is_ascii_digit()) {
            tag = tag.split_once('-')?.1;
        }
        if tag != TARGET && !pure(tag) {
            return None;
        }
        Some(Self {
            name,
            version,
            tag: Some(tag.to_owned()),
            source,
        })
    }
    pub fn native(&self) -> bool {
        self.tag.as_deref() == Some(TARGET)
    }
}

fn uleb(src: &mut File) -> Result<u32> {
    let mut value = 0;
    for shift in (0..35).step_by(7) {
        let mut b = [0];
        src.read_exact(&mut b)?;
        ensure!(shift < 28 || b[0] < 16, "invalid section length");
        value |= u32::from(b[0] & 127) << shift;
        if b[0] < 128 {
            return Ok(value);
        }
    }
    bail!("invalid section length")
}
pub fn skip_wrapper(src: &mut File) -> Result<()> {
    let mut magic = [0; 9];
    src.read_exact(&mut magic)?;
    ensure!(&magic == b"\0asm\x01\0\0\0\0", "invalid SAT package header");
    let len = uleb(src)?;
    ensure!(
        src.stream_position()? + u64::from(len) == src.metadata()?.len(),
        "invalid SAT package length"
    );
    let label = b"sat.python.wheel.v1";
    ensure!(
        uleb(src)? as usize == label.len(),
        "invalid SAT package section"
    );
    let mut actual = [0; b"sat.python.wheel.v1".len()];
    src.read_exact(&mut actual)?;
    ensure!(&actual == label, "unknown SAT package format");
    Ok(())
}

pub struct Metadata {
    pub dependencies: Vec<Requirement>,
    pub python: Option<VersionSpecifiers>,
    pub expanded: u64,
    pub filtered: BTreeSet<String>,
}
fn check_path(path: &str) -> Result<()> {
    ensure!(
        path.len() <= 4096
            && !path.contains(['\\', ':'])
            && !path.chars().any(char::is_control)
            && path.split('/').count() <= 128
            && path
                .split('/')
                .all(|c| !matches!(c, "" | "." | "..") && !c.ends_with(['.', ' '])),
        "invalid wheel path"
    );
    Ok(())
}
fn headers(zip: &mut ZipArchive<File>, path: &str) -> Result<Vec<(String, String)>> {
    let file = zip.by_name(path)?;
    let size = file.size();
    ensure!(size <= 8 * MIB, "wheel metadata too large");
    let mut text = String::new();
    file.take(size + 1).read_to_string(&mut text)?;
    ensure!(text.len() as u64 == size, "incorrect metadata size");
    let mut result: Vec<(String, String)> = Vec::new();
    for line in text.lines().take_while(|s| !s.is_empty()) {
        if line.starts_with([' ', '\t']) {
            let previous = &mut result.last_mut().context("unexpected continuation")?.1;
            previous.push(' ');
            previous.push_str(line.trim());
        } else {
            let (key, value) = line.split_once(':').context("invalid wheel header")?;
            result.push((key.to_ascii_lowercase(), value.trim().to_owned()));
        }
    }
    Ok(result)
}
fn one<'a>(headers: &'a [(String, String)], key: &str) -> Result<&'a str> {
    let mut matches = headers.iter().filter(|(k, _)| k == key);
    let value = &matches.next().with_context(|| format!("missing {key}"))?.1;
    ensure!(matches.next().is_none(), "duplicate {key}");
    Ok(value)
}
fn foreign(path: &str) -> bool {
    let p = path.to_ascii_lowercase();
    [".so", ".pyd", ".dll", ".dylib", ".exe"]
        .iter()
        .any(|s| p.ends_with(s))
        || p.rsplit_once(".so.").is_some_and(|(_, v)| {
            v.split('.')
                .all(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
        })
}
pub fn inspect(path: &Path, w: &Wheel) -> Result<Metadata> {
    let mut archive = crate::package_fs::checked_archive(File::open(path)?)?;
    let mut expanded = 0;
    let mut names = BTreeSet::new();
    let mut roots = BTreeSet::new();
    let mut binaries = BTreeSet::new();
    for i in 0..archive.len() {
        let f = archive.by_index(i)?;
        let p = std::str::from_utf8(f.name_raw())?;
        let key = p.strip_suffix('/').unwrap_or(p);
        check_path(key)?;
        ensure!(names.insert(key.to_owned()), "duplicate wheel path");
        let kind = f.unix_mode().unwrap_or_default() & 0o170000;
        ensure!(
            !f.encrypted() && (kind == 0 || kind == if f.is_dir() { 0o040000 } else { 0o100000 }),
            "invalid wheel member"
        );
        ensure!(f.size() <= 256 * MIB, "wheel member too large");
        expanded += f.size();
        ensure!(expanded <= 1024 * MIB, "wheel expands beyond size limit");
        if let Some((root, _)) = p.split_once('/')
            && root.ends_with(".dist-info")
        {
            roots.insert(root.to_owned());
        }
        if foreign(p) {
            binaries.insert(p.to_owned());
        }
    }
    ensure!(roots.len() == 1, "expected one dist-info directory");
    let root = roots.pop_first().unwrap();
    let (project, release) = root
        .trim_end_matches(".dist-info")
        .rsplit_once('-')
        .context("invalid dist-info")?;
    ensure!(
        project.parse::<PackageName>()?.as_ref() == w.name
            && release.parse::<Version>()? == w.version,
        "dist-info identity mismatch"
    );
    let meta = headers(&mut archive, &format!("{root}/METADATA"))?;
    ensure!(
        one(&meta, "name")?.parse::<PackageName>()?.as_ref() == w.name
            && one(&meta, "version")?.parse::<Version>()? == w.version,
        "wheel metadata mismatch"
    );
    let info = headers(&mut archive, &format!("{root}/WHEEL"))?;
    let tags: Vec<_> = info
        .iter()
        .filter(|(k, _)| k == "tag")
        .map(|(_, v)| v.as_str())
        .collect();
    let native = match one(&info, "root-is-purelib")?.to_ascii_lowercase().as_str() {
        "true" => false,
        "false" => true,
        _ => bail!("invalid Root-Is-Purelib"),
    };
    if native {
        let tag = one(&info, "tag")?;
        let allowed = if let Some(expected) = &w.tag {
            tag == TARGET && expected == tag
        } else {
            matches!(tag, TARGET | LEGACY)
                || (tag == SDK27 && w.name == "numpy" && w.version.to_string() == "1.26.0b1")
        };
        ensure!(allowed, "incompatible WASI wheel tag");
        for p in &binaries {
            let mut magic = [0; 8];
            archive.by_name(p)?.read_exact(&mut magic)?;
            ensure!(magic == *b"\0asm\x01\0\0\0", "expected a WASI extension");
        }
        binaries.clear();
    } else {
        ensure!(
            !w.native()
                && tags.iter().any(|t| pure(t))
                && tags.iter().all(|t| t.ends_with("-none-any")),
            "invalid pure wheel tags"
        );
    }
    let mut dependencies = vec![];
    let mut python = None;
    for (key, value) in meta {
        match key.as_str() {
            "requires-python" => ensure!(
                python.replace(value.parse()?).is_none(),
                "duplicate Requires-Python"
            ),
            "requires-dist" => {
                let dep: Requirement = value.parse()?;
                ensure!(
                    !matches!(dep.version_or_url, Some(pep508_rs::VersionOrUrl::Url(_))),
                    "direct dependency URLs are not allowed"
                );
                dependencies.push(dep)
            }
            _ => {}
        }
    }
    Ok(Metadata {
        dependencies,
        python,
        expanded,
        filtered: binaries,
    })
}

#[derive(Default)]
pub struct Bundle {
    pub fingerprint: String,
    pub required: BTreeSet<String>,
    pub owners: BTreeMap<String, String>,
    pub linked: Vec<String>,
}

fn module(path: &str) -> Option<&str> {
    let candidate = match path.split_once('/') {
        Some((base, rest))
            if rest == "__init__.py"
                || (rest.starts_with("__init__.")
                    && rest.ends_with(".so")
                    && !rest.contains('/')) =>
        {
            base
        }
        None if [".so", ".py", ".pyd"].iter().any(|ext| path.ends_with(ext)) => {
            path.split('.').next()?
        }
        _ => return None,
    };
    super::valid_module(candidate).then_some(candidate)
}

pub fn bundle(
    site: &Path,
    dest: &Path,
    selected: &[(&Wheel, &Metadata, &Path)],
    roots: &BTreeSet<String>,
) -> Result<Bundle> {
    let mut result = Bundle::default();
    let mut fingerprint = Sha256::new();
    let mut sources = ZipWriter::new(File::create_new(dest)?);
    let options = SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated);
    let mut remaining = crate::package_fs::MAX_ARCHIVE as u64;
    let mut entries = 0;
    for &(wheel, meta, path) in selected {
        let mut hash = Sha256::new();
        std::io::copy(&mut File::open(path)?, &mut hash)?;
        fingerprint.update(hash.finalize());
        let mut zip = ZipArchive::new(File::open(path)?)?;
        for i in 0..zip.len() {
            let mut f = zip.by_index(i)?;
            let raw = std::str::from_utf8(f.name_raw())?.to_owned();
            if f.is_dir() || raw.ends_with(".pyc") || meta.filtered.contains(&raw) {
                continue;
            }
            if !meta.filtered.is_empty()
                && (raw.ends_with(".dist-info/RECORD.p7s")
                    || raw.ends_with(".dist-info/RECORD.jws"))
            {
                continue;
            }
            let mut p = raw.as_str();
            if let Some((dir, tail)) = p.split_once('/')
                && dir.ends_with(".data")
            {
                let Some(("platlib" | "purelib", rest)) = tail.split_once('/') else {
                    continue;
                };
                p = rest;
            }
            check_path(p)?;
            let out = site.join(p);
            fs::create_dir_all(out.parent().unwrap())?;
            let mut file =
                File::create_new(&out).context("duplicate or invalid wheel destination")?;
            let size = f.size();
            if !meta.filtered.is_empty() && p.ends_with(".dist-info/RECORD") {
                ensure!(size <= 8 * MIB, "oversized wheel RECORD");
                let mut record = String::new();
                f.by_ref().take(size + 1).read_to_string(&mut record)?;
                ensure!(size == record.len() as u64, "incorrect RECORD size");
                for row in record.lines() {
                    let name = row
                        .rsplitn(3, ',')
                        .last()
                        .unwrap()
                        .trim_matches('"')
                        .replace("\"\"", "\"");
                    if !meta.filtered.contains(&name) {
                        writeln!(file, "{row}")?;
                    }
                }
            } else {
                ensure!(
                    std::io::copy(&mut f.by_ref().take(size + 1), &mut file)? == size,
                    "incorrect wheel member size"
                );
            }
            drop(file);
            if let Some(name) = module(p) {
                if roots.contains(&wheel.name) {
                    result.required.insert(name.to_owned());
                } else {
                    result.owners.insert(
                        name.to_owned(),
                        format!("{}=={}", wheel.name, wheel.version),
                    );
                }
            }
            if p.ends_with(".so") {
                result.linked.push(p.to_owned());
            } else {
                entries += 1;
                ensure!(
                    entries <= 65536 && size <= remaining,
                    "package archive exceeds size limits"
                );
                remaining -= size;
                sources.start_file(p, options)?;
                std::io::copy(&mut File::open(out)?, &mut sources)?;
            }
        }
    }
    ensure!(
        sources.finish()?.metadata()?.len() <= crate::package_fs::MAX_ARCHIVE as u64,
        "compressed package archive too large"
    );
    result.fingerprint = format!("{:x}", fingerprint.finalize());
    result.linked.sort();
    Ok(result)
}
