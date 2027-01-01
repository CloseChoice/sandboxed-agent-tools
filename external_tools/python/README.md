# Sandboxed Python

CPython 3.14 in a WASI component, built from [app.py](app.py) and
[wit/world.wit](wit/world.wit) with pinned `componentize-py==0.25.0`.
The Linux x86-64 release embeds a patched WASI SDK 34 componentizer.
SAT resolves wheels in Rust using `pep508_rs` and `resolvo`. With the
bundled builder, `sat python-venv install` works without host Python, pip
or uv. By default, SAT checks wasiwheels.org
first and queries PyPI for pure Python wheels only when that project has
no compatible wheel on the WASI index. An explicit `[python]` section
in `SAT_HOME/sat.toml` or a named registry disables this implicit fallback.
Remote indexes must serve HTTPS Simple API HTML with SHA-256 wheel
links on the same origin (PyPI may use files.pythonhosted.org). SAT checks
each hash before reading wheel metadata. Source builds of packages and
direct URL dependencies are disabled.

Use `--wheels-dir` with exact pins for offline package resolution. Package code
runs in the WASI guest. SAT stages its bundled executable in private scratch
only on a cache miss. Set `SAT_BUILD_TMP` to an executable filesystem if the
system temporary directory is mounted with `noexec`.

`SAT_COMPONENTIZE_PY` still overrides the bundled builder when it points
to a trusted componentize-py 0.25.0 installation. Source builds without
the SDK 34 inputs fall back to the portable PyPI builder, which needs
host Python, `uv` and network access on first setup. That builder lacks exception handling
and some SDK 34 libc symbols, so it cannot load every native wheel.

## Scripts and arguments

Use the same commands with `python` or a named environment. From a project
directory containing `main.py` and `helper.py`, run

```sh
sat python main.py arg1 --flag -- --read "$PWD"
sat python -c 'import sys; print(sys.argv)' arg1 --flag
sat python -m main arg1 --flag -- --read "$PWD"
```

The first command sets `sys.argv` to `['main.py', 'arg1', '--flag']`.
The second uses `'-c'` as the first entry. Options after the script path,
code or module name belong to Python, including `--help` and `--json`.
For SAT's JSON output, put `--json` before the script, `-c` or `-m`.
SAT removes the final permission suffix (such as `-- --read "$PWD"`).

Scripts search their own directory first for imports. With the directory
grant, `import helper` can load `helper.py` and `import helpers` can load a
local `helpers/__init__.py`. These files stay in the project. Grant only
`--read "$PWD/main.py"` if the script needs no other project files.
For `-c` and `-m`, grant the current directory to import from it.
Paths mapped with `--read "$PWD::/project"` are available under the guest
name, for example `sat python /project/main.py -- --read "$PWD::/project"`.

## Interactive console

Run `sat python` with no arguments to start one Python session inside WASI.
For example, enter the following at the numbered prompts.

```text
In [1]: numbers = [2, 4, 6]

In [2]: sum(numbers)
Out[2]: 12

In [3]: _ / len(numbers)
Out[3]: 4.0
```

Use the same console in a named environment by running its name with no
arguments, for example `sat numpy-tests`. Python executes inside one WASI
instance for the whole session, including completion and inspection.

| Key or command | Action |
| --- | --- |
| Tab, then Tab again | Complete a name or dotted attribute, then list matches |
| Up / Down, Ctrl-R | Recall previous inputs or search backwards |
| Left / Right | Move the cursor within the current line |
| `len(` | Show a signature hint when available |
| `len?`, `function??` | Read documentation or show available Python source |
| `%who`, `%history` | List user names or previous inputs in this session |
| `%time sum(range(100))` | Run once and print elapsed time |
| `%timeit sum(range(100))` | Run repeatedly and report time per loop |
| `_`, `In[2]`, `Out[2]` | Recall the last result, input 2 or its result |

