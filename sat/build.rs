use std::{env, fs, path::Path};

fn main() {
    python_inputs(Path::new(&env::var("OUT_DIR").unwrap()));
    println!("cargo:rerun-if-changed=dashboard/assets");
    fn collect(root: &Path, path: &Path, output: &mut String) {
        let mut entries: Vec<_> = fs::read_dir(path)
            .expect("Build the dashboard first: cd sat/dashboard && npm ci && npm run build")
            .map(|e| e.unwrap().path())
            .collect();
        entries.sort();
        for entry in entries {
            if entry.is_dir() {
                collect(root, &entry, output);
            } else {
                let route = format!(
                    "/{}",
                    entry
                        .strip_prefix(root)
                        .unwrap()
                        .to_string_lossy()
                        .replace('\\', "/")
                );
                output.push_str(&format!(
                    "({route:?}, include_bytes!({:?})),\n",
                    entry.canonicalize().unwrap()
                ));
            }
        }
    }
    let root = Path::new(&env::var("CARGO_MANIFEST_DIR").unwrap()).join("dashboard/assets");
    let mut assets = String::from("pub static ASSETS: &[(&str, &[u8])] = &[\n");
    collect(&root, &root, &mut assets);
    assets.push_str("];\n");
    fs::write(
        Path::new(&env::var("OUT_DIR").unwrap()).join("dashboard_assets.rs"),
        assets,
    )
    .unwrap();
}

// The Python release job produces the portable WASI extensions once.
// Embed the same builder inputs in each SAT host, including offline workers.
fn python_inputs(out: &Path) {
    let root = Path::new("../external_tools/python");
    let profile = root.join("profile.json");
    let spec: serde_json::Value = serde_json::from_slice(&fs::read(&profile).unwrap()).unwrap();
    let version = spec["componentize_py"].as_str().unwrap();
    let mut files = vec![
        profile,
        root.join("app.py"),
        root.join("build.py"),
        root.join("native_app.py"),
        root.join("sat_http.py"),
        root.join("sat_posix.py"),
        root.join("wit/world.wit"),
    ];
    let deps = root.join("wit/deps");
    println!("cargo:rerun-if-changed={}", deps.display());
    for entry in fs::read_dir(deps).expect("Python WIT dependencies") {
        let path = entry.unwrap().path();
        if path.extension().is_some_and(|ext| ext == "wit") {
            files.push(path);
        }
    }
    let native = root.join("target/native");
    println!("cargo:rerun-if-changed={}", native.display());
    if native.exists() {
        let mut expected: Vec<_> = spec["native"]
            .as_array()
            .unwrap()
            .iter()
            .map(|name| native.join(name.as_str().unwrap()))
            .collect();
        let mut actual: Vec<_> = fs::read_dir(&native)
            .unwrap()
            .map(|e| e.unwrap().path())
            .collect();
        expected.sort();
        actual.sort();
        assert_eq!(
            actual, expected,
            "rebuild the Python standard library in a clean target/native"
        );
        files.extend(expected);
    } else {
        println!(
            "cargo:warning=Building SAT without optional Python extensions. Run external_tools/python/build_native.py for the release profile."
        );
    }
    files.sort();
    let mut code = format!(
        "const COMPONENTIZE_PY_VERSION: &str = {version:?};\nconst PYTHON_INPUTS: &[(&str, &[u8])] = &[\n"
    );
    for path in files {
        println!("cargo:rerun-if-changed={}", path.display());
        let name = path
            .strip_prefix(root)
            .unwrap()
            .to_str()
            .unwrap()
            .replace('\\', "/");
        let absolute = path
            .canonicalize()
            .unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        code.push_str(&format!("({name:?}, include_bytes!({absolute:?})),\n"));
    }
    code.push_str("];\n");
    code.push_str(&sdk_builder(root, out));
    fs::write(out.join("python_inputs.rs"), code).unwrap();
}

// The SDK builder and all eight runtime libraries are staged together by
// build_componentizer.sh. Never discover native executables in wheel content.
fn sdk_builder(root: &Path, out: &Path) -> String {
    let dir = root.join("target/sdk34");
    println!("cargo:rerun-if-changed={}", dir.display());
    let mut exports = std::collections::BTreeSet::new();
    let binary = if dir.is_dir() {
        assert_eq!(env::var("TARGET").unwrap(), "x86_64-unknown-linux-gnu");
        for name in [
            "libpython3.14",
            "libc",
            "libc++",
            "libc++abi",
            "libwasi-emulated-mman",
            "libwasi-emulated-process-clocks",
            "libwasi-emulated-getpid",
            "libwasi-emulated-signal",
        ] {
            let path = dir.join(format!("{name}.so"));
            let bytes = fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
            let before = exports.len();
            for section in wasmparser::Parser::new(0).parse_all(&bytes) {
                if let wasmparser::Payload::ExportSection(section) = section.unwrap() {
                    for entry in section {
                        exports.insert(entry.unwrap().name.to_owned());
                    }
                }
            }
            assert!(exports.len() > before, "missing exports for {name}");
        }
        assert!(exports.contains("_ZdlPvm") && exports.contains("pipe"));
        let path = dir.join("componentize-py").canonicalize().unwrap();
        format!("Some(include_bytes!({path:?}))")
    } else {
        println!(
            "cargo:warning=No SDK 34 componentizer staged. Using the portable componentize-py fallback."
        );
        "None".to_owned()
    };
    fs::write(
        out.join("python_runtime_exports.txt"),
        exports.into_iter().collect::<Vec<_>>().join("\n"),
    )
    .unwrap();
    format!("const SDK_BUILDER: Option<&[u8]> = {binary};\n")
}
