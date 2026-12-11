# WASI build

The extension uses the exception-enabled componentizer and the WASI SDK 34
LLVM bitcode runtimes. Adding the same edit variable twice raises
`kiwisolver.DuplicateEditVariable`, and the solver remains usable afterward.

[Upstream results and logs](testresults.md)
