"""Run in the WASI guest at componentization time, after extension imports."""
import encodings
import importlib.abc
from importlib import metadata, resources, util
import io
import pkgutil
import re
import sys
import zipfile
from pathlib import Path


class WheelResources(resources.abc.TraversableResources):
    def __init__(self, archive, package):
        self.root = zipfile.Path(archive, at=package.replace(".", "/") + "/")

    def files(self):
        return self.root


class WheelModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, archive):
        self.archive = archive
        self.modules = {}
        self.distributions = []
        for path in archive.namelist():
            if path.endswith(".py"):
                module = path[:-3].replace("/", ".")
                self.modules[module.removesuffix(".__init__")] = path
            elif path.endswith(".dist-info/METADATA"):
                self.distributions.append(path.rsplit("/", 1)[0])

    def find_spec(self, fullname, path=None, target=None):
        filename = self.modules.get(fullname)
        if filename is not None:
            return util.spec_from_loader(fullname, self, is_package=filename.endswith("/__init__.py"))
        return None

    def get_filename(self, fullname):
        return "/sat-packages/" + self.modules[fullname]

    def get_code(self, fullname):
        return compile(self.archive.read(self.modules[fullname]), self.get_filename(fullname), "exec")

    def exec_module(self, module):
        module.__file__ = self.get_filename(module.__name__)
        exec(self.get_code(module.__name__), module.__dict__)

    def get_resource_reader(self, fullname):
        return WheelResources(self.archive, fullname)

    def find_distributions(self, context=metadata.DistributionFinder.Context()):
        for directory in self.distributions:
            name = directory.split("-", 1)[0]
            if not context.name or re.sub(r"[-_.]+", "_", context.name.lower()) == name.lower():
                yield metadata.PathDistribution(zipfile.Path(self.archive, at=directory + "/"))


def install():
    archive = Path(__file__).with_name("sources.zip").read_bytes()
    finder = WheelModules(zipfile.ZipFile(io.BytesIO(archive)))
    sys.meta_path.append(finder)
    for name in finder.modules.keys() & sys.modules.keys():
        module = sys.modules[name]
        if getattr(module, "__path__", None) is not None:
            module.__spec__.loader = module.__loader__ = finder

    # Encodings are looked up dynamically, e.g. IDNA uses the punycode codec.
    for codec in pkgutil.iter_modules(encodings.__path__):
        if codec.name not in {"bz2_codec", "mbcs", "oem"}:
            __import__("encodings." + codec.name)
    # These APIs import their stdlib adapters on first use. Exercise them while
    # componentize-py still has the guest stdlib mounted.
    resources.files(resources)
    for distribution in finder.find_distributions():
        distribution.version
