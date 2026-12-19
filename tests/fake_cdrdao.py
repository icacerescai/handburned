"""Stands in for cdrdao: replays recorded output and never reaches a drive.

`script.json` holds, for each command, a list of [exit code, text]. The last one repeats.
"""

import json
import shutil
import sys
import time
from pathlib import Path

folder, verb = Path(sys.argv[1]), sys.argv[2]
calls = folder / "calls.json"
done = json.loads(calls.read_text()) if calls.exists() else []
answers = json.loads((folder / "script.json").read_text(encoding="utf-8"))[verb]
code, text = answers[min(sum(call[0] == verb for call in done), len(answers) - 1)]
calls.write_text(json.dumps([*done, sys.argv[2:]]))
if verb == "write":
    for name in ("disc.toc", "master.wav"):
        shutil.copy(name, folder / name)
begin, middle, end = text.partition("Writing track 06")
sys.stdout.buffer.write(begin.encode())
sys.stdout.flush()
while verb == "write" and (folder / "hold").exists():  # a test looks meanwhile
    time.sleep(0.02)
sys.stdout.buffer.write((middle + end).encode())
sys.stdout.flush()
sys.exit(code)
