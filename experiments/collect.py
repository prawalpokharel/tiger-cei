"""Pull detached-run results from the cei-tiger-results volume and merge them.

  python experiments/collect.py

Writes results/raw/cascade.jsonl and results/raw/single.jsonl from the volume.
Keys whose attacked set was identical to an earlier job (recorded in the
launch manifests) get a copy of that job's row with ``alias_of`` set. Each run
pulls into its own temporary folder and replaces the output atomically, and it
never replaces a file with fewer rows (a partial download), so concurrent
runs are safe. Prints how many launched keys are still missing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
MODAL = "modal"


def pull(tag: str, dest: Path) -> bool:
    res = subprocess.run([MODAL, "volume", "get", "cei-tiger-results", f"/{tag}", str(dest), "--force"],
                         capture_output=True, text=True)
    return res.returncode == 0


def merge(tag: str):
    tmp = Path(tempfile.mkdtemp(prefix=f"collect_{tag}_", dir=RAW))
    try:
        ok = pull(tag, tmp)
        rows = {}
        for f in tmp.rglob("*.jsonl"):
            for line in open(f):
                if line.strip():
                    row = json.loads(line)
                    rows[row["key"]] = row
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    launched, aliases = set(), {}
    for m in sorted(RAW.glob(f"{tag}_launch_*.json")):
        man = json.loads(m.read_text())
        for keys in man["keys"].values():
            launched.update(keys)
        for src, dups in man["aliases"].items():
            aliases.setdefault(src, set()).update(dups)
    out = dict(rows)
    for src, dups in aliases.items():
        if src in rows:
            for key in dups:
                out.setdefault(key, {**rows[src], "key": key, "alias_of": src})
    target = RAW / f"{tag}.jsonl"
    # Union with what was collected before: every cascade is deterministic, so a row
    # never changes, and a partial or overwritten volume file must not lose results.
    before = {}
    if target.exists():
        for line in open(target):
            if line.strip():
                row = json.loads(line)
                before[row["key"]] = row
    merged = {**before, **out}
    if ok or before:
        part = target.with_suffix(f".jsonl.{os.getpid()}")
        with open(part, "w") as f:
            for key in sorted(merged):
                f.write(json.dumps(merged[key]) + "\n")
        os.replace(part, target)
    have = {k for k, r in merged.items() if "alias_of" not in r}
    missing = sorted(launched - have)
    rows = {k: merged[k] for k in have}
    out = merged
    print(f"{tag}: {len(rows)} run, {len(out) - len(rows)} reused, {len(missing)} launched keys missing")
    return missing


if __name__ == "__main__":
    for tag in ("cascade", "single", "enron_pilot"):
        merge(tag)
