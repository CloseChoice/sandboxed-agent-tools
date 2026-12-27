"""Run in the WASI guest, both standalone and with installed wheels."""
import _thread
from concurrent.futures import Future
import getpass
import http.cookiejar
import inspect
import optparse
import os
from pathlib import Path
import pathlib.types
import queue
import resource
import sqlite3
import sys
import threading
import time

assert "class OptionParser" in inspect.getsource(optparse.OptionParser)
assert Path("/python/pathlib/types.py").is_file()
assert not Path("/python/site-packages").exists()
try:
    Path("/python/denied.py").write_text("no")
except OSError:
    pass
else:
    raise AssertionError("writable standard library")

if "_ctypes" in sys.modules:
    import ctypes

    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int)]

    assert Point(1, 2).y == 2

db = sqlite3.connect(":memory:")
db.execute("create table sample(value integer)")
assert "CREATE TABLE sample" in "\n".join(db.iterdump())
db.close()
assert resource.getpagesize() == os.sysconf("SC_PAGE_SIZE") == 65536

def check_wait(name, wait, error=None):
    start = time.monotonic()
    try:
        result = wait(0.1)
    except Exception as exc:
        if error is None or not isinstance(exc, error):
            raise
    else:
        assert error is None and result is False, (name, result)
    elapsed = time.monotonic() - start
    assert 0.095 <= elapsed < 3, (name, elapsed)
    print(name, round(elapsed, 4))

lock = threading.Lock()
assert isinstance(lock, _thread.LockType)
assert lock.acquire(timeout=0.1)
assert not lock.acquire(False)
assert not lock.acquire(timeout=0)
for kwargs, error in [
    ({"blocking": False, "timeout": 1}, ValueError),
    ({"timeout": -2}, ValueError),
    ({"timeout": threading.TIMEOUT_MAX * 2}, OverflowError),
]:
    try:
        lock.acquire(**kwargs)
    except error:
        pass
    else:
        raise AssertionError(kwargs)
check_wait("Lock", lambda t: lock.acquire(timeout=t))
lock.release()
with lock:
    assert lock.locked()
assert not lock.locked()
event = threading.Event()
check_wait("Event", event.wait)
event.set()
assert event.wait(0)
condition = threading.Condition()
with condition:
    check_wait("Condition", condition.wait)
check_wait("Future", Future().result, TimeoutError)
check_wait("Semaphore", lambda t: threading.Semaphore(0).acquire(timeout=t))
for cls in (queue.Queue, queue.SimpleQueue):
    q = cls()
    check_wait(cls.__name__, lambda t: q.get(timeout=t), queue.Empty)
    q.put(1)
    assert q.get_nowait() == 1
print("stdlib and waits passed")

# Event loop startup must not need a socket pair or network grant.
import asyncio
import socket
import socketserver

assert socket.gethostname() == "sat"

import subprocess
try:
    subprocess.run(["git", "--version"])
except PermissionError:
    pass
else:
    raise AssertionError("unexpected external process")

if "fcntl" in sys.modules:
    import fcntl
    import termios

    # A window-size probe must take the caller's headless fallback.
    try:
        fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8))
    except OSError:
        pass
    else:
        raise AssertionError("unexpected terminal window")

assert socket.AF_UNIX not in (socket.AF_INET, socket.AF_INET6, socket.AF_UNSPEC)
assert socketserver.UnixStreamServer.address_family == socket.AF_UNIX
try:
    unexpected = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
except OSError:
    pass
else:
    unexpected.close()
    raise AssertionError("Unix sockets must remain unsupported")


async def exercise():
    q = asyncio.Queue()
    asyncio.get_running_loop().call_soon_threadsafe(q.put_nowait, 42)
    assert await q.get() == 42
    values = await asyncio.gather(*(asyncio.sleep(.01, result=i) for i in range(50)))
    assert values == list(range(50))
    try:
        await asyncio.wait_for(q.get(), .01)
    except TimeoutError:
        pass
    else:
        raise AssertionError("asyncio timeout did not expire")


asyncio.new_event_loop().close()
asyncio.run(exercise())
print("asyncio and socket compatibility passed")
