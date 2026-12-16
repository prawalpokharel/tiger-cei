# tiger-cei

Node rankings from the Centrality-Entropy Index (CEI), tested against the cascading-failure models in
[TIGER](https://github.com/safreita1/TIGER) (Freitas et al., CIKM 2021).

The ranking is the Centrality-Entropy Index (CEI) of Pokharel (FTC 2026):

```
CEI_v = 0.40 C_v + 0.35 H_v + 0.25 R_v
```

- `C` is a composite centrality: 0.35 PageRank + 0.30 betweenness + 0.20 degree + 0.15 closeness, divided by its maximum.
- `H` is the flow-edge entropy: the normalised Shannon entropy of the shortest-path flow (edge betweenness) over a node's incident edges.
- `R` is an operator-declared governance weight. It is 0 in graphs without labels.

The package does not change TIGER. It adds:

- `tiger_cei.scores`: the CEI score and its parts. Betweenness, closeness and edge betweenness come from igraph and match NetworkX (see the tests).
- `tiger_cei.rankings.top_k(graph, arm, k)`: the first k nodes each compared ranking attacks. The rankings are degree, betweenness, NetShield, eigenvector, PageRank, random, CEI, CEI centrality-only and CEI entropy-only.
- `tiger_cei.cascade.SeededCascade`: TIGER's `Cascading` started from a chosen set of failed nodes. TIGER accepts `initial_failures` only for local load sharing, so for Motter-Lai the class sets them after TIGER's reset. Every later step is TIGER's code. The exact Motter-Lai load is computed with igraph for speed.

## Install and test

```
pip install -e .            # needs graph-tiger, networkx, igraph, numpy, scipy
pip install pytest && pytest
```

## Example

```python
from graph_tiger.graphs import datasets
from tiger_cei import SeededCascade, top_k

g = datasets["electrical"]()
k = round(0.01 * len(g))
for arm in ("betweenness", "degree", "cei"):
    print(arm, SeededCascade(g, top_k(g, arm, k), r=0.2).run_once()["failed_share"])
```

## Results

Nine of TIGER's bundled graphs, the Motter-Lai and local-load-sharing models at r = 0.1, 0.2 and 0.5, and attack budgets of 0.2% to 5% of nodes (126 paired settings per model). Differences are in percentage points of nodes failed, with 95% CIs from a bootstrap over graphs. The analysis plan (`PLAN.md`) was committed before any run.

- **Motter-Lai:** CEI's top nodes started slightly larger cascades than betweenness, +2.8 points (95% CI +0.5 to +5.7), mostly on oregon_1 and as_733. They were larger than degree, +4.2 points (95% CI +1.9 to +6.8), and larger than the better of NetShield and eigenvector, +5.2 points (95% CI +1.9 to +8.8).
- **Which part helps:** CEI against its centrality part alone was +1.5 points (95% CI -0.2 to +3.6), a tie. Flow-edge entropy on its own did about as well as random attacks.
- **Single nodes:** for the damage one node causes alone, CEI's rank correlation was 0.27 lower than betweenness's (95% CI 0.13 to 0.43).
- **Local load sharing:** strong attacks collapse most of each graph, so it does not separate the rankings. CEI against betweenness was -1.2 points (95% CI -2.8 to +0.0).
- **enron_email**, run on a reduced grid and reported separately: CEI was ahead of betweenness in 5 of 5 budgets, by 1.5 points on average.
- **Novelty:** weighted centrality mixes (TOPSIS) and entropy centralities predate this score, and its governance term has no data in these graphs.

The tables behind these numbers are in `results/` (see `results/README.md`), and `python experiments/analyze.py` rebuilds them from `results/raw/`. `notebooks/tiger_cei_demo.ipynb` runs the comparison on one graph.

## Citation

If you use the score, please cite the CEI papers (Pokharel, Future Technologies Conference 2026; code at https://github.com/prawalpokharel/Centrality-Entropy-Index-FTC-2026) and TIGER:

> Scott Freitas, Diyi Yang, Srijan Kumar, Hanghang Tong and Duen Horng Chau. Evaluating Graph Vulnerability and Robustness using TIGER. CIKM Resource Track, 2021.

## Contributing

Contributions are welcome: bug reports, results from your own system, and pull requests. See [CONTRIBUTING.md](CONTRIBUTING.md) and the issues labelled [`good first issue`](https://github.com/prawalpokharel/tiger-cei/labels/good%20first%20issue). I review pull requests within a few days.

## Licence

MIT, the same as TIGER.
