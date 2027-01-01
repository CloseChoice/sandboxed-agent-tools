//! Component-owned, read-only package tree. No entry name is ever a host path.
use anyhow::{Result, ensure};
use bytes::Bytes;
use std::collections::BTreeMap;
use std::io::{Cursor, Read};
use std::ops::Bound::{Excluded, Unbounded};
use std::sync::OnceLock;
use wasm_encoder::Encode;
use wasmtime_wasi::p2::{
    FsResult, InputStream, Pollable, StreamError,
    bindings::filesystem::types::{self, ErrorCode},
};
use zip::ZipArchive;

const SECTION: &str = "sat.packages.v1";
const STDLIB: &str = "sat.stdlib.v1";
const MAX_STDLIB: usize = 64 * MIB;
// componentize-py 0.25 stages site-packages at /1. Imports can cache
// absolute paths (including inside native code) before the snapshot.
const ROOTS: [&str; 2] = ["/sat-packages", "/1"];
const MIB: usize = 1024 * 1024;
pub(crate) const MAX_ARCHIVE: usize = 512 * MIB;

pub(crate) fn append(component: &mut Vec<u8>, archive: &[u8]) -> Result<()> {
    append_section(component, SECTION, archive)
}

// Read the descriptor opened before guest code executed. Never resolve a
// guest-writable path on the host after running Python startup hooks.
pub(crate) fn append_stdlib(component: &mut Vec<u8>, file: std::fs::File) -> Result<()> {
    let mut archive = Vec::new();
    file.take(MAX_STDLIB as u64 + 1).read_to_end(&mut archive)?;
    ensure!(
        !archive.is_empty() && archive.len() <= MAX_STDLIB,
        "invalid stdlib archive size"
    );
    append_section(component, STDLIB, &archive)
}

fn append_section(component: &mut Vec<u8>, name: &str, archive: &[u8]) -> Result<()> {
    ensure!(archive.len() <= MAX_ARCHIVE, "package archive too large");
    component.push(0); // custom section
    wasm_encoder::CustomSection {
        name: name.into(),
        data: archive.into(),
    }
    .encode(component);
    Ok(())
}

// The component has already passed Wasmtime validation. Skip nested components
// and core modules by length; their private sections do not define our mounts.
pub(crate) fn load(component: &[u8]) -> Result<Option<Packages>> {
    let mut fs = Packages::default();
    if let Some(data) = custom_section(component, SECTION)? {
        fs.mount(data, &ROOTS)?;
    }
    if let Some(data) = custom_section(component, STDLIB)? {
        ensure!(data.len() <= MAX_STDLIB, "stdlib archive too large");
        fs.mount(data, &["/python"])?;
    }
    Ok((!fs.mounts.is_empty()).then_some(fs))
}

pub(crate) fn custom_section<'a>(component: &'a [u8], name: &str) -> Result<Option<&'a [u8]>> {
    let mut reader = wasmparser::BinaryReader::new(&component[8..], 8);
    let mut found = None;
    while !reader.eof() {
        let id = reader.read_u8()?;
        let mut section = reader.read_reader()?;
        if id == 0 && section.read_string()? == name {
            ensure!(found.is_none(), "multiple {name} sections");
            found = Some(
                &component[section.original_position() as usize..section.range().end as usize],
            );
        }
    }
    Ok(found)
}

// Inspect the outer wheel archive without instantiating the component or
// copying the full package tree. Standalone environments only ship stdlib.
pub(crate) fn wheel_archive(component: &[u8]) -> Result<Option<ZipArchive<Cursor<&[u8]>>>> {
    ensure!(
        wasmparser::Parser::is_component(component),
        "invalid Python component"
    );
    let Some(raw) = custom_section(component, SECTION)? else {
        ensure!(
            custom_section(component, STDLIB)?.is_some(),
            "environment has no embedded package metadata; rebuild it with sat python-venv install --replace"
        );
        return Ok(None);
    };
    ensure!(raw.len() <= MAX_ARCHIVE, "package archive too large");
    Ok(Some(checked_archive(Cursor::new(raw))?))
}

