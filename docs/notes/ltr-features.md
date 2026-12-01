# LTR features

## Problem
BM25 and dense retrieval each score a (query, product) pair from one point of view. Hybrid fusion
(RRF) combines their ranks, but in this study it did not beat dense alone. The question for the
`ltr` system is whether a LightGBM ranker that sees many cheap signals at once beats all three,
without any signal that leaks the label, and whether LLM query understanding adds anything on top
for the queries where the baselines are weakest (negation, numbers or units, brand in query).

## Options considered
- Fusion by a fixed rule (RRF) only: no training, but it ranks ties by `product_id` and cannot
  learn which retriever to trust. It scored below dense on every locale, so it was not enough.
- A grid for `ltr_qu` of its own against the `ltr` config reused: a grid could favour `ltr_qu`, but
  one shared config keeps the paired difference about the features. We reused the config.
- The SPEC's `n_bullets` against `bullet_len`: the count cannot be rebuilt from the prepared data,
  so the length of the bullet text stands in.

## Decision
`rank/features.py` builds twenty features per (query, product) row: five BM25 field scores,
`bm25_rank`, `dense_cos`, `dense_rank`, `rrf_score`, text overlap features (`title_jaccard`,
`query_tokens_in_title`, `brand_in_query`, `color_in_query`, `number_match`), shape features
(`title_len`, `has_description`, `bullet_len`, `query_len`, `n_candidates`) and `locale_es`.
`bullet_len` replaces the SPEC's `n_bullets`: `prepare` joins the bullets into one string, so
their count is not recoverable.
Leakage tests: no feature name contains `label` or `esci`; the feature table does not change
when labels change; with shuffled training labels the val score falls to the random-order level.
Training is LightGBM `lambdarank` with `label_gain = [0, 0.01, 0.1, 1.0]`, so it optimises the
gains the metric uses. A grid of eight configs is scored on val only; the test split is touched by
`psr eval` alone. The configs scored almost the same on val, so the choice among them barely
matters. The pick was `num_leaves = 63`, `learning_rate = 0.1`, `min_data_in_leaf = 200`.
`ltr_qu` adds six `qu_*` features from `gemini-3.5-flash-lite` for hard queries and reuses the
`ltr` config without a grid of its own.

## Evidence
`reports/metrics.json` → `systems` (`all`, NDCG@10): bm25 0.6949, dense 0.7307, hybrid 0.7227,
ltr 0.742 [0.7383, 0.7458], ltr_qu 0.746 [0.7423, 0.7497].
`reports/metrics.json` → `comparisons`: ltr vs bm25 +0.0471 [0.044, 0.0502]; ltr vs hybrid +0.0193
[0.0172, 0.0214]; both p ≤ 0.0001. By locale, ltr vs bm25 is +0.0441 in us and +0.058 in es.
`reports/metrics.json` → `slices` (ltr vs dense): negation 0.599 vs 0.586; number_or_unit 0.7199 vs
0.6992; brand_in_query 0.7752 vs 0.762. Negation stays the weakest slice for ltr.
`reports/qu.json` → `comparisons` (hard queries, ltr_qu vs ltr): us +0.0115 [0.009, 0.014],
p ≤ 0.0001, 3,606 queries; es +0.0019 [-0.0017, 0.0055], p 0.3177, 1,191 queries; all +0.0091
[0.007, 0.0112], 4,797 queries. The gain is in us; es shows no measurable change.
`reports/qu.json` → `systems` (`all`): ltr 0.7278, ltr_qu 0.7369. Every hard test query got an
extraction (`hard_test_with_output` 4,797 of `hard_test_queries` 4,797). `n_calls` 449,
`input_tokens` 323,918, `output_tokens` 543,853, `cost_usd` null (prices unset).
`reports/metrics.json` → `comparisons` (ltr_qu vs ltr, all): +0.004 [0.0029, 0.0051]. Negation
moves from 0.599 to 0.6249 in `slices`.
Importance plots: `reports/ltr_importance.png`, `reports/ltr_qu_importance.png`. The dense and RRF
features lead by gain; the `qu_*` features rank low.

## Limits
- There is no saved paired test of ltr against dense. The slice rows above are point values with
  their own intervals, not a tested difference.
- LightGBM stops early on its own `ndcg@10`, which counts a query with no relevant item as 1, while
  the grid is chosen with the project metric. Val is used for both, so the val score is slightly
  optimistic and is not cited. The test row is the estimate.
- `ltr_qu` reuses the ltr config, which was picked for ltr. That may favour ltr slightly.
- `qu_present` is 1 for every hard val and test query but only for a sample of hard train queries,
  so in train it is not a clean hard-query flag.
- One training run per model: seed variation is not in the intervals.
- Hybrid below dense is reported as measured. Reasons (ties in BM25, fp16 cosines) were not
  tested.
- The importance plots show gain in this model, not a causal effect of a feature.
