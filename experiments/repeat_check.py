"""Rerun a seeded sample of finished cascades on fresh containers and compare.

Modal mixes CPUs with and without AVX-512, which can change floating-point
sums. Every ranking was computed once and stored, so only the cascade itself
could differ. This checks that it does not.

  MODAL_PROFILE=... python experiments/repeat_check.py launch   # spawn
  MODAL_PROFILE=... python experiments/repeat_check.py compare  # after it finishes
"""

import gzip
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
MODAL = "modal"
N = 60


def sample():
    rows = [json.loads(x) for x in open(RAW / "cascade.jsonl")]
    rows = [r for r in rows if "alias_of" not in r and r["graph"] not in ("enron_email",)]
    rows.sort(key=lambda r: r["key"])
    return random.Random(7).sample(rows, min(N, len(rows)))


def nodes_for(key, ranks):
    g, model, r, k, arm, rep = key.split("|")
    k = int(k)
    if arm == "random":
        labels = sorted(ranks[(g, 0)]["scores"]["degree"].keys())
        return random.Random(1_000_003 * int(rep[4:]) + k).sample(labels, k)
    return ranks[(g, int(rep[3:]))]["top"][arm][:k]


if __name__ == "__main__":
    if sys.argv[1] == "launch":
        import modal

        ranks = {}
        for p in RAW.glob("rank_*.json.gz"):
            row = json.loads(gzip.open(p, "rt").read())
            ranks[(row["graph"], row["tie_seed"])] = row
        fn = modal.Function.from_name("cei-tiger", "cascade_batch")
        picks = sample()
        for i, r in enumerate(picks):
            g, model, rr = r["graph"], r["model"], r["r"]
            fn.spawn(g, model, rr, [{"key": r["key"], "nodes": nodes_for(r["key"], ranks)}], "repeat", f"rep_{i:03d}")
        (RAW / "repeat_keys.json").write_text(json.dumps([r["key"] for r in picks]))
        print("spawned", len(picks))
    else:
        dest = RAW / "vol_repeat"
        dest.mkdir(exist_ok=True)
        subprocess.run([MODAL, "volume", "get", "cei-tiger-results", "/repeat", str(dest), "--force"],
                       capture_output=True, text=True)
        first = {json.loads(x)["key"]: json.loads(x) for x in open(RAW / "cascade.jsonl")}
        again = {}
        for f in dest.rglob("*.jsonl"):
            for line in open(f):
                row = json.loads(line)
                again[row["key"]] = row
        same = [k for k in again if again[k]["failed"] == first[k]["failed"]]
        cross = [k for k in again if again[k]["avx512f"] != first[k]["avx512f"]]
        out = {"repeated": len(again), "identical_failed_count": len(same),
               "pairs_on_different_cpu_type": len(cross),
               "identical_across_cpu_type": len([k for k in cross if k in same])}
        (ROOT / "evidence" / "repeat_check.json").write_text(json.dumps(out, indent=1))
        print(out)
