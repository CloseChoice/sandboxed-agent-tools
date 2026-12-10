"""Run with the demo environment built from the NumPy and idna pins."""
import sys, numpy as np, idna
from importlib.metadata import version
from importlib.resources import files
assert sys.platform == 'wasi'
assert np.__version__ == version('numpy') == '1.26.0b1'
assert idna.__version__ == version('idna') == '3.10'
assert np.arange(3).sum() == 3
assert np.dot([1, 2], [3, 4]) == 11
assert abs(np.linalg.det([[2., 0.], [0., 3.]]) - 6.) < 1e-10
assert files('idna').joinpath('py.typed').is_file()
assert idna.encode("BÜCHER.de", uts46=True) == b"xn--bcher-kva.de"
print(sys.platform, np.__version__, np.arange(3).sum(), idna.encode('BÜCHER.de', uts46=True).decode())
