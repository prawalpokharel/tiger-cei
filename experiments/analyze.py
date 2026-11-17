"""Analysis fixed by PLAN.md. Reads results/raw/, writes results/*.csv and results/analysis.json.

  python experiments/analyze.py
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grid  # noqa: E402

ROOT = HERE.parent
RAW = ROOT / "results" / "raw"
OUT = ROOT / "results"
B = 10_000
RNG = np.random.default_rng(20261115)

LABEL = {
    "degree": "Degree", "betweenness": "Betweenness", "netshield": "NetShield", "eigenvector": "Eigenvector",
    "pagerank": "PageRank", "random": "Random", "cei": "CEI", "cei_centrality": "CEI centrality only",
    "cei_entropy": "CEI entropy only", "best_tiger": "Better of NetShield, eigenvector",
}


def read_jsonl(path):
    """Read results/raw/<name>.jsonl, or <name>.jsonl.gz when only the compressed copy exists."""
    gz = path.with_name(path.name + ".gz")
    if path.exists():
        lines = open(path)
    elif gz.exists():
        lines = gzip.open(gz, "rt")
    else:
        return pd.DataFrame()
    return pd.DataFrame([json.loads(x) for x in lines if x.strip()])


def cluster_boot(df, value, by="graph"):
    """Mean of ``value`` over all rows, with a 95% CI from resampling whole graphs."""
    groups = [g[value].to_numpy() for _, g in df.groupby(by)]
    sums = np.array([g.sum() for g in groups])
    counts = np.array([len(g) for g in groups])
    mean = sums.sum() / counts.sum()
    idx = RNG.integers(0, len(groups), size=(B, len(groups)))
    boots = sums[idx].sum(1) / counts[idx].sum(1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return mean, lo, hi


def cascade_cells(cas, sizes):
    parts = cas["key"].str.split("|", expand=True)
    cas = cas.assign(k=parts[3].astype(int), arm=parts[4], rep=parts[5])
    cell = ["graph", "model", "r", "k"]
    det = cas[cas.arm != "random"]
    spread = (det.groupby(cell + ["arm"])["failed_share"].agg(lambda x: x.max() - x.min())
              .rename("tie_spread").reset_index())
    mean = cas.groupby(cell + ["arm"])[["failed_share", "amplification", "lcc_share"]].mean().reset_index()
    wide = mean.pivot_table(index=cell, columns="arm", values="failed_share").reset_index()
    wide["best_tiger"] = wide[["netshield", "eigenvector"]].max(axis=1)
    wide["n"] = wide["graph"].map(sizes)
    return cas, mean, wide, spread


def contrasts(wide, model):
    rows = []
    sub = wide[wide.model == model]
    for base in ("betweenness", "degree", "best_tiger", "netshield", "eigenvector", "pagerank", "random",
                 "cei_centrality", "cei_entropy"):
        d = sub.assign(D=sub["cei"] - sub[base]).dropna(subset=["D"])
        mean, lo, hi = cluster_boot(d, "D")
        tie = d["D"].abs() < 1.0 / d["n"]
        rows.append({
            "model": model, "baseline": base, "label": LABEL[base], "cells": len(d),
            "mean_D": mean, "ci_lo": lo, "ci_hi": hi,
            "verdict": "CEI higher" if lo > 0 else ("CEI lower" if hi < 0 else "tie"),
            "wins": int(((d["D"] > 0) & ~tie).sum()), "ties": int(tie.sum()), "losses": int(((d["D"] < 0) & ~tie).sum()),
        })
    return rows


def arm_means(mean, model):
    rows = []
    sub = mean[mean.model == model]
    for arm, g in sub.groupby("arm"):
        m, lo, hi = cluster_boot(g, "failed_share")
        a, alo, ahi = cluster_boot(g, "amplification")
        rows.append({"model": model, "arm": arm, "label": LABEL[arm], "failed_share": m, "lo": lo, "hi": hi,
                     "amplification": a, "amp_lo": alo, "amp_hi": ahi})
    return sorted(rows, key=lambda r: -r["failed_share"])


def per_graph(wide, model):
    sub = wide[wide.model == model]
    arms = list(grid.DETERMINISTIC_ARMS) + ["random"]
    g = sub.groupby("graph")[arms].mean()
    g["best_arm"] = g[arms].idxmax(axis=1)
    g["cei_minus_betweenness"] = g["cei"] - g["betweenness"]
    return g.reset_index()


def single_node(single, ranks, sizes):
    if single.empty:
        return pd.DataFrame(), []
    single = single.assign(node=single["key"].str.split("|").str[2])
    rows, summary = [], []
    for graph, s in single.groupby("graph"):
        imp = dict(zip(s["node"], s["failed_share"]))
        nodes = list(imp)
        truth = np.array([imp[v] for v in nodes])
        cutoff = np.sort(truth)[-10] if len(truth) >= 10 else truth.min()
        true_top = {v for v in nodes if imp[v] >= cutoff}
        rk = ranks[(graph, 0)]
        for arm in grid.DETERMINISTIC_ARMS:
            if arm in rk.get("scores", {}):
                sc = rk["scores"][arm]
                x = np.array([sc[v] for v in nodes])
                rho = spearmanr(x, truth).statistic if np.ptp(truth) > 0 and np.ptp(x) > 0 else np.nan
                order = sorted(nodes, key=lambda v: (-round(sc[v], 7), rk["top"][arm].index(v) if v in rk["top"][arm] else 10**9))
                top10 = order[:10]
            else:
                rho = np.nan
                top10 = [v for v in rk["top"][arm] if v in imp][:10]
            prec = len(set(top10) & true_top) / 10
            rows.append({"graph": graph, "arm": arm, "rho": rho, "precision10": prec, "pool": len(nodes),
                         "nonzero_cascades": int((truth > 1.0 / sizes[graph] + 1e-12).sum())})
    df = pd.DataFrame(rows)
    # paired single-node contrasts, CEI minus each baseline, bootstrapped over graphs
    paired = []
    wide = df.pivot_table(index="graph", columns="arm", values=["rho", "precision10"])
    for base in ("betweenness", "degree", "cei_centrality", "pagerank"):
        for col in ("rho", "precision10"):
            dd = (wide[col]["cei"] - wide[col][base]).dropna().rename("D").reset_index()
            if len(dd):
                m, lo, hi = cluster_boot(dd, "D")
                paired.append({"baseline": base, "metric": col, "mean_D": m, "ci_lo": lo, "ci_hi": hi,
                               "graphs": len(dd), "verdict": "CEI higher" if lo > 0 else ("CEI lower" if hi < 0 else "tie")})
    single_node.paired = paired
    for arm, g in df.groupby("arm"):
        out = {"arm": arm, "label": LABEL[arm]}
        for col in ("rho", "precision10"):
            gg = g.dropna(subset=[col])
            if len(gg):
                m, lo, hi = cluster_boot(gg, col)
                out.update({col: m, col + "_lo": lo, col + "_hi": hi, col + "_graphs": len(gg)})
        summary.append(out)
    return df, summary


def main():
    insp = read_jsonl(RAW / "inspect.jsonl")
    sizes = dict(zip(insp["graph"], insp["n"]))
    ranks = {}
    for path in RAW.glob("rank_*.json.gz"):
        row = json.loads(gzip.open(path, "rt").read())
        ranks[(row["graph"], row["tie_seed"])] = row
    cas = read_jsonl(RAW / "cascade.jsonl")
    cas, mean, wide, spread = cascade_cells(cas, sizes)
    arms = list(grid.DETERMINISTIC_ARMS) + ["random"]
    n_all = len(wide)
    wide = wide.dropna(subset=arms)  # only cells where every arm has a result
    # PLAN.md amendments 1 and 2: enron_email runs on a reduced grid and is reported on its own.
    separate = {"enron_email"}
    enron = wide[wide.graph.isin(separate)].copy()
    wide = wide[~wide.graph.isin(separate)]
    spread = spread[~spread.graph.isin(separate)]
    cas_all = cas
    cas = cas[~cas.graph.isin(separate)]
    cell = ["graph", "model", "r", "k"]
    mean = mean.merge(wide[cell], on=cell)
    analysis = {"graphs": insp.to_dict("records"), "cells": {m: int((wide.model == m).sum()) for m in grid.MODELS},
                "incomplete_cells_dropped": int(n_all - len(wide) - len(enron))}
    if len(enron):
        enron.to_csv(OUT / "enron_reduced_cells.csv", index=False)
        analysis["enron_reduced"] = {
            "cells": int(len(enron)),
            "mean_failed": {a: float(enron[a].mean()) for a in arms},
            "cei_minus": {a: float((enron["cei"] - enron[a]).mean()) for a in arms if a != "cei"},
            "cei_wins_vs_betweenness": int((enron["cei"] - enron["betweenness"] > 1.0 / enron["n"]).sum()),
            "cei_losses_vs_betweenness": int((enron["betweenness"] - enron["cei"] > 1.0 / enron["n"]).sum()),
            "runs": int(len(cas_all[cas_all.graph.isin(separate)])),
        }
    analysis["contrasts"] = sum((contrasts(wide, m) for m in grid.MODELS if (wide.model == m).any()), [])
    analysis["arm_means"] = sum((arm_means(mean, m) for m in grid.MODELS if (mean.model == m).any()), [])
    analysis["tie_spread_max"] = float(spread["tie_spread"].max())
    analysis["tie_spread_nonzero_cells"] = int((spread["tie_spread"] > 0).sum())
    analysis["truncated_runs"] = int(cas["truncated"].sum())
    analysis["cascade_runs"] = int(len(cas))
    analysis["cascade_runs_executed"] = int(cas["alias_of"].isna().sum()) if "alias_of" in cas else int(len(cas))
    analysis["avx512_mix"] = sorted(map(bool, cas["avx512f"].unique()))
    pg = pd.concat([per_graph(wide, m).assign(model=m) for m in grid.MODELS if (wide.model == m).any()])
    pg.to_csv(OUT / "per_graph.csv", index=False)
    wide.to_csv(OUT / "cells_failed_share.csv", index=False)
    pd.DataFrame(analysis["contrasts"]).to_csv(OUT / "contrasts.csv", index=False)
    pd.DataFrame(analysis["arm_means"]).to_csv(OUT / "arm_means.csv", index=False)
    single = read_jsonl(RAW / "single.jsonl")
    sn, sn_summary = single_node(single, ranks, sizes)
    if not sn.empty:
        sn.to_csv(OUT / "single_node_per_graph.csv", index=False)
    analysis["single_node"] = sn_summary
    analysis["single_node_paired"] = getattr(single_node, "paired", [])
    if not sn.empty:
        analysis["single_node_pools"] = (sn.groupby("graph")[["pool", "nonzero_cascades"]].first()
                                         .reset_index().to_dict("records"))
    # Exploratory, not in PLAN.md: leave one graph out for the headline contrast.
    loo = []
    sub = wide[wide.model == "motter_lai"].assign(D=lambda x: x["cei"] - x["betweenness"])
    for g in sorted(sub.graph.unique()):
        rest = sub[sub.graph != g]
        loo.append({"left_out": g, "mean_D": float(rest["D"].mean())})
    analysis["loo_motter_lai_cei_vs_betweenness"] = loo
    # Tie-break sensitivity by arm: settings where the three tie seeds differ by more than 1 point
    big = spread[spread["tie_spread"] > 0.01]
    analysis["tie_sensitive"] = {f"{m}|{a}": int(n) for (m, a), n in big.groupby(["model", "arm"]).size().items()}
    analysis["tie_sensitive_graphs"] = {g: int(n) for g, n in big.groupby("graph").size().items()}
    analysis["arm_settings"] = int(len(spread))
    runtime = []
    for (g, s), row in ranks.items():
        if s == 0:
            for arm, sec in row["seconds"].items():
                runtime.append({"graph": g, "n": sizes[g], "arm": arm, "seconds": sec})
    rt = pd.DataFrame(runtime)
    if not rt.empty:
        rt.pivot_table(index=["graph", "n"], columns="arm", values="seconds").reset_index().sort_values("n").to_csv(
            OUT / "runtime_seconds.csv", index=False)
    check = read_jsonl(RAW / "stock_check.jsonl")
    if not check.empty:
        analysis["stock_check"] = {"runs": len(check), "matches": int((check.stock_failed == check.ours_failed).sum())}
    (OUT / "analysis.json").write_text(json.dumps(analysis, indent=1, default=float))
    print(json.dumps({k: analysis[k] for k in ("cells", "contrasts")}, indent=1, default=float))


if __name__ == "__main__":
    main()
