//! Bridge PEP 508 requirements to Resolvo. Each extra is a virtual package
//! pinned to the same wheel as the base project, including during backtracking.
use super::{
    Registry,
    index::{Sources, pin},
    wheels::{self, Bundle, Metadata, Wheel},
};
use anyhow::{Context, Result, bail, ensure};
use pep508_rs::{
    ExtraName, MarkerEnvironment, MarkerEnvironmentBuilder, Requirement as Req, VersionOrUrl,
    pep440_rs::{Version, VersionSpecifiers},
};
use resolvo::{
    utils::{Pool, VersionSet},
    *,
};
use std::{
    cell::{Cell, RefCell},
    collections::{BTreeSet, HashMap},
    fmt::Display,
    path::{Path, PathBuf},
};

#[derive(Clone, Eq, PartialEq, Hash)]
enum Range {
    Spec(VersionSpecifiers),
    SameWheel(usize),
}
impl VersionSet for Range {
    type V = usize;
}
struct Entry {
    wheel: Wheel,
    path: PathBuf,
    metadata: Option<Metadata>,
}
struct Provider<'a> {
    pool: Pool<Range>,
    env: MarkerEnvironment,
    py: Version,
    sources: Sources,
    cache: &'a Path,
    entries: RefCell<Vec<Entry>>,
    projects: RefCell<HashMap<String, Vec<usize>>>,
    remaining: Cell<u64>,
    error: RefCell<Option<anyhow::Error>>,
    runtime: tokio::runtime::Runtime,
    started: std::time::Instant,
    timeout: std::time::Duration,
}
impl Interner for Provider<'_> {
    type NameId = NameId;
    type SolvableId = SolvableId;
    fn display_solvable(&self, s: SolvableId) -> impl Display + '_ {
        self.entries.borrow()[self.key(s)].wheel.version.clone()
    }
    fn display_name(&self, n: NameId) -> impl Display + '_ {
        self.pool.resolve_package_name(n)
    }
    fn display_version_set(&self, v: VersionSetId) -> impl Display + '_ {
        match self.pool.resolve_version_set(v) {
            Range::Spec(spec) => spec.to_string(),
            Range::SameWheel(k) => format!("=={}", self.entries.borrow()[*k].wheel.version),
        }
    }
    fn display_string(&self, s: StringId) -> impl Display + '_ {
        self.pool.resolve_string(s)
    }
    fn version_set_name(&self, v: VersionSetId) -> NameId {
        self.pool.resolve_version_set_package_name(v)
    }
    fn solvable_name(&self, s: SolvableId) -> NameId {
        self.pool.resolve_solvable(s).name
    }
    fn version_sets_in_union(&self, v: VersionSetUnionId) -> impl Iterator<Item = VersionSetId> {
        self.pool.resolve_version_set_union(v)
    }
    fn resolve_condition(&self, c: ConditionId) -> Condition {
        self.pool.resolve_condition(c).clone()
    }
}
impl DependencyProvider for Provider<'_> {
    async fn filter_candidates(
        &self,
        c: &[SolvableId],
        v: VersionSetId,
        inverse: bool,
    ) -> Vec<SolvableId> {
        let range = self.pool.resolve_version_set(v);
        let entries = self.entries.borrow();
        c.iter()
            .copied()
            .filter(|&s| {
                let k = self.key(s);
                let version = &entries[k].wheel.version;
                let matches = match range {
                    Range::SameWheel(i) => k == *i,
                    Range::Spec(spec) => {
                        spec.contains(version)
                            && (!version.any_prerelease()
                                || spec.iter().any(|s| s.version().any_prerelease()))
                    }
                };
                matches != inverse
            })
            .collect()
    }
    async fn sort_candidates(&self, _: &SolverCache<Self>, c: &mut [SolvableId]) {
        let entries = self.entries.borrow();
        c.sort_by_key(|s| {
            let w = &entries[self.key(*s)].wheel;
            std::cmp::Reverse((&w.version, w.native()))
        });
    }
    async fn get_candidates(&self, n: NameId) -> Option<Candidates> {
        match self.list(n) {
            Ok(c) => Some(c),
            Err(e) => {
                self.error.replace(Some(e));
                None
            }
        }
    }
    async fn get_dependencies(&self, s: SolvableId) -> Dependencies {
        match self.dependencies(s) {
            Ok(Some(d)) => Dependencies::Known(d),
            Ok(None) => {
                Dependencies::Unknown(self.pool.intern_string("incompatible Requires-Python"))
            }
            Err(e) => {
                self.error.replace(Some(e));
                Dependencies::Unknown(self.pool.intern_string("invalid wheel"))
            }
        }
    }
    fn should_cancel_with_value(&self) -> Option<Box<dyn std::any::Any>> {
        if self.started.elapsed() >= self.timeout && self.error.borrow().is_none() {
            self.error.replace(Some(anyhow::anyhow!(
                "Python dependency resolution timed out"
            )));
        }
        self.error.borrow().as_ref().map(|_| Box::new(()) as _)
    }
}
impl Provider<'_> {
    fn wait<T>(&self, work: impl std::future::Future<Output = Result<T>>) -> Result<T> {
        let remaining = self
            .timeout
            .checked_sub(self.started.elapsed())
            .context("Python dependency resolution timed out")?;
        self.runtime
            .block_on(async { tokio::time::timeout(remaining, work).await })
            .context("Python dependency resolution timed out")?
    }

    fn key(&self, id: SolvableId) -> usize {
        self.pool.resolve_solvable(id).record
    }
    fn requirements(&self, r: &Req) -> Result<Vec<ConditionalRequirement>> {
        let range = match &r.version_or_url {
            None => VersionSpecifiers::empty(),
            Some(VersionOrUrl::VersionSpecifier(s)) => s.clone(),
            _ => bail!("direct package URLs are not allowed"),
        };
        let mut names = vec![r.name.to_string()];
        names.extend(r.extras.iter().map(|extra| format!("{}[{extra}]", r.name)));
        Ok(names
            .into_iter()
            .map(|name| {
                let n = self.pool.intern_package_name(name);
                self.pool
                    .intern_version_set(n, Range::Spec(range.clone()))
                    .into()
            })
            .collect())
    }

    fn list(&self, n: NameId) -> Result<Candidates> {
        let name = self.pool.resolve_package_name(n).split('[').next().unwrap();
        let mut projects = self.projects.borrow_mut();
        if !projects.contains_key(name) {
            let mut keys = vec![];
            let wheels = self.wait(self.sources.list(name, &self.py))?;
            let mut entries = self.entries.borrow_mut();
            ensure!(
                entries.len() + wheels.len() <= 100_000,
                "too many wheel candidates"
            );
            for wheel in wheels {
                let key = entries.len();
                keys.push(key);
                entries.push(Entry {
                    wheel,
                    path: self.cache.join(key.to_string()),
                    metadata: None,
                });
            }
            projects.insert(name.to_owned(), keys);
        }
        let candidates = projects[name]
            .iter()
            .map(|&key| self.pool.intern_solvable(n, key))
            .collect();
        Ok(Candidates {
            candidates,
            ..Default::default()
        })
    }

    fn dependencies(&self, s: SolvableId) -> Result<Option<KnownDependencies>> {
        let k = self.key(s);
        let mut entries = self.entries.borrow_mut();
        let entry = &mut entries[k];
        let wheel = &entry.wheel;
        if entry.metadata.is_none() {
            let size = self
                .wait(self.sources.fetch(wheel, &entry.path, self.remaining.get()))
                .with_context(|| format!("fetching {}=={}", wheel.name, wheel.version))?;
            self.remaining.set(self.remaining.get() - size);
            entry.metadata = Some(
                wheels::inspect(&entry.path, wheel)
                    .with_context(|| format!("validating {}=={}", wheel.name, wheel.version))?,
            );
        }
        let metadata = entry.metadata.as_ref().unwrap();
        if metadata
            .python
            .as_ref()
            .is_some_and(|spec| !spec.contains(&self.py))
        {
            return Ok(None);
        }
        let mut deps = KnownDependencies::default();
        let name = self.pool.resolve_package_name(self.solvable_name(s));
        let mut extras = vec![];
        if let Some((_, extra)) = name.split_once('[') {
            extras.push(extra.trim_end_matches(']').parse::<ExtraName>()?);
            let base = self.pool.intern_package_name(wheel.name.clone());
            deps.requirements.push(
                self.pool
                    .intern_version_set(base, Range::SameWheel(k))
                    .into(),
            );
        }
        for r in &metadata.dependencies {
            if r.evaluate_markers(&self.env, &extras) {
                deps.requirements.extend(self.requirements(r)?);
            }
        }
        Ok(Some(deps))
    }

    fn solve(self, args: &[String], local: bool, site: &Path, archive: &Path) -> Result<Bundle> {
        let mut roots = BTreeSet::new();
        let mut requirements = vec![];
        for arg in args {
            let parts: Vec<_> = if local {
                arg.split(',').collect()
            } else {
                vec![arg.as_str()]
            };
            for part in parts {
                if local {
                    pin(part)?;
                }
                let r: Req = part.trim().parse()?;
                if !r.evaluate_markers(&self.env, &[]) {
                    continue;
                }
                roots.insert(r.name.to_string());
                requirements.extend(self.requirements(&r)?);
            }
        }
        ensure!(
            !requirements.is_empty(),
            "no requirements match Python 3.14 WASI"
        );
        let mut solver = Solver::new(self);
        let result = solver.solve(Problem::new().requirements(requirements));
        let p = solver.provider();
        if let Some(e) = p.error.take() {
            return Err(e);
        }
        let ids = match result {
            Ok(ids) => ids,
            Err(UnsolvableOrCancelled::Unsolvable(conflict)) => bail!(
                "no compatible WASI wheel resolution: {}",
                conflict.display_user_friendly(&solver)
            ),
            Err(_) => bail!("wheel resolution cancelled"),
        };
        let keys = ids.into_iter().map(|s| p.key(s)).collect::<BTreeSet<_>>();
        let entries = p.entries.borrow();
        let mut selected = vec![];
        for key in keys {
            let e = &entries[key];
            selected.push((
                &e.wheel,
                e.metadata
                    .as_ref()
                    .context("missing resolved wheel metadata")?,
                e.path.as_path(),
            ));
        }
        selected.sort_by_key(|(w, _, _)| &w.name);
        ensure!(
            selected.iter().map(|(_, m, _)| m.expanded).sum::<u64>() <= 2 * 1024 * 1024 * 1024,
            "expanded environment too large"
        );
        eprintln!(
            "Resolved {} package{}",
            selected.len(),
            if selected.len() == 1 { "" } else { "s" }
        );
        for (w, _, path) in &selected {
            let size = path.metadata()?.len() as f64 / 1024.;
            let (amount, unit) = if size >= 1024. {
                (size / 1024., "MiB")
            } else {
                (size, "KiB")
            };
            eprintln!("  + {}=={} ({amount:.1} {unit})", w.name, w.version);
        }
        wheels::bundle(site, archive, &selected, &roots)
    }
}

