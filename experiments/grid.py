"""Experiment grid fixed by PLAN.md (shared by the Modal app and the analysis)."""

GRAPHS = (
    "karate", "ky2", "as_733", "electrical", "ca_grqc",
    "p2p_gnuetella08", "oregon_1", "ca_hep_th", "wiki_vote", "enron_email",
)
MODELS = ("motter_lai", "local_load_sharing")
TOLERANCES = (0.1, 0.2, 0.5)
BUDGET_FRACTIONS = (0.002, 0.005, 0.01, 0.02, 0.05)
DETERMINISTIC_ARMS = ("degree", "betweenness", "netshield", "eigenvector", "pagerank",
                      "cei", "cei_centrality", "cei_entropy")
TIE_SEEDS = (0, 1, 2)
RANDOM_SEEDS = tuple(range(20))
STEPS = 100
POOL_TOP = 50
POOL_RANDOM = 100
SINGLE_NODE_R = 0.2


def budgets(n: int) -> list[int]:
    """Distinct attack sizes k = max(1, round(p n)) in increasing order."""
    return sorted({max(1, round(p * n)) for p in BUDGET_FRACTIONS})
