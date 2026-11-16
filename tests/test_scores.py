import math

import networkx as nx
import pytest

from tiger_cei.scores import (
    betweenness,
    cei_parts,
    closeness,
    composite_centrality,
    flow_edge_entropy,
)


def graphs():
    yield nx.karate_club_graph()
    yield nx.barabasi_albert_graph(120, 2, seed=3)
    yield nx.watts_strogatz_graph(80, 4, 0.1, seed=4)
    two = nx.disjoint_union(nx.path_graph(6), nx.cycle_graph(5))
    yield two


@pytest.mark.parametrize("g", list(graphs()))
def test_betweenness_matches_networkx(g):
    for norm in (True, False):
        ours = betweenness(g, normalized=norm)
        ref = nx.betweenness_centrality(g, normalized=norm)
        for n in g:
            assert ours[n] == pytest.approx(ref[n], rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("g", list(graphs()))
def test_closeness_matches_networkx(g):
    ours = closeness(g)
    ref = nx.closeness_centrality(g)
    for n in g:
        assert ours[n] == pytest.approx(ref[n], rel=1e-9, abs=1e-12)


def reference_composite(g):
    pr = nx.pagerank(g, alpha=0.85)
    bw = nx.betweenness_centrality(g)
    dg = nx.degree_centrality(g)
    cl = nx.closeness_centrality(g)
    comp = {n: 0.35 * pr[n] + 0.30 * bw[n] + 0.20 * dg[n] + 0.15 * cl[n] for n in g}
    top = max(comp.values())
    return {n: v / top for n, v in comp.items()}


@pytest.mark.parametrize("g", list(graphs()))
def test_composite_matches_reference(g):
    ours = composite_centrality(g)
    ref = reference_composite(g)
    for n in g:
        assert ours[n] == pytest.approx(ref[n], rel=1e-9, abs=1e-12)


def test_entropy_star_path_and_leaf():
    star = nx.star_graph(5)
    h = flow_edge_entropy(star)
    assert h[0] == pytest.approx(1.0)
    assert all(h[i] == 0.0 for i in range(1, 6))
    path = nx.path_graph(5)
    h = flow_edge_entropy(path)
    assert h[0] == 0.0 and h[4] == 0.0
    # Node 1's edges carry 4 pairs (0,1) and 6 pairs (1,2), so its flow is not uniform.
    p = [4 / 10, 6 / 10]
    assert h[1] == pytest.approx(-sum(x * math.log(x) for x in p) / math.log(2))
    assert h[2] == pytest.approx(1.0)


def test_entropy_matches_networkx_edge_betweenness():
    g = nx.barabasi_albert_graph(60, 2, seed=7)
    eb = nx.edge_betweenness_centrality(g, normalized=False)
    ours = flow_edge_entropy(g)
    for v in g:
        flows = [eb[e] if e in eb else eb[(e[1], e[0])] for e in g.edges(v)]
        if len(flows) <= 1:
            assert ours[v] == 0.0
            continue
        s = sum(flows)
        ref = -sum(f / s * math.log(f / s) for f in flows if f > 0) / math.log(len(flows))
        assert ours[v] == pytest.approx(ref, rel=1e-9)


def test_cei_weights_and_governance():
    g = nx.karate_club_graph()
    parts = cei_parts(g, governance={0: 1.0})
    for n, p in parts.items():
        assert p["cei"] == pytest.approx(0.40 * p["centrality"] + 0.35 * p["entropy"] + 0.25 * p["governance"])
    assert parts[0]["governance"] == 1.0 and parts[1]["governance"] == 0.0
