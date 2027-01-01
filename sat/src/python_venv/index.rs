//! Sources for the wheel-only solver. No network client is needed for an offline wheelhouse.
use super::{
    Registry,
    wheels::{self, Source, Wheel},
};
use anyhow::{Context, Result, bail, ensure};
use pep508_rs::{
    Requirement, VersionOrUrl,
    pep440_rs::{Operator, Version, VersionSpecifiers},
};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::Write,
    path::Path,
};
use url::Url;

const PYPI: &str = "https://pypi.org/simple/";
const PAGE_LIMIT: usize = 32 * 1024 * 1024;

pub(super) fn pin(text: &str) -> Result<(String, Version)> {
    let r: Requirement = text.trim().parse()?;
    if let Some(VersionOrUrl::VersionSpecifier(spec)) = r.version_or_url
        && spec.len() == 1
        && *spec[0].operator() == Operator::Equal
        && r.extras.is_empty()
        && r.marker.is_true()
    {
        return Ok((r.name.to_string(), spec[0].version().clone()));
    }
    bail!("expected an exact package==version pin")
}

#[derive(Default)]
pub(super) struct Sources {
    local: BTreeMap<String, Vec<Wheel>>,
    generic: BTreeMap<String, BTreeSet<Version>>,
    catalog: Option<std::path::PathBuf>,
    indexes: Vec<Url>,
    fallback: bool,
    client: Option<reqwest::Client>,
}

impl Sources {
    pub fn new(registry: &Registry, folder: Option<&Path>, offline: bool) -> Result<Self> {
        let mut sources = Self::default();
        if let Some(dir) = folder {
            if offline {
                for entry in fs::read_dir(dir)? {
                    let path = entry?.path();
                    if path.extension().is_none_or(|s| s != "whl") {
                        continue;
                    }
                    let filename = path
                        .file_name()
                        .and_then(|s| s.to_str())
                        .context("invalid wheel filename")?;
                    if let Some(wheel) = Wheel::parse(filename, Source::File(path.clone())) {
                        let group = sources.local.entry(wheel.name.clone()).or_default();
                        ensure!(
                            !group.iter().any(|w| w.version == wheel.version),
                            "multiple wheels for {}=={}",
                            wheel.name,
                            wheel.version
                        );
                        group.push(wheel);
                    }
                }
                return Ok(sources);
            }
            sources.catalog = Some(dir.to_owned());
            for line in fs::read_to_string(dir.join("generic.txt"))?.lines() {
                let text = line.split('#').next().unwrap().trim();
                if text.is_empty() {
                    continue;
                }
                let (name, v) = pin(text)?;
                sources.generic.entry(name).or_default().insert(v);
            }
        }
        for base in registry.index_url.iter().chain(&registry.extra_index_urls) {
            let mut url = Url::parse(base)?;
            if !url.path().ends_with('/') {
                url.path_segments_mut()
                    .map_err(|_| anyhow::anyhow!("invalid registry"))?
                    .push("");
            }
            sources.indexes.push(url);
        }
        sources.fallback = registry.pure_fallback;
        sources.client = Some(
            reqwest::Client::builder()
                .https_only(true)
                .redirect(reqwest::redirect::Policy::none())
                .timeout(std::time::Duration::from_secs(60))
                .build()?,
        );
        Ok(sources)
    }

    pub async fn list(&self, name: &str, py: &Version) -> Result<Vec<Wheel>> {
        if self.client.is_none() {
            return Ok(self.local.get(name).cloned().unwrap_or_default());
        }
        let mut result = Vec::new();
        let mut allowed = self.generic.get(name).cloned().unwrap_or_default();
        if let Some(folder) = &self.catalog {
            let dir = folder.join(name);
            if dir.is_dir() {
                for entry in fs::read_dir(dir)? {
                    let entry = entry?;
                    let path = entry.path().join("package.wasm");
                    if path.is_file() {
                        let version = entry.file_name().to_string_lossy().parse::<Version>()?;
                        allowed.remove(&version);
                        result.push(Wheel {
                            name: name.to_owned(),
                            version,
                            tag: None,
                            source: Source::Package(path),
                        });
                    }
                }
            }
            if allowed.is_empty() {
                return Ok(result);
            }
        }
        let mut seen = BTreeSet::new();
        for index in &self.indexes {
            let links = self.page(index, name, py, self.catalog.is_some()).await?;
            for w in links {
                if self.catalog.is_some() && !allowed.contains(&w.version) {
                    continue;
                }
                if seen.insert((w.version.clone(), w.tag.clone())) {
                    result.push(w)
                }
            }
        }
        if result.is_empty() && self.fallback {
            result = self.page(&Url::parse(PYPI)?, name, py, true).await?;
        }
        Ok(result)
    }