pub(super) fn stage(
    registry: &Registry,
    folder: Option<&Path>,
    offline: bool,
    args: &[String],
    root: &Path,
    site: &Path,
) -> Result<Bundle> {
    let env = MarkerEnvironmentBuilder {
        implementation_name: "cpython",
        implementation_version: "3.14.0",
        os_name: "posix",
        platform_machine: "wasm32",
        platform_python_implementation: "CPython",
        platform_release: "",
        platform_system: "WASI",
        platform_version: "",
        python_full_version: "3.14.0",
        python_version: "3.14",
        sys_platform: "wasi",
    }
    .try_into()?;
    // Resolvo is synchronous. Keep networking on one isolated runtime even when
    // called from the CLI's Tokio runtime or from a synchronous embedding.
    std::thread::scope(|scope| {
        scope
            .spawn(move || {
                let cache = tempfile::tempdir_in(root)?;
                let runtime = tokio::runtime::Builder::new_current_thread()
                    .enable_all()
                    .build()?;
                let sources = Sources::new(registry, folder, offline)?;
                let p = Provider {
                    started: std::time::Instant::now(),
                    timeout: std::time::Duration::from_secs(super::timeout_secs()),
                    env,
                    py: "3.14.0".parse()?,
                    pool: Pool::new(),
                    sources,
                    cache: cache.path(),
                    runtime,
                    entries: Default::default(),
                    projects: Default::default(),
                    remaining: Cell::new(2 * 1024 * 1024 * 1024),
                    error: Default::default(),
                };
                p.solve(args, folder.is_some(), site, &root.join("sources.zip"))
            })
            .join()
            .map_err(|_| anyhow::anyhow!("wheel resolver thread failed"))?
    })
}
