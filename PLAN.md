# TIGER + CEI: analysis plan (written before any experiment run)

Date: 15 Nov 2026. Upstream: safreita1/TIGER at commit 60ebc3f (13 Sep 2026, release 0.8.0).

## Question

Does a CEI ranking pick nodes whose removal causes larger cascades than degree, betweenness or TIGER's own vulnerability measures?

## Literature check (done before the design)

- Weighted combinations of degree, betweenness and closeness for node importance already exist: TOPSIS (Du et al., Physica A 399, 2014) and weighted TOPSIS (Hu et al., Physica A 444, 2016). CEI's centrality term is a fixed-weight version of the same idea.
- Entropy-based node centrality is established: Tutzauer (Social Networks, 2007) for path-transfer flow, Nikolaev et al. (2015) for random-walk flow, Oggier et al. (PeerJ CS, 2019) for split-and-transfer flow, and entropy-weighted multi-attribute rankings (for example Entropy 24, 2022).
- Motter and Lai (Phys. Rev. E 66, 065102, 2002) define load as betweenness and attack the most loaded nodes, which they found more damaging than degree attacks. TIGER's Motter-Lai model uses exactly this load.

So CEI makes no novelty claim here. Its distinct part, the governance term, has no data in these graphs. The experiment tests usefulness only.

## Engine

TIGER's own `graph_tiger.cascading.Cascading`, unmodified, through a thin subclass in `tiger-cei` that does two things:
1. Sets the initially failed nodes from a given ranking. TIGER accepts `initial_failures` only for `local_load_sharing`, so for Motter-Lai the subclass sets them after TIGER's reset.
2. Computes the Motter-Lai node load with igraph instead of networkx: the same quantity (unnormalised shortest-path betweenness, endpoints excluded, undirected pairs counted once). Before any sweep, this is validated against TIGER's networkx load on every graph (relative error at most 1e-9) and against complete stock-TIGER cascades on the small graphs (identical failed sets).

Models: `motter_lai` (primary, load = betweenness) and `local_load_sharing` (secondary, load = degree, TIGER defaults beta = 0 and degree allocation).

## Graphs

The 10 smallest of TIGER's 14 bundled datasets by edge count, as TIGER loads them (largest connected component): karate, ky2, as_733, electrical, ca_grqc, p2p_gnuetella08, oregon_1, ca_hep_th, wiki_vote and enron_email. The excluded four are ca_astro_ph, cit_hep_th, email_eu_all and dblp. If the pilot shows that one Motter-Lai cascade on enron_email takes more than 10 minutes on one core, it is replaced by the next graph down, and the change is recorded here before the full run.

## Arms (rankings)

1. Degree (TIGER `get_node_id`).
2. Betweenness, exact (same order as TIGER `get_node_ib`). Under Motter-Lai this is the initial load, so it is the attack the model's authors used.
3. NetShield (TIGER `get_node_ns`), a TIGER vulnerability measure.
4. Eigenvector (TIGER `get_node_eig`), a TIGER vulnerability measure.
5. PageRank (TIGER `get_node_pr`).
6. Random (20 seeds).
7. CEI = 0.40 C + 0.35 H + 0.25 R, with the default weights and no tuning.
8. CEI centrality only (C).
9. CEI entropy only (H).

- **C** is the composite centrality of the CEI reference implementation: 0.35 PageRank + 0.30 betweenness + 0.20 degree + 0.15 closeness, divided by its maximum.
- **H** is defined for a static graph as the flow-edge entropy. For node v with incident edges e, p_e = EB(e) / sum of EB over v's edges, where EB is edge betweenness on the intact graph, and H_v = -sum p_e ln p_e / ln deg(v). H_v = 0 when deg(v) = 1. The CEI paper's H uses a demand history, which these graphs lack, so this is the one substitute, fixed now and not tuned.
- **R** = 0 for every node, because the graphs carry no governance labels. A constant does not change a ranking, so a governance-only arm is not applicable and is not run.

Ties are broken by node order after a seeded random relabelling.

## Settings

- Attack budget k = max(1, round(p n)) for p in {0.002, 0.005, 0.01, 0.02, 0.05}. Duplicate k values on small graphs are run once and reported.
- Tolerance r in {0.1, 0.2, 0.5}, where 0.2 is TIGER's default.
- Seeds: given the attacked set, both models are deterministic with exact load. Seeds matter only for the random arm (20 seeds) and for tie-breaking (3 relabelling seeds for every deterministic arm). Twenty seeds per arm, as first sketched, would repeat identical runs, so this is a stated deviation. The spread across tie seeds is reported.

