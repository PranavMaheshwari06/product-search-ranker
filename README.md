# product-search-ranker

Product search ranking on Amazon's Shopping Queries dataset (ESCI), built step by step and
measured against the human relevance labels: BM25, dense retrieval, hybrid fusion, a
learning-to-rank model (LightGBM) and the same model with LLM query understanding. The second
question is whether an LLM judge can stand in for those human labels.

Everything here is an offline evaluation on a public dataset. There are no users and no online
test. Headline findings: the learning-to-rank model `ltr` beats BM25 by +0.0471 NDCG@10 on the
test split (CI [0.044, 0.0502], 11,373 queries). The judge orders the systems much like the human
labels, but its per-pair agreement is moderate (Cohen's kappa 0.4111) and it gives every system
a higher NDCG than the human labels do.

Design: [docs/SPEC.md](docs/SPEC.md). Progress and open items: [STATE.md](STATE.md). Decision
memo for a product manager: [docs/decision_memo.md](docs/decision_memo.md).

All numbers below are copied from `reports/*.json` (named under each table). CI means the
bootstrap confidence interval stored as `ci95`. NDCG@10 uses the ESCI gains E 1.0, S 0.1,
C 0.01, I 0.0, and is computed over each query's judged candidates (re-ranking), not over the
whole catalogue.

## Results

### Ranking table

Official ESCI test split, `reports/metrics.json`, no query excluded.

| System | Locale | NDCG@10 | CI | MRR | Queries |
|---|---|---|---|---|---|
| bm25 | us | 0.6997 | [0.6952, 0.704] | 0.7567 | 8,956 |
| bm25 | es | 0.6772 | [0.6677, 0.6869] | 0.7569 | 2,417 |
| bm25 | all | 0.6949 | [0.6909, 0.699] | 0.7568 | 11,373 |
| dense | us | 0.7328 | [0.7286, 0.7371] | 0.797 | 8,956 |
| dense | es | 0.7226 | [0.7135, 0.7315] | 0.8106 | 2,417 |
| dense | all | 0.7307 | [0.7269, 0.7344] | 0.7999 | 11,373 |
| hybrid | us | 0.7256 | [0.7214, 0.7298] | 0.7886 | 8,956 |
| hybrid | es | 0.7116 | [0.7025, 0.7207] | 0.7973 | 2,417 |
| hybrid | all | 0.7227 | [0.7189, 0.7265] | 0.7905 | 11,373 |
| ltr | us | 0.7438 | [0.7397, 0.748] | 0.8083 | 8,956 |
| ltr | es | 0.7353 | [0.7264, 0.7439] | 0.8232 | 2,417 |
| ltr | all | 0.742 | [0.7383, 0.7458] | 0.8115 | 11,373 |
| ltr_qu | us | 0.7486 | [0.7445, 0.7526] | 0.8128 | 8,956 |
| ltr_qu | es | 0.7364 | [0.7276, 0.7451] | 0.8245 | 2,417 |
| ltr_qu | all | 0.746 | [0.7423, 0.7497] | 0.8153 | 11,373 |

Hybrid (reciprocal rank fusion of bm25 and dense) scores below dense alone in every locale.
Fusing with BM25 did not help in re-ranking here. The fusion rule was not changed after seeing
test numbers. `ltr` can use both ranks as features, and it scores above both.

### Paired differences

Same queries for both systems, paired bootstrap CI, p-value from a paired sign-flip test.
`p ≤ 0.0001` is the smallest value that test can report. Source: `reports/metrics.json`,
`comparisons`.

| A vs B | Locale | Delta NDCG@10 | CI | p | Queries |
|---|---|---|---|---|---|
| dense vs bm25 | all | +0.0358 | [0.0325, 0.0391] | p ≤ 0.0001 | 11,373 |
| hybrid vs bm25 | all | +0.0278 | [0.0258, 0.0297] | p ≤ 0.0001 | 11,373 |
| ltr vs bm25 | all | +0.0471 | [0.044, 0.0502] | p ≤ 0.0001 | 11,373 |
| ltr vs hybrid | all | +0.0193 | [0.0172, 0.0214] | p ≤ 0.0001 | 11,373 |
| ltr_qu vs ltr | all | +0.004 | [0.0029, 0.0051] | p ≤ 0.0001 | 11,373 |
| ltr_qu vs ltr | us | +0.0047 | [0.0035, 0.006] | p ≤ 0.0001 | 8,956 |
| ltr_qu vs ltr | es | +0.0012 | [-0.0009, 0.0034] | 0.263 | 2,417 |

The query-understanding step adds a small gain in us. In es the interval includes zero, so
there is no measurable gain. No paired test of `ltr` against `dense` was saved; the per-slice
point estimates below put `ltr` above `dense` everywhere, but that is not a test.

### Hard queries and LLM usage

Hard queries are those in the negation, number_or_unit or brand_in_query slice. Test split,
`reports/qu.json`. Every hard test query got an extraction (4,797 of 4,797).

| System | Locale | NDCG@10 | CI | Queries |
|---|---|---|---|---|
| ltr | all | 0.7278 | [0.7216, 0.734] | 4,797 |
| ltr_qu | all | 0.7369 | [0.7308, 0.7429] | 4,797 |
| ltr | us | 0.7282 | [0.7211, 0.7351] | 3,606 |
| ltr_qu | us | 0.7397 | [0.7328, 0.7465] | 3,606 |
| ltr | es | 0.7265 | [0.7137, 0.7392] | 1,191 |
| ltr_qu | es | 0.7284 | [0.7157, 0.741] | 1,191 |

Paired `ltr_qu` vs `ltr` on hard queries: all +0.0091 [0.007, 0.0112], us +0.0115 [0.009, 0.014]
(both p ≤ 0.0001), es +0.0019 [-0.0017, 0.0055] (p 0.3177, no measurable gain).

LLM use for query understanding (model `gemini-3.5-flash-lite`), for all of it, not only the test
split: hard queries of val and test plus a sample of hard train queries, 20 queries per call
(`per_split` in `reports/qu.json`): 449 calls, 323,918 input tokens, 543,853 output tokens.
Queries that are not hard get no LLM call; their `qu_*` features are zero. No cost is shown because token prices were not set.

### Slices

NDCG@10 by query slice, all locales, `reports/metrics.json`, `slices`. Each query can fall in
more than one slice.

| Slice | Queries | bm25 | ltr | ltr_qu |
|---|---|---|---|---|
| len_1_2 | 2,267 | 0.6962 | 0.7505 | 0.7519 |
| len_3_5 | 7,595 | 0.6991 | 0.745 | 0.7488 |
| len_6_plus | 1,511 | 0.6717 | 0.7139 | 0.7227 |
| negation | 1,143 | 0.5624 | 0.599 | 0.6249 |
| number_or_unit | 2,493 | 0.6582 | 0.7199 | 0.7293 |
| brand_in_query | 2,194 | 0.7235 | 0.7752 | 0.7779 |

Negation is the weakest slice for bm25 (0.5624, CI [0.5476, 0.5772]) and for `ltr` (0.599, CI
[0.5844, 0.6133]). Queries that contain a brand are the strongest for both (bm25 0.7235, ltr
0.7752, CI [0.7671, 0.7831]). `ltr_qu` moves negation the most (0.599 to 0.6249). Slice CIs are
per system, not paired, so slice-level gaps are point estimates.

### LLM judge study

Can an LLM label query-product pairs like the human annotators? Model `gemini-3.5-flash-lite`,
run on 2026-11-24, 150 test queries (100 us, 50 es), 3,391 pairs, none missing. One call per
query with all its candidates. Source: `reports/judge.json`.

| Locale | Pairs | Accuracy | CI | Kappa (4 classes) | CI | Kappa E vs rest | CI |
|---|---|---|---|---|---|---|---|
| us | 2,078 | 0.5563 | [0.5136, 0.5978] | 0.3585 | [0.2995, 0.413] | 0.4678 | [0.3942, 0.5392] |
| es | 1,313 | 0.6474 | [0.577, 0.7125] | 0.4849 | [0.3928, 0.5719] | 0.6513 | [0.5708, 0.7232] |
| all | 3,391 | 0.5916 | [0.5529, 0.6294] | 0.4111 | [0.357, 0.4615] | 0.5409 | [0.4827, 0.5957] |

Accuracy on us is modest: the judge matches the human label on a little over half of the pairs.
Most disagreements are E against S and S against I (`pair_level` → `all` → `confusion`).

![Judge vs human confusion matrix, row-normalised](reports/judge_confusion.png)

System level, NDCG@10 on the 150 judged queries, with human labels and with judge labels:

| System | Human labels | Judge labels |
|---|---|---|
| bm25 | 0.7015 | 0.7375 |
| dense | 0.7279 | 0.7699 |
| hybrid | 0.7281 | 0.7689 |
| ltr | 0.7412 | 0.784 |
| ltr_qu | 0.7425 | 0.7903 |

- The judge gives every system a higher NDCG@10 than the human labels do, although per pair it
  often labels a human E as S or I. The cause was not examined; judge scores should only be
  compared with judge scores.
- Kendall tau between the two system orders is 0.8. Same winner: yes (`same_winner` is true),
  but the winner is `ltr_qu` over `ltr`, a gap the human labels on these 150 queries cannot
  separate either (human CI [-0.0104, 0.0069]).
- The judge gets the sign of the difference right for 9/10 system pairs, and for 3/3 pairs whose
  human-label CI excludes zero; those three are all bm25 against another system.
- The one wrong pair is dense vs hybrid. On these 150 queries the human delta is -0.0017
  (CI [-0.0205, 0.0164]) and the judge delta is 0.0009: the humans cannot separate them either.
- Batch check: 30 queries (545 pairs) were also judged one pair per call. Batched against
  single-pair labels, accuracy is 0.7688 (CI [0.7119, 0.8194]) and kappa 0.6677 (CI [0.5785,
  0.7392]). The judge's label depends on how the question is asked.
- CIs are wide: 150 queries is a small sample. Several of the disagreement examples in
  `reports/judge.json` look like human-label errors, but they were not counted.
- Usage: 695 calls, 849,830 input tokens, 93,918 output tokens, latency p50 5.996 s and p95
  6.822 s per call. No cost is shown (prices not set).

### Retrieval recall and latency

`reports/demo.json`, `psr build-demo`, built 2026-12-01. Recall@100 is the share of a query's
Exact products in the top 100 of full-index retrieval (all 482,105 us and 167,761 es products), over the 11,372
test queries that have an Exact product.

| Candidate list | us | es | all | CI (all) |
|---|---|---|---|---|
| bm25, top 100 | 0.5496 | 0.592 | 0.5586 | [0.5519, 0.5653] |
| dense, top 100 | 0.5908 | 0.5888 | 0.5904 | [0.584, 0.5968] |
| RRF of 200 bm25 + 200 dense, top 100 | 0.635 | 0.663 | 0.641 | [0.6346, 0.6474] |

Fusion helps at retrieval (RRF vs bm25 +0.0824, RRF vs dense +0.0506, both p ≤ 0.0001), unlike
in re-ranking. The comparison favours RRF: its top 100 draws on 200 candidates per retriever,
while each single list is cut at 100. Still, about a third of Exact products never reach the re-ranker.

Latency of the search function behind `/search` (in process, no HTTP) on the demo index (us
37,353 products, es 12,647), 500 queries, k 10, on this
laptop's CPU (`device` cpu, 16 CPU cores, 8 torch threads): p50 106.1 ms, p95 141.7 ms, mean
108.1 ms. This is not Lambda latency; for that see AWS below.

Serving caveat: the API's scores are not the evaluated `ltr` system. At serve time BM25 IDF comes
from the small demo corpus and the rank features are taken over 100 retrieved candidates, while
training saw full-corpus IDF and the judged candidate lists. The API demonstrates the serving
path, not the NDCG numbers above.

## How it works

- `bm25`: `bm25s`, one index per locale over title, brand, colour and bullet points. Simple
  tokenizer, stopwords, no stemming.
- `dense`: `intfloat/multilingual-e5-small`, cosine between query and product embeddings.
  Embeddings were computed on a GPU in fp16 (resumable job); the API encodes queries on CPU.
- `hybrid`: reciprocal rank fusion (`k = 60`) of the bm25 and dense ranks.
- `ltr`: LightGBM lambdarank trained on the train split with the ESCI gains as label gains,
  early stopping and a small grid on the validation split, test split touched only by
  `psr eval`. Features: BM25 scores on several text fields, bm25 and dense ranks, dense cosine,
  RRF score, title overlap, brand, colour and number matches, and length features. No feature is
  derived from labels (tested). Runs are tracked in MLflow.
- `ltr_qu`: `ltr` plus extra features from an LLM that reads each hard query once and returns
  terms to avoid, brand, size, colour and product type. Results are cached, so runs resume.
- Pipeline: a daily Airflow DAG runs fetch, prepare, index, train, eval (candidate), gate,
  publish. The eval gate refuses to publish a model whose NDCG@10 is worse than the published
  one by more than a margin (`PSR_GATE_MARGIN`). In Compose the DAG runs on the fixture.
- API (FastAPI): `/search` (BM25 and dense, fused, top candidates re-ranked by `ltr`),
  `/explain` (per-feature contributions for one result), `/health`, `/metrics` (Prometheus) and
  `/` (one static page with a search box and a "why" toggle). The demo API serves `ltr`, not
  `ltr_qu`.

Design notes, each with problem, options, decision, evidence and limits:
[data and split](docs/notes/data-and-split.md),
[metrics and statistics](docs/notes/metrics-and-statistics.md),
[LTR features](docs/notes/ltr-features.md), [LLM judge](docs/notes/llm-judge.md),
[pipeline and gate](docs/notes/pipeline-gate.md),
[serving on Lambda](docs/notes/serving-on-lambda.md), [AWS deploy](docs/notes/aws-deploy.md).

## Reproduce

Python 3.12 and `uv`. Steps marked (paid) call the Gemini API and cost money; put the key in
`.env` (git-ignored, never committed) as `GEMINI_API_KEY`, and set `PSR_GEMINI_MODEL`.

```bash
uv sync
uv run psr fetch && uv run psr prepare            # real data, about 1.2 GB download
uv run psr index                                  # BM25 indexes, about 7 minutes
uv run psr embed                                  # GPU, resumable
uv run psr train                                  # features, grid on val, MLflow, models/ltr.txt
uv run psr eval --systems bm25,dense,hybrid,ltr   # writes reports/metrics.json
uv run psr qu                                     # (paid) query understanding, resumable
uv run psr train --qu                             # ltr_qu
uv run psr eval --systems ltr,ltr_qu              # also writes reports/qu.json
uv run psr judge                                  # (paid) LLM judge on 150 queries, resumable
uv run psr agreement                              # judge.json and the confusion plot
uv run psr build-demo                             # demo index and reports/demo.json
uv run psr serve                                  # http://127.0.0.1:8000
```

Long jobs (embed, qu, judge) are resumable: run them again after an interruption.

Fixture mode, no download and no network, uses the 200-query sample in `tests/fixtures/` and
the `replay` LLM provider:

```bash
uv run psr --fixtures prepare
uv run pytest -q
```

Docker Compose (Airflow, MLflow, API; the DAG runs on the fixture). On 2026-12-03 `up` ran from a
fresh state (no fixture outputs, e5 downloaded inside the container) and the scheduler's
`psr_daily` run finished with every task green:

```bash
AIRFLOW_UID=$(id -u) docker compose -f deploy/compose.yaml up
```

![psr_daily run in the Airflow UI, all seven tasks green](docs/img/l2_airflow_run.png)

The API image is `deploy/docker/Dockerfile.api` (`docker compose -f deploy/compose.yaml build
api`); it answers on http://127.0.0.1:8000. Tests and lint: `uv run ruff check .`,
`uv run ruff format --check .`, `uv run pytest -q`.

## AWS

Deployed on 2026-12-14 with `deploy/terraform/aws/` (region `eu-central-1`) and checked by
`deploy/verify_aws.py`; every value below is in `reports/aws_live.json`. Live URL:
<https://o6zgskfha3ahx25innvbnlgiiq0lsfck.lambda-url.eu-central-1.on.aws/>. How each step was run,
what failed and what it costs: [AWS deploy note](docs/notes/aws-deploy.md).

What runs: a Lambda function `psr` from the container image (model and demo index baked in,
3,008 MB, timeout 120 s), a public function URL without CORS, an S3 bucket (versioned, public
access blocked) and an ECR repository, an AWS Budgets limit of 10 USD a month, and a kill switch.
The account's applied concurrency quota is 10 runs; Lambda keeps part of the quota unreserved, so
no reservation was set (none was attempted) and the account limit is the cap.

Measured on the live URL:

| Check | Result |
|---|---|
| `/`, `/health`, three `/search` queries (one Spanish) | 200; `/docs` 404 |
| Headers | CSP, nosniff, HSTS, no-referrer; no CORS header |
| Warm `/search`, 10 sequential calls from the operator's laptop (network included) | median 122 ms, min 106 ms, max 130 ms (rounded) |
| Function time per request (REPORT lines, 18 calls) | median 7.095 ms, max 456.75 ms |
| Peak memory | 1,879 MB of 3,008 MB |
| Cold start, same image, second cold start | Init 1434.85 ms, first `/health` Duration 17131.72 ms |
| Cold start, first call on a freshly pushed image | 502 after a 60 s timeout, then 200 after 51495.0 ms |

The first load on a freshly pushed image was about three times slower than the next cold start;
this is one observation, and the cause (Lambda reading a new image's files lazily) is not proven.
It is why the timeout is 120 s.

Kill switch: an alarm on the function's run time publishes to SNS, and a small Lambda sets the
function's reserved concurrency to `0`, after which the URL answers 429. Two alarms trigger it:
more than 150 s of run time in 5 minutes (a flood) or more than 240 s in an hour (slow overuse).
The budget's actual spend passing 80% does the same, but budget data arrives hours late. Tested
twice: the 5-minute alarm on real metrics, when our own two cold-start calls (114845.6 ms of Duration in
one 5-minute window, init time included) passed the threshold of 60 s then in force; and the hourly alarm forced with
`set-alarm-state`. Both times concurrency went to `0` and the URL answered 429; the function came
back through the retune apply and through `terraform apply`. Not exercised: the current
thresholds on real metrics, the budget path, and the errors and throttles alarms. Budget alert
delivery is not measured: AWS has no test alert.

The DAG's `publish` writes to S3 (checked with the fixture model under a test prefix: 3 files, 2
versions each), but the function does not read from it, so a newly published model reaches the
API only through a new image.

Stop, restore, tear down:

```bash
aws lambda put-function-concurrency --function-name psr --reserved-concurrent-executions 0  # stop
aws cloudwatch describe-alarms --alarm-name-prefix psr-  # all OK before a restore, or a trip stays silent
terraform -chdir=deploy/terraform/aws apply              # restore (shows a plan first)
# tear down: empty the S3 bucket (all versions) and the ECR repository, then
terraform -chdir=deploy/terraform/aws destroy
```

The bill is in the AWS Billing console (monthly); the budget is `psr-monthly`, the alarms are
`psr-compute-per-5min`, `psr-compute-per-hour`, `psr-kill-switch-errors` and
`psr-kill-switch-throttles`, and alerts go to the address set in `terraform.tfvars`.

## Limitations

- Offline evaluation only: no real users and no online test. The proposal for one is in the
  decision memo and has not been run.
- US and Spanish catalogue only; Japanese is left out because BM25 would need a Japanese
  tokenizer. Not a German shop, and not a measure of any other catalogue.
- Scores are for re-ranking the judged candidates of each query, not search over the whole
  catalogue.
- The retrieval stage misses a large share of Exact products (recall above), so a re-ranker
  cannot fix those.
- The judge study covers 150 queries; its CIs are reported and are wide. Judge accuracy on us
  is modest, and the judge scores every system higher than the human labels do.
- LLM results depend on one model (`gemini-3.5-flash-lite`) on one date (2026-11-24).
- Hybrid trails dense in re-ranking; query understanding shows no measurable gain in es.
- Train/serve skew in the demo API (above): API scores are not the evaluated `ltr`.
- Latency in the recall section is this laptop's CPU; Lambda latency (AWS section) is from one
  run, one client location and one day, sequential calls only. No load test was run.
- Not yet run: `terraform destroy`, a budget alert crossing its threshold, the `ollama` LLM
  provider, and a CI smoke step for `judge` (it needs recorded replay fixtures). The list is kept
  in [STATE.md](STATE.md) under UNVERIFIED.

## Data, licence and citation

Amazon Shopping Queries Dataset (ESCI), Apache-2.0, https://github.com/amazon-science/esci-data.
Only the US and Spanish locales of the reduced (`small_version`) set are used. The dataset is
downloaded by `psr fetch` and not redistributed here; only a small sample is committed as a test
fixture. Splits, counts and known issues: [docs/data_card.md](docs/data_card.md).

> Reddy et al., "Shopping Queries Dataset: A Large-Scale ESCI Benchmark for Improving Product
> Search", arXiv:2206.06588, 2022.

## Layout

Code in `src/product_search_ranker/`, tests in `tests/`, reports in `reports/` (committed),
DAG in `dags/`, deployment in `deploy/`. Large and generated folders (`data/`, `indexes/`,
`models/`, `mlruns/`, `logs/`) are git-ignored. Design: [docs/SPEC.md](docs/SPEC.md). Progress:
[STATE.md](STATE.md).
