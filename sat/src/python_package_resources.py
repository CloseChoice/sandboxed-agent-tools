"""Point snapshot imports and later imports at the same WASI package tree."""
import encodings
from importlib import machinery, metadata, resources
import pkgutil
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


def preload(names, dependencies):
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

        # Preload other modules to capture their stdlib dependencies, but
        # defer their Python exceptions until the program tries to use them.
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


def install():
    # Warm lazy stdlib adapters before componentize-py unmounts its stdlib.
    for codec in pkgutil.iter_modules(encodings.__path__):
        if codec.name not in {"bz2_codec", "mbcs", "oem"}:
            __import__("encodings." + codec.name)
    resources.files(resources)
    for distribution in metadata.distributions(path=[SITE]):
        distribution.version
        break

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
    sys.path[:] = [ROOT, *(entry for entry in sys.path if entry != SITE)]
    sys.path_importer_cache.pop(ROOT, None)
