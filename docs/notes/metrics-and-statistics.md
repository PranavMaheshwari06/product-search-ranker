# Metrics and statistics

## Problem
A ranking score without an uncertainty is hard to read: a gain of a few thousandths may be noise,
and a system that wins on average may lose on some kinds of queries. The study compares five
systems on the same test queries, per locale and per query slice, so the metric has to be fixed
before any system runs, and the uncertainty has to be paired, because the systems are scored on
the same queries.

## Options considered
- Gains from the esci-data repo script (`ranking/prepare_trec_eval_files.py`) against gains from
  the paper. The script maps S to `2` and C to `3` and runs trec_eval with `ndcg.1=0,2=0.01,3=0.1,4=1`,
  which makes S 0.01 and C 0.1. The paper (Task 1) says 1.0, 0.1, 0.01 and 0.0 for E, S, C, I. The
  two disagree. We follow the paper and say so.
- An unpaired comparison of two confidence intervals: simple, but it ignores that both systems
  see the same queries and so it is too wide or misleading. A paired difference is tighter.
- A t-test on per-query differences: fewer assumptions are needed for a bootstrap and a
  sign-flip test, and both are short to write with numpy.

## Decision
Gains are `E 1.0, S 0.1, C 0.01, I 0.0` (`gains` in `reports/metrics.json`). NDCG@10 is computed
per query over that query's judged candidates with a `log2(rank + 1)` discount. Candidates are
sorted by score and ties are broken by `product_id`, so a run is deterministic. A query with no
candidate of gain above 0 has IDCG = 0 and is excluded and counted in `n_excluded`. MRR is the
reciprocal rank of the first Exact candidate, averaged over the same queries, so `n_queries`
describes both numbers.
`evaluate/stats.py` has the statistics: a paired bootstrap over queries (`10,000` resamples,
`seed 0`, percentile 95% CI) for each system mean and for each paired difference, and a paired
sign-flip randomization test (`10,000` permutations) for the p-value. The p-value is
`(hits + 1) / (n + 1)`, so the smallest value it can give is about one in ten thousand. It is
stored as 0.0001 and written here as p ≤ 0.0001: the test cannot say how far below.

## Evidence
`reports/metrics.json` → `systems` → every system and locale has `n_excluded` 0, so no query was
dropped, and `all` has `n_queries` 11,373.
`reports/metrics.json` → `systems` → `bm25` → `all`: NDCG@10 0.6949, CI [0.6909, 0.699], MRR 0.7568.
`reports/metrics.json` → `comparisons` (ltr vs bm25, all): delta 0.0471, CI [0.044, 0.0502],
p ≤ 0.0001, 11,373 queries.
`reports/metrics.json` → `comparisons` (ltr_qu vs ltr, es): delta 0.0012, CI [-0.0009, 0.0034],
p 0.263 on 2,417 queries. The interval contains 0 and the p-value agrees: no measurable change.
`reports/metrics.json` → `comparisons` (ltr_qu vs ltr, us): delta 0.0047, CI [0.0035, 0.006],
p ≤ 0.0001 on 8,956 queries.
`reports/demo.json` → `n_excluded_no_exact`: one us query has no Exact product and is left out of
recall@100, which is why recall counts 11,372 queries and not 11,373.

## Limits
- The bootstrap resamples queries only. It does not capture the variation from retraining the
  model with another seed or from another embedding run; each model was trained once.
- Many comparisons are listed and none is corrected for multiple testing. The p-values are per
  comparison.
- p ≤ 0.0001 is the floor of the test, not an estimate. A smaller true p-value looks the same.
- Slices overlap (a query can be in `negation` and `number_or_unit`), so slice rows are not
  independent samples.
- NDCG@10 over about the judged candidates is a re-ranking metric. It does not measure
  retrieval from the whole catalogue.
- The gains are a choice. With the repo script's S and C values the scores would change; we did
  not run that variant.
