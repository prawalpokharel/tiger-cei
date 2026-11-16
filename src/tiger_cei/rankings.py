"""Node rankings compared in the experiments.

Every ranking returns the k nodes it would attack first. Ties are broken the
way TIGER breaks them, by the graph's node order, so a seeded shuffle of that
order (``shuffled``) gives a seeded tie-break for every ranking alike.
"""

from __future__ import annotations

import numpy as np
import networkx as nx
from graph_tiger.attacks import _top_nodes, get_node_eig, get_node_id, get_node_ns, get_node_pr, get_node_rnd

from tiger_cei.scores import betweenness, cei_parts

ARMS = ("degree", "betweenness", "netshield", "eigenvector", "pagerank", "random",
        "cei", "cei_centrality", "cei_entropy")
SCORE_ARMS = ("degree", "betweenness", "eigenvector", "pagerank", "cei", "cei_centrality", "cei_entropy")


def shuffled(graph: nx.Graph, seed: int | None) -> nx.Graph:
    """Copy of ``graph`` with nodes and edges inserted in a seeded random order."""
    if seed is None:
        return graph.copy()
    rng = np.random.RandomState(seed)
    nodes = list(graph.nodes)
    order = rng.permutation(len(nodes))
    out = nx.Graph()
    out.add_nodes_from(nodes[i] for i in order)
    edges = list(graph.edges)
    out.add_edges_from(edges[i] for i in rng.permutation(len(edges)))
    return out


def scores(graph: nx.Graph, arm: str, cache: dict | None = None) -> dict:
    """Per-node score for the score-based arms (larger means attacked first)."""
    cache = {} if cache is None else cache
    if arm == "degree":
        return dict(graph.degree())
    if arm == "betweenness":
        if "betweenness" not in cache:
            cache["betweenness"] = betweenness(graph, normalized=True)
        return cache["betweenness"]
    if arm == "pagerank":
        return nx.pagerank(graph, alpha=0.85)
    if arm == "eigenvector":
        return nx.eigenvector_centrality(graph, tol=1e-3, max_iter=500)
    if arm in ("cei", "cei_centrality", "cei_entropy"):
        if "cei" not in cache:
            cache["cei"] = cei_parts(graph)
        key = {"cei": "cei", "cei_centrality": "centrality", "cei_entropy": "entropy"}[arm]
        return {n: v[key] for n, v in cache["cei"].items()}
    raise ValueError(f"{arm} has no per-node score")


def top_k(graph: nx.Graph, arm: str, k: int, seed: int = 0, cache: dict | None = None) -> list:
    """The first ``k`` nodes ``arm`` would attack on ``graph`` (in its node order)."""
    if arm == "degree":
        return get_node_id(graph, k=k)
    if arm == "netshield":
        return get_node_ns(graph, k=k)
    if arm == "eigenvector":
        return get_node_eig(graph, k=k)
    if arm == "pagerank":
        return get_node_pr(graph, k=k)
    if arm == "random":
        return list(get_node_rnd(graph, k=k, rng=np.random.RandomState(seed)))
    return _top_nodes(graph, scores(graph, arm, cache), k)
