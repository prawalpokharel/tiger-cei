"""Modal app for the TIGER + CEI experiments (design in ../PLAN.md).

Phases, each idempotent (finished keys in results/raw/*.jsonl are skipped):

  inspect  graph sizes, igraph-vs-NetworkX load check, timings
  rank     top-k lists and runtimes for every deterministic arm and tie seed
  cascade  attack cascades for every (graph, model, r, budget, arm, seed)
  single   single-node Motter-Lai impact over each graph's node pool
  check    stock-TIGER (NetworkX load) cascades against ours on small graphs

  modal run experiments/modal_app.py --phase inspect
  ... --phase rank --graphs karate,ky2   (subset for the pilot)
"""

from __future__ import annotations

import gzip
import json
import os
import random
import sys
import time
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
RAW = ROOT / "results" / "raw"
APPS = ROOT / "evidence" / "modal_apps.txt"

PINS = [  # the versions the tests passed with locally
    "networkx==3.7", "numpy==2.5.5", "scipy==1.18.1", "pandas==3.1.1",
    "matplotlib==3.11.2", "igraph==1.0.0", "pytest",
]

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(*PINS)
    .env({"PYTHONPATH": "/opt/TIGER:/opt/tiger-cei/src:/opt/exp", "OMP_NUM_THREADS": "1"})
    .add_local_dir(ROOT / "repo", "/opt/TIGER", ignore=[".git", "**/__pycache__", "docs", "images",
                                                        "experiments", "tests"])
    .add_local_dir(ROOT / "tiger-cei" / "src", "/opt/tiger-cei/src", ignore=["**/__pycache__"])
    .add_local_file(HERE / "grid.py", "/opt/exp/grid.py")
)
app = modal.App("cei-tiger", image=image)
vol = modal.Volume.from_name("cei-tiger-results", create_if_missing=True)
FN = dict(cpu=1.0, memory=2048, timeout=3 * 3600, max_containers=10)  # a modest share of a shared Modal workspace


def _load(name):
    os.chdir("/tmp")  # TIGER's Cascading writes a plots/ folder into the working directory
    from graph_tiger.graphs import datasets

    return datasets[name]()


def _cpu():
    flags = open("/proc/cpuinfo").read()
    return {"avx512f": " avx512f" in flags, "cpus": os.cpu_count()}


@app.function(**FN)
def inspect_graph(name: str) -> dict:
    import networkx as nx
    from tiger_cei.scores import betweenness

    g = _load(name)
    out = {"graph": name, "n": g.number_of_nodes(), "m": g.number_of_edges(),
           "selfloops": sum(1 for _ in nx.selfloop_edges(g)), "connected": nx.is_connected(g), **_cpu()}
    t = time.perf_counter()
    ours = betweenness(g, normalized=False)
    out["igraph_load_s"] = time.perf_counter() - t
    t = time.perf_counter()
    ref = nx.betweenness_centrality(g, normalized=False, endpoints=False)
    out["networkx_load_s"] = time.perf_counter() - t
    rel = [abs(ours[v] - ref[v]) / max(abs(ref[v]), 1e-12) for v in g if ref[v] > 0 or ours[v] > 0]
    out["max_rel_err"] = max(rel, default=0.0)
    out["max_abs_err"] = max(abs(ours[v] - ref[v]) for v in g)
    return out


@app.function(**FN)
def rank_graph(name: str, tie_seed: int, kmax: int, arms: list, time_it: bool) -> dict:
    from tiger_cei.rankings import SCORE_ARMS, scores, shuffled, top_k

    g = shuffled(_load(name), tie_seed)
    out = {"graph": name, "tie_seed": tie_seed, "kmax": kmax, "top": {}, "seconds": {}, **_cpu()}
    cache = {}
    for arm in arms:
        out["top"][arm] = [str(v) for v in top_k(g, arm, kmax, seed=tie_seed, cache=cache)]
    if time_it:
        for arm in arms:
            runs = []
            for _ in range(3):
                t = time.perf_counter()
                top_k(g, arm, kmax, seed=tie_seed, cache={})
                runs.append(time.perf_counter() - t)
            out["seconds"][arm] = sorted(runs)[1]
        out["scores"] = {arm: {str(v): float(s) for v, s in scores(g, arm, cache).items()}
                         for arm in SCORE_ARMS if arm in arms}
    return out


def _node_index(g):
    return {str(v): v for v in g}