The terminal editor colors prompts and Python syntax, suggests indentation
and pretty-prints results. Press Enter on a blank continuation line to finish
a block. Ctrl-C cancels input while editing. Interrupting executing Python
can end the session. Use `exit()`, `quit()` or Ctrl-D to leave.
Piped input uses the simpler line reader. Completion and inspection accept
names and dotted attributes. Dynamic attributes and native source may be
unavailable. Use `%timeit` only with code you intend to run many times.

History stays in memory by default. To enable history across terminal
sessions for a particular invocation, use `SAT_PYTHON_HISTORY=1 sat python`.
The host saves up to 1,000 entries per tool in plain text under
`$SAT_HOME/python-history/` (normally `~/.sat/python-history/`). The editor
skips entries beginning with whitespace. Avoid recording secrets. The guest
receives a recalled command when you submit it. The history file itself
requires the same file grants as any other host file.

The console connects to terminal input and output. File and network access
use the usual SAT grants, for example `sat python -- --read /path/to/data`.
The guest's temporary files disappear on exit. Use `-c`, `-m` or a script
path for noninteractive execution.

## Python environments

List installed environment names and export all pinned distributions,
including transitive dependencies, from an environment named `numpy-tests`.

```sh
sat python-venv list
sat python-venv freeze numpy-tests > requirements.txt
```

These commands read local manifests and embedded wheel metadata without
running guest code. An environment built without packages produces an empty
file. The output records versions only. It does not include wheel hashes,
registry settings or import status.

Standalone Python is the zero-package case of the same builder used by
`sat python-venv install`. SAT embeds the guest code,
HTTP adapter, WIT definitions and staged WASI extensions at Cargo build time.
The wheel resolver supplies an isolated guest site directory when requested.
The Rust host invokes the trusted componentizer directly. Package imports
and startup hooks run inside WASI. During that snapshot, Python socket
operations raise `PermissionError` before libc can cache a builder network
handle. This covers Python audit events, including IPv6 socket probes and
DNS lookups. Native libraries calling libc directly bypass Python audit
events. The runtime still enforces the registered grants.

SAT scopes native extension exports in the temporary installation tree.
An extension keeps its Python entry points, WASM runtime exports and
symbols needed by other libraries. Private global offset table references
receive matching local names. Support libraries without a Python initializer
remain global. The SDK build indexes exports from the componentizer's
libpython, libc, libc++, libc++abi and four WASI emulation libraries.
Extensions can keep private copies of those symbols. For example, NumPy can
use the runtime's C++ delete operator alongside multiple SciPy extensions.
An import with two possible extension providers and no shared provider
still produces a build error naming both.
The original wheels stay unchanged. Some universal pure-Python wheels
include optional native helpers. SAT omits `.so` (including numeric versions),
`.pyd`, `.dll`, `.dylib` and `.exe` helpers when staging pure wheels,
updates the staged RECORD and drops obsolete
RECORD signatures. Such helpers cannot run in the guest. WASI wheels still
require core Wasm extension headers.
Use `sat python-venv install` with `--replace` to rebuild old environments.

Both standalone Python and installed environments carry the componentizer's
WASI standard-library sources and data in the `sat.stdlib.v1` custom section.
The runtime serves these at `/python` through the same read-only filesystem
as wheel data. The builder captures the guest distribution before package
startup hooks run. The build host's Python files are never mounted. A grant
that overlaps `/python` is refused for components carrying this section.

Environments built with wheels carry a ZIP of their Python sources, data and
distribution metadata in the component's `sat.packages.v1` custom section.
SAT exposes it through WASI at `/sat-packages` without a host directory grant.
Python and native code can open paths, seek and list directories. For example,
`ssl.SSLContext.load_verify_locations(cafile=certifi.where())` can read the
bundled CA file. This grants no network access.

The runtime indexes the tree once per loaded component and decompresses each
file on first read. Handles share immutable bytes. The pinned componentizer
uses `/1` for site-packages, so that name aliases the same tree for paths
cached during initialization. Both roots reject changes and overlapping host
grants. Standalone Python reserves neither name. Native extensions are linked
separately. The package tree contains no host links or extracted files.

Rebuild existing environments with `sat python-venv install ... --replace`
using the updated SAT binary. Previously generated components retain their
original loader. Preserve custom sections when moving new components and use
a SAT runtime with package mount support.

