# kiwisolver 1.5.1 upstream results
The tagged checkout is `1.5.1` at commit
`166899b656d8caa3b2444f5ab2464e55a50b9554`. The built WASI extension
installed as a separate artifact and solved a linear constraint in SAT.
The whole upstream Python test run trapped when the solver threw a C++
exception. Retrying each module independently recorded **17 passes** in
the constraint, strength, and variable modules. The expression and term
modules each had a collection error because `ast.unparse` could not load
its implementation. The solver module trapped again.

[Installation log](../../../sat/target/recipe-runs/kiwisolver-1.5.1/install.log) ·
[Full suite attempt](../../../sat/target/recipe-runs/kiwisolver-1.5.1/pytest.log)
