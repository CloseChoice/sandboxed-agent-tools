"""Exercise package selection and the artifact boundary without a network or compiler."""
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import zipfile
import unittest
from unittest.mock import patch

import build

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sat/src"))
import local_wheels


class LocalPackages(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.wheels = self.root / "wheels"
        self.wheels.mkdir()
        (self.root / "generic.txt").write_text("")

    def artifact(self, name, requires):
        folder = self.root / name / "1.0"
        folder.mkdir(parents=True)
        source = folder / "tree.tar.gz"
        with tarfile.open(source, "w:gz") as archive:
            definition = tarfile.TarInfo(f"{name}/__init__.py")
            definition.size = 4
            archive.addfile(definition, io.BytesIO(b"x=1\n"))
        (folder / "LICENSE.txt").write_text("test fixture")
        recipe = folder / "recipe.toml"
        recipe.write_text(f'name="{name}"\nversion="1.0"\ntag="{local_wheels.TARGET}"\n'
                          f'sha256="{hashlib.sha256(source.read_bytes()).hexdigest()}"\n'
                          f'requires={requires!r}\n')
        build.build(recipe, source)
        return folder / "package.wasm"

    def test_universal_local_packages(self):
        for name, tags, filename_tag in [
            ("modern", ["py3-none-any"], "py3-none-any"),
            ("universal", ["py2-none-any", "py3-none-any"], "py2.py3-none-any"),
        ]:
            folder = self.root / name / "1.0"
            folder.mkdir(parents=True)
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as archive:
                dist = f"{name}-1.0.dist-info"
                archive.writestr(dist + "/METADATA", f"Name: {name}\nVersion: 1.0\n")
                info = "Root-Is-Purelib: true\n" + "".join(f"Tag: {tag}\n" for tag in tags)
                archive.writestr(dist + "/WHEEL", info)
            artifact = folder / "package.wasm"
            build.write_package(artifact, data.getvalue())
            with patch.object(local_wheels.subprocess, "run", side_effect=AssertionError):
                local_wheels.stage(self.root, self.wheels, [f"{name}==1.0"])
            self.assertEqual((self.wheels / f"{name}-1.0-{filename_tag}.whl").read_bytes(), data.getvalue())
            self.assertEqual((folder / "package.wasm.sha256").read_text().strip(),
                             hashlib.sha256(artifact.read_bytes()).hexdigest())

    def test_universal_artifact_rejects_native_extension(self):
        folder = self.root / "example" / "1.0"
        folder.mkdir(parents=True)
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("example-1.0.dist-info/METADATA", "Name: example\nVersion: 1.0\n")
            archive.writestr("example-1.0.dist-info/WHEEL", "Root-Is-Purelib: true\nTag: py3-none-any\n")
            archive.writestr("example/native.so", b"\0asm\x01\0\0\0")
        build.write_package(folder / "package.wasm", data.getvalue())
        with self.assertRaisesRegex(ValueError, "expected a WASI extension"):
            local_wheels.stage(self.root, self.wheels, ["example==1.0"])

    def test_graph_uses_guest_markers_and_prefers_local_artifacts(self):
        self.artifact("first", ["second>=1", 'missing; sys_platform == "win32"'])
        self.artifact("second", [])
        (self.root / "generic.txt").write_text("second==1.0\n")
        with patch.object(local_wheels.subprocess, "run", side_effect=AssertionError):
            local_wheels.stage(self.root, self.wheels, ["First==1.0"])
        self.assertEqual(len(list(self.wheels.glob("*.whl"))), 2)

    def test_unsupported_transitive_dependency(self):
        self.artifact("first", ["missing>=1"])
        with self.assertRaisesRegex(ValueError, "missing"):
            local_wheels.stage(self.root, self.wheels, ["first==1.0"])

    def test_rejects_trailing_bytes_and_conflicting_pins(self):
        artifact = self.artifact("first", [])
        with artifact.open("ab") as output:
            output.write(b"garbage")
        with self.assertRaisesRegex(ValueError, "length"):
            local_wheels.stage(self.root, self.wheels, ["first==1.0"])
        with self.assertRaisesRegex(ValueError, "conflicting pins"):
            local_wheels.stage(self.root, self.wheels, ["first==1.0,first==2.0"])


if __name__ == "__main__":
    unittest.main()
