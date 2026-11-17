# Results

Written by `experiments/analyze.py` from `raw/`. Shares are fractions of a graph's nodes. Differences are CEI minus the named ranking, with 95% CIs from a bootstrap over graphs.

- `contrasts.csv`: CEI against each ranking, per model, over every paired setting (graph, budget k, tolerance r).
- `arm_means.csv`: mean share of nodes failed for each ranking, per model.
- `per_graph.csv`: the same means per graph.
- `cells_failed_share.csv`: every paired setting, one column per ranking.
- `single_node_per_graph.csv`: rank correlation and precision at 10 against single-node damage, per graph.
- `runtime_seconds.csv`: seconds to rank each graph on one core (median of 3).
- `enron_reduced_cells.csv`: the separate reduced check on enron_email (PLAN.md, Amendment 2).
- `analysis.json`: all of the above in one file, plus the leave-one-graph-out check and tie-break sensitivity.

`raw/` holds the inputs: `cascade.jsonl.gz` (one row per cascade), `single.jsonl.gz` (single-node cascades), `rank_<graph>_0.json.gz` (each ranking's top nodes and scores), `inspect.jsonl` (graph sizes and the igraph-against-NetworkX load check), `stock_check.jsonl` (20 cascades against stock TIGER), `enron_pilot.jsonl` and `repeat_check.json` (60 reruns on fresh containers).
