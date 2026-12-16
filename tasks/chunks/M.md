# Chunk M: train the ranker on the candidates it serves (after L3b, before L3c; Opus, main session)
Found 2026-12-14 while pulling mock data from the demo index. On the open demo search the ranker
puts junk in its top 5 where keyword search does not: "parque de bolas" (ball pit) shows two books
at #4 and #5; "thick socks" shows costume thigh-high stockings. Cause: train/serve skew.
`bm25_rank`, `dense_rank`, `rrf_score` and `n_candidates` are computed within the candidate set
(`rank/features.py` `assemble`). In training that set is the 16-40 products people judged per
query, all plausible; at serving it is the fused top 100 of the catalogue, with ranks up to 100,
`n_candidates` 100 and products unlike any training row. The model never learned to push those
down. The official NDCG@10 (re-ranking judged candidates) is unaffected; the demo setting is.

### Decisions (Decision log, dated, before M1)
- **New model `ltr_open`, `ltr` kept unchanged** so every existing number stays comparable.
- **Serving-matched candidates for train and val:** per query, the serving retrieval on the full
  locale index (BM25 top 200 + dense top 200, RRF, top 100, as `serve/demo_index.py`), united with
  the judged products. Features assembled over that set, so ranks and `n_candidates` look as they
  do at serving. Retrieved products nobody judged get label I (gain 0): the standard "unjudged =
  negative" assumption, wrong for some rows (false negatives); measured in M3, not hidden.
- **Same features, same grid, same early stopping** (SPEC 5.4); no new dependency.
- **Two evaluation settings, both reported, whichever way they go:**
  (a) official: NDCG@10 on judged candidates, test split, `ltr_open` vs `ltr` paired;
  (b) open retrieval, test queries: serving candidates from the full index; per system (BM25
  order, `ltr`, `ltr_open`) the share of top-5 slots that are judged E, judged S/C, judged I and
  unjudged, and top-1 judged Exact. Unjudged is reported as unknown, never as wrong.
- **The demo switches to `ltr_open` only if** (b) improves and (a) does not drop beyond its CI.
  **STOP** with the numbers; the user decides.

### Tasks
- [ ] **M1 Serving-matched candidate sets.** `retrieval/`, `rank/features.py` (a candidate mode,
  not a copy), cached per split and per locale, resumable (query embeddings and per-field BM25
  cached first, as today). Background job with `logs/m1_*.log`. Accept: for a fixture query the
  candidate set equals `DemoIndex` candidates on the same products; no feature reads `label`;
  the existing leakage and shuffled-label tests pass on the new tables.
- [ ] **M2 Train `ltr_open`.** `rank/ltr.py` (a name and a table, not a new trainer), MLflow run,
  `models/ltr_open.txt`, importance plot. Accept: grid on val only; test untouched.
- [ ] **M3 Evaluate both settings.** `evaluate/` writes (a) to `reports/metrics.json` and (b) to a
  new `open_retrieval` block, with CIs. Optional M3b, its own **STOP** for cost: the existing
  Gemini judge labels a sample of unjudged top-5 rows for `ltr` and `ltr_open`, to size the
  false-negative effect. Accept: hand-example test for the (b) shares; `test_docs` green.
- [ ] **STOP:** user reads (a) and (b). If `ltr_open` is chosen: `build-demo` uses it (config
  value), demo report rebuilt; else the demo keeps `ltr` and the gap becomes a Limits card.
- Risks: compute (about 38k train/val/test queries over the full indexes: background, resumable;
  query encoding on CPU is the slow part); false negatives teach the model to push down good
  unjudged products (M3 (b) and M3b size it); (a) may drop slightly (reported as is).

### Build breakdown (2026-12-14, `/build`; main session = Opus)
Sizes measured: train 23,846 queries / val 2,674 / test 11,373; full indexes us 482,105, es
167,761 products; 11 GiB RAM (about 4 free), 6 GiB GPU (about 4.4 free).

- **M1a (main) One candidate function.** Move `_top`, `fuse` and `N_RETRIEVE`/`N_RERANK` from
  `serve/demo_index.py` to `retrieval/hybrid.py` with `serving_rows(b, d, ids)` = fused top 100;
  `DemoIndex` calls it (so `rank/` never imports `serve/`). Accept: `test_demo.py` unchanged and green.
- **M1b (main) Open feature tables.** `rank/features.py` `build(split, fixtures, mode="open")`:
  per locale, query vectors cached once (`qvec_<split>_<locale>.npy`, the one GPU step, seconds
  to minutes), then per shard of 1,000 queries: full-index BM25 + dense -> `serving_rows`;
  train/val add the judged products (union), test does not (it is what the demo would show);
  per-field BM25 for those rows; product text from `products_<locale>.parquet`; `assemble`.
  `label` is the judged label or empty for unjudged. Shards in `features_<split>_open/`, skipped
  when present; fingerprint as today. Accept (tests, fixtures): a fixture query's open
  candidates equal `DemoIndex` candidates when both see the same products; the label-independence
  and shuffled-label tests run on the open table too; a killed build resumes.
  Run: `nohup uv run psr features --open > logs/m1_features.log 2>&1 &` (about 1-2 h, CPU).
- **M2 (main) Train `ltr_open`.** `rank/ltr.py`: `SYSTEM_FEATURES["ltr_open"] = FEATURES`,
  `_table("ltr_open", train|val)` = open table with empty labels as I; same `GRID`/`BASE`, own
  MLflow experiment, `models/ltr_open.txt`, `reports/ltr_open_importance.png`; `psr train --open`.
  Test split untouched. Accept: grid picks on val; `test_train_*` style test on fixtures.
- **M3.1 (main) Setting (a).** `psr eval --systems ltr_open` scores the existing judged
  `features_test` table; `comparisons` gets `ltr_open vs ltr` (paired, CI).
- **M3.2 (`impl`) Setting (b) function and test.** `evaluate/open_retrieval.py`
  `slot_shares(ranked: DataFrame, k=5) -> per-query E, S/C, I, unjudged shares of top-k and
  top-1 Exact`; summary with `stats.ci95`, paired `ltr_open - ltr`. Hand-example test (3 queries,
  shares worked out on paper, one with fewer than 5 candidates). Fully specified in the prompt.
- **M3.3 (main) Wire (b).** `psr eval --open`: on the test open table, rank by `bm25_all`, `ltr`,
  `ltr_open`; write `open_retrieval` to `reports/metrics.json`. Results rows in `STATE.md`.
- **STOP** with (a) and (b).

Reviews (Sonnet): `ecc:python-reviewer` + `ecc:silent-failure-hunter` on every changed file;
`ecc:rag-pipeline-reviewer` on M1 (candidates), `ecc:mle-reviewer` on M1-M3 (skew, leakage,
unjudged-as-I, evaluation). `gatecheck` (Haiku) runs base gate, the leakage tests, `test_docs`.
Commits: M1, M2, M3, each with `STATE.md` updated, then push.

