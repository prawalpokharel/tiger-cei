# tiger-cei

Dependency-criticality node rankings, evaluated with the cascading-failure models in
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

See `notebooks/tiger_cei_demo.ipynb` and the project's plan PDF. The analysis plan in
`PLAN.md` was committed before any experiment ran.

## Citation

If you use the score, please cite the CEI paper (Pokharel, Future Technologies Conference 2026) and TIGER:

> Scott Freitas, Diyi Yang, Srijan Kumar, Hanghang Tong and Duen Horng Chau. Evaluating Graph Vulnerability and Robustness using TIGER. CIKM Resource Track, 2021.

## Licence

MIT, the same as TIGER.
