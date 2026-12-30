"""Numbered console and editor queries, executed only in the WASI guest."""
import builtins
import code
import contextlib
import inspect
import io
import json
import keyword
import linecache
import pprint
import sys
import time
import timeit
import traceback
import types


MAGICS = ("%history", "%who", "%time", "%timeit")


class Console(code.InteractiveConsole):
    def __init__(self):
        self.main = types.ModuleType("__main__")
        super().__init__(vars(self.main))
        self.inputs = self.locals["In"] = [""]
        self.outputs = self.locals["Out"] = {}
        self.number = 0
        self.argv = [""]
        self.color = sys.__stdout__.isatty()
        sys.__stdout__.reconfigure(line_buffering=True)
        print(f"Python {sys.version.split()[0]} • SAT on WASI", file=sys.__stdout__)
        print("Type exit() or press Ctrl-D to leave.", file=sys.__stdout__)

    def display(self, value):
        if value is None:
            return
        text = pprint.pformat(value, width=76, sort_dicts=False)
        label = f"Out[{self.number}]:"
        if self.color:
            label = f"\033[1;31m{label}\033[0m"
        print(label, text, sep="\n" if "\n" in text else " ")
        builtins._ = self.outputs[self.number] = value

    def resolve(self, name):
        # Never evaluate an expression or invoke a property for completion.
        root, *attrs = name.split(".")
        if not all(part.isidentifier() for part in [root, *attrs]):
            raise ValueError("Expected a name or dotted attribute")
        if root in self.locals:
            value = self.locals[root]
        elif root in vars(builtins):
            value = vars(builtins)[root]
        else:
            raise NameError(root)
        for attr in attrs:
            receiver = value
            value = inspect.getattr_static(receiver, attr)
            # Bind only known method descriptors. General getattr() here
            # would execute properties merely because the user typed Tab.
            if type(value) is staticmethod:
                value = value.__func__
            elif type(value) is classmethod:
                cls = receiver if isinstance(receiver, type) else type(receiver)
                value = types.MethodType(value.__func__, cls)
            elif (type(value) in (types.FunctionType, types.MethodDescriptorType,
                                  types.WrapperDescriptorType)
                  and not isinstance(receiver, type)
                  and inspect.getattr_static(type(receiver), attr, None) is value):
                value = value.__get__(receiver, type(receiver))
        return value

    def complete(self, word):
        parent, dot, prefix = word.rpartition(".")
        if word.startswith("%"):
            names = MAGICS
        elif dot:
            value = self.resolve(parent)
            # User-defined __dir__ may have side effects. Include module
            # exports and instance/class attributes without calling it.
            if isinstance(value, types.ModuleType):
                names = set(vars(value))
            elif isinstance(value, type):
                names = type.__dir__(value)
            else:
                names = object.__dir__(value)
        else:
            names = set(self.locals).union(vars(builtins), keyword.kwlist)
        return sorted(parent + dot + name for name in names
                      if isinstance(name, str) and name.startswith(prefix)
                      and (prefix.startswith("_") or not name.startswith("_"))
                      and (name.isidentifier() or name in MAGICS))[:512]

    def signature(self, name):
        value = self.resolve(name)
        try:
            return name + str(inspect.signature(value, eval_str=False))
        except (ValueError, TypeError):
            doc = inspect.getdoc(value)
            if doc and "(" in doc.splitlines()[0]:
                return doc.splitlines()[0]
            return ""

    def describe(self, name, source):
        value = self.resolve(name)
        print("Type:", type(value).__name__)
        signature = self.signature(name)
        if signature:
            print("Signature:", signature)
        print("Docstring:", inspect.getdoc(value) or "(none)")
        if source:
            try:
                print("Source:\n" + inspect.getsource(value).rstrip())
            except (TypeError, OSError):
                print("Source unavailable.")

    def magic(self, line):
        command, _, argument = line.partition(" ")
        if command == "%history":
            for i, cell in enumerate(self.inputs[1:-1], 1):
                print(f"{i}: {cell}")
        elif command == "%who":
            print("  ".join(sorted(k for k in self.locals
                                   if not k.startswith("_") and k not in ("In", "Out"))))
        elif command == "%time" and argument:
            start = time.perf_counter()
            try:
                exec(compile(argument, self.filename, "single"), self.locals)
            finally:
                print(f"Wall time: {(time.perf_counter() - start) * 1000:.3f} ms")
        elif command == "%timeit" and argument:
            timer = timeit.Timer(argument, globals=self.locals)
            count, elapsed = timer.autorange()
            print(f"{elapsed / count * 1e6:.3g} µs per loop ({count:,} loops)")
        else:
            print("Usage: %who, %history, %time CODE, %timeit CODE")

    def runsource(self, source, filename, symbol="single"):
        self.inputs[-1] = source
        linecache.cache[filename] = (len(source), None, source.splitlines(True), filename)
        line = source.strip()
        target = line.removesuffix("??" if line.endswith("??") else "?").strip()
        query = line.endswith("?") and all(part.isidentifier() for part in target.split("."))
        if "\n" not in line and (line.startswith("%") or query):
            try:
                if line.startswith("%"):
                    self.magic(line)
                else:
                    self.describe(target, line.endswith("??"))
            except Exception:
                self.showtraceback()
            return False
        return super().runsource(source, filename, symbol)

    def push_line(self, line):
        if not self.buffer:
            if not line.strip():
                return
            if line.strip() in ("exit", "quit"):
                raise SystemExit
            self.number += 1
            self.filename = f"<In [{self.number}]>"
            self.inputs.append("")
        # A whitespace-only line can finish an auto-indented block. If
        # Python still needs input, retain the exact text (e.g. in a string).
        if self.push("" if line.isspace() else line) and line.isspace():
            self.buffer[-1] = line

    def execute(self, line):
        # The component's -c handler creates a fresh __main__ per call. Keep
        # the user's module and command history across calls to this instance.
        sys.modules["__main__"] = self.main
        sys.argv = self.argv
        sys.displayhook = self.display
        with (contextlib.redirect_stdout(sys.__stdout__),
              contextlib.redirect_stderr(sys.__stderr__)):
            try:
                self.push_line(line)
            except SystemExit as error:
                if error.code not in (0, None):
                    raise
                return "exit"
            except KeyboardInterrupt:
                self.resetbuffer()
                print("\nKeyboardInterrupt", file=sys.stderr)
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
        return "more" if self.buffer else "next"

    def request(self, action, text):
        if action == "line":
            reply = self.execute(text)
        elif action == "cancel":
            if self.buffer:
                self.inputs.pop()
                self.number -= 1
                linecache.cache.pop(self.filename, None)
                self.resetbuffer()
            reply = "next"
        else:
            try:
                # Keep introspection warnings separate from the editor protocol.
                with (contextlib.redirect_stdout(io.StringIO()),
                      contextlib.redirect_stderr(io.StringIO())):
                    reply = self.complete(text) if action == "complete" else self.signature(text)
            except BaseException:
                reply = [] if action == "complete" else ""
        # The component mirrors normal writes for trap diagnostics. Return
        # editor data only via the component result, never on the terminal.
        io.StringIO.write(sys.stdout, json.dumps(reply))

    def run(self):
        while True:
            if self.buffer:
                label = "...:".rjust(len(f"In [{self.number}]:"))
            else:
                label = f"\nIn [{self.number + 1}]:"
            with contextlib.redirect_stdout(sys.__stdout__):
                try:
                    line = input(label + " ")
                except EOFError:
                    print()
                    return
            if self.execute(line) == "exit":
                return


sys._sat_console = Console()