During an environment build, SAT imports the top-level modules of explicitly
requested wheels first. If one fails, including because it requires a broken
dependency, the installation fails. SAT then tries the remaining dependency
modules. If one raises a Python exception, SAT keeps the exception and raises
it when the program imports that module. Unrelated modules remain usable.
For example, requesting `oletools` works without Tk. Importing its `easygui`
dependency still fails. Requesting `easygui` explicitly checks it at build
time, even when the same wheel set is already cached.

For a wheel with an optional top-level integration, pass
`--defer-import MODULE` to `sat python-venv install`. For example, use
`--defer-import vertex_ray` with `google-cloud-aiplatform` to use Vertex AI
without installing Ray. Repeat the flag for additional modules. SAT checks
each name against the requested wheels. It still probes the named module,
reports failures and raises the original exception on import. An import
needed by a strict module still fails the build. The cache distinguishes
these choices.

After a successful installation, SAT prints a warning on stderr for each
dependency module that failed to import, including when reusing the cached
component. It identifies the distribution and version when available,
shows the underlying error and flags a different final exception from a
fallback. The installation still exits successfully. SAT limits diagnostic
output to 100 warnings and reports how many more were omitted.

This applies to Python imports. Resolution errors, invalid wheels, native
link failures and WebAssembly traps still stop the build.

SAT loads Python submodules and PEP 420 namespace portions directly from
the mounted wheel tree. A namespace-only wheel needs neither an initializer
nor an import hint. Entry points can import their targets after startup.
The builder compiles wheel sources with filenames under `/sat-packages` so
tracebacks and `__file__` use the same path. A path saved by module-level
initialization may still use the equivalent `/1` prefix. Native modules
must be available in the component profile.

For large reads the SAT host sets a 16 MiB per-operation WASI I/O limit.
Set `SAT_MAX_IO_KIB` on the host to an integer from 1 to 65536 to adjust
the limit. For example, `SAT_MAX_IO_KIB=64` restores the former 64 KiB cap.
The setting affects Wasmtime filesystem and socket I/O and SAT's package file
reads. Programs must still handle short reads. It changes no file or network
permissions.

