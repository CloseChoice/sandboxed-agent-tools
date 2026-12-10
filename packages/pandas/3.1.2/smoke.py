from io import StringIO
from importlib.resources import files

import dateutil
from dateutil.parser import isoparse
import numpy as np
import pandas as pd
import tzdata

values = pd.read_csv(StringIO("kind,value\na,1\nb,2\na,3\n"))
assert values.groupby("kind")["value"].sum().to_dict() == {"a": 4, "b": 2}
assert np.arange(4).sum() == 6
assert isoparse("2026-07-01").day == 1
assert files("tzdata.zoneinfo.Europe").joinpath("Berlin").read_bytes()[:4] == b"TZif"
assert pd.Timestamp("2026-07-01", tz="Europe/Berlin").utcoffset().total_seconds() == 7200
print("pandas", pd.__version__, "numpy", np.__version__, "python-dateutil", dateutil.__version__, "tzdata", tzdata.__version__)
