# Build state

Read this first in every session. Update it before every commit.

Current stage: **L** (local WSL2 machine; the cloud session ended, so chunk 3 onward runs here)
Next: **chunk R** (`tasks/chunks/R.md`; index of all chunk plans: `tasks/chunks/README.md`),
all phases done; **R STOP open**: the user reads `tasks/review_explained.md` and answers `tasks/r_stop_decisions.md` (AWS steps A-D are there too); `tasks/chunks/F.md` is rewritten from the answers (findings `tasks/review.md`). Order after it: chunk F (engineering fixes, written at the R STOP from R's findings; it
ends by re-running R2 for the before/after), then the M STOP (`ltr` or `ltr_open`, numbers under
"Chunk M results"), then L3c (`tasks/chunks/L3c.md`, "Design rules", R2 and T-F1 findings as
input), then L4.
L3b done 2026-12-14: redesigned page live (same function URL), `reports/aws_live_l3b.json`.
L3 done 2026-12-14: measured values in `reports/aws_live.json`; AWS learning note
`docs/notes/aws-deploy.md`. Terraform state is local, backed up in `~/psr-tfstate-backup/`.
Stage C is complete (P7, P8 done 2026-12-01)

## Chunks (one cloud session per chunk; `/build` does the first unfinished one, then stops)
Sonnet: well-specified, self-contained work. Opus: work that has to hold many earlier modules
in mind at once. Pick the newest model of that tier.

| Chunk | Phases | Model | Done when |
|---|---|---|---|
| 1 | P0 | Sonnet | scaffold, CI, real data fetched and prepared, counts match SPEC 4.2, fixture committed |
| 2 | P1 | Opus | metrics + stats tested by hand examples; BM25 row in `reports/metrics.json` (real test split) |
| 3 | P2, P3 | Opus | dense, hybrid, ltr rows with CIs; leakage test; MLflow runs |
| 4 | P4, P5 | Opus | real Gemini judge run, `reports/judge.json`, query-understanding slice table. **STOP** after: user reads `reports/judge.json` |
| 5 | P6 | Sonnet | Docker image builds; Airflow DAG test passes in Compose; `terraform validate` ok |
| 6 | P7, P8 | Sonnet | API + UI in Docker; README, design notes, decision memo from reports; UNVERIFIED complete |

Between chunks: new session, `/check`, then `/build`.

## Stage C
- [x] P0 Scaffold + data (repaired 2026-11-03: the `data/` ignore line had kept the
  `src/product_search_ranker/data/` package out of git; now `/data/`, package committed)
- [x] P1 Metrics, statistics, BM25, eval runner
- [x] P2 Dense retrieval + hybrid (RRF) (2026-11-17: embeddings built for us and es, dense and hybrid rows in `reports/metrics.json`)
- [x] P3 Learning-to-rank + MLflow (2026-11-17: grid on val, `ltr` row and comparisons in `reports/metrics.json`)
- [x] P4 LLM client + query understanding (2026-11-24: real `psr qu` on 8,954 hard queries,
  `ltr_qu` row in `reports/metrics.json`, `reports/qu.json`)
- [x] P5 LLM judge vs human labels (2026-11-24: 150 test queries, 3,391 pairs, `reports/judge.json`;
  STOP closed 2026-11-24: user read it)
- [x] P6 Airflow DAG, Docker, Compose, Terraform (AWS) (2026-11-25: image builds; `airflow dags
  test psr_daily 2026-01-01` in Compose succeeded twice on the fixture, 134 s and 112 s wall time
  including container start: run 1 gate "first run", run 2 gate against run 1's published
  metrics; import errors empty; terraform fmt/validate and actionlint ok; logs in `logs/p6_*`)
- [x] P7 API, UI, Lambda adapter, metrics endpoint (2026-12-01: `psr build-demo` 50,000 products;
  `reports/demo.json` recall@100 on the full indexes + CPU latency; API image answers
  `/search?q=usb+cable`; Lambda image answers a function-URL event through the local emulator)
- [x] P8 README, design notes, decision memo, UNVERIFIED complete (2026-12-01: README, six
  `docs/notes/*.md`, `docs/decision_memo.md`; `tests/test_docs.py` checks every doc number
  against `reports/*.json`; data card unchanged, it is rendered by `psr prepare`)

## Hardening H (before L3; from the 2026-12-02 repo review; done before L2 started)
- [x] H1 Kill switch: budget (actual > 80%) and an hourly alarm on the search function's run time
  (`max_compute_seconds_per_hour`, default 60) publish to SNS; a small Lambda
  (`deploy/terraform/aws/kill_switch.py`) sets its reserved concurrency to 0. `terraform apply`
  re-enables.
- [x] H2 mlflow 3.17.2 -> 3.18.0 (CVE-2026-53995); `pip-audit` of the cpu group: no known
  vulnerabilities
- [x] H3 `/health` loads the index and the e5 query model; any failed load answers 503 for 60 s
  without retrying (no compute burnt per anonymous request), traceback logged
- [x] H4 Demo page says it is a 50,000-product sample and that scores are not the evaluated
  system; five example queries whose top 3 served results are all human-labelled Exact
- [x] H5 CSP (own script and style files only, inline code moved to `static/app.js`,
  `static/app.css`), nosniff, no-referrer, HSTS
- [x] H6 `/docs`, `/redoc`, `/openapi.json` off
- [x] H7 HEAD answers on `/` and `/health`
- [x] H8 Function URL without CORS (the page is same-origin)
- [x] H9 CI: `psr --fixtures prepare`, `train`, `eval --systems bm25,ltr`, e5 cached
- Reviewed, not changed: duplicate listings (same title, other ASIN) are catalogue data, deduping
  by title would hide real variants; Lambda never reads S3 and the DAG has no `build-demo` (a new
  model needs a new image; documented); base images pinned by tag; Lambda memory is set in L3
  from the measured peak; an unhandled 500 has no CSP (plain-text body).

## Stage L (VS Code, personal laptop)
- [x] L0 Clone, `uv sync`, gates green, work through UNVERIFIED (2026-11-04: torch and
  sentence-transformers added, BM25 indexes rebuilt, bm25 test row reproduced)
- [x] L1 Only if the cloud Gemini key failed: real judge + query-understanding runs (user reviews)
  (2026-11-24, done as chunk 4 on this machine)
- [x] L2 `docker compose up`, one full DAG run, screenshot of the run history (2026-12-03: fresh
  state, every fixture output moved aside and no `data/hf_cache`; `up -d airflow mlflow`; the
  scheduler's `scheduled__2026-12-03` run took 4 min 9 s, all 7 tasks success, gate "first run";
  MLflow server answered `/health` 200 and listed the `ltr` runs; import errors none; screenshot
  `docs/img/l2_airflow_run.png`; page checked in headless Chromium, see Decision log)
- [x] L3 AWS: **STOP**, user sets the budget; `terraform apply`, publish, live URL, kill switch,
  `reports/aws_live.json`, AWS learning note `docs/notes/aws-deploy.md` (2026-12-14: two-stage
  apply, 25 resources; verify script 18/18 REPORT lines matched, no errors; kill switch tripped
  twice (5-minute alarm on real metrics at its then 60 s threshold; hourly alarm forced), 429 both
  times, restored; publish to S3 checked on a
  test prefix; final `terraform plan` no changes)
- [x] L3b UI redesign: the demo page from the design artifact, rebuilt image, new digest applied,
  headers re-verified, screenshots (2026-12-14: `/search` returns keyword and meaning ranks and
  the query's cloud position, `/cloud` serves 900 PCA points, public `/metrics` off
  (`PSR_METRICS=1` in Compose only); `verify_aws.py` passed, `reports/aws_live_l3b.json`;
  `terraform plan` no changes after apply; screenshots `docs/img/l3b_*.png`). The video is not
  recorded: it moves to L3c T9 (see Decision log).