The release includes native WASI extensions for `bz2`, `lzma`, `mmap`,
`ssl`, `_hashlib`, `_ctypes`, `fcntl` and `_multiprocessing`.
To reproduce that build on Linux, first run the following from the
repository root with CPython 3.14, Git, Make, Perl, a C compiler and WASI SDK
34.0. The builder checks the CPython, OpenSSL, bzip2 and XZ source digests.
For offline builds pass `--sources DIR` with the four archives named in
[build_native.py](build_native.py).

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
python3.14 external_tools/python/build_native.py
bash external_tools/python/build_componentizer.sh
```

[The componentizer build](build_componentizer.sh) also needs Rust with
`wasm32-wasip2`, curl, patch, zstd and network access. It pins the
componentize-py commit and the component-init-transform archive. The
[patches](componentizer/) enable exceptions, shared support libraries and
large snapshots. The script stages the CLI and the exact libraries it
embeds under `target/sdk34`. Only stage trusted inputs before building SAT.

Build SAT after staging the extensions and SDK. A previously compiled host must
be rebuilt to pick them up. CI shares one set of WASI extensions across the
standalone package and all release host targets. The native extension files
are build inputs and users of a release binary do not need a local WASI SDK.

Package the component from the repository root. Packaging uses the extensions
in `target/native` when present. On a clean checkout, skipping the native
build produces the smaller portable profile for both build paths.

```sh
bash external_tools/python/package.sh       # dist/python.tar
bash external_tools/python/package.sh zip   # dist/python.zip
sat/target/release/sat register external_tools/python/dist/python.tar
sat/target/release/sat python -c 'print(1 + 2)'
sat/target/release/sat python /absolute/script.py -- --read /absolute/script.py
```

Registration defaults grant no filesystem or network access. Use absolute
paths and explicit read/write grants after `--`. The runtime enforces these
permissions; Python output capture is only presentation. Output and tracebacks
are returned as text. Choose `-c CODE`, a script path, or `-m MODULE [ARGS...]`.
Give SAT permission flags after `--` to keep them separate from module
arguments. To import a module from the current directory, grant it with
`-- --read "$PWD"`.

Python can import standard-library modules on demand, including `getpass`,
`pathlib.types`, `optparse`, `sqlite3.dump` and the native profile's
`ctypes._layout`. Platform-specific APIs and optional extensions still
depend on WASI support. For example, `curses` requires `_curses`.
`sysconfig` describes the WASI interpreter. Build variables such as `CC`
refer to the upstream CPython build. XML includes ElementTree (including XInclude
and cElementTree), DOM/minidom/pulldom/DOMBuilder, SAX and Expat.
[The XML suite](tests/test_xml.py) checks parsing, namespaces, Unicode,
serialization, incremental parsing and
host-enforced file grants, including denied external-entity file reads.
Use `sat python-venv install` to add wheels. The guest cannot load native
host extensions.

## Event loops and sockets

The single-threaded asyncio selector loop needs no socket pair. Coroutines,
timers, queues and cancellation work without a network grant. Other threads
and OS signal delivery cannot wake the loop. Python exposes `socket.AF_UNIX`
for imports and class definitions. Creating a Unix socket still raises
`OSError`. Host policy continues to govern network access.

## Single-threaded waits and page size

On this single WASI thread, a held lock cannot be released by another
thread. A timed acquisition sleeps for the requested interval and returns
`False`. Nonblocking acquisition returns immediately. An indefinite wait
on a held primitive lock raises `RuntimeError`. This applies to Python
locks, conditions, events, futures, semaphores and queues. `queue.SimpleQueue`
uses CPython's semaphore-based implementation, which lacks the C version's
reentrancy guarantee. Native code calling libc directly still uses its
own wait implementation. No additional threads are enabled.

`resource.getpagesize()` returns the WASI page size from
`os.sysconf("SC_PAGE_SIZE")`, currently 65,536 bytes.

## Standard-library commands

The component includes `unittest` discovery, `doctest`, `pickletools` and
`uuid`. Inline code and scripts run as the main module so that
`unittest.main()` and `doctest.testmod()` can find their tests.

```sh
sat python -m unittest discover -s "$PWD/tests" -- --read "$PWD/tests"
sat python -m doctest -v "$PWD/examples.txt" -- --read "$PWD/examples.txt"
sat python -m pickletools "$PWD/data.pickle" -- --read "$PWD/data.pickle"
sat python -m uuid -u uuid4
```

The native build supports anonymous memory and read-only or private file
copies via WASI's mmap emulation. File mappings take a snapshot of the
granted input. Shared writable files, writeback and descriptor tracking are
unavailable.

The native profile includes ctypes data types and a bounded set of call
signatures. The [symbol list](wasi/dl.c) exposes selected functions of the
guest CPython via `ctypes.pythonapi`. Callbacks and opening external shared
libraries are unsupported. The WASI calling convention and file-lock helpers
under `wasi/` come from the python-wasi-recipes ports in `packages/cross/libffi`,
`packages/sat-cpython-ctypes` and `packages/sat-cpython-fcntl`.

### Temporary files

SAT gives each invocation a private, writable `/tmp`. Python's `tempfile`
uses it automatically. SAT deletes the backing directory when the invocation
ends. A forced process termination can leave files behind. The virtual root
`/` exposes mount points without granting access to the host root.

An explicit mount at `/tmp` replaces this directory. With `-- --read /tmp`,
guest `/tmp` becomes read-only. Use `-- --read /tmp::/host_tmp` to read host
files at `/host_tmp` while keeping private scratch space. Only use
`-- --write /tmp::/host_tmp` if you intend to allow changes to host files.
More specific mounts such as `-- --read /tmp/input.csv` keep their permissions.

For environments containing Hypothesis, SAT points its example database at
`/tmp/.hypothesis` when private storage is available. To reuse examples across
runs, create a dedicated host directory and pass
`-- --write /absolute/host/directory::/.hypothesis`. That mount takes precedence.

Both profiles use one virtual account named `sat` with user and group ID
1000 and home `/home/sat`. The guest account database contains no host users.
During initialization and execution, `socket.gethostname()` returns the fixed
guest name `sat` without consulting the host or performing a network lookup.
The native profile supports file descriptor flag queries through `fcntl`.
File locking raises `ENOSYS`. Terminal helpers raise `ENOTTY`. The guest
exposes `termios.TIOCGWINSZ` so terminal size probes can handle an `OSError`.
PTY creation and resource limit calls raise `ENOSYS`. The limited POSIX helpers
are listed in [sat_posix.py](sat_posix.py). Importing the executor classes
does not enable spawning processes or threads.

The guest denies `subprocess.Popen` with `PermissionError` and sets
`GIT_PYTHON_REFRESH=quiet` so GitPython can load its in-process APIs.
`git.GIT_OK` is false. Commands requiring the Git executable remain unavailable.
For trusted local fixtures, `git.Repo(path, odbt=git.GitDB)` can read objects
without spawning Git. GitPython deprecates that backend for security and
performance reasons. Avoid using it for untrusted repositories.

The `ssl` module uses single-threaded OpenSSL 3.5.10. Use `SSLContext` and
`MemoryBIO` for in-memory TLS with explicit trust roots. The default component
has no raw socket transport.

The builder caches by SDK executable digest or portable builder and Python version,
native extension contents and wrapper/WIT source content, and verifies the cached component digest. Changed
inputs or a damaged artifact trigger a rebuild. Metadata is repackaged on every
invocation. Generated files stay under ignored `target/` and `dist/` directories.

## Tests

Run the builder cache tests independently of the SAT host.

```sh
python3 -m unittest discover -s external_tools/python/tests -p 'test_build.py'
```

Run execution, standard-library, XML and permission checks against an existing host.
For the release build add `--require-native` to check the native modules and
run a TLS handshake with a temporary certificate generated by the OpenSSL CLI.
[The symbol test](tests/test_symbols.py) builds two local WASI extensions
whose identically named C functions use different signatures. Supply
`--sat`, `--sdk`, `--source` (the pinned CPython tree) and `--prefix`
(the WASI CPython install prefix).

```sh
python3 external_tools/python/tests/test_stdlib.py --sat sat/target/release/sat
```

## HTTP and HTTPS

The component includes a `urllib.request` transport backed by WASI HTTP.
Requests use the host's HTTP/TLS implementation and hostname policy, without
granting Python raw sockets or host networking.

```sh
sat python -c 'import urllib.request
with urllib.request.urlopen("https://example.com", timeout=10) as response:
    print(response.status)
    print(response.read(200).decode())
