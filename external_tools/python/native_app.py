"""Snapshot the native stdlib extensions before their Python consumers."""
import _hashlib
import _multiprocessing
import ctypes
import ctypes.util
import concurrent.futures.process
import multiprocessing.pool
import fcntl
import bz2
import lzma
import mmap
import ssl

from app import WitWorld
