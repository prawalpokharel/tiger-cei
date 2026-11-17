# Experiments

These are the scripts that produced `results/`, as they were run.

- `grid.py`: the settings fixed in `PLAN.md` (graphs, models, tolerances, budgets, seeds).
- `analyze.py`: reads `results/raw/` and writes the summary tables and `results/analysis.json`. It runs in place in this repository:

  ```
  pip install -e . pandas scipy
  python experiments/analyze.py
  ```

- `modal_app.py`, `launch.py`, `collect.py`, `repeat_check.py`: the cascade runs on Modal CPU containers. They ran from a project folder laid out as `repo/` (a TIGER clone at 60ebc3f), `tiger-cei/` (this package), `experiments/` and `results/`. To rerun them, recreate that layout. The order was: `modal run experiments/modal_app.py --phase inspect`, then `--phase rank` and `--phase check`, then `modal deploy experiments/modal_app.py`, `python experiments/launch.py cascade`, `python experiments/launch.py single` and `python experiments/collect.py`.

The runs were 7,530 cascades in the nine-graph sweep, 79 on enron_email, 2,718 single-node cascades, 20 checks against stock TIGER and 60 reruns, all on 1-core containers, for $3.89 in total.