@app.function(**FN, volumes={"/vol": vol})
def cascade_batch(name: str, model: str, r: float, jobs: list, tag: str = "", batch: str = "") -> list:
    """jobs: list of {"key": str, "nodes": [labels as str]} sharing one graph, model and r.

    With ``tag`` and ``batch`` set, each finished row is also appended to
    /vol/<tag>/<batch>.jsonl, so a detached run keeps its results.
    """
    from tiger_cei.cascade import SeededCascade
    from tiger_cei.scores import betweenness

    g = _load(name)
    idx = _node_index(g)
    base = betweenness(g, normalized=False) if model == "motter_lai" else None
    path = Path("/vol") / tag / f"{batch}.jsonl" if tag else None
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        done = {json.loads(x)["key"] for x in open(path)} if path.exists() else set()
    out = []
    for job in jobs:
        if path and job["key"] in done:
            continue
        start = [idx[s] for s in job["nodes"]]
        t = time.perf_counter()
        res = SeededCascade(g, start, model=model, r=r, steps=100, base_load=base).run_once()
        res.update({"key": job["key"], "graph": name, "model": model, "r": r,
                    "seconds": time.perf_counter() - t, **_cpu()})
        out.append(res)
        if path:
            with open(path, "a") as f:
                f.write(json.dumps(res) + "\n")
            vol.commit()
    return out


@app.function(**FN)
def stock_check(name: str, r: float, k: int) -> dict:
    """Stock TIGER (NetworkX load, its own ib_node attack) against SeededCascade."""
    from graph_tiger.attacks import get_node_ib
    from graph_tiger.cascading import Cascading
    from tiger_cei.cascade import SeededCascade

    g = _load(name)
    stock = Cascading(g, model="motter_lai", runs=1, steps=100, r=r, attack="ib_node", k_a=k, seed=1)
    stock.reset_simulation()
    t = time.perf_counter()
    stock.run_single_sim()
    stock_s = time.perf_counter() - t
    ours = SeededCascade(g, get_node_ib(g, k=k), r=r, steps=100).run_once()
    return {"graph": name, "r": r, "k": k, "stock_failed": stock.sim_info[100]["failed"],
            "ours_failed": ours["failed"], "stock_seconds": stock_s}


# ---------------------------------------------------------------- local side

def _done(path: Path, field="key") -> set:
    if not path.exists():
        return set()
    with open(path) as f:
        return {json.loads(line)[field] for line in f if line.strip()}