## Metrics

- **Primary (attack experiment):** F = share of nodes failed at the end of the cascade, attacked nodes included (the metric fixed in the design). Also reported: amplification A = (failed − k) / n, and the remaining largest-component fraction.
- **Single-node impact:** impact_i = F after node i alone fails (Motter-Lai, r = 0.2). The node pool is the union of every arm's top 50 plus 100 uniformly random nodes (seed 0), or all nodes when n ≤ 1,000. Per graph:
  - Spearman rho between each score-based ranking (degree, betweenness, eigenvector, PageRank, CEI, C, H) and impact over the pool.
  - Precision@10 against the pool's 10 highest-impact nodes, for every arm.

  The pool is enriched with top nodes, so rho describes the pool, not the whole graph. This is stated with the result.
- **Runtime:** wall time to compute each arm's ranking on each graph, median of 3, on the same 1-core container.

## Analysis (fixed now)

- Unit of comparison: one cell = (graph, k, r, model). Deterministic arms are averaged over tie seeds, and the random arm over its 20 seeds.
- Paired difference D = F(CEI) − F(baseline) per cell. Mean D, with a 95% CI from a cluster bootstrap over graphs (10,000 resamples, resampling whole graphs). Win, tie and loss counts per cell, where a tie means |D| < 1/n (less than one node).
- Primary contrasts, under Motter-Lai: CEI against betweenness, CEI against degree, and CEI against the better of NetShield and eigenvector in each cell.
- Secondary: the same contrasts under local load sharing, the ablations (CEI against C and against H), and single-node impact rho, also bootstrapped over graphs.
- **Decision rule:** CEI beats a baseline only if mean D > 0 and the graph-clustered CI excludes 0. A CI that spans 0 is reported as a tie. If CEI loses to betweenness or degree, the page-1 verdict says that a simpler measure does as well or better.
- **Prediction, written before running:** under Motter-Lai, betweenness should be strongest, because it is the model's load. CEI gives betweenness 30% of C, so it may come close but is not expected to exceed it. Under local load sharing, degree should be strongest.

## Cost

Modal CPU containers, budget $5. A pilot of about 5% of the grid runs first and the rest is rescaled from it. Functions use 1 core and `max_containers` of 20 at most. Results are written as they stream in. The full run stops if the projected spend passes $4.

## Amendment 1 (16 Nov 2026, 05:40 UTC, before any enron_email cascade result was seen)

enron_email is dropped from the cascade sweep and the single-node pools, so the main analysis covers the other nine graphs. One igraph load on enron takes 107 s on one core (NetworkX: 7,792 s). The planned grid on enron is about 450 Motter-Lai cascades of roughly four loads each, which is about 50 core-hours and $3 or more. Spend at the time was $3.0 billed, with about $0.6 still queued. Running it would pass the plan's $4 stop line, and the budget rule is to cut work to fit the cap.

enron_email is still in the load validation (relative error 2e-14 against NetworkX) and the ranking-runtime table. Three timing-pilot cascades on enron (betweenness, CEI and degree top 5%, r = 0.1, tie seed 1) were already queued. They are reported as a single descriptive setting and are not part of any contrast. The 10-minute rule in "Graphs" was not needed, because cost decides first.

Note added after the pilot (16 Nov 2026, 06:00 UTC): the three 5%-budget pilot cascades on enron took 1.1 to 1.2 minutes each (2 to 3 steps), because removing 5% of nodes leaves a much smaller graph to re-route. So the 50 core-hour estimate above was too high for large budgets. Small budgets leave the graph nearly intact and need several 107-second loads each. A revised estimate for the whole enron grid is 10 to 30 core-hours ($0.7 to $1.9), which would still have taken the projected total past $4. The decision stands, and the estimate is reported as revised.

## Amendment 2 (16 Nov 2026, 06:05 UTC, after the three enron pilot cascades were seen)

A reduced enron_email check is added and reported separately from the nine-graph contrasts. Settings: Motter-Lai at r = 0.2 (TIGER's default), all five budgets, every deterministic ranking with its three tie seeds, and 5 random seeds (not 20). The estimate is about 4 core-hours (about $0.25), which keeps projected spend under $4. The three pilot results were known when this was decided (5% budget, r = 0.1: CEI 24.5% failed, betweenness 23.2%, degree 22.1%), so this check is disclosed as decided after seeing them. Its results are reported whatever they show, and they do not enter the main analysis.

## Edit note (17 Nov 2026)

Before publishing, internal file paths, a workspace name and a personal note were removed from every version of this file. No design, setting or decision changed.