    async fn page(
        &self,
        base: &Url,
        name: &str,
        py: &Version,
        pure_only: bool,
    ) -> Result<Vec<Wheel>> {
        let page = base.join(&format!("{name}/"))?;
        let mut response = self
            .client
            .as_ref()
            .unwrap()
            .get(page.clone())
            .header("Accept", "text/html")
            .send()
            .await
            .map_err(reqwest::Error::without_url)
            .with_context(|| format!("querying index for {name}"))?;
        if response.status() == reqwest::StatusCode::NOT_FOUND {
            return Ok(vec![]);
        }
        ensure!(
            response.status().is_success(),
            "index for {name} returned {}",
            response.status()
        );
        let mut bytes = Vec::new();
        while let Some(chunk) = response
            .chunk()
            .await
            .map_err(reqwest::Error::without_url)?
        {
            ensure!(
                chunk.len() <= PAGE_LIMIT - bytes.len(),
                "registry page too large"
            );
            bytes.extend_from_slice(&chunk);
        }
        links(std::str::from_utf8(&bytes)?, &page, name, py, pure_only)
    }

    pub async fn fetch(&self, wheel: &Wheel, path: &Path, remaining: u64) -> Result<u64> {
        let limit = remaining.min(wheels::MAX_WHEEL);
        let mut file = fs::File::create_new(path)?;
        match &wheel.source {
            Source::File(p) | Source::Package(p) => {
                let mut src = fs::File::open(p)?;
                let meta = src.metadata()?;
                ensure!(
                    meta.is_file() && meta.len() <= limit,
                    "invalid or oversized package"
                );
                if matches!(wheel.source, Source::Package(_)) {
                    wheels::skip_wrapper(&mut src)?;
                }
                use std::io::Read;
                ensure!(
                    std::io::copy(&mut src.take(limit + 1), &mut file)? <= limit,
                    "wheel too large"
                );
            }
            Source::Remote(url, hash) => {
                eprintln!("  Downloading {}=={}", wheel.name, wheel.version);
                let mut response = self
                    .client
                    .as_ref()
                    .unwrap()
                    .get(url.clone())
                    .send()
                    .await
                    .map_err(reqwest::Error::without_url)?;
                ensure!(
                    response.status().is_success(),
                    "wheel request returned {}",
                    response.status()
                );
                let mut digest = Sha256::new();
                let mut size = 0;
                while let Some(chunk) = response
                    .chunk()
                    .await
                    .map_err(reqwest::Error::without_url)?
                {
                    size += chunk.len() as u64;
                    ensure!(size <= limit, "wheel download exceeds size limit");
                    digest.update(&chunk);
                    file.write_all(&chunk)?;
                }
                ensure!(
                    format!("{:x}", digest.finalize()).eq_ignore_ascii_case(hash),
                    "SHA-256 mismatch for {}=={}",
                    wheel.name,
                    wheel.version
                );
            }
        }
        Ok(file.metadata()?.len())
    }
}

// Read quoted and unquoted Simple API attributes without treating a '>' inside
// data-requires-python as the end of the element.
fn attributes(mut input: &str) -> BTreeMap<String, &str> {
    let mut attrs = BTreeMap::new();
    loop {
        input = input.trim_start();
        let end = input
            .find(|c: char| c.is_whitespace() || matches!(c, '=' | '>' | '/'))
            .unwrap_or(input.len());
        if end == 0 {
            break;
        }
        let key = input[..end].to_ascii_lowercase();
        input = input[end..].trim_start();
        let mut value = "";
        if let Some(rest) = input.strip_prefix('=') {
            input = rest.trim_start();
            if let Some(quote @ ('"' | '\'')) = input.chars().next() {
                let Some((v, tail)) = input[1..].split_once(quote) else {
                    break;
                };
                value = v;
                input = tail;
            } else {
                let end = input
                    .find(|c: char| c.is_whitespace() || c == '>')
                    .unwrap_or(input.len());
                value = &input[..end];
                input = &input[end..];
            }
        }
        attrs.insert(key, value);
    }
    attrs
}

