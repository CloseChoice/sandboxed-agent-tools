# SAT Python demo

The example uses the [shared Python builder](../external_tools/python/README.md).
The standalone component has zero package requirements. Wheel environments
use the same entry point, HTTP adapter, standard library and WIT definition.

To build and register the standalone release in a demo registry, run these
commands from the repository root.

```sh
export SAT_HOME="$PWD/sat/target/demo/registry"
python3 python-example/build.py
export PATH="$PWD/sat/target/release:$PATH"
sat python -c 'print(1 + 2)'
sat python-venv install --name base
sat base -c 'import xml.etree.ElementTree'
```

The example accepts `--no-install` and respects `SAT_BUILD_PROFILE=debug`.
See [configuration](../sat/CONFIGURATION.md) for registry and permission settings.