' -- --allow-http example.com
```

Registration defaults deny HTTP. `--allow-http example.com` permits that
hostname for this invocation. Every redirect is checked again by the host;
a redirect to an ungranted hostname fails. Requests do not need filesystem grants.

GET, HEAD, byte-body requests such as POST, headers, HTTP errors, and
`urlopen(..., timeout=seconds)` are supported. Request and response bodies
are buffered up to 8 MiB by the adapter. Streaming uploads/downloads, proxies,
custom TLS contexts for urllib, and socket-based third-party clients such as
requests/httpx are outside this transport. HTTPS certificate validation stays
in the host transport; Python does not need an SSL extension for this adapter.

Run the deterministic local-server checks, including denied hosts and redirects:

```sh
python3 external_tools/python/tests/test_http.py --sat sat/target/release/sat
```

## Upstream credits and license

Built on [CPython](https://github.com/python/cpython), maintained by the Python
core team and community, and [componentize-py](https://github.com/bytecodealliance/componentize-py)
from the Bytecode Alliance. CPython uses the PSF License Version 2 with retained
historical license notices; componentize-py uses Apache-2.0 WITH LLVM-exception.
See [Python's license documentation](https://docs.python.org/3.14/license.html)
and [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) for the retained texts.
SAT adds the restricted standard-library profile, CLI wrapper, and WASI HTTP
adapter described above.
