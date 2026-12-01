# LLM judge

## Problem
Human relevance labels are slow and costly, so an LLM is often used to label search results
instead. Whether the judge agrees with humans, and whether it ranks systems in the same order as
humans do, is usually assumed. ESCI has a human label for every pair, so the assumption can be
checked here: label the same pairs with an LLM, then compare at pair level (agreement) and at
system level (does judge-based NDCG@10 pick the same winner?).

## Options considered
- A larger Flash model for the judge: possibly better labels, but on 2026-11-16 the larger Flash
  models answered with `503` or read timeouts, while `gemini-3.5-flash-lite` returned valid JSON. A
  model that cannot finish the run is no use, so the choice was the lite model.
- One pair per call against one query per call with all its candidates: a single pair per call
  has no neighbours to compare with, but costs one call per pair. Batching per query is cheaper
  and shows the judge the whole list, which may change its labels. We batch, and measure the effect.
- Judge prompt wording of our own against the ESCI label definitions: our own wording would add a
  variable. The four definitions are copied verbatim from the paper (arXiv:2206.06588).

## Decision
`judge/judge.py` sends one call per query with all of its candidates (title, brand, color,
bullets cut to `600` characters, in `product_id` order) and the ESCI definitions. The reply must
label every candidate exactly once; a bad reply is retried once and then the pair is counted as
missing, not filled. Replies are cached in an append-only file, so a run resumes.
The sample is 100 us and 50 es test queries, stratified by query length, `seed 0`. A subset of
queries is also judged one pair per call to measure the batch effect. `psr agreement` computes
accuracy and Cohen's kappa (four classes and Exact against the rest) with a query bootstrap, and
per system the NDCG@10 under human and judge labels, Kendall tau, whether the winner is the same,
and for each system pair whether the judge gets the sign of the difference right.

## Evidence
`reports/judge.json` → `pair_level` → `all`: 3,391 pairs, 150 queries, `n_missing` 0; accuracy
0.5916 [0.5529, 0.6294]; kappa 0.4111 [0.357, 0.4615]; Exact-vs-rest kappa 0.5409 [0.4827, 0.5957].
us: accuracy 0.5563, kappa 0.3585 [0.2995, 0.413]. es: accuracy 0.6474, kappa 0.4849 [0.3928, 0.5719].
`reports/judge.json` → `system_level`: `kendall_tau` 0.8, `same_winner` true (ltr_qu). The judge
gets the sign right for nine of the ten system pairs (`same_sign`), and for all three pairs whose
human CI excludes 0. It flips dense vs hybrid: human delta -0.0017, CI [-0.0205, 0.0164]; judge
delta 0.0009 (`wrong_winner_pairs`).
The judge scores every system higher than humans do (`systems`, human / judge): bm25 0.7015 /
0.7375, dense 0.7279 / 0.7699, hybrid 0.7281 / 0.7689, ltr 0.7412 / 0.784, ltr_qu 0.7425 / 0.7903.
`reports/judge.json` → `batch_effect` (30 queries, 545 pairs, batched against one pair per call):
accuracy 0.7688 [0.7119, 0.8194], kappa 0.6677 [0.5785, 0.7392]. The labels move with the format.
`reports/judge.json` → `n_calls` 695, `input_tokens` 849,830, `output_tokens` 93,918, latency p50
5.996 s and p95 6.822 s, `cost_usd` null (prices unset).
`reports/judge.json` → `examples`: several of the 20 disagreements look like human-label errors.
For the query "1 1/4” npt", many fittings marked 1/4 inch are labelled E by humans and I by the
judge. They were read by eye and not counted, so no number is claimed.

## Limits
- 150 queries from one split. The intervals are wide; the system-level result rests on ten pairs,
  and only three of them have a human CI that excludes 0.
- Kappa is 0.3585 in us and 0.4849 in es: moderate agreement, not a replacement for human labels.
  This is one lite model on one date.
- The judge scores every system higher on NDCG@10, although per pair it often labels a human E as
  S or I; the cause was not examined. A judge-only number cannot be compared with a human-label
  number, only judge numbers with judge numbers.
- The "same winner" is `ltr_qu` over `ltr`, a pair the human labels on these 150 queries cannot
  separate (human CI [-0.0104, 0.0069]). The three pairs with a human CI that excludes zero are
  all bm25 against another system.
- The batch check shows that the format changes labels, but does not say which format is closer to
  the truth. Humans are the reference only because the dataset treats them so.
- A larger judge model was not tried, because the larger models timed out on the day.
- The 150 queries score differently from the full test split, so these NDCG@10 values are not
  the headline ranking table.
