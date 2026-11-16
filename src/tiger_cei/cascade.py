"""Run TIGER's cascading-failure models from a chosen set of failed nodes.

TIGER accepts ``initial_failures`` only for its local-load-sharing model. For
the Motter-Lai and legacy models, ``SeededCascade`` sets the failed nodes after
TIGER's own reset, so every step after that is TIGER's code.

Motter-Lai load is shortest-path betweenness, recomputed at every step. The
exact load is computed with igraph (same values as NetworkX's unnormalised
betweenness, checked in the tests) because NetworkX is too slow for the larger
bundled graphs. A sampled load (``c`` below the node count) still uses TIGER's
NetworkX path.
"""

from __future__ import annotations

from collections import defaultdict

from graph_tiger.cascading import Cascading

from tiger_cei.scores import betweenness


class SeededCascade(Cascading):
    """TIGER ``Cascading`` started from ``initial_failed`` with no attack step.

    ``base_load`` is an optional precomputed Motter-Lai load of the intact
    graph (unnormalised betweenness by node). Passing it skips recomputing the
    same values when many cascades start on one graph.
    """

    def __init__(self, graph, initial_failed, model="motter_lai", fast_load=True, base_load=None, **kwargs):
        self._seed_failed = tuple(initial_failed)
        self._fast_load = fast_load
        self._base_load = base_load
        kwargs.setdefault("runs", 1)
        kwargs["attack"] = None
        if model == "local_load_sharing":
            kwargs["initial_failures"] = self._seed_failed
        super().__init__(graph, model=model, **kwargs)

    def get_load(self, graph, weight=None):
        if self._base_load is not None and weight is None and graph is getattr(self, "graph_og", None):
            return dict(self._base_load)
        exact = self.prm["c"] is None or self.prm["c"] >= len(graph)
        if self._fast_load and weight is None and exact and self.prm["model"] == "motter_lai":
            if len(graph) == 0:
                return {}
            return betweenness(graph, normalized=False)
        return super().get_load(graph, weight=weight)

    def reset_simulation(self):
        super().reset_simulation()
        if self.prm["model"] in ("motter_lai", "legacy_redistribution"):
            self.failed = set(self._seed_failed)
            self.sim_info = defaultdict()
            self.track_simulation(step=0)

    def run_once(self) -> dict:
        """Run one cascade and summarise it."""
        self.reset_simulation()
        lcc = self.run_single_sim()
        steps = self.prm["steps"]
        failed = [self.sim_info[s]["failed"] for s in range(steps + 1)]
        n = len(self.graph_og)
        k = len(self._seed_failed)
        last_change = max((s for s in range(1, steps + 1) if failed[s] != failed[s - 1]), default=0)
        return {
            "n": n,
            "k": k,
            "failed": failed[-1],
            "failed_share": failed[-1] / n if n else 0.0,
            "amplification": (failed[-1] - k) / n if n else 0.0,
            "lcc_share": lcc[-1] / n if n else 0.0,
            "cascade_steps": last_change,
            "truncated": last_change == steps,
            "lost_load": float(getattr(self, "lost_load", 0.0)),
        }
