"""Point snapshot imports and later imports at the same WASI package tree."""
from importlib import machinery
import sys


# The pinned componentize-py puts app.py in /0 and site-packages in /1.
# SAT also exposes /1 at runtime for paths cached before the snapshot.
SITE = "/1"
ROOT = "/sat-packages"


class _DeferredImports:
    """Replay failed dependency imports without repeating their side effects."""

    def __init__(self):
        self.errors = {}

    def report(self, stream):
        import json

        errors = {}
        for module, exc in self.errors.items():
            # Some libraries mask a missing dependency with a second error
            # while trying a fallback. Include the chain, bounded even for cycles.
            chain = []
            for _ in range(4):
                if exc is None:
                    break
                try:
                    detail = str(exc)[:240]
                except Exception:
                    detail = "<unprintable exception>"
                chain.append(f"{type(exc).__name__}: {detail}")
                if exc.__cause__ is not None:
                    exc = exc.__cause__
                else:
                    exc = None if exc.__suppress_context__ else exc.__context__
            errors[module] = chain[-1]
            if chain[0] != chain[-1]:
                errors[module] += f" (final error: {chain[0]})"
        json.dump(errors, stream)

    def find_spec(self, fullname, path=None, target=None):
        error = self.errors.get(fullname)
        if error is not None:
            raise error.with_traceback(None)


class _LinkedFinder(machinery.FileFinder):
    """Resolve lazy imports of already-linked extensions by their linker paths."""

    def __init__(self, path, modules):
        super().__init__(path, (machinery.SourceFileLoader, machinery.SOURCE_SUFFIXES),
                         (machinery.SourcelessFileLoader, machinery.BYTECODE_SUFFIXES))
        self.modules = modules

    def find_spec(self, fullname, target=None):
        name = fullname.rpartition(".")[2]
        entry = self.modules.get(name)
        if entry is None:
            return super().find_spec(fullname, target)
        origin, package = entry
        loader = machinery.ExtensionFileLoader(fullname, origin)
        spec = machinery.ModuleSpec(fullname, loader, origin=origin, is_package=package)
        spec.has_location = True
        if package:
            spec.submodule_search_locations.append(self.path + "/" + name)
        return spec


def _install_linked_extensions(paths):
    # The package zip deliberately omits native code. componentize-py links
    # each library once, under /1, but Python now searches /sat-packages.
    # Preserve normal sys.path ordering and keep unrelated directories alone.
    directories = {}
    for path in paths:
        folder, _, filename = path.rpartition("/")
        for suffix in machinery.EXTENSION_SUFFIXES:
            if filename.endswith(suffix):
                name = filename[:-len(suffix)]
                break
        else:
            continue
        package = name == "__init__"
        if package:
            folder, _, name = folder.rpartition("/")
        if not name.isidentifier():
            continue
        directory = ROOT + ("/" + folder if folder else "")
        directories.setdefault(directory, {}).setdefault(name, (SITE + "/" + path, package))

    if directories:
        def linked_hook(path):
            if path not in directories:
                raise ImportError
            return _LinkedFinder(path, directories[path])

        sys.path_hooks.insert(0, linked_hook)
        for directory in directories:
            sys.path_importer_cache.pop(directory, None)


def preload(names, dependencies, extensions):
    """Compile wheel source under its runtime filename, including nested code."""
    import importlib
    import os
    import site

    # A WASI network handle belongs to a single store. Even a failed
    # bind (e.g. urllib3 probing IPv6) can leave one cached in libc.
    # Refuse Python probes before they enter libc during initialization.
    # Runtime capabilities continue to be enforced by the host.
    import errno
    initializing = True

    def snapshot_guard(event, args):
        if initializing and event.startswith("socket."):
            raise PermissionError(errno.EACCES, "network unavailable during Python snapshot")

    sys.addaudithook(snapshot_guard)
    original = machinery.SourceFileLoader.source_to_code

    def source_to_code(loader, data, path, *, _optimize=-1):
        if isinstance(path, str) and path.startswith(SITE + "/"):
            path = ROOT + path[len(SITE):]
        return original(loader, data, path, _optimize=_optimize)

    machinery.SourceFileLoader.source_to_code = source_to_code
    report = open("/0/.sat-imports.json", "w", encoding="utf-8")
    try:
        for path in list(sys.path):
            if path and os.path.isdir(path):
                site.addsitedir(path)
        # A requested module (and anything it actually needs) must load.
        for name in names:
            importlib.import_module(name)

        # Probe dependencies for installation warnings. Defer their Python
        # exceptions until the program tries to use them.
        deferred = _DeferredImports()
        for name in dependencies:
            if name in sys.modules and sys.modules[name] is not None:
                continue
            before = set(sys.modules)
            try:
                importlib.import_module(name)
            except Exception as exc:
                # importlib removes the failed parent but leaves successfully
                # imported children behind. Do not expose that partial tree.
                for child in sys.modules.keys() - before:
                    if child.startswith(name + "."):
                        sys.modules.pop(child, None)
                deferred.errors[name] = exc.with_traceback(None)
                if len(deferred.errors) == 1:
                    sys.meta_path.insert(0, deferred)
        deferred.report(report)
    finally:
        report.close()
        machinery.SourceFileLoader.source_to_code = original
        initializing = False
    install()
    _install_linked_extensions(extensions)


def install():
    for name, module in tuple(sys.modules.items()):
        spec = getattr(module, "__spec__", None)
        if spec is None:
            continue
        if isinstance(spec.loader, machinery.SourceFileLoader) and (spec.origin or "").startswith(SITE + "/"):
            filename = ROOT + spec.origin[len(SITE):]
            module.__file__ = spec.origin = filename
            module.__loader__ = spec.loader = machinery.SourceFileLoader(name, filename)
            module.__cached__ = spec.cached = None
        if spec.submodule_search_locations is not None and spec.origin is not None:
            paths = list(spec.submodule_search_locations)
            if any(path.startswith(SITE + "/") for path in paths):
                module.__path__ = spec.submodule_search_locations = [
                    ROOT + path[len(SITE):] if path.startswith(SITE + "/") else path
                    for path in paths
                ]

    sys.dont_write_bytecode = True
    # Preserve the snapshot's search order, including /python before wheels.
    sys.path[:] = [ROOT if entry == SITE else entry for entry in sys.path]
    sys.path_importer_cache.pop(ROOT, None)
