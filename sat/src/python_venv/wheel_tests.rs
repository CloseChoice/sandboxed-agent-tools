use super::*;
use std::io::Write;
use zip::{ZipWriter, write::SimpleFileOptions};

fn make(
    dir: &Path,
    project: &str,
    version: &str,
    headers: &str,
    files: &[(&str, &[u8])],
) -> Result<PathBuf> {
    let stem = format!("{project}-{version}");
    let path = dir.join(format!("{stem}-py3-none-any.whl"));
    let mut z = ZipWriter::new(fs::File::create_new(&path)?);
    let options = SimpleFileOptions::default();
    z.start_file(format!("{stem}.dist-info/METADATA"), options)?;
    write!(z, "Name: {project}\nVersion: {version}\n{headers}\n")?;
    z.start_file(format!("{stem}.dist-info/WHEEL"), options)?;
    write!(z, "Root-Is-Purelib: true\nTag: py3-none-any\n")?;
    for (name, data) in files {
        z.start_file(*name, options)?;
        z.write_all(data)?;
    }
    z.finish()?;
    Ok(path)
}

fn offline(dir: &Path, root: &Path, requirements: &[&str]) -> Result<wheels::Bundle> {
    let registry = Registry {
        index_url: None,
        index_url_env: None,
        extra_index_urls: vec![],
        pure_fallback: false,
    };
    fs::create_dir(root.join("site"))?;
    resolve::stage(
        &registry,
        Some(dir),
        true,
        &requirements
            .iter()
            .map(|s| s.to_string())
            .collect::<Vec<_>>(),
        root,
        &root.join("site"),
    )
}

#[test]
fn offline_extras_markers_backtracking_and_ownership() -> Result<()> {
    let dir = tempfile::tempdir()?;
    let root = tempfile::tempdir()?;
    make(
        dir.path(),
        "app_dist",
        "1",
        "Requires-Dist: dep[fast]\nRequires-Dist: ignored; sys_platform == 'linux'",
        &[(
            "app_dist-1.data/purelib/actual/__init__.py",
            b"raise Exception()",
        )],
    )?;
    make(dir.path(), "dep", "3", "Requires-Python: >=3.15", &[])?;
    make(
        dir.path(),
        "dep",
        "2",
        "Requires-Dist: absent; extra == 'fast'",
        &[],
    )?;
    make(
        dir.path(),
        "dep",
        "1",
        "Requires-Dist: plugin; extra == 'fast' and\n python_version == '3.14' and sys_platform == 'wasi'",
        &[("helper.py", b"")],
    )?;
    make(
        dir.path(),
        "plugin",
        "1",
        "",
        &[("plugin/__init__.py", b"")],
    )?;
    let bundle = offline(dir.path(), root.path(), &["App-Dist==1"])?;
    assert_eq!(bundle.required.into_iter().collect::<Vec<_>>(), ["actual"]);
    assert_eq!(bundle.owners["helper"], "dep==1");
    assert_eq!(bundle.owners["plugin"], "plugin==1");
    assert!(root.path().join("site/actual/__init__.py").is_file());
    Ok(())
}

#[test]
fn rejects_direct_dependencies_and_incompatible_targets() -> Result<()> {
    for header in [
        "Requires-Dist: dep @ https://example.org/dep.whl",
        "Requires-Python: >=3.15",
        "Requires-Dist: absent",
    ] {
        let dir = tempfile::tempdir()?;
        let root = tempfile::tempdir()?;
        make(dir.path(), "demo", "1", header, &[])?;
        assert!(offline(dir.path(), root.path(), &["demo==1"]).is_err());
    }
    Ok(())
}

#[test]
fn strip_foreign_helpers_from_pure_wheels() -> Result<()> {
    let dir = tempfile::tempdir()?;
    let root = tempfile::tempdir()?;
    let wheel = make(
        dir.path(),
        "demo",
        "1",
        "",
        &[
            ("demo.py", b"raise RuntimeError()"),
            ("lib.so.4", b"bad"),
            ("demo/a.dll", b"bad"),
            ("demo/a.pyd", b"bad"),
            (
                "demo-1.dist-info/RECORD",
                b"demo.py,,\nlib.so.4,,\ndemo/a.dll,,\n",
            ),
        ],
    )?;
    let original = fs::read(&wheel)?;
    offline(dir.path(), root.path(), &["demo==1"])?;
    assert_eq!(original, fs::read(&wheel)?);
    assert_eq!(
        fs::read_to_string(root.path().join("site/demo-1.dist-info/RECORD"))?,
        "demo.py,,\n"
    );
    let mut zip = zip::ZipArchive::new(fs::File::open(root.path().join("sources.zip"))?)?;
    for file in ["lib.so.4", "demo/a.dll", "demo/a.pyd"] {
        assert!(!root.path().join("site").join(file).exists());
        assert!(zip.by_name(file).is_err());
    }
    Ok(())
}

