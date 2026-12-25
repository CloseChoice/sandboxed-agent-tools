"""Offline data-only checks for the end-user wheel installer.

Run with the Python interpreter used by pip: python3 -I sat/test_install.py
"""
import io
from pathlib import Path
import runpy
import stat
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

installer = runpy.run_path(str(Path(__file__).parent / "src/local_wheels.py"))


class TestInstall(unittest.TestCase):
    def test_dist_info_identity(self):
        version = installer["Version"]("0.3.4")
        with ZipFile(io.BytesIO(), "w") as archive:
            root = "InquirerPy-0.3.4.dist-info/"
            archive.writestr(root + "WHEEL", b"")
            self.assertEqual(installer["dist_info"](archive, "inquirerpy", version), root)
            for name, release in [("other", version), ("inquirerpy", installer["Version"]("1"))]:
                with self.assertRaises(ValueError):
                    installer["dist_info"](archive, name, release)
            archive.writestr("inquirerpy-0.3.4.dist-info/WHEEL", b"")
            with self.assertRaises(ValueError):
                installer["dist_info"](archive, "inquirerpy", version)

    def test_regular_members(self):
        with ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("demo/", b"")
            archive.writestr("demo/__init__.py", b"")
            archive.writestr("demo-1.dist-info/METADATA", b"")
            installer["check_entries"](archive)

    def test_non_regular_member(self):
        with ZipFile(io.BytesIO(), "w") as archive:
            entry = ZipInfo("demo/link")
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(entry, b"")
            with self.assertRaises(ValueError):
                installer["check_entries"](archive)

    def test_metadata_size_before_read(self):
        with ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("demo-1.dist-info/WHEEL", b"")
            archive.infolist()[0].file_size = installer["MAX_METADATA"] + 1
            with self.assertRaises(ValueError):
                installer["check_entries"](archive)

    def test_duplicate_entries(self):
        with ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("demo/data", b"")
            with self.assertWarns(UserWarning):
                archive.writestr("demo/data", b"")
            with self.assertRaises(ValueError):
                installer["check_entries"](archive)

    def test_declared_aggregate_limit(self):
        with ZipFile(io.BytesIO(), "w") as archive:
            for n in range(5):
                archive.writestr(f"demo/{n}", b"")
                archive.infolist()[-1].file_size = 256 * installer["MIB"]
            with self.assertRaises(ValueError):
                installer["check_entries"](archive)

    def test_package_format_checked_before_writing(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "package.wasm"
            target = Path(work) / "test.whl"
            source.write_bytes(b"not a package")
            with self.assertRaises(ValueError):
                installer["unpack_artifact"](source, target)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