def _append(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def _log_app():
    APPS.parent.mkdir(parents=True, exist_ok=True)
    with open(APPS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')}\t{app.app_id}\tcei-tiger\n")


def _graph_sizes() -> dict:
    sizes = {}
    for line in open(RAW / "inspect.jsonl"):
        row = json.loads(line)
        sizes[row["graph"]] = row["n"]
    return sizes


def _rank_files() -> dict:
    out = {}
    for path in sorted(RAW.glob("rank_*.json.gz")):
        row = json.loads(gzip.open(path, "rt").read())
        out[(row["graph"], row["tie_seed"])] = row
    return out


@app.local_entrypoint()
def main(phase: str = "inspect", graphs: str = "", models: str = "", tolerances: str = "",
         chunk: int = 8, max_random_seeds: int = 20):
    import grid

    _log_app()
    names = [g for g in graphs.split(",") if g] or list(grid.GRAPHS)
    model_list = [m for m in models.split(",") if m] or list(grid.MODELS)
    r_list = [float(x) for x in tolerances.split(",") if x] or list(grid.TOLERANCES)

    if phase == "inspect":
        path = RAW / "inspect.jsonl"
        todo = [g for g in names if g not in _done(path, "graph")]
        for row in inspect_graph.map(todo, return_exceptions=True):
            if isinstance(row, Exception):
                print("inspect failed:", row)
                continue
            _append(path, [row])
            print(row)
        return

    sizes = _graph_sizes()

    if phase == "rank":
        args = []
        for g in names:
            kmax = max(grid.budgets(sizes[g]))
            kmax = max(kmax, grid.POOL_TOP)
            kmax = min(kmax, sizes[g])
            for s in grid.TIE_SEEDS:
                if not (RAW / f"rank_{g}_{s}.json.gz").exists():
                    args.append((g, s, kmax, list(grid.DETERMINISTIC_ARMS), s == 0))
        for row in rank_graph.starmap(args, return_exceptions=True):
            if isinstance(row, Exception):
                print("rank failed:", row)
                continue
            RAW.mkdir(parents=True, exist_ok=True)
            with gzip.open(RAW / f"rank_{row['graph']}_{row['tie_seed']}.json.gz", "wt") as f:
                json.dump(row, f)
            print("ranked", row["graph"], row["tie_seed"], row["seconds"])
        return

    if phase == "cascade":
        calls, alias_rows = build_cascade_calls(names, model_list, r_list, chunk, max_random_seeds)
        _launch("cascade", calls, alias_rows)
        return

    if phase == "check":
        path = RAW / "stock_check.jsonl"
        args = [(g, r, k) for g in names for r in (0.1, 0.5) for k in grid.budgets(sizes[g])[:2]]
        for row in stock_check.starmap(args, return_exceptions=True):
            if isinstance(row, Exception):
                print("check failed:", row)
                continue
            _append(path, [row])
            print(row)
        return

    if phase == "single":
        calls = build_single_calls(names, chunk)
        _launch("single", calls, {})
        return

    raise SystemExit(f"unknown phase {phase}")


def build_cascade_calls(names, model_list, r_list, chunk, max_random_seeds):
    """One call per batch of distinct attacked sets; identical sets become aliases."""
    import grid

    sizes = _graph_sizes()
    ranks = _rank_files()
    done = _done(RAW / "cascade.jsonl")
    calls, alias_rows = [], {}
    for g in names:
        labels = sorted(ranks[(g, 0)]["scores"]["degree"].keys())
        for model in model_list:
            for r in r_list:
                first, jobs = {}, []
                for k in grid.budgets(sizes[g]):
                    wanted = []
                    for s in grid.TIE_SEEDS:
                        for arm in grid.DETERMINISTIC_ARMS:
                            wanted.append((f"{g}|{model}|{r}|{k}|{arm}|tie{s}", ranks[(g, s)]["top"][arm][:k]))
                    for s in grid.RANDOM_SEEDS[:max_random_seeds]:
                        rng = random.Random(1_000_003 * s + k)
                        wanted.append((f"{g}|{model}|{r}|{k}|random|seed{s}", rng.sample(labels, k)))
                    for key, nodes in wanted:
                        if key in done:
                            continue
                        sig = frozenset(nodes)
                        if sig in first:  # same set as an earlier job: same deterministic cascade
                            alias_rows.setdefault(first[sig], []).append(key)
                            continue
                        first[sig] = key
                        jobs.append({"key": key, "nodes": nodes})
                for i in range(0, len(jobs), chunk):
                    calls.append((g, model, r, jobs[i:i + chunk], "cascade", f"{g}_{model}_{r}_{i // chunk:04d}"))
    n_alias = sum(len(v) for v in alias_rows.values())
    print(f"{sum(len(c[3]) for c in calls)} cascades in {len(calls)} batches, {n_alias} duplicates reused")
    return calls, alias_rows


def build_single_calls(names, chunk):
    """Single-node Motter-Lai impact over each graph's node pool (PLAN.md)."""
    import grid

    sizes = _graph_sizes()
    ranks = _rank_files()
    done = _done(RAW / "single.jsonl")
    calls = []
    for g in names:
        row = ranks[(g, 0)]
        if sizes[g] <= 1000:
            pool = list(row["scores"]["degree"].keys())
        else:
            pool = set()
            for arm in grid.DETERMINISTIC_ARMS:
                pool.update(row["top"][arm][:grid.POOL_TOP])
            rest = sorted(set(row["scores"]["degree"]) - pool)
            pool = sorted(pool) + random.Random(0).sample(rest, min(grid.POOL_RANDOM, len(rest)))
        jobs = [{"key": f"{g}|single|{v}", "nodes": [v]} for v in pool if f"{g}|single|{v}" not in done]
        for i in range(0, len(jobs), chunk):
            calls.append((g, "motter_lai", grid.SINGLE_NODE_R, jobs[i:i + chunk], "single", f"{g}_{i // chunk:04d}"))
    print(f"{sum(len(c[3]) for c in calls)} single-node cascades in {len(calls)} batches")
    return calls


def _launch(tag, calls, alias_rows, fn=None, app_label=None):
    """Record what was launched, then spawn every batch without waiting.

    ``experiments/launch.py`` passes the function of the deployed app, so the
    calls do not depend on a live local client. Results land in the
    cei-tiger-results volume under <tag>/, and experiments/collect.py merges
    them into results/raw/<tag>.jsonl.
    """
    fn = fn or cascade_batch
    manifest = RAW / f"{tag}_launch_{time.strftime('%Y%m%d_%H%M%S')}.json"
    manifest.write_text(json.dumps({
        "app": app_label or app.app_id, "batches": [c[5] for c in calls],
        "keys": {c[5]: [j["key"] for j in c[3]] for c in calls}, "aliases": alias_rows,
    }))
    for call in calls:
        fn.spawn(*call)
    print(f"spawned {len(calls)} {tag} batches; manifest {manifest.name}")
