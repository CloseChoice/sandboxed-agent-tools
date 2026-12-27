//! componentize-py links every dlopen-able library in one symbol table.
//! Scope Python extensions in the disposable staging tree only. Shared
//! support libraries and symbols needed by another library remain visible.
use anyhow::{Context, Result, ensure};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use wasm_encoder::{
    ExportSection, ImportSection, Module, RawSection,
    reencode::{Reencode, RoundtripReencoder},
};
use wasmparser::{Parser, Payload};

#[derive(Default)]
struct Library {
    path: PathBuf,
    imports: BTreeSet<String>,
    exports: BTreeSet<String>,
}

fn init(name: &str) -> bool {
    name.starts_with("PyInit_") || name.starts_with("PyInitU_")
}

fn reserved(name: &str) -> bool {
    init(name)
        || name.starts_with("__wasm_")
        || name.starts_with("__tls_")
        || name.starts_with("cabi_")
        || matches!(
            name,
            "_initialize"
                | "_start"
                | "__heap_base"
                | "__data_end"
                | "__stack_pointer"
                | "__indirect_function_table"
                | "memory"
        )
}

fn dynamic(module: &str) -> bool {
    matches!(module, "env" | "GOT.func" | "GOT.mem")
}

fn inspect(path: PathBuf) -> Result<Library> {
    let bytes = fs::read(&path)?;
    ensure!(
        bytes.starts_with(b"\0asm\x01\0\0\0"),
        "expected a core WebAssembly library"
    );
    let mut lib = Library {
        path,
        ..Default::default()
    };
    for payload in Parser::new(0).parse_all(&bytes) {
        match payload? {
            Payload::ImportSection(section) => {
                for import in section.into_imports() {
                    let import = import?;
                    if dynamic(import.module) {
                        lib.imports.insert(import.name.to_owned());
                    }
                }
            }
            Payload::ExportSection(section) => {
                for export in section {
                    lib.exports.insert(export?.name.to_owned());
                }
            }
            _ => {}
        }
    }
    Ok(lib)
}

// Do not change function indices, relocations or instructions. A symbol
// referenced via the extension's own GOT needs a matching private import.
fn scope(lib: &Library, private: &BTreeMap<&str, Option<String>>) -> Result<()> {
    let bytes = fs::read(&lib.path)?;
    let mut module = Module::new();
    let mut encoder = RoundtripReencoder;
    for payload in Parser::new(0).parse_all(&bytes) {
        match payload? {
            Payload::ImportSection(section) => {
                let mut imports = ImportSection::new();
                for import in section.into_imports() {
                    let import = import?;
                    let mut name = import.name;
                    if dynamic(import.module)
                        && let Some(Some(local)) = private.get(name)
                    {
                        name = local;
                    }
                    imports.import(import.module, name, encoder.entity_type(import.ty)?);
                }
                module.section(&imports);
            }
            Payload::ExportSection(section) => {
                let mut exports = ExportSection::new();
                for export in section {
                    let export = export?;
                    let name = match private.get(export.name) {
                        Some(None) => continue,
                        Some(Some(local)) => local.as_str(),
                        None => export.name,
                    };
                    exports.export(name, encoder.export_kind(export.kind)?, export.index);
                }
                module.section(&exports);
            }
            other => {
                if let Some((id, range)) = other.as_section() {
                    module.section(&RawSection {
                        id,
                        data: &bytes[range.start as usize..range.end as usize],
                    });
                }
            }
        }
    }
    fs::write(&lib.path, module.finish())?;
    Ok(())
}

// Operators also exported by the portable 0.25 runtime. A portable
// source build lacks the SDK manifest, so recognize only these ABI names.
fn runtime_exports() -> BTreeSet<&'static str> {
    let names = include_str!(concat!(env!("OUT_DIR"), "/python_runtime_exports.txt"));
    if names.is_empty() {
        return ["_ZdlPv", "_ZdlPvm", "_ZdaPv", "_ZdaPvm", "_Znwm", "_Znam"]
            .into_iter()
            .collect();
    }
    names.lines().collect()
}