pub(crate) fn checked_archive<R: Read + std::io::Seek>(reader: R) -> Result<ZipArchive<R>> {
    let mut archive = ZipArchive::new(reader)?;
    ensure!(
        archive.len() <= 65536
            && !archive.has_duplicate_names()
            && !archive.has_overlapping_files()?,
        "invalid package archive"
    );
    Ok(archive)
}

#[derive(Default)]
pub(crate) struct Packages {
    archives: Vec<ZipArchive<Cursor<Bytes>>>,
    pub(crate) mounts: Vec<(&'static str, usize)>,
    nodes: Vec<Node>,
}

enum Node {
    Directory(BTreeMap<String, usize>),
    File {
        archive: usize,
        index: usize,
        size: usize,
        data: OnceLock<Option<Bytes>>,
    },
}

// The memory pipe in Wasmtime does not consult the filesystem I/O limit.
pub(crate) struct PackageStream {
    pub data: Bytes,
    pub limit: std::num::NonZeroUsize,
}

#[wasmtime_wasi::async_trait]
impl Pollable for PackageStream {
    async fn ready(&mut self) {}
}

#[wasmtime_wasi::async_trait]
impl InputStream for PackageStream {
    fn read(&mut self, size: usize) -> Result<Bytes, StreamError> {
        if self.data.is_empty() {
            return Err(StreamError::Closed);
        }
        let count = size.min(self.limit.get()).min(self.data.len());
        Ok(self.data.split_to(count))
    }
}

pub(crate) struct Entries {
    id: usize,
    last: Option<String>,
}

impl Packages {
    pub(crate) fn contains(&self, path: &str) -> bool {
        self.mounts.iter().any(|&(root, _)| {
            path.strip_prefix(root)
                .is_some_and(|tail| tail.is_empty() || tail.starts_with('/'))
        })
    }

