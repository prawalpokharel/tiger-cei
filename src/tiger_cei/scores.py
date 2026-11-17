"""Centrality-Entropy Index (CEI) node scores for an undirected NetworkX graph.

The score is the Centrality-Entropy Index (CEI) of Pokharel (FTC 2026):

    CEI_v = alpha * C_v + beta * H_v + gamma * R_v

* ``C`` is a composite centrality: 0.35 PageRank + 0.30 betweenness
  + 0.20 degree + 0.15 closeness, each in NetworkX's normalisation, divided by
  the largest composite value so it lies in [0, 1].
* ``H`` is the flow-edge entropy of a node: the normalised Shannon entropy of
  the shortest-path flow (edge betweenness) over the node's incident edges.
  The original index uses the entropy of a demand history, which a static
  graph does not have, so this is the static stand-in.
* ``R`` is an operator-declared governance weight in [0, 1]. Graphs without
  labels use 0, which leaves every ranking unchanged.

Betweenness, closeness and edge betweenness come from igraph, which computes
the same quantities as NetworkX far faster. ``tests/test_scores.py`` checks the
two against each other.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import igraph as ig
import networkx as nx
import numpy as np

DEFAULT_WEIGHTS = {"alpha": 0.40, "beta": 0.35, "gamma": 0.25}
CENTRALITY_WEIGHTS = {"pagerank": 0.35, "betweenness": 0.30, "degree": 0.20, "closeness": 0.15}


def to_igraph(graph: nx.Graph):
    """Return an undirected igraph copy, the node list and a label-to-index map."""
    nodes = list(graph.nodes)
    index = {n: i for i, n in enumerate(nodes)}
    edges = [(index[u], index[v]) for u, v in graph.edges if u != v]
    return ig.Graph(n=len(nodes), edges=edges, directed=False), nodes, index


def betweenness(graph: nx.Graph, normalized: bool = True) -> dict:
    """Shortest-path node betweenness with NetworkX's conventions.

    Unnormalised values count each unordered node pair once, as
    ``nx.betweenness_centrality(G, normalized=False)`` does for undirected
    graphs. Normalised values divide by (n - 1)(n - 2) / 2.
    """
    g, nodes, _ = to_igraph(graph)
    raw = g.betweenness(directed=False)
    n = len(nodes)
    scale = 2.0 / ((n - 1) * (n - 2)) if normalized and n > 2 else 1.0
    return {v: raw[i] * scale for i, v in enumerate(nodes)}


def closeness(graph: nx.Graph) -> dict:
    """Closeness with the Wasserman-Faust correction, as ``nx.closeness_centrality``."""
    g, nodes, _ = to_igraph(graph)
    n = len(nodes)
    out = {}
    sizes = {}
    for comp in g.connected_components():
        for i in comp:
            sizes[i] = len(comp)
    raw = g.closeness(normalized=True)
    for i, v in enumerate(nodes):
        reach = sizes[i]
        c = raw[i]
        if c is None or math.isnan(c) or reach <= 1 or n <= 1:
            out[v] = 0.0
        else:
            out[v] = c * (reach - 1) / (n - 1)
    return out


def flow_edge_entropy(graph: nx.Graph) -> dict:
    """Normalised entropy of each node's edge-betweenness flow over its edges."""
    g, nodes, _ = to_igraph(graph)
    eb = g.edge_betweenness(directed=False)
    incident = [[] for _ in nodes]
    for eid, (a, b) in enumerate(g.get_edgelist()):
        incident[a].append(eb[eid])
        incident[b].append(eb[eid])
    out = {}
    for i, v in enumerate(nodes):
        flows = np.asarray(incident[i], dtype=float)
        if flows.size <= 1 or flows.sum() <= 0:
            out[v] = 0.0
            continue
        p = flows / flows.sum()
        p = p[p > 0]
        out[v] = float(-(p * np.log(p)).sum() / math.log(flows.size))
    return out


def composite_centrality(graph: nx.Graph) -> dict:
    """0.35 PageRank + 0.30 betweenness + 0.20 degree + 0.15 closeness, max-normalised."""
    if graph.number_of_nodes() == 0:
        return {}
    try:
        pr = nx.pagerank(graph, alpha=0.85)
    except nx.PowerIterationFailedConvergence:
        pr = {n: 1.0 / graph.number_of_nodes() for n in graph}
    bw = betweenness(graph, normalized=True)
    dg = nx.degree_centrality(graph)
    cl = closeness(graph)
    w = CENTRALITY_WEIGHTS
    comp = {
        n: w["pagerank"] * pr[n] + w["betweenness"] * bw[n] + w["degree"] * dg[n] + w["closeness"] * cl[n]
        for n in graph
    }
    top = max(comp.values())
    return {n: (v / top if top > 0 else 0.0) for n, v in comp.items()}


def cei_parts(graph: nx.Graph, governance: Mapping | None = None, weights: Mapping | None = None) -> dict:
    """Per-node dictionary with ``cei``, ``centrality``, ``entropy`` and ``governance``."""
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    cen = composite_centrality(graph)
    ent = flow_edge_entropy(graph)
    gov = governance or {}
    out = {}
    for n in graph:
        c, h, r = cen.get(n, 0.0), ent.get(n, 0.0), float(gov.get(n, 0.0))
        out[n] = {
            "cei": w["alpha"] * c + w["beta"] * h + w["gamma"] * r,
            "centrality": c,
            "entropy": h,
            "governance": r,
        }
    return out
