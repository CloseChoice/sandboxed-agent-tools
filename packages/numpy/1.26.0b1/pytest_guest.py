"""Executed in the WASI guest; targets is supplied by the host runner."""
import contextlib
import importlib.util
from pathlib import Path
import os
import sys
import tempfile
import traceback

os.chdir('/scratch')
os.environ.update(TMPDIR='/scratch', HOME='/scratch', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',HYPOTHESIS_NO_PLUGINS='1')
tempfile.tempdir='/scratch'
sys.dont_write_bytecode=True
# Add only explicitly mounted source trees. Already-snapshotted packages may
# retain build-time paths; append their matching mounted package directories.
for root in ['/1']:
    for name, module in tuple(sys.modules.items()):
        if getattr(module, '__path__', None) is None:
            continue
        directory = root + '/' + name.replace('.', '/')
        if os.path.isdir(directory) and directory not in module.__path__:
            module.__path__ = [*module.__path__, directory]
# pytest can resolve a test through the component's in-memory wheel finder,
# even with an explicit filename. Resolve upstream tests and fixtures first.
class TaggedTests:
    def find_spec(self, fullname, path=None, target=None):
        parts = fullname.split(".")
        leaf = parts[-1]
        if parts[0] != "numpy" or not ("tests" in parts or leaf == "conftest"
                or leaf.startswith("test_") or leaf.endswith("_test")):
            return None
        base = Path("/upstream").joinpath(*parts)
        for source in (base / "__init__.py", base.with_suffix(".py")):
            if source.is_file():
                return importlib.util.spec_from_file_location(fullname, source)
        raise ModuleNotFoundError(fullname, name=fullname)


sys.meta_path.insert(0, TaggedTests())
with open('/scratch/pytest.txt','w',buffering=1) as output, contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
    try:
        import pytest
        class Progress:
            def pytest_sessionstart(self, session):
                fixture = sys.modules.get("numpy.conftest")
                if getattr(fixture, "__file__", None) != "/upstream/numpy/conftest.py":
                    raise RuntimeError("pytest did not load the tagged NumPy conftest")

            def pytest_itemcollected(self, item):
                if item.module.__file__ != str(item.path) or not item.path.is_relative_to("/upstream"):
                    raise RuntimeError(f"unexpected test origin {item.module.__file__} for {item.path}")

            def pytest_collection_modifyitems(self, config, items):
                if os.path.exists('/scratch/remaining.txt'):
                    with open('/scratch/remaining.txt') as f: selected = set(f.read().splitlines())
                    removed = [item for item in items if item.nodeid not in selected]
                    items[:] = [item for item in items if item.nodeid in selected]
                    config.hook.pytest_deselected(items=removed)
            def pytest_collection_finish(self, session):
                with open('/scratch/collected.txt','w') as f:
                    for item in session.items: print(item.nodeid,file=f)
            def pytest_runtest_logstart(self, nodeid, location):
                with open('/scratch/current.txt','w') as f: print(nodeid,file=f)
            def pytest_runtest_logreport(self, report):
                if report.when=='call' or report.outcome!='passed':
                    with open('/scratch/outcomes.tsv','a') as f:
                        print(report.when, report.outcome, bool(getattr(report, "wasxfail", False)), report.nodeid, sep='\t', file=f)
                        if report.failed:
                            with open('/scratch/failures.txt','a') as errors:
                                print(report.nodeid, report.longrepr, file=errors)
            def pytest_collectstart(self, collector):
                with open("/scratch/collector.txt","w") as f: print(collector.nodeid,file=f)
            def pytest_collectreport(self, report):
                if report.failed:
                    with open('/scratch/collection-errors.txt','a') as f: print(report.nodeid, report.longrepr, file=f)
        args=['-q','--assert=plain','--color=no','--capture=sys','--tb=line','--continue-on-collection-errors',
              '-p','no:debugging','-p','no:cacheprovider','-p','no:faulthandler','-p','_hypothesis_pytestplugin',
              '--log-file=/scratch/pytest.log','--basetemp=/scratch/basetemp','--import-mode=importlib','-c','/upstream/pytest.ini', *targets]
        rc=int(pytest.main(args,plugins=[Progress()]))
        print('pytest exit code',rc)
    except BaseException:
        traceback.print_exc()
        rc=90
print(rc)