pub(super) fn isolate(site: &Path) -> Result<()> {
    let mut pending = vec![site.to_owned()];
    let mut libs = Vec::new();
    while let Some(dir) = pending.pop() {
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            let ty = entry.file_type()?;
            if ty.is_dir() {
                pending.push(entry.path());
            } else if ty.is_file() && entry.path().extension().is_some_and(|ext| ext == "so") {
                libs.push(
                    inspect(entry.path())
                        .with_context(|| format!("inspecting {}", entry.path().display()))?,
                );
            }
        }
    }
    libs.sort_by(|a, b| a.path.cmp(&b.path));
    let mut required = BTreeSet::new();
    let runtime = runtime_exports();
    let mut shared = BTreeSet::new();
    let mut used = BTreeSet::new();
    for lib in &libs {
        required.extend(lib.imports.difference(&lib.exports));
        if !lib.exports.iter().any(|name| init(name)) {
            shared.extend(&lib.exports);
        }
        used.extend(lib.imports.union(&lib.exports));
    }

    let mut providers = BTreeMap::new();
    let mut serial = 0u64;
    for lib in &libs {
        if !lib.exports.iter().any(|name| init(name)) {
            continue;
        }
        let mut private = BTreeMap::new();
        for name in &lib.exports {
            if reserved(name) {
                continue;
            }
            if required.contains(name) && !shared.contains(name) && !runtime.contains(name.as_str())
            {
                if let Some(previous) = providers.insert(name, lib.path.display()) {
                    anyhow::bail!(
                        "ambiguous shared symbol {name:?} in {previous} and {}",
                        lib.path.display()
                    );
                }
                continue;
            }
            let local = if lib.imports.contains(name) {
                Some(loop {
                    serial += 1;
                    let candidate = format!("__sat_private_{serial}");
                    if !used.contains(&candidate) {
                        break candidate;
                    }
                })
            } else {
                None
            };
            private.insert(name.as_str(), local);
        }
        if !private.is_empty() {
            scope(lib, &private).with_context(|| format!("scoping {}", lib.path.display()))?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn library(site: &Path, name: &str, body: &str) -> Result<PathBuf> {
        let path = site.join(format!("{name}.so"));
        fs::write(&path, wat::parse_str(format!("(module {body})"))?)?;
        Ok(path)
    }

    #[test]
    fn runtime_delete_is_not_an_ambiguous_extension_export() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let numpy = library(
            dir.path(),
            "numpy",
            r#"(import "env" "_ZdlPvm" (func)) (func (export "PyInit_numpy"))"#,
        )?;
        for name in ["fft", "uarray"] {
            library(
                dir.path(),
                name,
                &format!(r#"(func (export "PyInit_{name}")) (func (export "_ZdlPvm"))"#),
            )?;
        }
        isolate(dir.path())?;
        assert!(inspect(numpy)?.imports.contains("_ZdlPvm"));
        for name in ["fft", "uarray"] {
            let exports = inspect(dir.path().join(format!("{name}.so")))?.exports;
            assert_eq!(exports, BTreeSet::from([format!("PyInit_{name}")]));
        }
        Ok(())
    }

    #[test]
    fn scopes_private_symbols_and_self_relocations() -> Result<()> {
        let dir = tempfile::tempdir()?;
        for name in ["left", "right"] {
            library(
                dir.path(),
                name,
                &format!(
                    r#"
                (import "GOT.func" "system" (global (mut i32)))
                (func (export "PyInit_{name}"))
                (func (export "system"))
                (func (export "__cxa_thread_atexit_impl"))
                (func (export "__wasm_apply_data_relocs"))
            "#
                ),
            )?;
        }
        isolate(dir.path())?;
        let mut names = BTreeSet::new();
        for name in ["left", "right"] {
            let lib = inspect(dir.path().join(format!("{name}.so")))?;
            assert_eq!(lib.exports.len(), 3);
            assert!(lib.exports.contains(&format!("PyInit_{name}")));
            assert!(lib.exports.contains("__wasm_apply_data_relocs"));
            let local = lib.imports.first().unwrap();
            assert!(local.starts_with("__sat_private_") && lib.exports.contains(local));
            assert!(names.insert(local.clone()));
        }
        Ok(())
    }

    #[test]
    fn preserves_support_libraries_and_explicit_imports() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let support = library(dir.path(), "support", r#"(func (export "shared"))"#)?;
        let provider = library(
            dir.path(),
            "provider",
            r#"(func (export "PyInit_provider"))
            (func (export "shared")) (func (export "only"))"#,
        )?;
        library(
            dir.path(),
            "client",
            r#"(import "env" "shared" (func))
            (import "env" "only" (func)) (func (export "PyInit_client"))"#,
        )?;
        isolate(dir.path())?;
        let exports = inspect(provider)?.exports;
        assert!(exports.contains("only") && !exports.contains("shared"));
        assert!(inspect(support)?.exports.contains("shared"));
        library(
            dir.path(),
            "other",
            r#"(func (export "PyInit_other")) (func (export "only"))"#,
        )?;
        assert!(
            isolate(dir.path())
                .unwrap_err()
                .to_string()
                .contains("ambiguous shared symbol")
        );
        Ok(())
    }
}
