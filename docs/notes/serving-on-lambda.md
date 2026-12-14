# Serving on Lambda

## Problem
The study re-ranks short lists of judged candidates. A search box has no such list: the system has
to find candidates in a whole catalogue first, then rank them, and answer fast enough to use. The
demo has to do this on a small, cheap deployment (one Lambda function, no always-on server), with
a public URL that must not run up a bill, and without claiming that its scores are the evaluated
ones.

## Options considered
- Index the whole catalogue: closest to the study, but too large to
  bake into a Lambda image and to build for a demo. We built a smaller demo index.
- Measure recall on the demo index: easy, but half of its products are the test queries' own
  candidates, which would inflate recall. We measure recall on the full locale indexes.
- Fix the train and serve differences: possible by indexing more, but the demo corpus is small by
  design. The skew is documented, not fixed.

## Decision
`psr build-demo` builds an index of `50,000` products. The test candidates alone are more than
that budget, so test queries are taken in seeded order (`seed 0`) and add their candidates up to
half the budget, then seeded random products fill the rest. The embeddings are rows of the full
GPU-built indexes.
`/search` runs BM25 top 200 and dense top 200, fuses them with RRF (`k = 60`), keeps the top 100
and gives them to the LightGBM model, which returns the top k with a score. `/explain` returns
LightGBM per-feature contributions. A query with no token left after tokenization returns nothing
and is counted in `psr_zero_results_total`.
The Lambda image (`Dockerfile.lambda`) holds the locked CPU dependencies, the e5 model, the model
file and the demo index; the handler is Mangum around the FastAPI app. Terraform creates a
function URL without authorization and without CORS (the page is served from the same URL),
memory `3008` MB and a `120` s timeout. The account's concurrency quota is 10 runs (a new account),
which rejects any reservation, so the function has none and the account limit caps how fast a
public URL can spend. A kill switch caps the total: the budget's actual-spend notification (80%)
and two CloudWatch alarms on the function's run time (more than `150` s in 5 minutes, more than
`240` s in an hour) publish to SNS, and a small function sets the search function's reserved
concurrency to `0`. Budget data arrives hours late; the 5-minute alarm reacts within minutes. `terraform
apply` restores the concurrency. A budget notification fires once per month, so after a restore
in the same month only the compute alarms (5-minute, hourly) can stop the function again. The AWS budget for the project is 10 EUR a month (`10` USD in AWS Budgets).
The API loads the demo index and the e5 query model on the first request or `/health`, so a ready
`/health` means the next search pays no model load. It sends a content security policy (only its
own script and style files, only its own origin), `nosniff` and `no-referrer`, and has no
generated API docs.
Train and serve differ, and this is kept as it is: at serve time the BM25 features use the IDF of
the demo corpus, and the rank features and `n_candidates` are taken over 100 retrieved candidates,
while training saw the full-corpus IDF and the judged lists. API scores are therefore not the
evaluated `ltr` system and are not cited as such.

## Evidence
`reports/demo.json` → `demo_index`: us 37,353 products, es 12,647 products, 1,195 test queries
complete.
`reports/demo.json` → `recall@100` (full indexes, `all`, 11,372 queries): bm25 0.5586
[0.5519, 0.5653]; dense 0.5904 [0.584, 0.5968]; RRF 0.641 [0.6346, 0.6474]. By locale, RRF is 0.635
in us and 0.663 in es.
`reports/demo.json` → `comparisons`: RRF vs bm25 +0.0824 [0.0787, 0.0862]; RRF vs dense +0.0506
[0.0473, 0.054]; both p ≤ 0.0001. RRF draws on 200 per retriever and the single lists have 100, so
the comparison favours RRF. Fusion helps at retrieval, unlike at re-ranking, where hybrid scores
0.7227 and dense 0.7307 (`reports/metrics.json` → `systems`). A large share of Exact products
never reaches the re-ranker.
`reports/demo.json` → `latency_ms`: p50 106.1, p95 141.7, mean 108.1 over 500 queries, k 10, CPU,
16 cores, 8 torch threads, after one warm-up per locale.
Before the deploy, cold start was seen only under the local Lambda emulator: the first call was
slow because the model loaded on first use, later calls were fast, and `/health` now does that
load. Cold starts on AWS are in the README AWS table (`reports/aws_live.json`).

## Limits
- Lambda numbers (cold start, peak memory, latency, no read-only filesystem errors) come from one
  deploy on 2026-12-14 and are in the README AWS section; the demo latency above is this laptop.
- The page's JavaScript (search, "why" toggle, example queries) ran in headless Chromium
  (Playwright) on 2026-12-03 against the demo index, with no console or CSP errors; no other
  browser was tried.
- Deployed on AWS on 2026-12-14; how, and what it costs, is in [aws-deploy.md](aws-deploy.md).
- Recall is for the retrieval stage on the full indexes. The demo index of `50,000` products
  would give different numbers.
- A small demo corpus changes BM25 IDF and the ranks, so API results can differ from the
  evaluated `ltr` on the same query.
- The e5 model is not pinned to a hub revision, and a failed index load is retried on every request.
- The kill-switch handler's unit test uses a fake client; on AWS it tripped twice on 2026-12-14
  (see [aws-deploy.md](aws-deploy.md) for what was and was not exercised).
