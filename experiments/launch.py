"""Spawn cascade or single-node batches on the deployed cei-tiger app.

  modal deploy experiments/modal_app.py
  python experiments/launch.py cascade \
      [--graphs a,b] [--models m] [--tolerances 0.1] [--max-random-seeds 20] [--chunk 8]

Deployed-app calls keep running when this script exits. Collect with collect.py.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import modal  # noqa: E402

import grid  # noqa: E402
import modal_app as M  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("phase", choices=["cascade", "single"])
ap.add_argument("--graphs", default="")
ap.add_argument("--models", default="")
ap.add_argument("--tolerances", default="")
ap.add_argument("--max-random-seeds", type=int, default=len(grid.RANDOM_SEEDS))
ap.add_argument("--chunk", type=int, default=8)
a = ap.parse_args()

names = [g for g in a.graphs.split(",") if g] or list(grid.GRAPHS)
models = [m for m in a.models.split(",") if m] or list(grid.MODELS)
rs = [float(x) for x in a.tolerances.split(",") if x] or list(grid.TOLERANCES)
fn = modal.Function.from_name("cei-tiger", "cascade_batch")
if a.phase == "cascade":
    calls, aliases = M.build_cascade_calls(names, models, rs, a.chunk, a.max_random_seeds)
else:
    calls, aliases = M.build_single_calls(names, a.chunk), {}
M._launch(a.phase, calls, aliases, fn=fn, app_label="deployed cei-tiger")