#[test]
fn reject_paths_collisions_and_invalid_identities() -> Result<()> {
    for file in [
        "../escape",
        "a/../../escape",
        "/absolute",
        "bad\\file",
        "C:evil",
        "a./foo",
        "other-1.dist-info/METADATA",
        "demo-1.data/purelib/demo.py",
    ] {
        let dir = tempfile::tempdir()?;
        let root = tempfile::tempdir()?;
        make(
            dir.path(),
            "demo",
            "1",
            "",
            &[("demo.py", b""), (file, b"")],
        )?;
        assert!(
            offline(dir.path(), root.path(), &["demo==1"]).is_err(),
            "{file}"
        );
        assert!(!root.path().join("escape").exists());
    }
    let dir = tempfile::tempdir()?;
    let root = tempfile::tempdir()?;
    let path = make(dir.path(), "other", "1", "", &[])?;
    fs::rename(path, dir.path().join("demo-1-py3-none-any.whl"))?;
    assert!(offline(dir.path(), root.path(), &["demo==1"]).is_err());
    Ok(())
}

#[test]
fn wrapped_package_works_offline_and_rejects_bad_header() -> Result<()> {
    use wasm_encoder::Encode;
    let dir = tempfile::tempdir()?;
    let root = tempfile::tempdir()?;
    fs::write(dir.path().join("generic.txt"), "")?;
    let path = make(dir.path(), "demo", "1", "", &[("demo.py", b"")])?;
    let mut data = b"\0asm\x01\0\0\0\0".to_vec();
    wasm_encoder::CustomSection {
        name: "sat.python.wheel.v1".into(),
        data: fs::read(path)?.into(),
    }
    .encode(&mut data);
    let wrapped = dir.path().join("demo/1/package.wasm");
    fs::create_dir_all(wrapped.parent().unwrap())?;
    fs::write(&wrapped, &data)?;
    let registry = Registry {
        index_url: None,
        index_url_env: None,
        extra_index_urls: vec![],
        pure_fallback: false,
    };
    let bundle = resolve::stage(
        &registry,
        Some(dir.path()),
        false,
        &["demo==1".to_string()],
        root.path(),
        &root.path().join("site"),
    )?;
    assert!(bundle.required.contains("demo"));
    data[8] = 1;
    fs::write(&wrapped, &data)?;
    assert!(wheels::skip_wrapper(&mut fs::File::open(wrapped)?).is_err());
    Ok(())
}

#[test]
fn native_extension_requires_matching_target_and_wasm_header() -> Result<()> {
    let dir = tempfile::tempdir()?;
    let tag = "cp314-cp314-wasip2_sdk34_wasm32";
    let name = format!("demo-1-{tag}.whl");
    let file = dir.path().join(&name);
    let wheel = wheels::Wheel::parse(&name, wheels::Source::File(file.clone())).unwrap();
    for (magic, declared, valid) in [
        (b"\0asm\x01\0\0\0", tag, true),
        (b"not wasm", tag, false),
        (b"\0asm\x01\0\0\0", "cp314-cp314-wasm32_wasi", false),
    ] {
        let mut zip = ZipWriter::new(fs::File::create(&file)?);
        let options = SimpleFileOptions::default();
        zip.start_file("demo-1.dist-info/METADATA", options)?;
        zip.write_all(b"Name: demo\nVersion: 1\n")?;
        zip.start_file("demo-1.dist-info/WHEEL", options)?;
        write!(zip, "Root-Is-Purelib: false\nTag: {declared}\n")?;
        zip.start_file("demo.so", options)?;
        zip.write_all(magic)?;
        zip.finish()?;
        assert_eq!(wheels::inspect(&file, &wheel).is_ok(), valid);
    }
    Ok(())
}

#[test]
fn reject_symlink_in_wheel() -> Result<()> {
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("demo-1-py3-none-any.whl");
    let mut zip = ZipWriter::new(fs::File::create(&path)?);
    zip.add_symlink("demo.py", "../outside", SimpleFileOptions::default())?;
    zip.finish()?;
    let wheel = wheels::Wheel::parse(
        "demo-1-py3-none-any.whl",
        wheels::Source::File(path.clone()),
    )
    .unwrap();
    let err = wheels::inspect(&path, &wheel).err().unwrap();
    assert!(err.to_string().contains("invalid wheel member"), "{err}");
    Ok(())
}