- [ ] M Ranker trained on serving candidates (`ltr_open`, `ltr` unchanged); both evaluation
  settings reported. **STOP** after M3: user decides which model the demo serves.
  - [x] M1 open feature tables, served rows only (2026-12-14: `psr features --open`; train
    23,843 queries / 2,384,300 rows, val 2,674 / 267,400, test 11,373 / 1,137,300; 100 rows per
    query; test candidates equal `DemoIndex` candidates on the fixture; gate 146 passed)
  - [x] M2 `psr train --open` (2026-12-14: same 8-config grid on open val; chosen num_leaves 31,
    learning_rate 0.1, min_data_in_leaf 50, val NDCG@10 0.5108 on the open val table, unjudged
    as I, so not comparable with ltr's val score; `models/ltr_open.txt`,
    `reports/ltr_open_importance.png`, MLflow experiment `ltr_open`)
  - [x] M3 `psr eval --systems ltr,ltr_open`, `psr judge --open` (137 sampled test queries,
    929 pairs, 0 missing), `psr eval-open` -> `reports/metrics.json` `open_retrieval`. Results
    under "Results so far". Existing systems' numbers unchanged.
  - [ ] **STOP (open):** user reads (a) and (b) and decides which model the demo serves. Waits for
    the R STOP (user decision 2026-12-16).
- [ ] R Whole-pipeline review before the UI work (plan: `tasks/chunks/R.md`). Measure and
  review only; fixes become chunk F. **STOP** at the end with `tasks/review.md`.
  - [x] Phase 1 (main): R1 fair comparison with the published baseline; R2 visitor-eye audit of
    about 40 queries (bm25 / `ltr` / `ltr_open`, Gemini labels, cause per bad result); R3
    train/serve skew and full-catalogue serving cost. Checkpoint A: gates, commit, push.
  - [x] Phase 2 (Sonnet reviewers, read-only, waves of 3): T-ML, T-RAG, T-SEC1; T-SEC2 (history
    secrets/PII, pip-audit), T-API, T-QA; T-REL, T-DOC, T-SIMP. 93 findings in `tasks/review.md`
    (1 blocker DOC-1, 34 major, 58 minor); blockers and majors checked against the code.
  - [x] Phase 3 (main): T-OPS1 live API probe and local concurrency, T-OPS2 cold start, T-OPS3
    drift/cost/runbook, T-F1 frontend audit (findings only, to the L3c UI plan), T-CI.
    Checkpoint B. Done except the AWS-login parts: T-OPS2 CloudWatch Init/Duration and all of
    T-OPS3 (`terraform plan`, Cost Explorer, alarms, runbook) wait for `aws sso login --profile
    psr` by the user (UNVERIFIED).
  - [ ] **STOP (R, open):** user picks fixes (draft `tasks/chunks/F.md`), model work, the M
    answer, then L3c; also the account-id masking (SEC-5) and repo visibility (public now).
- [ ] L3c Page explains itself: before/after results, top-1 Exact share, plain wording, chip rule,
  page rewritten to the "Design rules" (plan: `tasks/chunks/L3c.md`; A1 done).
  **STOP** after Checkpoint C and after T8's plan.
- [ ] L4 Final README numbers; user reviews the repo before it goes public

## Results so far
Filled from `reports/metrics.json` after each run (system, locale, NDCG@10, 95% CI).
Test split, 2026-11-03. No query was excluded (`n_excluded` = 0 everywhere).

| System | Locale | NDCG@10 | 95% CI | MRR | Queries |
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

Paired differences vs bm25 (all locales): dense +0.0358 [0.0325, 0.0391], hybrid +0.0278
[0.0258, 0.0297]. Hybrid (RRF, k = 60) is below dense alone on every locale, so fusing with
bm25 did not help here; it is reported as measured. Dense also leads bm25 on every slice
(negation 0.586 vs 0.5624, number_or_unit 0.6992 vs 0.6582).
Possible reasons hybrid trails dense, not measured: bm25 gives equal scores to candidates that
share no query term, and RRF ranks such ties by `product_id`; the embeddings are fp16, so
near-equal cosines can swap order. The RRF rule stays as SPEC 5.3 defines it (no change after
seeing test numbers); `ltr` (P3) gets both ranks as features and can learn around either.

ltr (LightGBM lambdarank, 20 features, SPEC 5.4), test split, 2026-11-17:

| System | Locale | NDCG@10 | 95% CI | MRR | Queries |
|---|---|---|---|---|---|
| ltr | us | 0.7438 | [0.7397, 0.748] | 0.8083 | 8,956 |
| ltr | es | 0.7353 | [0.7264, 0.7439] | 0.8232 | 2,417 |
| ltr | all | 0.742 | [0.7383, 0.7458] | 0.8115 | 11,373 |

Paired differences (all locales): ltr vs bm25 +0.0471 [0.044, 0.0502]; ltr vs hybrid +0.0193
[0.0172, 0.0214]. ltr is above dense on every slice in `reports/metrics.json` (negation 0.599 vs
0.586, number_or_unit 0.7199 vs 0.6992, brand_in_query 0.7752 vs 0.762); there is no saved
paired test for ltr vs dense. The 8 grid configs scored 0.7377 to 0.7391 on val, so the config
choice barely matters; the best (`num_leaves` 63, `learning_rate` 0.1, `min_data_in_leaf` 200,
70 rounds) scored 0.7391. Most important features by gain: `dense_rank`, `dense_cos`,
`rrf_score`, `query_tokens_in_title`, `title_len`, `n_candidates` (`reports/ltr_importance.png`).
Timing: feature build for train + val took under 2 minutes, the grid about 4 minutes.

