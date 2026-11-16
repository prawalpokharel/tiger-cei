import networkx as nx
import pytest
from graph_tiger.attacks import get_node_ib
from graph_tiger.cascading import Cascading

from tiger_cei import SeededCascade, shuffled, top_k
from tiger_cei.rankings import ARMS


@pytest.fixture(autouse=True)
def _tmp_cwd(tmp_path, monkeypatch):
    # TIGER's Cascading creates a plots/ folder in the working directory.
    monkeypatch.chdir(tmp_path)


def small_graphs():
    yield nx.karate_club_graph()
    yield nx.barabasi_albert_graph(150, 2, seed=11)
    yield nx.watts_strogatz_graph(120, 4, 0.05, seed=12)


@pytest.mark.parametrize("g", list(small_graphs()))
@pytest.mark.parametrize("r", [0.1, 0.5])
def test_fast_load_matches_networkx_load(g, r):
    start = top_k(g, "betweenness", 3)
    fast = SeededCascade(g, start, r=r, steps=40, fast_load=True).run_once()
    slow = SeededCascade(g, start, r=r, steps=40, fast_load=False).run_once()
    assert fast == slow


@pytest.mark.parametrize("g", list(small_graphs()))
def test_motter_lai_matches_stock_tiger_attack(g):
    k = 4
    stock = Cascading(g, model="motter_lai", runs=1, steps=40, r=0.2, attack="ib_node", k_a=k, seed=1)
    stock.reset_simulation()
    stock.run_single_sim()
    ours = SeededCascade(g, get_node_ib(g, k=k), r=0.2, steps=40).run_once()
    assert ours["failed"] == stock.sim_info[40]["failed"]


@pytest.mark.parametrize("g", list(small_graphs()))
def test_local_load_sharing_uses_tiger_initial_failures(g):
    start = top_k(g, "degree", 3)
    stock = Cascading(g, model="local_load_sharing", runs=1, steps=40, r=0.2, attack=None,
                      initial_failures=start)
    stock.reset_simulation()
    stock.run_single_sim()
    ours = SeededCascade(g, start, model="local_load_sharing", r=0.2, steps=40).run_once()
    assert ours["failed"] == stock.sim_info[40]["failed"]


def test_precomputed_base_load_gives_same_cascade():
    from tiger_cei.scores import betweenness

    g = nx.barabasi_albert_graph(150, 2, seed=11)
    start = top_k(g, "degree", 5)
    base = betweenness(g, normalized=False)
    plain = SeededCascade(g, start, r=0.1, steps=40).run_once()
    cached = SeededCascade(g, start, r=0.1, steps=40, base_load=base).run_once()
    assert plain == cached


def test_betweenness_ranking_matches_tiger():
    for g in small_graphs():
        assert top_k(g, "betweenness", 10) == get_node_ib(g, k=10)


def test_every_arm_returns_k_distinct_nodes():
    g = nx.barabasi_albert_graph(100, 2, seed=5)
    for arm in ARMS:
        nodes = top_k(g, arm, 7, seed=2)
        assert len(nodes) == 7 and len(set(nodes)) == 7 and set(nodes) <= set(g)


def test_shuffle_keeps_graph_and_changes_order():
    g = nx.barabasi_albert_graph(50, 2, seed=1)
    s = shuffled(g, 3)
    assert set(s.nodes) == set(g.nodes)
    assert {frozenset(e) for e in s.edges} == {frozenset(e) for e in g.edges}
    assert list(s.nodes) != list(g.nodes)
    assert list(shuffled(g, 3).nodes) == list(s.nodes)


def test_summary_fields():
    g = nx.karate_club_graph()
    out = SeededCascade(g, [0, 33], r=0.1, steps=30).run_once()
    assert out["k"] == 2 and out["n"] == 34
    assert out["failed"] >= 2
    assert out["failed_share"] == pytest.approx(out["failed"] / 34)
    assert out["amplification"] == pytest.approx((out["failed"] - 2) / 34)
    assert not out["truncated"]
