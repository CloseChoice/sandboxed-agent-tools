"""Terminal integration tests using an installed SAT Python tool (Unix)."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


@unittest.skipUnless(os.name == "posix", "requires a Unix pseudo-terminal")
class ConsoleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = Path(os.environ.get("SAT_HOME", Path.home() / ".sat"))
        shutil.copytree(home / "tools/python", self.root / "tools/python")

    def session(self, steps, history=False):
        import pty
        import select

        command = [os.environ.get("SAT_BINARY", "sat")]
        logger = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
        if logger.exists():
            command = [sys.executable, str(logger), "--"]
        env = dict(os.environ, SAT_HOME=str(self.root), TERM="xterm-256color",
                   SAT_PYTHON_HISTORY="1" if history else "0")
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        proc = subprocess.Popen([*command, "python"], stdin=slave, stdout=slave,
                                stderr=slave, env=env, cwd=self.root)
        os.close(slave)
        try:
            for keys, expected in [("", "In [1]:"), *steps]:
                os.write(master, keys.encode())
                output = b""
                deadline = time.monotonic() + 60
                # Send the next key only when the editor has restored raw mode.
                match = re.match(r"Out\[(\d+)\]", expected)
                prompt = f"In [{int(match[1]) + 1}]:" if match else expected
                while True:
                    clean = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", output)
                    if expected.encode() in clean and prompt.encode() in clean:
                        break
                    timeout = max(0, deadline - time.monotonic())
                    if not select.select([master], [], [], timeout)[0]:
                        self.fail((expected, output[-1000:]))
                    try:
                        output += os.read(master, 8192)
                    except OSError:
                        self.fail((expected, output[-1000:]))
            os.write(master, b"\x04")
            self.assertEqual(proc.wait(timeout=10), 0)
        finally:
            if proc.poll() is None:
                os.write(master, b"\x15exit()\r")
                proc.wait(timeout=10)

    def test_editing_and_live_queries(self):
        self.session([
            ("amount = 21\r", "In [2]:"),
            ("amou\t * 2\r", "Out[2]: 42"),
            ("\x1b[A\r", "Out[3]: 42"),
            ("def double(value):\r", "...:     "),
            ("return 2 * value\r", "...:     "),
            ("\r", "In [5]:"),
            ("doubl\t(", "double(value)"),
            ("4)\r", "Out[5]: 8"),
            ("import math\r", "In [7]:"),
            ("math.sqr\t(81)\r", "Out[7]: 9.0"),
            ("if True:\r", "...:     "),
            ("\x03", "In [8]:"),
            ("double(amount)\r", "Out[8]: 42"),
            ("\x12math.sqr\r", "Out[9]: 9.0"),
        ])
        self.assertFalse((self.root / "python-history").exists())

    def test_history_is_opt_in(self):
        self.session([("6 * 7\r", "Out[1]: 42")], history=True)
        self.session([("\x1b[A\r", "Out[1]: 42")], history=True)
        history = self.root / "python-history/python.txt"
        self.assertEqual(history.stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