ltr_qu (ltr's config plus 6 `qu_*` features from `gemini-3.5-flash-lite`, SPEC 5.5), test split,
2026-11-24, from `reports/qu.json` (hard queries = negation, number_or_unit or brand_in_query):

| Comparison | Locale | Delta NDCG@10 | 95% CI | p | Queries |
|---|---|---|---|---|---|
| ltr_qu vs ltr, hard | us | +0.0115 | [0.009, 0.014] | 0.0001 | 3,606 |
| ltr_qu vs ltr, hard | es | +0.0019 | [-0.0017, 0.0055] | 0.3177 | 1,191 |
| ltr_qu vs ltr, hard | all | +0.0091 | [0.007, 0.0112] | 0.0001 | 4,797 |

On the hard queries ltr scores 0.7278 [0.7216, 0.734] and ltr_qu 0.7369 [0.7308, 0.7429]. The gain
is in us; es shows no measurable change. Every hard test query got an extraction (4,797 of
4,797, none empty). LLM use: 449 calls, 323,918 input and 543,853 output tokens; no cost shown
(prices unset). On all test queries (`reports/metrics.json`): ltr_qu 0.746 [0.7423, 0.7497],
MRR 0.8153; vs ltr +0.004 [0.0029, 0.0051]. Biggest slice change: negation 0.599 -> 0.6249.
The `qu_*` features rank low by gain (`reports/ltr_qu_importance.png`); the dense and RRF
features still lead. Re-scoring ltr in the same call reproduced `ltr.parquet` byte for byte.

LLM judge vs human labels (`gemini-3.5-flash-lite`, 150 test queries: 100 us, 50 es; 3,391
pairs, 0 missing), 2026-11-24, from `reports/judge.json`:

| Locale | Pairs | Accuracy | 95% CI | Kappa (4-class) | 95% CI | Kappa E vs rest | 95% CI |
|---|---|---|---|---|---|---|---|
| us | 2,078 | 0.5563 | [0.5136, 0.5978] | 0.3585 | [0.2995, 0.413] | 0.4678 | [0.3942, 0.5392] |
| es | 1,313 | 0.6474 | [0.577, 0.7125] | 0.4849 | [0.3928, 0.5719] | 0.6513 | [0.5708, 0.7232] |
| all | 3,391 | 0.5916 | [0.5529, 0.6294] | 0.4111 | [0.357, 0.4615] | 0.5409 | [0.4827, 0.5957] |

System level on the 150 judged queries (NDCG@10, human labels / judge labels): bm25 0.7015 /
0.7375, dense 0.7279 / 0.7699, hybrid 0.7281 / 0.7689, ltr 0.7412 / 0.784, ltr_qu 0.7425 /
0.7903. Kendall tau 0.8, same winner (ltr_qu). The judge gets the sign of 9 of 10 system pairs
right, and 3 of 3 of the pairs whose human-label CI excludes 0; the one it flips is dense vs
hybrid (human delta -0.0017, CI [-0.0205, 0.0164]). The judge scores every system higher than
the human labels do. Batch effect (30 queries, 545 pairs, batched vs one pair per call):
accuracy 0.7688 [0.7119, 0.8194], kappa 0.6677 [0.5785, 0.7392]. Usage: 695 calls, 849,830
input and 93,918 output tokens, latency p50 5.996 s, p95 6.822 s; no cost (prices unset).
Several of the 20 disagreement examples look like human-label errors (e.g. "1 1/4” npt": 1/4"
fittings labelled E by humans, I by the judge); not counted, so not claimed as a number.

AWS Lambda (`reports/aws_live.json`, 2026-12-14, eu-central-1, 3008 MB, timeout 120 s, no
reserved concurrency under the account quota of 10): warm `/search` from the operator's laptop
median 122 ms (106-130, 10 sequential calls, network included); function Duration median 7.095 ms,
max 456.75 ms over 18 REPORT lines; peak memory 1,879 MB; 0 read-only filesystem errors. Cold
start on a cached image: Init 1434.85 ms, first `/health` 17131.72 ms; on the freshly pushed
image the first call hit the then 60 s timeout (502) and the next took 51495.0 ms.

Retrieval stage and serving (`reports/demo.json`, `psr build-demo`, 2026-12-01, git sha 3e1d5f2):
recall@100 of each candidate list on the full locale indexes (about 650k products), all 11,372
test queries with an Exact product (1 us query has none):

| Candidate list | us | es | all | 95% CI (all) |
|---|---|---|---|---|
| bm25 top 100 | 0.5496 | 0.592 | 0.5586 | [0.5519, 0.5653] |
| dense top 100 | 0.5908 | 0.5888 | 0.5904 | [0.584, 0.5968] |
| RRF of bm25 200 + dense 200, top 100 | 0.635 | 0.663 | 0.641 | [0.6346, 0.6474] |

RRF vs bm25 +0.0824 [0.0787, 0.0862], RRF vs dense +0.0506 [0.0473, 0.054]. Fusion helps at
retrieval, unlike re-ranking (hybrid < dense there); its top 100 draws on 200 per retriever. About
a third of Exact products never reach the re-ranker. Demo index 50,000 products (us 37,353,
es 12,647), 1,195 test queries complete. `/search` latency on it, laptop CPU (16 cores, 8 torch
threads), 500 queries: p50 106.1 ms, p95 141.7 ms, mean 108.1 ms. A first run without a per-locale
warm-up gave p95 490.5 ms (first es query timed cold); not kept.

bm25 by slice (all locales): negation 0.5624 [0.5476, 0.5772] (1,143 queries) is the weakest;
number_or_unit 0.6582, len_6_plus 0.6717, brand_in_query 0.7235. Full table in
`reports/metrics.json` → `slices`.

Local rebuild, 2026-11-04 (WSL2, 16 threads, 11 GB): `psr index` built the 10 indexes (399 s of
build time in the log); `psr eval --systems bm25 --split test` gave the same NDCG@10, CIs and
`n_queries` as the table above, and `reports/runs/test/bm25.parquet` is byte-identical. Only the
`updated` and `git_sha` fields of `reports/metrics.json` changed, so that file was not committed.
Pre-flight for P2 (throwaway script, not a report): multilingual-e5-small on CPU, 2,000 random
products, 31.1 passages/s with 8 torch threads, which projects to 5.80 h for 649,866 products.
`/build` decides whether to embed a subset (SPEC 5.2).
GPU re-time (RTX 4050 Laptop, 6.00 GiB, fp16, 2,000 passages, max_seq_length 256), passages/s and
peak `max_memory_allocated`: bs 64 955.5, 0.37 GiB; bs 128 1132.0, 0.51 GiB; bs 256 1110.2,
0.80 GiB; bs 512 976.3, 1.29 GiB (no OOM). Projected for 649,866 products at bs 512: 0.18 h.

Rebuild on a fresh VM: `uv run psr index` (10 BM25 indexes, about 7 min) then
`uv run psr eval --systems bm25` (a few minutes; logs in `logs/bm25.log`).

Data (from `reports/data_stats.json`, `psr prepare` on real data, 2026-11-03):

| Locale | Queries | Judgements |
|---|---|---|
| us | 29,844 | 601,354 |
| es | 8,049 | 218,774 |

Both match SPEC 4.2 exactly. Per-split counts are in `docs/data_card.md`.

Chunk M results (2026-12-14, `reports/metrics.json`, test split, 95% bootstrap CIs):

(a) Official NDCG@10 on judged candidates, 11,373 queries: `ltr` 0.742 [0.7383, 0.7458],
`ltr_open` 0.7373 [0.7335, 0.741]; `ltr_open - ltr` -0.0047 [-0.0064, -0.003] (us -0.0041,
es -0.007). A small drop whose CI excludes 0; `ltr_open` is scored here outside the ~100-row
candidate sets it learned on (Decision log).

(b) Open retrieval, top 5 of the 100 candidates the demo would serve, human labels only, mean
share of slots per query:

| System | Exact | Sub/Comp | Irrelevant | Unjudged | Top-1 Exact | Top-1 unjudged |
|---|---|---|---|---|---|---|
| bm25 | 0.2683 | 0.1243 | 0.0312 | 0.5762 | 0.3634 | 0.4722 |
| ltr | 0.3103 | 0.1041 | 0.0264 | 0.5591 | 0.4288 | 0.4454 |
| ltr_open | 0.347 | 0.129 | 0.035 | 0.489 | 0.4668 | 0.3827 |

`ltr_open - ltr`: Exact +0.0366 [0.0339, 0.0393], Top-1 Exact +0.038 [0.0316, 0.0445],
Unjudged -0.07 [-0.0735, -0.0665], judged Irrelevant +0.0085 [0.0073, 0.0097]. Part of the
Exact gain is fewer unjudged slots (the model learned to prefer products like judged ones).

LLM check, 137 sampled test queries, unjudged top-5 slots labelled by the Gemini judge (a
direction check: 59% pair agreement with humans, kappa 0.41, lenient on I): Exact `bm25` 0.381,
`ltr` 0.4321, `ltr_open` 0.5182; Irrelevant 0.2905, 0.2964, 0.1912. `ltr_open - ltr`: Exact
+0.0861 [0.0569, 0.1182], Irrelevant -0.1051 [-0.1431, -0.0701], Top-1 Exact +0.0365
[-0.0292, 0.1022] (CI includes 0).

Against the plan's rule ("switch only if (b) improves and (a) does not drop beyond its CI"):
(b) improves on both label sources; (a) drops by 0.0047 with a CI below 0, so the rule as
written says keep `ltr`. The user decides at the STOP.

### Chunk R results (`reports/review.json`, write-up in `tasks/review.md`)
R1, test split, us + es, 11,373 queries (`benchmark`): `ltr` NDCG@10 paper gains 0.742; whole
judged list, paper gains 0.8511 [0.8484, 0.8538]; whole list, esci-data script gains (S 0.01,
C 0.1) 0.8339 [0.8308, 0.837]. Random order gets 0.5665 / 0.7445 / 0.7129. Published: README
0.83 (us + es + jp, script convention, fine-tuned cross-encoders), KDD Cup 2022 baseline 0.8503
(`published`). Most of the 0.742 vs 0.83 gap is the convention; jp and the paper's Table 4 keep
it from being an exact match. Dense re-scored on CPU differs from the GPU-encoded saved run on
121 queries (mean 1.6e-05).

R2, 40 new visitor queries on the demo index, Gemini judge, top 5 (`audit`): Exact `bm25`
0.455, `ltr` 0.49, `ltr_open` 0.53; Irrelevant 0.205, 0.25, 0.165; top-1 Exact 0.5, 0.575,
0.725. Hard queries (negation, units) Exact 0.175-0.25; "dog food no chicken" all I everywhere.

R3 (`skew`, `cost`): demo vs full-index BM25 features median Spearman 0.9993-1.0, `ltr` keeps
0.9702 of its top 5; setting (b) on the demo flatters (`ltr` Exact 0.4624 demo vs 0.3059 full
index, same 1,195 queries); `ltr_open - ltr` Exact on the demo +0.03 [0.0214, 0.0387]. Full
catalogue: image estimate 5,576.1 MB (current 4,001.1), load 10.87 s and about 2,966 MB RSS
locally, retrieval p95 65.5 ms (demo 24.3).

## Decision log
One line each: date, decision, reason.

- 2026-11-03: Gains kept as E 1.0, S 0.1, C 0.01, I 0.0. Source: the ESCI paper (arXiv:2206.06588,
  Task 1): "we set gain values of 1.0, 0.1, 0.01, and 0.0" for E, S, C, I. Note: the esci-data
  repo script `ranking/prepare_trec_eval_files.py` maps S->2, C->3 and runs trec_eval with
  `ndcg.1=0,2=0.01,3=0.1,4=1`, i.e. S 0.01 and C 0.1, the reverse of the paper. We follow the paper.
- 2026-11-03: MRR is averaged over the same queries as NDCG (IDCG = 0 queries excluded from both),
  so `n_queries` describes both numbers.
- 2026-11-03: `psr eval` saves per-query results to `reports/runs/<split>/<system>.parquet`
  (small, committed) and recomputes `comparisons` and `slices` from every saved run, so P2/P3 can
  compare with bm25 without re-running it. Pairs are listed in `config.COMPARISONS`.
- 2026-11-03: `--fixtures` eval writes to `data/fixtures_reports/`, never to `reports/`; a split
  other than test writes `metrics_<split>.json`.
- 2026-11-03: `psr index` builds all five BM25 field indexes (all, title, bullets, brand, desc) now,
  since P3 features need them; `psr eval` builds `all` on demand if missing.
- 2026-11-03: `text.normalize` skips accent stripping for pure-ASCII strings (same output, much
  faster on ~650k product texts).

- 2026-11-03: `.gitignore` entries for `data/`, `indexes/`, `models/`, `mlruns/`, `logs/` are
  anchored with a leading `/`. The unanchored `data/` also matched the `data` source package, so
  `git add -A` silently skipped it. After a commit that adds a package, run `git ls-files src`.
- 2026-11-02 (resolved 2026-11-04): `torch` and `sentence-transformers` were not in `pyproject.toml`
  because the cloud session's network policy blocked `download-r2.pytorch.org`, where the PyTorch
  CPU index serves its wheels. On the local machine both hosts are reachable and `uv` resolves
  them, so the CPU index entry stays.
- 2026-11-04: torch + sentence-transformers added (CPU index); chunk 3 onward runs locally because
  the cloud session ended. Locked: torch 2.15.0+cpu, sentence-transformers 6.2.0, Linux only (no
  macOS marker needed). SPEC section 7 already lists both.
- 2026-11-04: torch from PyPI (CUDA build, 2.15.0+cu132) instead of the CPU index, so embeddings
  run on the local GPU; CI still runs on CPU. The wheel's CUDA 13.2 is newer than the 13.1 the
  driver (591.66) reports; fp16 kernels ran fine (same major version), so no `cuXXX` index.
- 2026-11-16: All 20 GitHub Actions runs failed in 0 s with "workflow file issue", not a torch
  problem: `hashFiles` is not allowed in a job-level `if`, so GitHub rejected `ci.yml` and started
  no runner. The terraform job is removed (it returns in P6, once `deploy/terraform/aws` exists).
  Check workflow files with `uvx --from actionlint-py actionlint .github/workflows/ci.yml`.
- 2026-11-16: torch comes from two dependency groups, `gpu` (default, local; CUDA build from the
  pytorch.org `cu132` index) and `cpu` (CI, Docker, Lambda; `cpu` index). Both lock torch 2.15.0,
  so results do not depend on the variant. `cu130` (the driver's 13.1 match) only has torch up to
  2.14.1 and `cu131` does not exist, so `cu132` stays; it ran fp16 correctly on the 13.1 driver.
  If a CUDA kernel ever fails, switch the `gpu` index to `cu130` and the floor to 2.14. Local:
  `uv sync`. CI: `uv sync --frozen --no-group gpu --group cpu` plus `UV_NO_SYNC=1` (else
  `uv run` re-syncs to the GPU group). Lock restricted to Linux (`tool.uv.environments`).
- 2026-11-16: AWS budget for L3 is at most 5 EUR in total. Design for it: Lambda and S3, no NAT
  gateway, RDS or ECS, and an AWS Budgets alert before any `terraform apply`. Still a STOP at L3.
- 2026-11-04: Dense embeddings (P2) are computed on the GPU in fp16 with batch size 512 (peak
  1.29 GB of 6.00 GB). This deviates from SPEC 5.2 ("on CPU"). The 2.5 h subset rule is applied to
  the measured GPU throughput: 0.18 h for all 649,866 products, so no subset. Serving (P7) still
  encodes queries on CPU.
- 2026-11-04: LightGBM stays on CPU (the PyPI wheel has no GPU build; data is small).
- 2026-11-04: `.claude/settings.json` (was `.claude/commands/settings.json`, where Claude Code does
  not read it as settings). Allow and deny rules unchanged; the deny list still blocks
  `terraform apply`/`destroy`, force pushes and reading `.env`.
- 2026-11-02: `shopping_queries_dataset_sources.csv` is fetched from `raw.githubusercontent.com`:
  the LFS media host answers 404 for it (it is a plain file, not LFS). The two parquet files come
  from the media host as SPEC 4.1 says; `data/MANIFEST.json` records the source of each.
- 2026-11-02: Validation split uses `((query_id * 2654435761) % 4294967296) // 65536 % 10 = 0`
  instead of DuckDB `hash()`, so the split does not change if DuckDB changes its hash function.
- 2026-11-02: `psr prepare` also writes `reports/data_stats.json` and renders
  `docs/data_card.md` from it, so the card's numbers come from a report. `--fixtures` writes to
  `data/fixtures_processed/`, never to `data/processed/`.
- 2026-11-02: The `fixture` is sampled from train, val and test (not only train and test) in
  proportion per locale, so the fixture has validation queries for the LTR smoke run.
- 2026-11-02: CI `ci.yml` has the lint and test steps only; the `psr --fixtures train` and
  `eval` smoke steps are added when P1 and P3 create those commands. The terraform job was
  meant to skip itself until `deploy/terraform/aws/*.tf` exists; it was invalid and is removed
  (2026-11-16).

- 2026-11-04: P4/P5 offline code built on branch `p4-p5-llm-code` in the cloud (merged into `main`
  2026-11-16), in parallel with chunk 3; the user approved the change of order. The cloud proxy did not add a Gemini
  key (`GET /v1beta/models` without a key answered 403), so the real runs are Stage L1, locally,
  with `GEMINI_API_KEY` in `.env`.
- 2026-11-04: Judge prompt uses the four ESCI label definitions verbatim from Reddy et al. 2022
  (arXiv:2206.06588), read via Firecrawl because arxiv.org is blocked here. The same paper says
  "we set gain values of 1.0, 0.1, 0.01, and 0.0" for E, S, C, I, matching `config.GAINS`.
- 2026-11-04: `PSR_GEMINI_MODEL` has no default. `psr llm-ping` lists the models when it is unset
  and picks the stable `gemini-<version>-flash` with the highest version (lite and preview
  models left out), then says to put it in `.env` and log the name and date here.
- 2026-11-04: `config.load_dotenv()` reads `.env` with the stdlib (no python-dotenv, SPEC 7).
- 2026-11-04: Judge sample: per locale, query counts split across the length buckets in
  proportion (largest remainder), seed 0, capped by what exists (the fixture has 45 us + 15 es
  test queries). Candidates go into the prompt in `product_id` order. The 30 batch-effect
  queries are every k-th sampled query id. A query call is retried once (real providers only)
  when a candidate is missing, duplicated or has a bad label; after that the pair is counted in
  `n_missing`, not filled.
- 2026-11-04: Judge cache `data/llm_cache/judge.jsonl` (fixtures: `data/fixtures_llm_cache/`),
  append-only, keyed `batch:<query_id>` / `single:<query_id>:<product_id>`, so a run resumes.
  `reports/judge_labels.parquet` has `label_human`, `label_judge` (batched) and `label_single`.
- 2026-11-04: Kappa and accuracy CIs: query bootstrap (10,000 resamples, seed 0) over summed
  per-query confusion matrices. System level uses only judged queries where every candidate got
  a label (`n_dropped_incomplete` reported); it scores systems with `evaluate.run.score_system`,
  so it covers whatever systems exist when `psr agreement` runs.
- 2026-11-04: Query understanding: hard = negation, number_or_unit or brand_in_query (brands
  from the query's candidates). Batches of 20 queries from one locale, in query_id order.
  Coverage on the real data: 8,954 queries (val 1,157, test 4,797, train sample 3,000), 448
  batches. Items missing, duplicated or invalid get one retry call together; after that they
  are cached empty and counted. `qu_features` lives in `query_understanding.py` so
  `rank/features.py` (P3) only imports it: `qu_present`, `must_not_in_title`, `qu_brand_match`,
  `qu_size_match` (size with spaces removed, not inside a longer number), `qu_color_match`,
  `qu_type_in_title` (share of type words in the title); all 0 when a query has no output.
- 2026-11-04: Judge and qu cache only items whose call got a reply. A call that fails outright
  (network, quota, after the 5/15/45 s retries) writes nothing, so the next run asks again
  instead of storing an empty result.
- 2026-11-16: Gemini key checked with direct calls (the key itself never printed): model listing
  works; `generateContent` returned a valid JSON reply on `gemini-3.5-flash-lite`,
  `gemini-3.1-flash-lite`, `gemini-3-flash-preview` and `gemini-flash-lite-latest`, but 503 or a
  read timeout on `gemini-3.5-flash` to `gemini-3.8-flash` and `gemini-flash-latest`, and
  `gemini-2.5-flash` is closed to new users. `psr llm-ping` picks the highest stable Flash,
  which is the overloaded `gemini-3.8-flash`, so it stalls for about 90 s per call on its
  5/15/45 s retries. `PSR_GEMINI_MODEL` stays unset: chunk 4 re-tests the models, picks one
  (the judge needs a model that is not a lite one if quality matters) and logs name and date
  here. A first 403 ("API not used in project ... or disabled") was the API still switching on
  after it was enabled; it cleared within minutes.
- 2026-11-16: Chunk 3 embed job (P2) guards the GPU: `psr embed` reads free VRAM first
  (`torch.cuda.mem_get_info`) and stops below 3 GiB free, saying what to close and to run
  `nvidia-smi`. `/build` tells the user before it launches the ~11 min job and ends with a DONE
  line in `logs/embed.log`. The user keeps the laptop plugged in and awake; the job resumes.
- 2026-11-16: Model routing (user-approved): main session (Opus) plans, writes hard code, commits
  and handles STOP lines; `.claude/agents/impl.md` (Sonnet) builds self-contained tasks;
  `.claude/agents/gatecheck.md` (Haiku, read-only) runs gates; `ecc:*` reviewers per phase. `/build`
  now plans first and stops for the user's OK. Routing table in `docs/CHECKS.md`, rule in `CLAUDE.md`.
  P2/P3 stay mostly in the main session (coupled code, leakage risk).
- 2026-11-16: Docker Desktop with WSL integration works (Docker 29.8.2, Compose v5.5.1,
  `hello-world` ran), so L2 can start when P6 exists.
- 2026-11-17: `psr embed` embedded all 649,866 products (us 482,105 in 448 s, es 167,761 in 151 s on
  the RTX 4050, fp16, batch 512), under the 2.5 h limit, so no subset (SPEC 5.2). The first run
  died when WSL crashed after shard 0 (host RAM and swap were nearly full, cause not confirmed);
  the job resumes from saved shards. The VRAM guard now calls `empty_cache()` first: after the
  us locale it counted its own cache as another program's and stopped before es.

- 2026-11-17: `n_bullets` is replaced by `bullet_len` (`bullet_raw_len`): `prepare` joins the
  bullets into one string, so their count is not recoverable. Everything else in the SPEC 5.4
  feature list is as written.
- 2026-11-17: the grid keeps the best grid model (same seed, `deterministic`) instead of
  retraining the best config once more, which would give the same model.
- 2026-11-17: MLflow 3.17 refuses a file store unless `MLFLOW_ALLOW_FILE_STORE=true`; `ltr.train`
  sets it, because SPEC 5.4 asks for the `./mlruns` file store.
- 2026-11-17: P4's `ltr_qu` needs `rank/features.py` (now present) and the 20-feature table
  `features_<split>.parquet` as its base.

- 2026-11-17: known limits of `psr train`, from the P3 review: LightGBM stops early on its own
  `ndcg@10` (counts a query with no relevant item as 1) while the config is chosen with the
  project metric; val is used for both, so the val score 0.7391 is slightly optimistic and is not
  cited as an estimate (the test row is). The feature cache is invalidated by `data_sha`, the
  feature list or the embedding model name, not by rebuilt BM25 indexes or embeddings on the same
  data: delete `data/processed/features_*` after rebuilding either.

- 2026-11-17: `PSR_GEMINI_MODEL=gemini-3.5-flash-lite` set in `.env`; `psr llm-ping` returned
  `{'ok': True}` (15 input, 9 output tokens, 0.693 s). Chosen because the larger Flash models gave
  503 or timeouts on 2026-11-16 (see above).

- 2026-11-24: `ltr_qu` reuses ltr's chosen config (`num_leaves` 63, `learning_rate` 0.1,
  `min_data_in_leaf` 200) with no grid of its own (user-approved): the 8 ltr configs were within
  0.0014 on val, and one config keeps the paired difference about the features. It may slightly
  favour ltr, whose config was picked for it.
- 2026-11-24: `psr train --qu` trains ltr_qu; `psr eval --systems ltr,ltr_qu` writes the ltr_qu
  row and `reports/qu.json` (it requires ltr in the same call, so both runs come from the same
  code). `ltr_qu` refuses to train or score while a covered query is missing from the qu cache,
  and `models/ltr_qu_meta.json` stores the cache's sha256 (`qu_cache_sha`), so a changed cache
  forces a retrain.
- 2026-11-24: `qu_present` is 1 for every hard val/test query but only for the 3,000 sampled hard
  train queries (SPEC 5.5 cap), so in train it is not a clean hard-query flag. Kept as specified.
- 2026-11-24: `psr qu` and `psr judge` ran at the same time (10 requests/min each, billing on). A
  network drop made one qu batch and one judge query give up after 4 attempts; nothing was cached
  for them, and rerunning the command filled the gap (qu: 1 extra call).
- 2026-11-24: Judge writes a batch-check query's single-pair records only when all its pairs are
  done, so a crash inside such a query repeats up to about 20 calls on the next run. Left as is.

- 2026-11-24: P5 had no code changes (judge and agreement code merged 2026-11-16 and reviewed
  then), so no reviewer run this phase; gates ran on the real outputs.

- 2026-11-25: P6 plan cut to what the SPEC needs. `psr eval --candidate` writes under
  `<reports>/candidate/` (git-ignored), so the committed `metrics.json` and runs never change;
  `psr gate` compares it with `published_metrics.json` at `--target` (default
  `PSR_PUBLISH_TARGET`), margin `PSR_GATE_MARGIN` (0.005); a missing published file passes.
- 2026-11-25: `published_metrics.json` is a copy of the candidate metrics, not
  `reports/metrics.json` (SPEC 11), so the next gate compares against what the DAG itself measured.
- 2026-11-25: No `embed` task in the DAG: fixtures mode embeds on demand (`dense.DenseIndex`);
  real mode uses the precomputed GPU embeddings (5.8 h on CPU, too slow for a daily task).
- 2026-11-25: `psr fetch` is a no-op in fixtures mode, so the Compose DAG run downloads no data.
- 2026-11-25: Airflow `apache/airflow:3.4.0-python3.12` (latest stable 3.x tag on Docker Hub);
  BashOperator from `airflow.providers.standard.operators.bash`, `DAG` from `airflow.sdk`
  (upstream example DAG). psr lives in its own venv `/opt/psr-venv` (cpu group, `uv sync
  --frozen`), so Airflow's constraints never meet mlflow/torch pins. The MLflow service reuses
  that image. `Dockerfile.api`, the `api` service and `Dockerfile.lambda` move to P7, which
  builds `serve/`. Compose runs as `AIRFLOW_UID` (default 1000) in group 0; ports bound to
  127.0.0.1; e5 cache at `data/hf_cache`.

- 2026-12-01: Demo index (SPEC 12): the test candidates are 223,022 products, more than the 50,000
  budget, so test queries in seeded order (seed 0) add their candidates up to half the budget
  (1,195 queries), then seeded random products fill the rest: us 37,353, es 12,647. Embeddings are
  rows of the full GPU-built indexes (no new embedding job).
- 2026-12-01: Recall@100 (SPEC 3) is measured on the full locale indexes over every test query with
  an Exact product (user-approved), not on the 50k demo index, whose small corpus, half made of the
  queries' own candidates, would inflate it. bm25, dense and RRF candidate lists each get a row
  and paired diffs. Latency: `search` on the demo index, CPU (`CUDA_VISIBLE_DEVICES=`), 500
  queries, after one warm-up per locale. New report `reports/demo.json` (user-approved).
- 2026-12-01: Serving retrieval: BM25 list = products with score > 0 (zero scores are no evidence),
  dense top 200, RRF k = 60 over both, top 100 to LTR. A query with no token left after
  tokenization (stopwords, punctuation) returns no results and counts in `psr_zero_results_total`;
  otherwise dense always returns something and the counter could never fire.
- 2026-12-01: `features.assemble` builds the 20 features for training (`features.build`) and
  serving; the real test feature table rebuilt through it is identical (247,584 rows). A test checks
  serving features against the training scorers on the demo index's own scores.
- 2026-12-01: Known skew, not fixed (SPEC 12 design): at serve time `bm25_*` use the IDF of the 50k
  demo corpus, and `bm25_rank`, `dense_rank`, `rrf_score`, `n_candidates` are taken over 100
  retrieved candidates; training saw full-corpus IDF and the judged lists. API scores are therefore
  not the evaluated `ltr` system and are not cited as such.
- 2026-12-01: Report `git_sha` gets `-dirty` when tracked files differ from HEAD; `demo.json` is
  regenerated after the P7 code commit so its sha names the code that produced it.
- 2026-12-01: API: one `DemoIndex` per process, loaded under a lock outside the latency timer;
  query encoding under a lock (HF fast tokenizers are not thread-safe); a failed load (SystemExit)
  answers 503 "index unavailable" with the cause logged; `/health` loads the index (readiness);
  `candidates` cached per (query, locale), 128 entries, so `/explain` reuses `/search` work.
- 2026-12-01: Images: `Dockerfile.api` (python:3.12-slim) and `Dockerfile.lambda`
  (lambda/python:3.12) both `uv sync --frozen` the cpu group (Lambda into `/opt/venv` via
  `PYTHONPATH`, keeping the lock's sources and hashes; an `uv export --no-hashes` +
  `unsafe-best-match` install was dropped after review). e5 is downloaded at build time,
  `HF_HUB_OFFLINE=1` at run time. Sizes: api 3.62 GB, lambda 4.19 GB (uncompressed).
- 2026-12-01: Terraform `reserved_concurrency` default 5 -> 2 (security review: a public URL against
  a 5 EUR budget). Timeout stays 30 s: the first local emulator call took 13.9 s (lazy model load).
- 2026-12-01: P7 review (python, silent-failure, fastapi, security; Sonnet). Fixed: the items above,
  atomic demo swap (rename aside, then swap), `select` checks every chosen product exists, blank
  `q` fails validation, metrics test checks counts. Accepted, not fixed: e5 not pinned to a hub
  revision (offline load by name needs `refs/main`); base images pinned by tag; a failed index load
  is retried on every request.

- 2026-12-01: P8 numbers rule enforced by `tests/test_docs.py` (runs in CI): every decimal and
  every integer of 1,000 or more in README.md and `docs/**/*.md` (not SPEC.md, CHECKS.md) must be
  stored in `reports/*.json`, or be a named config value (`CONFIG_VALUES`: gate margin, bootstrap
  count, demo size, Lambda memory, long-bullet threshold). Not checked: integers below 1,000 and
  whether a number sits under the right key (left to review). Derived numbers are written in
  words ("about a third").
- 2026-12-01: P8 drafts by `impl` (Sonnet) from the reports; main session checked the claims
  against the code and reports. Review (comment-analyzer, python-reviewer on the docs test).
  Fixed: LLM usage scope (val + test + train sample, hard queries only); RRF recall comparison
  favours RRF (deeper lists), now said wherever it is cited; "same winner" is ltr_qu over ltr,
  which humans cannot separate either, and the 3/3 CI-excluding pairs are all bm25 pairs; the
  judge scores systems higher although per pair it often marks a human E as S or I ("inflates"
  dropped, cause not examined); latency is the in-process search function, not HTTP; reserved
  concurrency limits spend rate, not the monthly bill; memo risks add one training run per model;
  docs test catches unit suffixes, numeric code spans, counts that look like years or shas.
- 2026-12-01: Known gap, not fixed: the Lambda image bakes in the model and demo index and never
  reads S3 (`PSR_BUCKET` is set, unused), so `psr publish` does not reach the API; a new model needs
  a new image. The DAG has no `build-demo` task, so it publishes a demo index only if one was built
  by hand. Both stated in README and `docs/notes/pipeline-gate.md`.

- 2026-12-02: Hardening H after a full repo review (base gate, CI history, reports recomputed from
  runs, live API probe, load test, pip-audit). Terraform provider `hashicorp/archive` (~> 2.7,
  locked 2.8.1) added to zip the kill-switch function; mlflow 3.18.0 brings `python-multipart` in
  as its own dependency. No new direct Python dependency. Alarm default 60 s/h: at 3008 MB that is
  inside the Lambda free tier for a month (review found 300 s/h could spend unseen). Reviews:
  security, python (Sonnet); fixed: threshold, failed-load backoff, broad catch with traceback,
  HSTS, header test on 422, CI cache key version. Accepted: a 500 without CSP.
  Live check on the real demo index (CPU): `/health` 200 after loading index + e5, then the first
  `/search` 98 ms; HEAD 200 on `/` and `/health`; docs routes 404; the four headers present.

- 2026-11-25: P6 review (python, silent-failure, security; Sonnet). Fixed: `published_metrics.json`
  is uploaded last; publish refuses candidate metrics older than `models/ltr.txt` or without an
  ltr NDCG@10; the gate rejects NaN and a negative margin; `local:` targets must be absolute;
  Compose fixture runs publish to `data/fixtures_published`; Compose MLflow uses its own `mlruns`
  volume (host `mlruns/` stores absolute host paths the container cannot create); image adds
  `libgomp1` (LightGBM); CI `permissions: contents: read`; Lambda `reserved_concurrency`
  (default 5, -1 for new accounts with a 10-run quota); S3 noncurrent versions expire after 30 d.
  Accepted, not fixed: each publish becomes the next baseline, so dips inside the margin can add
  up (SPEC 11 wording); `train` overwrites the local model and `reports/ltr_importance.png` before
  the gate (only the published copy is gated); actions and base image pinned by tag, not digest.

- 2026-12-03: L2 found `mlflow server` exits 1 on the `./mlruns` file store (MLflow 3.17+ needs
  `MLFLOW_ALLOW_FILE_STORE=true`; `ltr.train` set it only for its own process). Set in the shared
  Compose environment. Local build note: Docker's `credsStore: desktop.exe` cannot run from this
  WSL distro (exec format error), so L2 built with a throwaway `DOCKER_CONFIG` holding `{}`;
  `~/.docker/config.json` unchanged. The api service was not started (memory).
- 2026-12-03: Page check without host Chrome (no sudo for its libraries): `psr serve` ran inside
  `psr-airflow-1` on the real demo index (`PSR_DATA_MODE` cleared), and a throwaway
  `python:3.12-slim` container on `psr_default` ran Playwright Chromium (not a project
  dependency). "usb cable" gave 10 results, "why" a 22-row table (20 features, bias, header),
  example "thick socks" 10 results; no console, page or CSP errors.

- 2026-12-03: L3 prep, local Lambda check (2 CPUs, 3008 MB, read-only root, writable /tmp): cold
  start 19.9 s, so the user raised the search function timeout 30 -> 60 s and the kill-switch
  default 60 -> 120 s/h (about 5 cold starts an hour; 120 s x 720 h x 2.94 GB is about 254,000
  GB-s, inside the 400,000 GB-s monthly free tier). Not done, by decision: recording Gemini replay
  fixtures for a CI judge step. `tests/test_judge.py` already runs `judge.run` and `agreement`
  end to end on the fixture with replay files in the base gate, and the real run (3,391 pairs, 0
  missing) exercised the live reply format; real replies would only freeze one model's output.
  The UNVERIFIED line for it is removed.

- 2026-12-09: L3 budget STOP answered by the user: 10 EUR a month for the whole project, users
  included. Supersedes the 2026-11-16 line (5 EUR total). AWS Budgets takes USD, so
  `budget_limit_usd = 10`; the kill switch fires at 80% of actual spend (8 USD).
- 2026-12-09: AWS account `<account name>`, region `eu-central-1`, SSO profile `psr` (IAM Identity
  Center); no access keys anywhere. The user runs `aws sso login --profile psr`. The alert address
  lives only in `deploy/terraform/aws/terraform.tfvars` (git-ignored).
- 2026-12-09: Terraform state stays local (`*.tfstate` git-ignored) and is copied outside the repo
  after each apply. Ceiling: one machine, one operator; move to an S3 backend if that changes. The
  demo stays public while the budget holds; destroy only if the kill switch trips repeatedly or
  the user retires it.
- 2026-12-09: Model split for L3 only (user decision, overrides `CLAUDE.md`): subagents that review
  or write run as Opus where judgment matters, up to 3 in parallel per wave; `gatecheck` stays
  Haiku. Main session owns every `aws`, `terraform` and `docker push` command. Plan in
  `tasks/plan.md`.
- 2026-12-14: The demo page design to build is the design artifact "Product search ranker: demo
  page design" (dark theme, US/ES toggle, keywords/meaning/ranked ranks per result, reasons bars,
  rotating 3D cloud of demo products, nav with Results, How it ranks, Measured, Limits). It is not
  built: the committed page stays the plain one through L3. It becomes chunk L3b, after L3 and
  before L4, because it changes the Lambda image (rebuild, push, new digest, apply). The video
  moves from L3 to after L3b so it shows the final page. The 3D cloud is drawn on a 2D canvas with
  no new dependency (projection with scikit-learn, already in SPEC 7); any other dependency needs
  its own Decision log line. Every number on the page comes from `reports/*.json`.
- 2026-12-14: L3 also writes `docs/notes/aws-deploy.md` (same Problem / Options considered /
  Decision / Evidence / Limits format as the other notes), from the command outputs of the run
  and from `reports/aws_live.json`, so the AWS steps are explained as they were done.
- 2026-12-14: STOP 1 approved by the user: stage 1 apply (10 resources: S3 bucket + versioning,
  lifecycle, public access block; ECR repo + lifecycle; budget `psr-monthly` 10 USD; SNS topic
  `psr-kill-switch` + policy + email subscription). Security review items accepted: the search
  role keeps S3 read (SPEC 12); `terraform apply` re-enables the function by design; anyone can
  trip the switch (spend is what trips it). `terraform apply` is denied to the agent in this
  session, so the user runs each apply of a plan file shown and approved first.
- 2026-12-14: Lambda concurrency quota is 10 (applied; AWS default 1000). The user chose to ask
  for an increase, but the Service Quotas API rejects any value at or below the default 1000, so
  10 -> 1000 needs a console Support case. Fallback the user approved: `reserved_concurrency = -1`
  for stage 2; the account limit of 10 is then the cap, with the 120 s/h alarm and kill switch.
  Return to 2 if the increase lands. Log: `logs/l3_t02_quota_request.log`.
- 2026-12-14: Stage 1 applied by the user (10 added, 0 destroyed); `describe-budget` 10.0 USD
  monthly; bucket versioned, all four public blocks on; SNS email subscription confirmed; state
  copied to `~/psr-tfstate-backup/`. Image pushed (3 min 29 s) as an OCI index (Docker Desktop
  containerd store): `image_uri` pins the linux/amd64 manifest `sha256:164a63ea...`, since Lambda
  does not run multi-arch indexes. The push made 3 manifests (index, image, attestation) and the
  ECR lifecycle keeps 3 of any tag status: in L3b build with `--provenance=false` or the next push
  can expire parts of the live image. Docker's `desktop.exe` credential helper failed from WSL;
  the push used a temporary `DOCKER_CONFIG` in the session scratchpad, deleted after.
- 2026-12-14: Stage 2 adversarial review (fresh-context Opus). Fixed: a 5-minute compute alarm
  (`max_compute_seconds_per_5min = 60`) beside the hourly one, since a flood at the 10-run account
  limit is about 1.76 USD an hour and the hourly alarm can take up to about 2 h (worst case with
  the 5-minute alarm about 0.3 USD); a `Throttles` alarm on the kill switch, which shares the
  10-run pool with `psr` and cannot reserve. Logged, not changed: `terraform apply` restores the
  function, and an alarm still in ALARM does not notify again (runbook: alarms `OK` before a
  restore); public `/metrics` exposes counters only (gate it in L3b, which rebuilds the image).
  To measure in T4: `Init Duration` (Lambda's 10 s init limit), concurrency 0 under quota 10.
- 2026-12-14: Stage 2 applied by the user (15 added, 0 destroyed; function created in 1 min 4 s).
  First `/health`: 502 after 63.8 s (`Status: timeout`, Init Duration 3350.60 ms, Max Memory
  Used 1128 MB); second: 200 in 51.6 s (Duration 51495.00 ms, 1876 MB). The first load (index,
  e5 weights) took about 110 s of compute against 19.9 s locally; where the time went was not
  profiled (Lambda's lazy image loading is the hypothesis). Those two calls
  (Duration sum 114845.6 ms in one 5-minute window) tripped `psr-compute-per-5min`: ALARM at
  12:02:31, kill switch set reserved concurrency 0, URL answered 429 in 0.15 s. So the chain
  alarm -> SNS -> kill switch -> 429 is tested on real metrics, and concurrency 0 works under
  quota 10 (`logs/l3_t45_natural_trip.log`). User chose to retune: timeout 60 -> 120 s, flood
  alarm 60 -> 150 s per 5 min, hourly 120 -> 240 s per hour (507,600 GB-s a month if held just
  under it, about 1.79 USD over the free tier; the 8 USD budget alert still guards).
- 2026-12-14: Memory stays 3008 MB (T5.1): peak 1,879 MB is 62%; 2048 MB would leave about 8%
  headroom and also cuts the CPU share that the cold-start load needs. `deploy/verify_aws.py`
  first-call timeout 70 -> 125 s to stay above the function timeout. `tests/test_docs.py` expects
  7 notes (new `docs/notes/aws-deploy.md`). `reports/aws_live.json` gets an `observations` block
  for values taken by hand (cold starts, kill-switch trips, publish, image, cost arithmetic),
  each with a `how` string, so README and notes cite only report values.
- 2026-12-14: L3c added after L3b (user decision after a recruiter-eye review of the L3b page:
  it shows the method before it shows that search got better). Approved with the recommended
  options: the cloud moves out of the hero into "How it ranks" (`/cloud` stays); one example chip
  where the ranker loses; the draft copy in `tasks/plan.md`. New page number: share of test
  queries whose top result is Exact (`rr == 1` in `reports/runs/test/*.parquet`), written to
  `reports/metrics.json` by code with a CI; no new run, no new dependency. `/search` gains the
  keyword-only top k and ESCI labels for the example chips. The L3b video is not recorded; the
  script is rewritten in L3c T9. Before L3c code, the user reviews a mock of the page.
- 2026-12-14: Chunk M before L3c (user decision). Pulling mock data from the local demo index
  showed the ranker putting unjudged junk in its open-search top 5 where keyword search did
  not ("parque de bolas": two books at #4 and #5). Cause: train/serve skew in the rank and
  `n_candidates` features, computed over judged candidates in training and over the fused top
  100 at serving. Options weighed: re-rank judged products on the page (honest, no model
  change), open search with picked examples (hides the problem), retrain on serving
  candidates (chosen). New model `ltr_open`; `ltr` and its numbers stay. Plan: `tasks/plan.md`.
  Plan approved by the user 2026-12-14; M runs in its own session (`/check`, then `/build`).
  Page mock for L3c: design artifact "Product search ranker: demo page L3c mock"
  (https://claude.ai/artifact/EpDeheeq9zyxdG5AFw7c7A); L3c reads it, with the user's edits, first.
- 2026-12-14: Chunk M build plan approved by the user (`tasks/plan.md`, "Build breakdown"), with
  the GPU step (query encoding) and the LLM check on unjudged top-5 rows (`psr judge --open`).
  `fuse`/`_top` moved from `serve/demo_index.py` to `retrieval/hybrid.py` (`serving_rows`), so
  training and the demo call the same candidate function.
- 2026-12-14: Chunk M: open tables hold only the served rows, in every split (changed from the
  plan's "served plus judged"). The reviewers (`ecc:rag-pipeline-reviewer`, `ecc:mle-reviewer`)
  found that added judged rows sit below every served rank, push `n_candidates` above 100 and
  are nearly all relevant, while served unjudged rows are I: the model could learn "the tail is
  good", a pattern serving never shows. Served-only matches the demo exactly and keeps about
  half the judged rows as labels (train 260,577 of 515,570; val 28,984 of 56,974). Queries with no word after tokenization are
  skipped (3 in train; the demo shows nothing for them). Dense scores are one query at a time,
  as in `DemoIndex`: a batched matmul rounded differently and flipped near-tied dense ranks.
- 2026-12-14: Chunk M, known limits kept and reported, not fixed: (1) the demo serves a 50,000-
  product sample whose BM25 indexes have their own IDF and length statistics, and whose pool is
  half test-query products; `ltr_open` is trained on the full catalogue, so 5 of 20 features
  (`bm25_*`) and the rank distributions still differ at serving; (2) setting (a) scores
  `ltr_open` on judged candidates (16-40 per query), outside the ~100-row sets it learned on,
  so a drop there is partly that shift; (3) unjudged = I in training biases `ltr_open` toward
  products like those ESCI annotators were shown, so setting (b)'s exact and unjudged shares are
  read side by side, and the LLM check (59% agreement with humans, kappa 0.41, lenient on I per
  `reports/judge.json`) is a direction check, not a precision; (4) setting (b) p-values are
  exploratory (3 pairs x 6 measures x 3 locale cuts, uncorrected).
- 2026-12-16: Chunk R before the M STOP and L3c (user decision). A review of every stage found
  three open questions the repo cannot answer yet: how our 0.742 NDCG@10 compares with the
  dataset's published baseline (0.83, fine-tuned cross-encoders; not yet checked for cutoff,
  gains, locales), the retrieval ceiling (recall@100 0.641), and how far the 50,000-product demo
  is from the measured system. R measures and reviews per engineering team (ML, retrieval,
  security, API, QA, reliability, docs, simplicity, SRE, frontend); it changes no served code,
  model or AWS resource. New report `reports/review.json`. L3c is on hold: the user is
  rewriting its UI plan in another session.
- 2026-12-16: Plans split into `tasks/chunks/` (one file per chunk, index `README.md`; L3/L3b
  in `done/`); `tasks/plan.md` is now a pointer, so older lines here that cite it still resolve.
  Every chunk file carries its skills order, an end-of-session message and the next starting
  prompt. `/build` reads the chunk file `STATE.md` names, skips STOPs deferred to a later chunk,
  and stages files by name instead of `git add -A`. Order fixed by the user: R, then F
  (engineering fixes, retrieval expected), then R2 re-run, then the M answer, then L3c.
- 2026-12-16: L3c design rules (user): 20 design habits to avoid (cards, eyebrows, "·"
  separators, numbered steps, load and scroll animation, glows, punchy fragments, invented
  numbers, the words "quiet" and "real", and others), plus phone first, light and dark themes,
  one accent, 1-2 typefaces. They override the L3c mock and the L3b look; the mock stays the
  source for content and order, with no new mock round. Fixed in `tasks/plan.md` "Design rules":
  one visual idea (the ranked list, each ranker row showing its keyword rank as the only
  graphic), system font stack (no web font: the CSP has no `font-src` and the L3b font names
  never loaded), one accent for the ranker only, no pinned header, no auto-rotating cloud, motion
  only after a search. Checked by `test_page_design_rules`, a `gatecheck` number match on the
  page, and a written 20-item review at Checkpoint C. No new dependency, no CSP change. Fits the
  L3c session because T4-T7 rewrite the page anyway; T8-T9 may move to a second session.
- 2026-12-16: Chunk R Phase 1 done. Measurement code only: `evaluate/metrics.py` gains a
  cutoff (`k=None`, whole list) and a gains option, defaults unchanged; new
  `evaluate/review.py` and `psr review benchmark|skew|cost|audit`. Served code, models, image
  and AWS untouched. R2 used 40 Gemini calls (approved 40-60), no errors. Findings: the
  published gap is mostly the metric convention; global IDF on the sample buys nothing;
  misspellings and negation fail at retrieval, absent products give five confident wrong rows.
- 2026-12-16: Chunk R Phases 2-3 done (commit after Checkpoint B). New measurement step `psr
  review live` (edge probes on the function URL, 4 x 200 local concurrency) with a fixture test;
  cold-start values by hand in `reports/review.json` `observations`. Found: the GitHub repo is
  public while the plans assumed private until L4, and the AWS account id is in
  `tasks/chunks/done/L3_L3b.md` and in `tasks/plan.md` history (not a credential; no key, token or
  `.env` anywhere in history). Reported to the user at once; nothing changed, waiting for the
  user's decision. `tasks/chunks/L3c.md` is not edited (the user is rewriting it); R's page
  findings for it are in `tasks/review.md` (DOC-1, F-*, R2).

## UNVERIFIED
- R T-OPS2: Init/Duration of the 21.203165 s first search not read from CloudWatch and the idle period
  not confirmed; R T-OPS3 (terraform plan, Cost Explorer, alarm state, runbook vs resources) not
  run. Both need `aws sso login --profile psr` (user).
- R reviewer numbers marked "reviewer sample" in `tasks/review.md` (RAG-1 recall at cuts 200/300,
  RAG-3 miss analysis, RAG-5 plural gain, ML-7 ltr-dense CI) come from scratch scripts, not
  reports; F re-measures them by code before any claim.
- R3 full-catalogue cost: measured locally (WSL2 CPU), not deployed; the image size is an
  estimate (current image minus demo index plus full files), RSS is approximate.
- R2 causes: the judge is a direction check (kappa 0.41); "coverage" is an upper bound because
  the probes match on the query's own words, so misspelled and negated queries count retrieval
  failures as coverage (`tasks/review.md` R2).
Things written but not run. Each line: file, what is unverified, how to check. Delete the line
when it is confirmed or fixed.

- `deploy/terraform/aws` budget notification: subscribers checked (e-mail + SNS topic at 80%
  actual), delivery not measured (AWS has no test budget alert). Check: the first month a
  threshold is crossed, the e-mail arrives and the kill-switch log shows a run.

- `deploy/terraform/aws` alarms: the current thresholds (150 s per 5 min, 240 s per hour) have
  not tripped on real metrics (the real trip was at the old 60 s), the hourly alarm only by
  `set-alarm-state`; the errors and throttles alarms and alarm e-mail delivery are not exercised.
  Check: watch the next real trip, or `set-alarm-state` each alarm and confirm the e-mail.
- `pipeline/publish.py` real model to S3: only the fixture model went to the `l3-check/` test
  prefix. Check: `psr train`, `psr eval --systems ltr --candidate`, then `psr publish --target
  s3://<bucket>/models`.
- Lambda concurrency quota raise to 1000: needs a console Support case (not filed). Until then the
  account limit of 10 is the only concurrency cap.

- `llm/client.py` ollama provider: never called (gemini ran for `psr qu` on 2026-11-24). Check:
  `PSR_LLM_PROVIDER=ollama uv run psr llm-ping` with a local Ollama.

- `deploy/terraform/aws` `destroy`: not run. S3 and ECR have no force_destroy, so it needs the
  bucket (all versions) and the repository emptied first. Check when the demo is retired.
- L3 cold start: the 51495.0 ms first load on a freshly pushed image is one observation; the
  cause (Lambda's lazy image loading) is a hypothesis. L3b did not settle it: a page request had
  already started the container, so the 47.8 s first `/health` there is an index load in a
  running function, not a start from nothing (`reports/aws_live_l3b.json`). Check in L3c T8:
  make `/health` the very first request after the apply.

## Blockers
Anything that stopped progress twice in a row, with what was tried.
