import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PATH = Path("results/ledger.jsonl")


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True).stdout.strip()


def append(name, config, results, data_sha256):
    dirty = [x for x in git("status", "--porcelain").splitlines() if "results/" not in x and "model.pt" not in x]
    line = dict(experiment=name, time=datetime.now(timezone.utc).isoformat(timespec="seconds"), commit=git("rev-parse", "HEAD"),
                dirty=bool(dirty), python=platform.python_version(), config=config, results=results, data_sha256=data_sha256)
    with PATH.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line) + "\n")