    fn mount(&mut self, raw: &[u8], roots: &[&'static str]) -> Result<()> {
        ensure!(raw.len() <= MAX_ARCHIVE, "package archive too large");
        let mut archive = checked_archive(Cursor::new(Bytes::copy_from_slice(raw)))?;
        let nodes = &mut self.nodes;
        let root = nodes.len();
        nodes.push(Node::Directory(BTreeMap::new()));
        let mut expanded = 0;
        let mut names = 0;
        for index in 0..archive.len() {
            let file = archive.by_index(index)?;
            let path = std::str::from_utf8(file.name_raw())?;
            names += path.len();
            ensure!(
                names <= 16 * MIB
                    && path.len() <= 4096
                    && !path.contains(['\\', ':', '\0'])
                    && path.split('/').count() <= 128
                    && matches!(
                        file.unix_mode().unwrap_or_default() & 0o170000,
                        0 | 0o100000
                    ),
                "invalid package file"
            );
            ensure!(file.size() <= (256 * MIB) as u64, "package file too large");
            let size = file.size() as usize;
            expanded += size;
            ensure!(
                expanded <= MAX_ARCHIVE,
                "expanded package archive too large"
            );
            let mut parent = root;
            let mut parts = path.split('/').peekable();
            while let Some(part) = parts.next() {
                ensure!(!matches!(part, "" | "." | ".."), "invalid package path");
                let next = nodes.len();
                let Node::Directory(children) = &mut nodes[parent] else {
                    anyhow::bail!("package file used as directory");
                };
                if let Some(&id) = children.get(part) {
                    ensure!(parts.peek().is_some(), "duplicate package path");
                    parent = id;
                } else {
                    ensure!(next < 131072, "too many package paths");
                    children.insert(part.to_owned(), next);
                    nodes.push(if parts.peek().is_some() {
                        Node::Directory(BTreeMap::new())
                    } else {
                        Node::File {
                            archive: self.archives.len(),
                            index,
                            size,
                            data: OnceLock::new(),
                        }
                    });
                    parent = next;
                }
            }
        }
        self.archives.push(archive);
        self.mounts.extend(roots.iter().map(|&name| (name, root)));
        Ok(())
    }

    fn children(&self, id: usize) -> FsResult<&BTreeMap<String, usize>> {
        match &self.nodes[id] {
            Node::Directory(children) => Ok(children),
            _ => Err(ErrorCode::NotDirectory.into()),
        }
    }

    pub(crate) fn lookup(&self, mut id: usize, path: &str) -> FsResult<usize> {
        if path != "." {
            for part in path.split('/') {
                id = *self.children(id)?.get(part).ok_or(ErrorCode::NoEntry)?;
            }
        }
        Ok(id)
    }

    pub(crate) fn stat(&self, id: usize) -> types::DescriptorStat {
        let (type_, size) = match &self.nodes[id] {
            Node::Directory(_) => (types::DescriptorType::Directory, 0),
            Node::File { size, .. } => (types::DescriptorType::RegularFile, *size as u64),
        };
        types::DescriptorStat {
            type_,
            size,
            link_count: 1,
            data_access_timestamp: None,
            data_modification_timestamp: None,
            status_change_timestamp: None,
        }
    }

    pub(crate) fn hash(id: usize) -> types::MetadataHashValue {
        types::MetadataHashValue {
            lower: id as u64 + 1,
            upper: u64::MAX,
        }
    }

    pub(crate) fn entries(&self, id: usize) -> FsResult<Entries> {
        self.children(id)?;
        Ok(Entries { id, last: None })
    }

    pub(crate) fn next(&self, entries: &mut Entries) -> FsResult<Option<types::DirectoryEntry>> {
        let children = self.children(entries.id)?;
        let start = entries.last.as_ref().map_or(Unbounded, Excluded);
        let Some((name, &id)) = children.range::<String, _>((start, Unbounded)).next() else {
            return Ok(None);
        };
        entries.last = Some(name.clone());
        Ok(Some(types::DirectoryEntry {
            name: name.clone(),
            type_: self.stat(id).type_,
        }))
    }

    pub(crate) fn read_from(&self, id: usize, offset: u64) -> FsResult<Bytes> {
        let Node::File {
            archive,
            index,
            size,
            data,
        } = &self.nodes[id]
        else {
            return Err(ErrorCode::IsDirectory.into());
        };
        let bytes = data
            .get_or_init(|| {
                // Clones share both the compressed bytes and the central directory.
                let mut archive = self.archives[*archive].clone();
                let file = archive.by_index(*index).ok()?;
                let mut buffer = Vec::with_capacity(*size);
                file.take(*size as u64 + 1).read_to_end(&mut buffer).ok()?;
                (buffer.len() == *size).then(|| Bytes::from(buffer))
            })
            .as_ref()
            .ok_or(ErrorCode::Io)?;
        Ok(bytes.slice(offset.min(*size as u64) as usize..))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use zip::{ZipWriter, write::SimpleFileOptions};

    fn zip(paths: &[&str]) -> Vec<u8> {
        let mut writer = ZipWriter::new(Cursor::new(Vec::new()));
        for path in paths {
            writer
                .start_file(*path, SimpleFileOptions::default())
                .unwrap();
            writer.write_all(b"hello").unwrap();
        }
        writer.finish().unwrap().into_inner()
    }

    #[test]
    fn stream_respects_limit_until_eof() {
        let mut stream = PackageStream {
            data: Bytes::from_static(b"abcdefg"),
            limit: std::num::NonZeroUsize::new(4).unwrap(),
        };
        assert_eq!(&stream.read(8).unwrap()[..], b"abcd");
        assert_eq!(&stream.read(8).unwrap()[..], b"efg");
        assert!(matches!(stream.read(8), Err(StreamError::Closed)));
    }

    #[test]
    fn separate_stdlib_and_wheel_trees() -> Result<()> {
        let mut component = wat::parse_str("(component)")?;
        append_section(&mut component, STDLIB, &zip(&["email/utils.py"]))?;
        let fs = load(&component)?.unwrap();
        assert!(fs.contains("/python/email"));
        assert!(!fs.contains("/python3") && !fs.contains("/1"));
        append(&mut component, &zip(&["wheel.py"]))?;
        let fs = load(&component)?.unwrap();
        let [
            ("/sat-packages", wheels),
            ("/1", alias),
            ("/python", python),
        ] = fs.mounts[..]
        else {
            panic!("unexpected mounts");
        };
        assert_eq!(alias, wheels);
        assert!(fs.lookup(wheels, "email/utils.py").is_err());
        assert!(fs.lookup(python, "wheel.py").is_err());
        assert_eq!(
            fs.read_from(fs.lookup(python, "email/utils.py")?, 0)?,
            "hello"
        );
        append_section(&mut component, STDLIB, &zip(&["email/utils.py"]))?;
        assert!(load(&component).is_err());
        Ok(())
    }

    #[test]
    fn mount_boundaries() {
        let mut fs = Packages::default();
        fs.mount(&zip(&["sample.py"]), &ROOTS).unwrap();
        for path in ["/sat-packages", "/1", "/sat-packages/x", "/1/x"] {
            assert!(fs.contains(path));
        }
        for path in ["/sat-packages-new", "/11", "/x/1", "/"] {
            assert!(!fs.contains(path));
        }
    }

    #[test]
    fn custom_section_is_optional_and_unique() -> Result<()> {
        let mut component = wat::parse_str("(component)")?;
        assert!(load(&component)?.is_none());
        let data = zip(&["demo/data"]);
        append(&mut component, &data)?;
        let fs = load(&component)?.unwrap();
        assert_eq!(fs.stat(fs.lookup(0, "demo/data")?).size, 5);
        append(&mut component, &data)?;
        assert!(load(&component).is_err());
        Ok(())
    }

    #[test]
    fn rejects_ambiguous_names_and_file_directory_collisions() {
        for path in [
            "../secret",
            "/host",
            "a//b",
            "a/./b",
            "a/../b",
            r"a\b",
            "C:/data",
        ] {
            assert!(
                Packages::default().mount(&zip(&[path]), &ROOTS).is_err(),
                "{path}"
            );
        }
        for paths in [["a", "a/b"], ["a/b", "a"]] {
            assert!(Packages::default().mount(&zip(&paths), &ROOTS).is_err());
        }
    }

    #[test]
    fn directory_streams_are_independent_and_reads_share_bytes() -> Result<()> {
        let mut fs = Packages::default();
        fs.mount(&zip(&["demo/z", "demo/a"]), &ROOTS)?;
        let dir = fs.lookup(0, "demo")?;
        let mut first = fs.entries(dir)?;
        let mut second = fs.entries(dir)?;
        assert_eq!(fs.next(&mut first)?.unwrap().name, "a");
        assert_eq!(fs.next(&mut first)?.unwrap().name, "z");
        assert!(fs.next(&mut first)?.is_none());
        assert_eq!(fs.next(&mut second)?.unwrap().name, "a");
        assert!(fs.read_from(dir, 0).is_err());
        assert!(fs.lookup(0, "demo/missing").is_err());
        let id = fs.lookup(0, "demo/a")?;
        assert!(fs.entries(id).is_err());
        let Node::File { data, .. } = &fs.nodes[id] else {
            panic!()
        };
        assert!(data.get().is_none());
        let full = fs.read_from(id, 0)?;
        let tail = fs.read_from(id, 2)?;
        assert_eq!(&tail[..], b"llo");
        assert_eq!(full[2..].as_ptr(), tail.as_ptr());
        assert!(fs.read_from(id, u64::MAX)?.is_empty());
        Ok(())
    }
}
