"""Verify that source changes and artifact tampering invalidate the build cache."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

# Load this tool's builder even when the PyPA build package is installed.
spec = importlib.util.spec_from_file_location(
    "python_tool_build", Path(__file__).resolve().parents[1] / "build.py"
)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class BuildCacheTests(unittest.TestCase):
    def test_lazy_linked_extensions_follow_the_package_search_path(self):
        path = Path(__file__).resolve().parents[3] / "sat/src/python_package_resources.py"
        spec = importlib.util.spec_from_file_location("sat_package_resources", path)
        resources = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resources)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(sys, "path_hooks", sys.path_hooks.copy()), \
                patch.object(sys, "path_importer_cache", {}):
            resources.ROOT = tmp
            pkg = Path(tmp) / "pkg"
            pkg.mkdir()
            (pkg / "sibling.py").touch()
            find = importlib.machinery.PathFinder.find_spec
            self.assertIsNotNone(find("pkg.sibling", [str(pkg)]))
            self.assertIsNone(find("pkg.lazy", [str(pkg)]))

            suffix = importlib.machinery.EXTENSION_SUFFIXES[0]
            resources._install_linked_extensions(
                ["pkg/lazy" + suffix, "pkg/native/__init__.so", "pkg/ignored.txt"])
            importlib.invalidate_caches()
            lazy = find("pkg.lazy", [str(pkg)])
            self.assertIsInstance(lazy.loader, importlib.machinery.ExtensionFileLoader)
            self.assertEqual(lazy.origin, "/1/pkg/lazy" + suffix)
            self.assertTrue(lazy.has_location)
            self.assertIsNone(find("lazy", [tmp]))
            self.assertIsNone(find("pkg.ignored", [str(pkg)]))
            self.assertIsNotNone(find("pkg.sibling", [str(pkg)]))
            native = find("pkg.native", [str(pkg)])
            self.assertEqual(native.submodule_search_locations, [str(pkg / "native")])

    def test_package_imports_are_only_staged_for_the_guest(self):
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            site, base, extra = tmp / "site", tmp / "base", tmp / "extra"
            for folder in (site, base, extra):
                folder.mkdir()
            with patch.object(build, "TARGET", tmp / "target"):
                cmd = build.stage_component(base, "componentize-py", "out")
                (site / "sub").mkdir()
                (site / "sub/lazy.so").touch()
                other = build.stage_component(extra, "componentize-py", "out",
                                              site=site, modules=["sat_uninstalled_probe"])
                self.assertEqual(cmd, other)
                self.assertIn("sub/lazy.so", (extra / "app.py").read_text())
                self.assertNotIn("sub/lazy.so", (base / "app.py").read_text())
                self.assertTrue((extra / "app.py").read_text().startswith((base / "app.py").read_text()))
                self.assertIn("sat_uninstalled_probe", (extra / "app.py").read_text())
                self.assertNotIn("sat_uninstalled_probe", (base / "app.py").read_text())
                self.assertEqual((base / "sat_http.py").read_bytes(), (extra / "sat_http.py").read_bytes())
                with self.assertRaises(ValueError):
                    build.stage_component(extra, "componentize-py", "out", site=site, modules=["../bad"])

    def test_partial_native_profile_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / "native").mkdir()
            (target / "native/ssl.py").touch()
            with patch.object(build, "TARGET", target), self.assertRaises(ValueError):
                build.native_files()

    def test_cache_requires_matching_sources_builder_and_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            executables = target / "builder/bin"
            executables.mkdir(parents=True)
            (executables / "python").touch()
            (target / "builder/Scripts").mkdir()
            (target / "builder/Scripts/python.exe").touch()
            (root / "wit").mkdir()
            (root / "sat_posix.py").write_text("# guest id")
            (root / "app.py").write_text("# wrapper one\n")
            (root / "sat_http.py").write_text("# transport one\n")
            (root / "build.py").write_text("# builder\n")
            (root / "wit/world.wit").write_text("world test {}\n")
            builds = []

            def command(args, **kwargs):
                if "componentize" in args:
                    stage = Path(kwargs["cwd"])
                    assert stage != root and not (stage / "target").exists()
                    assert (stage / "app.py").is_file()
                    if "native_app" in args:
                        assert (stage / "native_app.py").is_file()
                        assert (stage / "ssl.py").is_file()
                    (stage / ".sat-stdlib.zip").write_bytes(b"fixture")
                    builds.append(args)
                    Path(args[-1]).write_bytes(b"component " + str(len(builds)).encode())
                return subprocess.CompletedProcess(args, 0, stdout=build.BUILDER)

            with (patch.object(build, "ROOT", root), patch.object(build, "TARGET", target),
                  patch.object(build.subprocess, "run", side_effect=command),
                  patch.object(build.subprocess, "check_output", return_value="Python 3.12.0"),
                  contextlib.redirect_stdout(io.StringIO())):
                artifact = build.build()
                build.build()
                self.assertEqual(len(builds), 1)
                (root / "app.py").write_text("# wrapper two\n")
                build.build()
                self.assertEqual(len(builds), 2)
                (root / "wit/world.wit").write_text("world changed {}\n")
                build.build()
                self.assertEqual(len(builds), 3)
                (root / "sat_http.py").write_text("# transport two\n")
                build.build()
                self.assertEqual(len(builds), 4)
                (root / "wit/deps").mkdir()
                (root / "wit/deps/http.wit").write_text("package wasi:http;\n")
                build.build()
                self.assertEqual(len(builds), 5)
                artifact.write_bytes(b"tampered")
                build.build()
                self.assertEqual(len(builds), 6)
                with patch.object(build, "BUILDER", "different-version"):
                    build.build()
                self.assertEqual(len(builds), 7)
                (root / "native_app.py").write_text("# native wrapper")
                native = target / "native"
                native.mkdir()
                for mod in ("_bz2", "_lzma", "_ssl", "mmap", "_ctypes", "fcntl", "_multiprocessing", "_hashlib"):
                    (native / f"{mod}.cpython-314-wasm32-wasi.so").touch()
                (native / "ssl.py").write_text("# original")
                build.build()
                self.assertIn("native_app", builds[-1])
                count = len(builds)
                build.build()
                self.assertEqual(len(builds), count)
                (native / "ssl.py").write_text("# changed")
                build.build()
                self.assertEqual(len(builds), count + 1)

                sdk = target / "sdk34/componentize-py"
                sdk.parent.mkdir()
                sdk.write_bytes(b"first sdk build")
                build.build()
                self.assertEqual(builds[-1][0], str(sdk.resolve()))
                count = len(builds)
                build.build()
                self.assertEqual(len(builds), count)
                sdk.write_bytes(b"second sdk build")
                build.build()
                self.assertEqual(len(builds), count + 1)


if __name__ == "__main__":
    unittest.main()
