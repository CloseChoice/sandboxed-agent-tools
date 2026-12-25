"""Point snapshot imports and later imports at the same WASI package tree."""
import encodings
from importlib import machinery, metadata, resources
import pkgutil
import sys


# The pinned componentize-py puts app.py in /0 and site-packages in /1.
# SAT also exposes /1 at runtime for paths cached before the snapshot.
SITE = "/1"
ROOT = "/sat-packages"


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