fn links(html: &str, page: &Url, name: &str, py: &Version, pure_only: bool) -> Result<Vec<Wheel>> {
    let mut found = Vec::new();
    for element in html.split('<').skip(1) {
        if !element.starts_with(['a', 'A']) || !element[1..].starts_with(char::is_whitespace) {
            continue;
        }
        let attrs = attributes(&element[1..]);
        if attrs.contains_key("data-yanked") {
            continue;
        }
        let Some(href) = attrs.get("href") else {
            continue;
        };
        let mut url = page.join(&href.replace("&amp;", "&"))?;
        let Some(file) = url
            .path()
            .rsplit('/')
            .next()
            .filter(|s| s.ends_with(".whl"))
        else {
            continue;
        };
        let file = file.replace("%2B", "+").replace("%2b", "+");
        let hash = url
            .fragment()
            .and_then(|f| f.strip_prefix("sha256="))
            .unwrap_or_default()
            .to_owned();
        url.set_fragment(None);
        let Some(wheel) = Wheel::parse(&file, Source::Remote(url.clone(), hash.clone())) else {
            continue;
        };
        if wheel.name != name || (pure_only && wheel.native()) {
            continue;
        }
        if let Some(spec) = attrs.get("data-requires-python").filter(|s| !s.is_empty()) {
            let spec = spec
                .replace("&gt;", ">")
                .replace("&lt;", "<")
                .replace("&amp;", "&");
            if !spec
                .parse::<VersionSpecifiers>()
                .is_ok_and(|s| s.contains(py))
            {
                continue;
            }
        }
        ensure!(
            url.origin() == page.origin()
                || (page.host_str() == Some("pypi.org")
                    && url.origin() == Url::parse("https://files.pythonhosted.org/")?.origin()),
            "unexpected wheel origin for {name}"
        );
        ensure!(
            url.username() == page.username() && url.password() == page.password(),
            "unexpected wheel credentials"
        );
        ensure!(
            hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()),
            "missing or invalid SHA-256 for {name}"
        );
        found.push(wheel);
    }
    Ok(found)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(html: &str, fallback: bool) -> Result<Vec<Wheel>> {
        links(
            html,
            &Url::parse("https://pypi.org/simple/demo/")?,
            "demo",
            &"3.14.0".parse()?,
            fallback,
        )
    }
    #[test]
    fn simple_index_target_and_fallback() -> Result<()> {
        let hash = "a".repeat(64);
        let html = format!(
            r#"
        <a href="demo-4-py3-none-any.whl#sha256={hash}" data-requires-python="&gt;=3.15">future</a>
        <a href="demo-3-py3-none-any.whl#sha256={hash}" data-yanked>yanked</a>
        <a href="demo-3-cp314-cp314-manylinux_x86_64.whl#sha256={hash}">linux</a>
        <a href="demo-2-cp314-cp314-wasip2_sdk34_wasm32.whl#sha256={hash}">wasi</a>
        <A data-requires-python='>=3.10' href='https://files.pythonhosted.org/demo-1-py2.py3-none-any.whl#sha256={hash}'>pure</A>"#
        );
        assert_eq!(parse(&html, false)?.len(), 2);
        let pure = parse(&html, true)?;
        assert_eq!(pure.len(), 1);
        assert_eq!(pure[0].version.to_string(), "1");
        Ok(())
    }
    #[test]
    fn reject_untrusted_downloads() {
        for link in [
            "https://unrelated.invalid/demo-1-py3-none-any.whl",
            "http://pypi.org/demo-1-py3-none-any.whl",
            "https://user:pw@pypi.org/demo-1-py3-none-any.whl",
        ] {
            assert!(
                parse(
                    &format!("<a href='{link}#sha256={}'>", "0".repeat(64)),
                    false
                )
                .is_err()
            );
        }
        assert!(parse("<a href='demo-1-py3-none-any.whl'>", false).is_err());
    }
    #[test]
    fn local_pins_are_exact() {
        assert_eq!(pin("App_Data==1").unwrap().0, "app-data");
        for bad in [
            "app",
            "app==1.*",
            "app>=1",
            "app[x]==1",
            "app @ https://example.com/a",
        ] {
            assert!(pin(bad).is_err())
        }
    }
}
