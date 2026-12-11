# WASI limitations

MarkupSafe's native speedups are compiled with WASI SDK 34. SAT snapshots the extension at initialization. Reimporting it after removing the module from `sys.modules` fails.
