"""The SAT host supplies this as Python code inside one WASI invocation."""
import code
import linecache
import sys
import types


class Console(code.InteractiveConsole):
    def __init__(self):
        main = types.ModuleType("__main__")
        sys.modules["__main__"] = main
        super().__init__(vars(main))
        self.inputs = self.locals["In"] = [""]
        self.outputs = self.locals["Out"] = {}

    def display(self, value):
        if value is not None:
            number = len(self.inputs) - 1
            print(prompt(f"Out[{number}]:", 31), end=" ")
            sys.__displayhook__(value)
            self.outputs[number] = value

    def runsource(self, source, filename, symbol="single"):
        self.inputs[-1] = source
        lines = source.splitlines(keepends=True)
        linecache.cache[filename] = (len(source), None, lines, filename)
        return super().runsource(source, filename, symbol)

    def run(self):
        sys.argv = [""]
        sys.displayhook = self.display
        print(f"Python {sys.version.split()[0]} • SAT on WASI")
        print("Type exit() or press Ctrl-D to leave.")
        while True:
            number = len(self.inputs)
            if self.buffer:
                label = "...:".rjust(len(f"In [{number - 1}]:"))
            else:
                label = f"\nIn [{number}]:"
            try:
                line = input(prompt(label, 32) + " ")
                if not self.buffer:
                    if not line.strip():
                        continue
                    if line.strip() in ("exit", "quit"):
                        break
                    self.filename = f"<In [{number}]>"
                    self.inputs.append("")
                self.push(line)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                self.resetbuffer()
                print("\nKeyboardInterrupt", file=sys.stderr)


def prompt(text, color):
    return f"\033[1;{color}m{text}\033[0m" if sys.stdout.isatty() else text


# app.py captures ordinary -c output. In console mode the host connects the
# original WASI streams to the terminal so input() and output are immediate.
sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
sys.stdout.reconfigure(line_buffering=True)
Console().run()
