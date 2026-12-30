"""Black-box SAT Python console contract. Run with a registered Python tool.

SAT_BINARY selects the CLI. Set SAT_CONSOLE_ARCHIVE to register a freshly
built python.tar in the temporary registry instead of copying a local tool.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
SAT = Path(os.environ.get("SAT_BINARY") or shutil.which("sat") or "sat").resolve()
COMMAND = [sys.executable, str(LOGGER), "--"] if LOGGER.exists() else [str(SAT)]
TEMP = None


def setUpModule():
    global TEMP
    TEMP = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(TEMP.cleanup)
    root = Path(TEMP.name) / "registry"
    home = Path(os.environ.get("SAT_HOME", Path.home() / ".sat"))
    archive = os.environ.get("SAT_CONSOLE_ARCHIVE")
    if archive:
        subprocess.run([*COMMAND, "register", str(Path(archive).resolve())],
                       input=b"[]\n" * 5 + b"unset\n", cwd=TEMP.name,
                       env=environment(), check=True, timeout=180)
    else:
        shutil.copytree(home / "tools/python", root / "tools/python")
    if name := os.environ.get("SAT_TEST_PYTHON_VENV"):
        shutil.copytree(home / "tools" / name, root / "tools" / name)


def environment(history=False):
    return dict(os.environ, SAT_HOME=str(Path(TEMP.name) / "registry"), SAT_BINARY=str(SAT), TERM="xterm-256color",
                SAT_PYTHON_HISTORY="1" if history else "0", SAT_CONSOLE_SECRET="host-only")


class Session(unittest.TestCase):
    def invoke(self, *args, data=""):
        result = subprocess.run([*COMMAND, *args], input=data, capture_output=True,
                                env=environment(), text=True, cwd=TEMP.name, timeout=120)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        return result.stdout, result.stderr

    def console(self, *lines, args=(), error=None):
        out, err = self.invoke("python", *args, data="".join(line + "\n" for line in lines))
        if error is None:
            self.assertEqual(err, "")
        else:
            self.assertIn(error, err)
        return out

    def test_banner_and_eof(self):
        self.assertRegex(self.console(), r"(?s)Python 3\.14.*WASI.*In \[1\]:")

    def test_empty_lines_do_not_consume_a_number(self):
        out = self.console("", "  ", "6 * 7")
        self.assertIn("Out[1]: 42", out)

    def test_none_and_assignments_are_silent(self):
        out = self.console("items = []", "items.append(7)", "None", "items")
        self.assertEqual(out.count("Out["), 1)
        self.assertIn("Out[4]: [7]", out)

    def test_print_is_not_an_expression_result(self):
        out = self.console("print('hello')", "print('world')")
        self.assertIn("hello\n", out)
        self.assertIn("world\n", out)
        self.assertNotIn("Out[", out)

    def test_unicode_and_literal_backslashes(self):
        self.assertIn("Out[2]: 'π ☕\\\\n'", self.console(r"π = 'π ☕\\n'", "π"))

    def test_functions_see_later_global_changes(self):
        out = self.console("x = 5", "def add(y):", "    return x + y", "", "x = 40", "add(2)")
        self.assertIn("Out[4]: 42", out)

    def test_triple_quoted_strings_preserve_whitespace(self):
        out = self.console('s = """alpha', '    ', 'omega"""', "s")
        self.assertIn(r"'alpha\n    \nomega'", out)

    def test_nested_blocks(self):
        out = self.console("values = []", "for i in range(4):", "    if i % 2:",
                           "        values.append(i)", "", "values")
        self.assertIn("Out[3]: [1, 3]", out)

    def test_bracket_continuation(self):
        self.assertIn("Out[1]: 42", self.console("sum([", "    40,", "    2,", "])"))

    def test_main_module_and_interactive_argv(self):
        out = self.console("import __main__, sys", "x = 42", "(__main__.x, sys.argv)")
        self.assertIn("(42, [''])", out)

    def test_input_reads_one_response(self):
        out = self.console("name = input('Name? ')", "Ada", "name.upper()")
        self.assertIn("Name? ", out)
        self.assertIn("Out[2]: 'ADA'", out)

    def test_last_value_survives_silent_commands_and_exceptions(self):
        out = self.console("40", "x = 2", "1/0", "_ + x", error="ZeroDivisionError")
        self.assertIn("Out[4]: 42", out)

    def test_history_preserves_original_source_and_values(self):
        out = self.console("3 + 4", "x = 0", "(In[1], Out[1], 2 in Out)")
        self.assertIn("('3 + 4', 7, False)", out)

    def test_pretty_print_long_values(self):
        self.assertIn("Out[1]:\n", self.console("list(range(60))"))

    def test_pretty_print_cycle(self):
        out = self.console("a=[]", "a.append(a)", "a", "a[0] is a")
        self.assertRegex(out, r"Out\[3\]: .*(Recursion|\.\.\.)")
        self.assertIn("Out[4]: True", out)

    def test_syntax_error_recovers(self):
        out = self.console("x=40", "x = )", "x + 2", error="SyntaxError")
        self.assertIn("Out[3]: 42", out)

    def test_traceback_identifies_original_function_cell(self):
        out, err = self.invoke("python", data="def fail():\n    return 1 / 0\n\nfail()\n6 * 7\n")
        self.assertRegex(err, r'(?s)Traceback.*In \[2\].*fail\(\).*In \[1\].*return 1 / 0.*ZeroDivisionError')
        self.assertIn("Out[3]: 42", out)

    def test_exception_messages_keep_line_breaks(self):
        _, err = self.invoke("python", data=r'raise ValueError("one\ntwo")' + "\n")
        self.assertIn("ValueError: one\ntwo\n", err)

    def test_bad_repr_does_not_end_the_session(self):
        out = self.console("class Bad:", "    def __repr__(self):", "        raise ValueError('bad repr')",
                           "", "Bad()", "6 * 7", error="bad repr")
        self.assertIn("Out[3]: 42", out)

    def test_exit_stops_pending_input(self):
        self.assertNotIn("after", self.console("exit()", "print('after')"))

    def test_quit_stops_pending_input(self):
        self.assertNotIn("after", self.console("quit()", "print('after')"))

    def test_fresh_session(self):
        self.console("private_name = 42")
        self.assertIn("Out[1]: False", self.console("'private_name' in globals()"))

    def test_inspect_doc_and_signature(self):
        out = self.console("def twice(x=1):", "    'Double the input.'", "    return 2*x", "", "twice?")
        self.assertIn("twice(x=1)", out)
        self.assertIn("Double the input.", out)

    def test_bound_method_signature_omits_receiver(self):
        out = self.console("class Adder:", "    def add(self, x, y=1):", "        return x+y",
                           "", "a = Adder()", "a.add?")
        self.assertIn("a.add(x, y=1)", out)

    def test_classmethod_signature_omits_class(self):
        out = self.console("class Thing:", "    @classmethod", "    def make(cls, size):",
                           "        pass", "", "Thing.make?")
        self.assertIn("Thing.make(size)", out)

    def test_unbound_method_signature_keeps_receiver(self):
        out = self.console("class Thing:", "    def run(self, size):", "        pass", "", "Thing.run?")
        self.assertIn("Thing.run(self, size)", out)

    def test_static_method_keeps_first_argument(self):
        out = self.console("class Thing:", "    @staticmethod", "    def run(size):",
                           "        pass", "", "Thing().run(4)", "Thing.run?")
        self.assertIn("Thing.run(size)", out)

    def test_inspection_does_not_evaluate_properties(self):
        out = self.console("calls=[]", "class Thing:", "    @property", "    def size(self):",
                           "        calls.append(1)", "", "x = Thing()", "x.size?", "calls")
        self.assertIn("Out[5]: []", out)

    def test_inspect_python_source(self):
        out = self.console("def f(x):", "    return x * 42", "", "f??")
        self.assertIn("def f(x):\n    return x * 42", out)

    def test_inspect_builtin_without_source(self):
        out = self.console("len??", "1+1")
        self.assertIn("Source unavailable", out)
        self.assertIn("Out[2]: 2", out)

    def test_missing_inspection_target_recovers(self):
        out = self.console("missing_name?", "6*7", error="missing_name")
        self.assertIn("Out[2]: 42", out)

    def test_trailing_question_in_comment_is_python(self):
        self.assertIn("Out[1]: 42", self.console("40 + 2  # right?"))

    def test_who_lists_public_names_only(self):
        out = self.console("amount=7", "_hidden=1", "%who")
        self.assertIn("amount", out)
        self.assertNotIn("_hidden", out)

    def test_history_contains_multiline_block_once(self):
        out = self.console("def f():", "    return 7", "", "f()", "%history")
        self.assertEqual(out.count("def f():"), 1)
        self.assertIn("    return 7", out)
        self.assertIn("2: f()", out)

    def test_time_executes_once_in_session(self):
        out = self.console("calls=[]", "%time calls.append(1)", "calls")
        self.assertIn("Wall time:", out)
        self.assertIn("Out[3]: [1]", out)

    def test_timeit_repeats_using_session_names(self):
        out = self.console("x = 42", "%timeit x + 1", "x")
        self.assertRegex(out, r"per loop.*loops")
        self.assertIn("Out[3]: 42", out)

    def test_magic_error_recovers(self):
        self.assertIn("Out[2]: 42", self.console("%time 1/0", "6*7", error="ZeroDivisionError"))

    def test_host_environment_is_private(self):
        out = self.console("import os", "os.getenv('SAT_CONSOLE_SECRET', 'hidden')")
        self.assertIn("Out[2]: 'hidden'", out)

    def test_file_requires_grant(self):
        path = Path(TEMP.name) / "unguarded.txt"
        path.write_text("host-only")
        out = self.console(f"open({str(path)!r}).read()", "1+1", error="Error")
        self.assertNotIn("host-only", out)
        self.assertIn("Out[2]: 2", out)

    def test_registry_stays_private_even_with_ancestor_grant(self):
        path = Path(TEMP.name) / "registry/private"
        path.write_text("host-only")
        out = self.console("open('/parent/registry/private').read()", "6*7",
                           args=("--", "--read", f"{TEMP.name}::/parent"), error="PermissionError")
        self.assertNotIn("host-only", out)
        self.assertIn("Out[2]: 42", out)

    def test_read_only_file_stays_unchanged(self):
        path = Path(TEMP.name) / "data.txt"
        path.write_text("original")
        out = self.console("open('/data', 'w').write('changed')", "open('/data').read()",
                           args=("--", "--read", f"{path}::/data"), error="PermissionError")
        self.assertIn("Out[2]: 'original'", out)
        self.assertEqual(path.read_text(), "original")

    def test_scratch_survives_cells_but_not_sessions(self):
        out = self.console("open('/tmp/a', 'w').write('ok')", "open('/tmp/a').read()")
        self.assertIn("Out[2]: 'ok'", out)
        self.assertIn("Out[2]: False", self.console("import os", "os.path.exists('/tmp/a')"))

    def test_json_execution_has_no_prompt(self):
        out, err = self.invoke("python", "--json", "-c", "print(42)")
        self.assertEqual((out.strip(), err), ('"42\\n"', ""))

    def test_script_execution_stays_noninteractive(self):
        path = Path(TEMP.name) / "script.py"
        path.write_text("print(6 * 7)")
        out, err = self.invoke("python", "/script.py", "--", "--read", f"{path}::/script.py")
        self.assertEqual((out.strip(), err), ("42", ""))

    def test_module_execution_stays_noninteractive(self):
        out, err = self.invoke("python", "-m", "platform")
        self.assertIn("wasi", out.lower())
        self.assertNotIn("In [", out)
        self.assertEqual(err, "")

    @unittest.skipUnless(os.environ.get("SAT_TEST_PYTHON_VENV"), "set SAT_TEST_PYTHON_VENV")
    def test_named_environment(self):
        out, err = self.invoke(os.environ["SAT_TEST_PYTHON_VENV"], data="x = 6\nx * 7\n")
        self.assertIn("Out[2]: 42", out)
        self.assertEqual(err, "")


@unittest.skipUnless(os.name == "posix", "requires a Unix pseudo-terminal")
class Terminal(unittest.TestCase):
    def shell(self, steps, history=False, tool="python"):
        import pty
        import select

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        proc = subprocess.Popen([*COMMAND, tool], stdin=slave, stdout=slave, stderr=slave,
                                env=environment(history), cwd=TEMP.name)
        os.close(slave)
        transcript = []
        try:
            for keys, prompt in [("", "In [1]:"), *steps]:
                os.write(master, keys.encode())
                output = b""
                deadline = time.monotonic() + (120 if not keys else 8)
                while True:
                    clean = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", output).decode(errors="replace")
                    if prompt in clean:
                        transcript.append(clean)
                        break
                    timeout = max(0, deadline - time.monotonic())
                    if not select.select([master], [], [], timeout)[0]:
                        self.fail((prompt, clean[-500:]))
                    try:
                        output += os.read(master, 8192)
                    except OSError:
                        self.fail((prompt, clean[-500:]))
            os.write(master, b"\x04")
            self.assertEqual(proc.wait(timeout=15), 0)
        finally:
            if proc.poll() is None:
                os.write(master, b"\x03")
                time.sleep(0.1)
                os.write(master, b"\x15exit()\r")
                proc.wait(timeout=15)
        return transcript

    def test_left_right_and_backspace(self):
        lines = self.shell([("43\x1b[D\x1b[C\x7f2\r", "In [2]:")])
        self.assertIn("Out[1]: 42", lines[-1])

    def test_up_and_down_navigate_history(self):
        lines = self.shell([("10\r", "In [2]:"), ("42\r", "In [3]:"),
                            ("\x1b[A\x1b[A\x1b[B\r", "In [4]:")])
        self.assertIn("Out[3]: 42", lines[-1])

    def test_reverse_search(self):
        lines = self.shell([("6 * 7\r", "In [2]:"), ("0\r", "In [3]:"),
                            ("\x126 *\r", "In [4]:")])
        self.assertIn("Out[3]: 42", lines[-1])

    def test_complete_local_name(self):
        lines = self.shell([("answer_value=42\r", "In [2]:"), ("answer_v\t\r", "In [3]:")])
        self.assertIn("Out[2]: 42", lines[-1])

    def test_complete_unicode_name(self):
        lines = self.shell([("größe=42\r", "In [2]:"), ("grö\t\r", "In [3]:")])
        self.assertIn("Out[2]: 42", lines[-1])

    def test_complete_in_middle_of_line(self):
        lines = self.shell([("quantity=40\r", "In [2]:"),
                            ("quant+2\x1b[D\x1b[D\t\r", "In [3]:")])
        self.assertIn("Out[2]: 42", lines[-1])

    def test_dotted_completion(self):
        lines = self.shell([("import math\r", "In [2]:"), ("math.sqr\t(81)\r", "In [3]:")])
        self.assertIn("Out[2]: 9.0", lines[-1])

    def test_instance_method_hint_omits_receiver(self):
        lines = self.shell([("items=[]\r", "In [2]:"), ("items.append(1)\r", "In [3]:")])
        self.assertIn("items.append(object, /)", lines[-1])
        self.assertNotIn("items.append(self,", lines[-1])

    def test_list_ambiguous_names(self):
        lines = self.shell([("berry_one, berry_two = 1, 2\r", "In [2]:"),
                            ("berry_\t\t", "berry_two"), ("\x15berry_one\r", "In [3]:")])
        self.assertIn("berry_one", lines[-2])

    def test_completion_does_not_run_a_property(self):
        lines = self.shell([("calls=[]\r", "In [2]:"),
                            ("class Probe:\r", "...:     "),
                            ("@property\r", "...:     "),
                            ("def value(self):\r", "...:         "),
                            ("calls.append(1)\r", "...:         "),
                            ("\r", "In [3]:"), ("p=Probe()\r", "In [4]:"),
                            ("p.value.real\t\x15calls\r", "In [5]:")])
        self.assertIn("Out[4]: []", lines[-1])

    def test_signature_is_a_hint_only(self):
        lines = self.shell([("len(", "len(obj"), ("'ab')\r", "In [2]:")])
        self.assertIn("Out[1]: 2", lines[-1])

    def test_incomplete_block_autoindent(self):
        lines = self.shell([("def f():\r", "...:     "), ("return 42\r", "...:     "),
                            ("\r", "In [2]:"), ("f()\r", "In [3]:")])
        self.assertIn("Out[2]: 42", lines[-1])

    def test_cancel_block_preserves_state_and_number(self):
        lines = self.shell([("x = 42\r", "In [2]:"), ("if True:\r", "...:     "),
                            ("\x03", "In [2]:"), ("x\r", "In [3]:")])
        self.assertIn("Out[2]: 42", lines[-1])

    def test_recall_whole_multiline_definition(self):
        lines = self.shell([("def f():\r", "...:     "), ("return 42\r", "...:     "),
                            ("\r", "In [2]:"), ("\x1b[A\r", "In [3]:"),
                            ("f()\r", "In [4]:")])
        self.assertIn("return 42", lines[-2])
        self.assertNotIn("Error", lines[-2])
        self.assertIn("Out[3]: 42", lines[-1])

    def test_history_skips_space_prefixed_commands(self):
        self.shell([("24 + 18\r", "In [2]:"), (" 123456\r", "In [3]:")], history=True)
        text = (Path(TEMP.name) / "registry/python-history/python.txt").read_text()
        self.assertIn("24 + 18", text)
        self.assertNotIn("123456", text)

    def test_history_is_not_shared_by_default(self):
        self.shell([("4141\r", "In [2]:")])
        lines = self.shell([("\x1b[A+1\r", "In [2]:")])
        self.assertIn("Out[1]: 1", lines[-1])

    @unittest.skipUnless(os.environ.get("SAT_TEST_PYTHON_VENV"), "set SAT_TEST_PYTHON_VENV")
    def test_named_editor_session(self):
        lines = self.shell([("answer_value=42\r", "In [2]:"), ("answer_v\t\r", "In [3]:")],
                           tool=os.environ["SAT_TEST_PYTHON_VENV"])
        self.assertIn("Out[2]: 42", lines[-1])


if __name__ == "__main__":
    unittest.main()
