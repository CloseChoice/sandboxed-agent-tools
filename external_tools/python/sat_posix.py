"""Guest-only POSIX compatibility for the single-user, headless WASI runtime."""
from collections import namedtuple
import errno
from importlib.machinery import ModuleSpec
import os
import sys
from types import ModuleType


def _module(name, **members):
    mod = ModuleType(name)
    mod.__spec__ = ModuleSpec(name, loader=None, origin="sat")
    vars(mod).update(members)
    sys.modules.setdefault(name, mod)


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
        VINTR=0, VEOF=4, ECHO=8, TCSANOW=0, TCSADRAIN=1, TCSAFLUSH=2)
_module("tty", tcgetattr=_no_tty, tcsetattr=_no_tty, setraw=_no_tty, setcbreak=_no_tty)
_module("pty", STDIN_FILENO=0, STDOUT_FILENO=1, STDERR_FILENO=2, CHILD=0,
        openpty=_unsupported, fork=_unsupported, spawn=_unsupported)
_module("resource", error=OSError, RLIMIT_NOFILE=7, RLIM_INFINITY=-1,
        getrlimit=_unsupported, setrlimit=_unsupported, getrusage=_unsupported)
