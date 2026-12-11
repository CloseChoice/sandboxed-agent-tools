# kiwisolver 1.5.1 upstream results

The tagged checkout is `1.5.1` at commit
`166899b656d8caa3b2444f5ab2464e55a50b9554`. SAT installed the separate
WASI extension with pytest 8.4.2 under CPython 3.14 and WASI SDK 34.0.

The full upstream rerun finished with **50 passed**. Adding the same edit
variable twice raised Python `DuplicateEditVariable` and preserved the
original variable on the exception. The same solver accepted a subsequent
value update. The original build trapped on the duplicate edit variable.

[Repaired exception check](../../../sat/target/recipe-runs/cxx-exception-check/kiwisolver/probe-only-catches.log) ·
[Upstream rerun](../../../sat/target/recipe-runs/cxx-exception-check/kiwisolver/upstream.log) ·
[Original trap](../../../sat/target/recipe-runs/kiwisolver-1.5.1/exception-check/reproducer.log)
