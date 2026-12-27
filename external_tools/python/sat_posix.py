"""Guest-only POSIX compatibility for the single-user, headless WASI runtime."""
import _thread
from collections import namedtuple
import errno
from importlib.machinery import ModuleSpec
import os
import queue
import subprocess
import sys
import threading
import time
from types import ModuleType


def _module(name, **members):
    mod = ModuleType(name)
    mod.__spec__ = ModuleSpec(name, loader=None, origin="sat")
    vars(mod).update(members)
    sys.modules.setdefault(name, mod)


# WASI cannot launch programs. Make that denial a PermissionError so
# executable probes can use their permission-denied fallback.
class _DeniedProcess(subprocess.Popen):
    def __init__(self, *args, **kwargs):
        raise PermissionError(errno.EACCES, "process creation is unavailable in SAT")


subprocess.Popen = _DeniedProcess
# GitPython otherwise treats a missing Git executable as an import error.
# GitDB's in-process reader works without a command-line client.
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")


def _guest_id():
    return 1000


def _lookup(key, expected, record):
    if key != expected:
        raise KeyError(key)
    return record


def _group():
    return struct_group("sat", "x", _guest_id(), ["sat"])


def _no_tty(*args):
    raise OSError(errno.ENOTTY, "SAT has no terminal")


def _unsupported(*args, **kwargs):
    raise OSError(errno.ENOSYS, "operation unavailable in WASI")


# Never use host user or group information, even in a privileged build.
for name in ("getuid", "geteuid", "getgid", "getegid"):
    if not hasattr(os, name):
        setattr(os, name, _guest_id)

struct_passwd = namedtuple("struct_passwd", "pw_name pw_passwd pw_uid pw_gid pw_gecos pw_dir pw_shell", module="pwd")
struct_group = namedtuple("struct_group", "gr_name gr_passwd gr_gid gr_mem", module="grp")
_user = struct_passwd("sat", "x", _guest_id(), _guest_id(), "", "/home/sat", "")
_module("pwd", struct_passwd=struct_passwd, getpwall=lambda: [_user],
        getpwuid=lambda uid: _lookup(uid, _user.pw_uid, _user),
        getpwnam=lambda name: _lookup(name, _user.pw_name, _user))
_module("grp", struct_group=struct_group, getgrall=lambda: [_group()],
        getgrgid=lambda gid: _lookup(gid, _user.pw_gid, _group()),
        getgrnam=lambda name: _lookup(name, _user.pw_name, _group()))

# Packages often import their interactive helpers even in noninteractive mode.
# All terminal and process operations fail explicitly, including on stdin.
_module("termios", error=OSError, tcgetattr=_no_tty, tcsetattr=_no_tty,
        tcdrain=_no_tty, tcflush=_no_tty, tcflow=_no_tty, tcsendbreak=_no_tty,
        tcgetwinsize=_no_tty, tcsetwinsize=_no_tty,
        TIOCGWINSZ=0x5413, VINTR=0, VEOF=4, ECHO=8, TCSANOW=0, TCSADRAIN=1, TCSAFLUSH=2)
_module("tty", tcgetattr=_no_tty, tcsetattr=_no_tty, setraw=_no_tty, setcbreak=_no_tty)
_module("pty", STDIN_FILENO=0, STDOUT_FILENO=1, STDERR_FILENO=2, CHILD=0,
        openpty=_unsupported, fork=_unsupported, spawn=_unsupported)
_module("resource", error=OSError, RLIMIT_NOFILE=7, RLIM_INFINITY=-1,
        getpagesize=lambda: os.sysconf("SC_PAGE_SIZE"),
        getrlimit=_unsupported, setrlimit=_unsupported, getrusage=_unsupported)


# A stable guest name needs neither a host lookup nor a network handle.
# Keep it identical during wheel initialization and later execution.
import socket


def _guest_hostname():
    return "sat"


socket.gethostname = _guest_hostname

# WASI uses 1 for AF_INET. Use a distinct, unsupported family so importing
# socketserver exposes its Unix classes without ever opening an IP socket.
if not hasattr(socket, "AF_UNIX"):
    socket.AF_UNIX = 3

# The only WASI thread runs the selector. No other thread or OS signal
# handler can wake it. Keep the selector, scheduling and timers unchanged.
from asyncio.selector_events import BaseSelectorEventLoop


def _no_self_pipe(loop):
    loop._ssock = loop._csock = None


def _no_wakeup(loop):
    pass


BaseSelectorEventLoop._make_self_pipe = _no_self_pipe
BaseSelectorEventLoop._close_self_pipe = _no_self_pipe
BaseSelectorEventLoop._write_to_self = _no_wakeup


# Both supported WASI libcs have broken timed condition waits. A held
# primitive lock cannot change owners while the only thread sleeps.
_native_lock = _thread.allocate_lock


class Lock:
    __slots__ = ("_lock", "__weakref__")

    def __init__(self):
        self._lock = _native_lock()

    def acquire(self, blocking=True, timeout=-1):
        if not self._lock.locked() or not blocking:
            return self._lock.acquire(blocking, timeout)
        # Reuse CPython's argument checks (including NaN and TIMEOUT_MAX)
        # on an uncontended lock, without entering the libc wait path.
        _native_lock().acquire(blocking, timeout)
        if timeout == -1:
            raise RuntimeError("indefinite lock wait on the only WASI thread")
        if timeout:
            time.sleep(timeout)
        return False

    def locked(self):
        return self._lock.locked()

    def release(self):
        self._lock.release()

    def _at_fork_reinit(self):
        self._lock = _native_lock()

    __enter__ = acquire
    acquire_lock = acquire
    locked_lock = locked
    release_lock = release

    def __exit__(self, *exc):
        self.release()


threading.Lock = threading._allocate_lock = threading._LockType = Lock
_thread.allocate_lock = _thread.LockType = Lock
# CPython's C SimpleQueue bypasses threading.Condition. Use the stdlib's
# semaphore-backed implementation to share the same timeout handling.
queue.SimpleQueue = queue._PySimpleQueue
