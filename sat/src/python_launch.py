"""Run in the registered Python guest through its existing -c entry point."""
import json
import os
import sys
import types

mode, argv = json.loads(os.environ.pop("SAT_PYTHON_LAUNCH"))
main = types.ModuleType("__main__")
sys.modules["__main__"] = main
if mode == "script":
    sys.argv = argv
    filename = main.__file__ = os.path.abspath(argv[0])
    sys.path.insert(0, os.path.dirname(filename))
    # Compile bytes to honor Python encoding declarations.
    with open(filename, "rb") as stream:
        source = stream.read()
else:
    source = argv[0]
    sys.argv = ["-c", *argv[1:]]
    filename = "<string>"
    sys.path.insert(0, "")

try:
    exec(compile(source, filename, "exec"), vars(main))
except BaseException as error:
    # Omit the launcher frame from user tracebacks.
    error.__traceback__ = error.__traceback__.tb_next
    raise
