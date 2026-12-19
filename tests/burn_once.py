"""One job in a process of its own, so that a test can kill it: folder, music."""

import sys
from pathlib import Path

from test_engine import Bench

from cdapp.folder import read_folder

Bench(Path(sys.argv[1]), read_folder(Path(sys.argv[2]))).run()
