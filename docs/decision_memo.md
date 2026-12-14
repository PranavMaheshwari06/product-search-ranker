# Decision memo: ship the learning-to-rank model instead of BM25?

For: product management. Basis: offline evaluation on a public dataset (Amazon ESCI, US and
Spanish locales). There are no users and no online test behind these numbers.

## Recommendation

Yes, as a candidate for an online test, not as a finished decision. On the official test split
the learning-to-rank model (`ltr`) ranks better than BM25 in both locales, and the gap is far
larger than the query-sampling noise (each model was trained once, so training variance is not
in the intervals). Offline NDCG does not tell us whether shoppers find or buy
more, so the next step is an online test (proposal at the end), run behind a switch that can
go back to BM25.

Adding LLM query understanding (`ltr_qu`) is a smaller, separate question. Its gain is small
and shows only in the US locale. It adds an LLM call for each new hard query (negation, number or brand). We do not recommend it yet.

## Evidence

NDCG@10 on 11,373 test queries (all locales), from `reports/metrics.json`. CI is the bootstrap
confidence interval.

| System | NDCG@10 | CI | MRR |
|---|---|---|---|
| bm25 | 0.6949 | [0.6909, 0.699] | 0.7568 |
| ltr | 0.742 | [0.7383, 0.7458] | 0.8115 |
| ltr_qu | 0.746 | [0.7423, 0.7497] | 0.8153 |

Paired differences on the same queries (`comparisons`):

| Comparison | Locale | Delta NDCG@10 | CI | p |
|---|---|---|---|---|
| ltr vs bm25 | all | +0.0471 | [0.044, 0.0502] | p ≤ 0.0001 |
| ltr vs bm25 | us | +0.0441 | [0.0408, 0.0476] | p ≤ 0.0001 |
| ltr vs bm25 | es | +0.058 | [0.0513, 0.065] | p ≤ 0.0001 |
| ltr_qu vs ltr | all | +0.004 | [0.0029, 0.0051] | p ≤ 0.0001 |
| ltr_qu vs ltr | es | +0.0012 | [-0.0009, 0.0034] | 0.263 |

Where `ltr` helps (`slices`, point estimates, not paired): it is above BM25 on every slice. The
gap looks widest on queries with a number or unit (0.7199 against 0.6582) and narrowest on
negation queries (0.599 against 0.5624). Negation stays the weakest slice for both systems.
Brand queries are the strongest. Query understanding helps negation most
(0.599 to 0.6249).

Other systems: dense retrieval alone (0.7307) beats BM25, and hybrid fusion (0.7227) trails
dense in re-ranking. `ltr` is above both. There is no saved paired test of `ltr` against
`dense`.

Speed (`reports/demo.json`): the search function behind the demo API, on a demo index of 50,000
products, took p50 106.1 ms and p95 141.7 ms on this laptop's CPU (16 cores, 8 torch threads, 500 queries). That is not a measurement of any
deployed service; Lambda numbers from the live deployment are in the README AWS section
(`reports/aws_live.json`).

## Can the LLM judge replace human labels?

Not fully. Use it to screen changes, and keep human spot checks (`reports/judge.json`, model
`gemini-3.5-flash-lite`, 150 test queries, 3,391 pairs).

- For: Kendall tau between the judge and human system orders is 0.8, and it gets the sign of 9/10
  system differences right, including 3/3 where the human difference is clearly non-zero (all
  three are bm25 against a stronger system). It names the same winner, `ltr_qu`, but humans
  cannot separate `ltr_qu` from `ltr` on these queries either.
- Against: per-pair agreement is moderate. Cohen's kappa is 0.4111 (CI [0.357, 0.4615]), and
  accuracy on US pairs is modest (0.5563, CI [0.5136, 0.5978]). It scores every system higher
  (for example bm25 0.7015 with human labels, 0.7375 with the judge; cause not examined), so its
  scores cannot be compared with human-label scores. Its labels also change with how the question is asked:
  batched against single-pair labels, kappa is 0.6677.
- The one pair it got wrong, dense vs hybrid, is a difference humans cannot separate either.
- Small differences (for example `ltr_qu` vs `ltr`) are inside the noise of 150 queries.

Suggested use: let the judge screen out candidate models that are clearly worse, send every
close call and any model that is about to ship to human raters, and re-check the judge against a
fresh human sample, and after any change of LLM model, before trusting it again.

## Risks

- Offline only. NDCG against ESCI labels is a proxy for shopper behaviour.
- Retrieval recall. In the full-index test, the candidate list of 100 holds 0.641 of Exact
  products (CI [0.6346, 0.6474]), so about a third never reach the re-ranker. (Fusion beats each
  single retriever there, but it draws on deeper lists, so that comparison favours it.) A better ranker
  cannot fix that; better retrieval would.
- Train/serve skew. The demo API computes BM25 IDF over a small corpus and ranks over 100
  retrieved candidates, unlike training, so its scores are not the evaluated `ltr`. Fix this
  before any online test.
- One LLM, one date. Query understanding and judge results come from `gemini-3.5-flash-lite` on
  2026-11-24 and may change with another model or version.
- Cost. Query understanding used 449 calls (323,918 input and 543,853 output tokens) for the
  hard queries; the judge used 695 calls. Token prices were not set, so no cost figure exists.
  Running `ltr_qu` online would add an LLM call for each new hard query; its latency and cost were not
  measured.
- Scope. US and Spanish catalogue only, re-ranking of judged candidates only.
- One training run. Each model was trained once with one seed; the intervals cover query
  sampling, not training variance.

## Next step (proposal, not run): an online A/B test

There are no results for this. It is a plan.

- Question: does `ltr` serve shoppers better than BM25, with BM25 as control.
- Primary metric: add-to-cart or purchase rate per search session (to be fixed with the shop's
  analysts before launch).
- Secondary: click-through on the first results, zero-result rate, searches per session.
- Duration: at least two full weeks, to cover weekday and weekend patterns, with the sample size
  set from the baseline rate in advance.
- Guardrails: search latency, error rate, and revenue per session. Stop the test if one of them
  gets clearly worse.
- Before launch: fix the train/serve skew, and set up the switch back to BM25.
