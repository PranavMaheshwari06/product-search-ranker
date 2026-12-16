# Chunk R: whole-pipeline review

Measured numbers come from `reports/review.json` (blocks `benchmark`, `skew`, `cost`, `audit`) and
`reports/review_queries.parquet`. Published numbers are in `reports/review.json` `published`, each
with its source URL. R measures and reviews; fixes are chosen at the R STOP.

## Findings

93 findings: 1 blocker, 34 major, 58 minor. Reviewers were Sonnet subagents, read-only (T-ML
`ecc:mle-reviewer`, T-RAG `ecc:rag-pipeline-reviewer`, T-SEC1 `ecc:security-reviewer`, T-SEC2
`ecc:opensource-sanitizer`, T-API `ecc:fastapi-reviewer`, T-QA `agent-skills:test-engineer`,
T-REL `ecc:silent-failure-hunter`, T-DOC `ecc:comment-analyzer`, T-F1 `ecc:a11y-architect`);
T-SIMP (`ponytail:ponytail-review`) and the T-F1 browser checks ran in the main session. The main
session checked every blocker and major against the code or a command; "verified" marks those
checked line by line, and corrections to a reviewer's claim are noted in the row. Numbers marked
"reviewer sample" come from the reviewer's scratch scripts, not from a report: F re-measures them
by code before any claim. No usable credential was found anywhere in history (T-SEC2).

| id | team | severity | evidence | proposed fix | size |
|---|---|---|---|---|---|
| DOC-1 | T-DOC | blocker (verified) | index.html:98 labels the 0.742 row "Ranker (this demo)"; :102 says "offline results on the full catalogue"; both wrong: the score re-ranks judged candidate lists and is not the demo's | Label "Ranker (ltr, as measured)"; say it re-ranks judged candidates, not this demo's 50,000-product search | S |
| SEC-1 | T-SEC1 | major (verified) | main.tf:223-236 Duration sum > 150 s/5 min trips kill switch; index load is lazy in first request; no per-IP limit; app.js:43 "restored by hand" | Say in Limits that a visitor can pause the demo; optional scheduled auto-restore once alarm is OK | S doc / M auto-restore |
| SEC-2 | T-SEC1 | major (verified) | aws_live.json ReservedConcurrentExecutions null; account quota 10; kill-switch function has no reserved slot, a saturated flood can throttle it (~1.76 USD/h if never stopped) | Ask AWS for quota increase, then reserve 2 on search; document exposure until then | M (waits on AWS) |
| ML-1 | T-ML | major (verified) | ltr trains on judged lists (mean 21.6 rows/query, max 188) but is scored in (b) on 100 rows; dense_rank (a within-list rank) carries 46.7% of ltr gain; ltr_open trains on served rows, ~89% unjudged as I. The (b) win of ltr_open is not separated from ltr being scored out of range | Control model: served 100-row candidates with unjudged rows dropped, scored in (a) and (b) beside ltr and ltr_open | M |
| ML-2 | T-ML | major (verified) | open_retrieval.py:142-145 keeps only queries with LLM labels, i.e. with an unjudged top-5 slot (137 of 150 sampled): selection on outcome; strict human labels on judged slots vs lenient judge on unjudged | Report on all 150 sampled queries (no-unjudged queries keep human labels) beside human-only on the same queries | S |
| RAG-1 | T-RAG | major (code verified; numbers from reviewer's 1,600-query scratch sample, not in a report) | hybrid.py:13 N_RERANK=100; RRF recall 0.652 at cut 100, 0.723 at 200, 0.753 at 300 | Cut 200-300, retrain ltr_open (n_candidates and rank features change), re-measure (b) with Irrelevant share | M |
| RAG-2 | T-RAG | major (framing; consistent with R1) | NDCG@10 0.742 is on judged lists and does not pass through retrieval; recall moves only (b) and the demo | Docs and memo say which lever moves which number | S |
| RAG-3 | T-RAG | major (reviewer sample) | e5-small not fine-tuned; of missed Exact products 28% have BM25 0, 26% dense rank >= 5,000; recall@1000 dense 0.80 vs 0.59 at 100 | Fine-tune multilingual-e5-small on ESCI train (E positives, I/C hard negatives), re-embed, retrain | L |
| RAG-4 | T-RAG | major (verified) | tokenize("dog food no chicken") -> dog, food, chicken; "sin" dropped in es; negation slice ltr 0.599 vs 0.742 overall, ltr_qu 0.6249 | Drop the negated term from the BM25 query; add neg_term_in_title feature | S-M |
| RAG-5 | T-RAG | major (verified tokenizer; gain from reviewer sample) | tokenize("men's") -> men, s; no plural merge; crude strip: bm25 recall +0.035, RRF +0.014 | Plural and 's strip in tokenize for index and query; rebuild indexes and models | S |
| API-1 | T-API | major (verified; trigger corrected: live has no reservation, so plain throttling comes at the account's 10 concurrent runs, not 2) | app.js:43 maps every 429 to "paused by its cost limit ... restored by hand"; Lambda throttling also answers 429 | Word the 429 text as "busy or paused, try again in a few seconds" | S |
| API-2 | T-API | major (verified) | lambda_handler.py:5 lifespan="off"; app.py:69-89 loads index and e5 inside the first invocation; timeout 120 s (main.tf:123) after one 63.8 s timeout and a 51.5 s first call; page fetch has no timeout | Load once at import (try/except, still 503 on failure) to use Lambda init; measure Init/Duration on a fresh image (T-OPS2, L3c T8) | S / M with measurement |
| QA-1 | T-QA | major (mutation survived) | bm25.py query tokenized without locale: 56 tests green; test_demo.py:57 only checks membership | Test es stopwords/accents equal scores via Bm25Index("es").all_scores | S |
| QA-2 | T-QA | major (mutation survived) | demo_index empty-token guard without locale: 36 tests green; empty-query tests only "the"/"!!! ??" on us | Parametrize over "de la"/"sin" es and "the of" us | S |
| QA-3 | T-QA | major (mutation survived) | text_features ignoring locale: 52 tests green; parity test is one us query | Parity and open-vs-demo tests over both locales; es hand case | S-M |
| QA-4 | T-QA | major (mutation survived) | features._fresh ignoring fingerprint: 21 tests green; stale open shards reused silently | Change fingerprint, expect rebuild | S |
| QA-5 | T-QA | major (mutation survived) | run_open no longer re-asking missing labels: 17 tests green; torn last cache line crashes resume (judge.py:162, 262); run vs run_open differ | Re-ask test, torn-line test, decide run behaviour | S-M |
| QA-6 | T-QA | major (mutation survived) | ltr._load feature-list guard disabled: 57 tests green | Shuffled features in meta -> SystemExit and /health 503; missing model case | S |
| REL-1 | T-REL | major (verified; reviewer's line numbers were off) | features.py:135-148 checks the fingerprint only if the final parquet exists; after a crash the old bm25_*/dense_cos .npy arrays are reused (_cached, features.py:59-61, no length check) and the new fingerprint is written over them | Use _fresh() in build; assert array length equals rows | S |
| REL-2 | T-REL | major (verified) | judge.py:286 writes the open label file with NaN labels before raising; open_retrieval.py:140-150 reads it and counts unlabelled slots as unjudged, no count reported | Drop NaN rows; count unlabelled top-k slots, raise or report | S |
| REL-3 | T-REL | major (verified) | run.py:140-146 stamps today's git_sha/data_sha on metrics.json, then re-summarises every run parquet on disk, including systems scored at other commits or data | Per-run sha sidecar; raise on data_sha mismatch | M |
| REL-4 | T-REL | major (verified; partly admitted in the features.py:131 ponytail comment) | bm25.py:52 and dense.py:72 skip the build when the index exists, no data/model/tokenizer check; Bm25Index has no ids-vs-docs count check | meta.json per index, compared on load and build | M |
| DOC-2 | T-DOC | major (verified) | README.md:177-180, decision_memo.md:82-84, serving-on-lambda.md:42-45 blame BM25 IDF of the small corpus; review.json skew shows IDF is not the cause (Spearman 0.999, top-5 overlap 0.9702) and the sample's make-up flatters (Exact 0.4624 vs 0.3059) | Replace the IDF sentence with the measured cause | M |
| DOC-3 | T-DOC | major | README.md:158-159, index.html:88, data_card.md:36-37 call the judged-product index the "full catalogue" (ML-8) | "full index of judged products, not a shop catalogue" | S |
| DOC-4 | T-DOC | major | index.html:110 limits card omits that half the sample is test queries' own candidates | Add one sentence | S |
| DOC-5 | T-DOC | major (verified: 0 hits) | README and memo never mention ltr_open or the open_retrieval block in metrics.json | "Open candidates" subsection with its numbers, including what did not help | M |
| DOC-6 | T-DOC | major | README.md:17-20, memo:20 give 0.742 next to nothing about the published 0.83 convention | One paragraph with the R1 numbers, no match claim | S |
| DOC-7 | T-DOC | major | README AWS section cites aws_live.json only; the L3b redeploy (aws_live_l3b.json) changed the image | Add one line with the L3b values | S |
| DOC-8 | T-DOC | major | serving-on-lambda.md:11-12 says the full catalogue is "too large to bake into a Lambda image"; review.json cost estimates 5,576.1 MB vs 10 GB | Replace with the measured estimate | S |
| F-1 | T-F1 | major (verified) | app.js:87-88 auto-clicks the first "Why here?" after every search; /explain panel load and failure not announced, no aria-controls (4.1.3) | L3c: no auto-open; "Loading reasons" in a polite live region | S |
| F-2 | T-F1 | major (verified) | Spanish titles, brands, query heading and ES chips have no lang="es" (app.js:82-99, index.html:45-46; 3.1.2) | L3c: lang="es" per row/span when locale is es | S |
| F-3 | T-F1 | major | after chip/submit focus stays in the hero, results 680 px below, no scroll (app.js:240-250; 2.4.3) | L3c: results under the first screen; scroll heading into view without moving focus | S |
| F-4 | T-F1 | major | cloud rotation is drag-only, information only in pixels, dark-theme colours hard-coded, points at 0.12 alpha (app.js:176-235; 2.5.7, 1.1.1) | L3c: figure with caption, turn buttons, colours from CSS variables | M |
| F-5 | T-F1 | major (verified) | 20 s cold start announced only as "Loading results"; fetch has no timeout or abort (app.js:25); role=alert on a container toggled from hidden | L3c: one persistent status node; AbortController with a timeout; aria-busy | M |
| F-B1 | T-F1 | major (Lighthouse, live) | mobile: app.js requestAnimationFrame loop (rotating cloud, app.js:191-193) runs non-stop: 97.5 s main-thread work, TTI 15.2 s, TBT 410 ms, performance 90 (desktop 100); accessibility 100 both | L3c already removes the auto-rotating cloud; animate only on interaction | S |
| SEC-3 | T-SEC1 | minor | variables.tf:27-31 default 2 but live has none and description says -1 | default -1 until quota raised | S |
| SEC-4 | T-SEC1 | minor | main.tf:95-103 Lambda role has S3 Get/List, PSR_BUCKET unused in src | Drop both statements and env var | S |
| SEC-5 | T-SEC1, T-SEC2 | minor (main session: repo is PUBLIC) | account id at tasks/chunks/done/L3_L3b.md:91 and tasks/plan.md history (8 revisions) | Mask in tree; repo private until L4; history rewrite optional (user) | S |
| SEC-6 | T-SEC1 | minor | Dockerfiles: base images by tag, e5 model without revision | Pin digest and model revision | S |
| SEC-7 | T-SEC1 | minor | ci.yml actions by tag, no dependency audit (pip-audit clean today) | Pin actions by SHA, add pip-audit step | S |
| SEC-8 | T-SEC1 | minor | no per-request log line (app.py:39-43) | One structured line per request without q | S |
| SEC-9 | T-SEC1 | minor | aws-deploy.md:151-152 thresholds, budget path, error/throttle alarms never exercised | set-alarm-state check in T-OPS3 or UNVERIFIED | S |
| ML-3 | T-ML | minor | dense_cos cache fingerprint has no device/dtype (features.py:133); GPU fp16 vs CPU fp32; serving encodes on CPU; saved_run_check reuses the cache | Rebuild dense_cos on CPU for test, re-score, report delta; add device to fingerprint | S |
| ML-4 | T-ML | minor | gate.py:9 hard-codes ltr, 0.005 margin on test; ltr_open never gated | Gate the served system on val or paired CI, fixed baseline | S |
| ML-5 | T-ML | minor | 0.8339 vs 0.83 easy to over-read (ltr-dense 0.008 on whole list) | README wording: different convention, no jp, compressed scale | S |
| ML-6 | T-ML | minor | R2 audit shares on 40 queries have no CI (SE ~0.07 for top-1), groups ~5 queries | Paired bootstrap CIs; call it a direction check | S |
| ML-7 | T-ML | minor | config.COMPARISONS has no ltr-dense or dense-hybrid pair; reviewer computed ltr-dense +0.0113 [0.0096, 0.0130] | Add the pairs and re-run psr eval | S |
| ML-8 | T-ML | minor | prepare.py:82-84 keeps only products judged for some query, so the "full catalogue" is judged inventory | Say so in data_card and README limits | S |
| ML-9 | T-ML | minor | ltr.py:50 early-stops on LightGBM ndcg@10 (IDCG=0 counts 1) while grid uses project metric; best config at grid edge on all axes | Custom feval or note; widen grid or call untuned | S |
| ML-10 | T-ML | minor | reports stamped by different dirty SHAs (metrics 17b6298-dirty, review ddcdd26-dirty, ltr_meta 283224e) | Re-run on a clean tree at ship time or note code unchanged | S |
| RAG-6 | T-RAG | minor | bm25.py:74 silently drops OOV tokens; demo_index.py:180 serves an all-unknown query dense-only with no signal; 6.4% of test queries have an OOV token | Edit-distance-1 correction for unknown tokens only | S |
| RAG-7 | T-RAG | minor (verified) | "64gb" vs "64 gb" different tokens (~1% of queries) | Split number+unit in tokenize using UNITS; number_match feature | S |
| RAG-8 | T-RAG | minor | Spanish: 26 stopwords, no stemming, n/ñ collide; es recall not below us | None now; same plural strip if RAG-5 lands | S |
| SAN-1 | T-SEC2 | minor | Personal e-mail and full name in commit author metadata (not in any file); repo already public | Accept, or use the GitHub noreply address for future commits; history rewrite not recommended | S |
| SAN-2 | T-SEC2 | minor | AWS account name, SSO profile and AdministratorAccess role named in STATE.md:596 and tasks/chunks/done/L3_L3b.md:15, next to the account id (SEC-5) | Redact name and id in the tree with SEC-5 | S |
| SAN-3 | T-SEC2 | minor | docs/data_card.md:9 says only the fixture sample is committed from ESCI; reports/review_queries.parquet and reports/judge_labels.parquet also carry ESCI-derived text and ids | List them in the data card with the Apache-2.0 notice | S |
| SAN-4 | T-SEC2 | minor | No LICENSE or NOTICE at the repo root of a public repo | Owner picks a code licence; one-line ESCI NOTICE | S |
| API-3 | T-API | minor | dense.py:48 raises SystemExit per request via demo_index.py:137; only the load path catches it; repro shows it escapes as CancelledError | Convert to IndexUnavailable/500 in _query_vectors or a handler | S |
| API-4 | T-API | minor | app.py:77 imports demo_index before the try; ImportError is a bare 500 every request, not a cached failed load | Move import inside the try | S |
| API-5 | T-API | minor | /health (app.py:131) runs the full load and blocks on the lock; no "loading" state; any anonymous /health costs a cold load | Non-blocking liveness answer; keep readiness for verify_aws | S |
| API-6 | T-API | minor | 503 has no Retry-After (app.py:101) | Add Retry-After header | S |
| API-7 | T-API | minor (measured: 4 local clients p50 693.1 ms, review.json live) | one global encode lock, no queue cap (Compose only); lru_cache no single-flight; candidates called twice per search (app.py:110-111) | One call returning both; semaphore only if T-OPS1 shows a problem | S |
| API-8 | T-API | minor | response echoes requested k even when fewer results; /explain 404 text misleading for empty-token query | Return len(results); general 404 text | S |
| API-9 | T-API | minor | no Mangum v2-event round trip, no concurrent-first-load test, no SystemExit-at-request test (test_api.py:189-190) | Add the 3 tests | S |
| QA-7 | T-QA | minor (verified) | query_slices("shoes in black") counts number_or_unit: "in" in UNITS (text.py:15) | Drop "in" or require a digit | S |
| QA-8 | T-QA | minor | negation invisible to retrieval, no test states it (see RAG-4) | Documented-limitation test | S |
| QA-9 | T-QA | minor | test_shuffled_labels_* cannot detect a label-copy feature | Recast as fit sanity check; real leak guards exist | S |
| QA-10 | T-QA | minor | test_llm.py:46 tautology: the key-leak assert is always true | Recognisable fake key, assert absent from replay, cache, logs | S |
| QA-11 | T-QA | minor | test_review audit test asserts what the all-I fake returns | Mixed labels and one missing product | S |
| QA-12 | T-QA | minor | ltr._load lru_cache not reset by api.reset_index | Clear in fixture teardown | S |
| SIMP-1 | T-SIMP | minor | text.py:6-7,28-32 strip_html/TAG_RE: no caller in src, only test_text.py:5-6 | Delete with its test | S |
| SIMP-2 | T-SIMP | minor | llm/client.py:160-177 ollama provider never called (STATE UNVERIFIED), PSR_OLLAMA_MODEL set nowhere | Delete provider, config.ollama_model, SPEC 6.1 line | S |
| SIMP-3 | T-SIMP | minor | client.py:200-204 cost_usd + config.llm_prices always None (prices never set) | Delete with its test | S |
| SIMP-4 | T-SIMP | minor | agreement.py:42-43 cohen_kappa wrapper used only by tests | Tests call kappa_from_counts directly | S |
| SIMP-5 | T-SIMP | minor | config.py:63-64 PSR_GATE_MARGIN env and cli --margin: two knobs for one value | Keep the flag | S |
| SIMP-6 | T-SIMP | minor | publish.py S3 branch: nothing reads it (Lambda ships model in image; PSR_BUCKET unused, SEC-4) | Keep local: target, drop s3 until a consumer exists (SPEC P6, user decides) | S |
| REL-5 | T-REL | minor | metrics.per_query: unknown label -> NaN gain -> NaN ndcg not marked excluded (review._summary raises, run.py does not) | Raise on unknown labels and NaN locale | S |
| REL-6 | T-REL | minor | demo.json recall and latency include queries the demo answers with nothing (near-0 ms samples); all-OOV bm25 rows ranked by product_id, uncounted | Filter empty-token queries, report n_skipped_empty | S |
| REL-7 | T-REL | minor | /search returns 200 [] for a stopword-only query with no note (seen live: "de la", emoji) | Add a note field | S |
| REL-8 | T-REL | minor | demo report and DemoIndex do not compare demo_meta data_sha with current data or ltr_meta | Raise on mismatch | S |
| DOC-9 | T-DOC | minor | index.html:60 "after a quiet spell": the 18.9 s was a new init after an apply, not idleness | Reword; T-OPS2 now has an idle measurement | S |
| DOC-10 | T-DOC | minor | metrics-and-statistics.md:56-57 says the script-gains variant was not run; R1 ran it (whole list) | Point to review.json benchmark | S |
| DOC-11 | T-DOC | minor | decision_memo.md:95 heading "online A/B test" (repo rule) | "an online test with BM25 as control" | S |
| DOC-12 | T-DOC | minor | README headline +0.0471 lacks "re-ranking judged candidates"; browser test note predates the L3b page | Add the qualifier; date the note | S |
| F-6 | T-F1 | minor | search input labelled only by aria-label + placeholder; "US"/"ES" buttons ambiguous (3.3.2) | Visible label; "US English"/"Spain Spanish" | S |
| F-7 | T-F1 | minor | button text swaps and aria-expanded flips ("Hide reasons, expanded") | Stable name, aria-expanded carries state | S |
| F-8 | T-F1 | minor | list-style:none drops list semantics in Safari; rank number repeated | role="list", aria-hidden on visible number | S |
| F-9 | T-F1 | minor | control borders about 1.65:1 (app.css:1,15); L3c --rule about 1.3:1 (1.4.11) | --mute or --ink for control edges | S |
| F-10 | T-F1 | minor | reduced-motion read once at load (app.js:4) | Read matchMedia at use | S |
| F-11 | T-F1 | minor | CI plot is a div grid with sr-only text | Real table with caption in details | S |
| F-12 | T-F1 | minor | .nav hidden at 760 px and below (app.css:105) | Keep the two links on phones | S |
| F-B2 | T-F1 | minor (Lighthouse, live) | /favicon.ico 404 is the console error (best practices 96); no text compression (about 33 KiB), static files without cache lifetime | Inline favicon link or route; gzip middleware; cache headers on /static | S |
| F-B3 | T-F1 | minor (live, 375 px) | "Back to search" link is under 24 px (2.5.8); no horizontal overflow at 375 px; Tab order input, Search, US, ES, chips, result buttons with visible rings; Enter searches | 24 px minimum target in L3c | S |

## R1: how far from the published baseline, on matched terms

Sources: the ESCI paper (arXiv:2206.06588, Table 4 and section 5) and the esci-data repository's
`ranking/` scripts and README (URLs in `reports/review.json` `published`). The published 0.83
(README) is the released test split, us + es + jp pooled, scored by terrier `trec_eval -c -J -m
'ndcg.1=0,2=0.01,3=0.1,4=1'`: the **whole judged list** (no cutoff), with Substitute 0.01 and
Complement 0.1 (swapped against the paper's S 0.1 / C 0.01). The model is a fine-tuned
query-product cross-encoder on query + title (ms-marco-MiniLM-L-12-v2 for us,
all-mpnet-base-v1 for es/jp). Our headline 0.742 is NDCG@10 with paper gains, us + es.

Re-scored on matched terms (`benchmark`, `all` = us + es, 11,373 test queries, 95% CIs):

| System | NDCG@10, paper gains | Full list, paper gains | Full list, script gains |
|---|---|---|---|
| random order (floor) | 0.5665 | 0.7445 | 0.7129 |
| bm25 | 0.6949 | 0.823 | 0.8042 |
| dense | 0.7307 | 0.8443 | 0.8257 |
| ltr | 0.742 [0.7383, 0.7458] | 0.8511 [0.8484, 0.8538] | 0.8339 [0.8308, 0.837] |
| ltr_open | 0.7373 | 0.849 | 0.8319 |

On the script's own convention `ltr` scores 0.8339 (us 0.8318, es 0.8417) against the README's
0.83, and with full list and paper gains 0.8511 against the KDD Cup 2022 baseline's 0.8503. **Most
of the 0.742 vs 0.83 gap is the convention, not the model**: scoring the whole judged list
compresses the scale (a random order already gets 0.7445). The comparison is still not exact: the
published figures include jp, which we do not use, and the paper's Table 4 does not fit either
convention cleanly (its BM25 us 0.675 is below our random floor under the full-list convention, so
Table 4 is likely a cutoff metric; if it is @10, the cross-encoder's us 0.857 is well above our
`ltr` us 0.7438). So: no "matches the baseline" claim in the repo; "on the esci-data script's
convention, our ranker scores 0.8339, us + es only" is supportable. What the published setup has
that we do not: a query-product cross-encoder fine-tuned on the ESCI train labels. Ours uses
BM25 fields, an off-the-shelf e5-small and 20 hand-made features. Reproducibility: bm25, `ltr` and
`ltr_open` re-scored to the saved runs exactly; dense differs on 121 queries (max 0.135, mean
1.6e-05) because the saved run's queries were encoded on GPU and these on CPU (`dense_note`).

## R2: visitor-eye audit (40 queries, demo index, Gemini judge)

40 queries from `tasks/review_queries.csv`, none of them in the train, val or test splits. Each
went through `DemoIndex` (the served 50,000-product sample); the top 5 of bm25 order, `ltr` and
`ltr_open` were labelled by the Gemini judge (a direction check: kappa 0.41 against humans in
`reports/judge.json`, not human labels). 40 judge calls, 1,241 labelled pairs, 0 missing labels.

Top-5 slots (200 per system), `reports/review.json` `audit`:

| System | Exact | Substitute | Complement | Irrelevant | Top-1 Exact |
|---|---|---|---|---|---|
| bm25 | 0.455 | 0.24 | 0.1 | 0.205 | 0.5 |
| ltr | 0.49 | 0.21 | 0.05 | 0.25 | 0.575 |
| ltr_open | 0.53 | 0.255 | 0.05 | 0.165 | 0.725 |

Exact share by query group (`by_group_exact_share`):

| Group | bm25 | ltr | ltr_open |
|---|---|---|---|
| common (10) | 0.76 | 0.76 | 0.8 |
| hard (8) | 0.175 | 0.25 | 0.25 |
| spanish (8) | 0.725 | 0.7 | 0.825 |
| long_tail (6) | 0.1 | 0.2333 | 0.2 |
| absent (4) | 0.15 | 0.25 | 0.25 |
| misspelled (4) | 0.55 | 0.5 | 0.6 |

Causes of the Irrelevant slots (`causes_of_I`): bm25 coverage 29 / ranking 12; `ltr` coverage 40 /
ranking 10; `ltr_open` coverage 27 / ranking 6; retrieval 0 for all three. How a cause is given
(`review.attribute`): *ranking* if the judge found an Exact product among the system's own top 15
that it did not show; else *retrieval* if one of up to 5 probes (sample products outside the
served 100 with the most query words in the title) is Exact; else *coverage*. Ranking and
retrieval are lower bounds, coverage an upper bound. The probes match on the query's own words, so
they miss what the retriever misses on a misspelling ("bluetoth headphnes": all 15 judged pairs
without an Exact, labelled coverage, yet 63 US sample titles contain both "bluetooth" and
"headphone"). Probes also favour the query's words, so "dog food no chicken" probes are chicken
dog foods, while 25 of 39 "dog food" titles in the US sample do not say chicken. Both are
retrieval failures counted as coverage (title counts by hand from `indexes/demo/products_us.parquet`,
not in a report). Retrieval 0 means "not found by a lexical probe", not "never happens".

Side by side: labels of the top 5 in rank order (E Exact, S Substitute, C Complement, I
Irrelevant), the `ltr_open` top result (cut to 50 characters), and the causes of each system's I
slots.

| id | group | query | bm25 | ltr | ltr_open | ltr_open #1 | causes of I |
|---|---|---|---|---|---|---|---|
| 1 | common | usb c cable | SEEIS | EESSE | EEESS | Apple Lightning to USB-C Cable (1 m) | bm25:ranking |
| 2 | common | wireless earbuds | EEEEE | EEEEE | EEEEE | Wireless Earbuds for Sports KL1 |  |
| 3 | common | running shoes men | EEEEE | EEEEE | EEEEE | ASICS Men's Gel-Venture 7 Running Shoes, 11.5, Ele |  |
| 4 | common | coffee maker | ECECE | EECEC | EECEE | Mr. Coffee 12-Cup Coffee Maker, Black |  |
| 5 | common | iphone 13 case | SECIC | ECSII | ECSII | Lex Altern Case Compatible with iPhone 13 Pro 12 M | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 6 | common | yoga mat | EEEEE | EEEEE | EEEEE | Yoga Mat Eco Friendly TPE Non Slip Yoga Mats By SG |  |
| 7 | common | led desk lamp | EESSE | EEEES | EEEES | PHIVE LED Desk Lamp, Architect Clamp Task Table La |  |
| 8 | common | water bottle | EEEEE | EEEEE | EEEEE | #za - 20oz Hashtag Stainless Steel White Water Bot |  |
| 9 | common | laptop backpack | EEEEE | EEEEE | EEEEE | School Backpack Vintage Canvas Laptop Backpacks Me |  |
| 10 | common | bluetooth speaker | CEEEE | SEESC | EESES | Bluetooth Alexa Speaker for Smart Home - Wireless, |  |
| 11 | hard | shampoo without sulfates | EESSS | EEESE | EEEES | Curl Care by The Curl Company Sulphate-Free Shampo |  |
| 12 | hard | dog food no chicken | IIIII | IIIII | IIIII | Purina ONE Natural Dog Food, SmartBlend Chicken an | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 13 | hard | 64gb micro sd card | CCCCS | SSSSS | SSSSS | HTONM 1TB Micro SD SDXC 1024GB Memory Card High Sp |  |
| 14 | hard | 2 inch binder | SSSSS | ISIII | SSSSS | Emraw Super Great 1/2" 3-Ring View Binder with 2-P | ltr:coverage |
| 15 | hard | 1/4 inch drill bit | ICIIS | IEIII | EIIII | Vermont American 13166 Black Oxide Fractional Exte | bm25:ranking; ltr:ranking; ltr_open:ranking |
| 16 | hard | 32 oz stainless steel water bottle | ECEEE | EEEES | EEEES | ALBOR Insulated Water Bottle with Straw - 32 oz Wa |  |
| 17 | hard | samsung galaxy s21 screen protector | EIIII | EIIII | EIIII | [2 Pack] Galaxy S21 Privacy Screen Protector Tempe | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 18 | hard | anker power bank 20000mah | SSSSI | SSIII | SSISI | Anker PowerCore 13000 Portable Charger - Compact 1 | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 19 | spanish | funda movil samsung | EEEES | EIIII | EIEEE | Reifen-Markt Hard Cover - Funda para teléfono móvi | ltr:ranking; ltr_open:ranking |
| 20 | spanish | zapatillas running mujer | ISSSE | SEEES | ESEEE | Zapatillas Deportivas Mujer Antideslizante Running | bm25:ranking |
| 21 | spanish | cafetera italiana | EEEES | EEEES | EEEES | Bialetti Moka Express Cafetera Italiana Espresso,  |  |
| 22 | spanish | auriculares inalambricos | EEEEE | EEESE | EEEEE | IMAXDR Auriculares-1 |  |
| 23 | spanish | mochila escolar | EEEES | EEEEE | EEEEE | WYCY Mochila escolar para niñas Mochilas escolares |  |
| 24 | spanish | lampara de escritorio led | EEEEE | EEEEE | EEEEE | Lámpara Escritorio LED TaoTronics Flexo Escritorio |  |
| 25 | spanish | botella de agua sin bpa | EEEEE | EEEEE | EEEEE | Grsta Botella Agua - Botella de Agua Deportes 1L B |  |
| 26 | spanish | cargador usb c rapido | SECSS | SCESC | ESCSS | BBABBT Enchufe del Cargador USB - Enchufe Adaptado |  |
| 27 | long_tail | replacement filter for brita pitcher | SIISS | SIISI | SIISS | Brita Longlast Everyday Water Filter Pitcher, Turq | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 28 | long_tail | gift for dad who loves fishing | IIIII | SEEEC | ECISE | LED Flashlight Glove Gifts for Men Father Day Outd | bm25:ranking; ltr_open:ranking |
| 29 | long_tail | waterproof hiking boots wide toe box | SSSSI | ISIIS | SSSSS | Bearpaw Brock Men's Hiking Boots - 1875m Black/Gre | bm25:coverage; ltr:coverage |
| 30 | long_tail | dinosaur birthday party decorations for kids | CEICC | EESIC | ECSEI | HEETON Three Rex Cake Topper Dinosaur Birthday Cak | bm25:ranking; ltr:coverage; ltr_open:coverage |
| 31 | long_tail | ergonomic mouse for small hands | ESCCS | SSSES | SSSES | Perixx PERIMICE-713L, Wireless Ergonomic Left Hand |  |
| 32 | long_tail | 10 inch pre seasoned cast iron skillet | SSSES | SESSS | ESSSS | Uno Casa Cast Iron Skillet Set - 2-Piece Set 10 In |  |
| 33 | absent | tesla model 3 floor mats | EEESS | EEEEE | EEEEE | TeslaShields Custom Fit All-Weather Floor Mats Set |  |
| 34 | absent | harley davidson exhaust pipe | IIIII | IIIII | IICII | Harley-Davidson Men's Chase Athletic Motorcycle Hi | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 35 | absent | steinway grand piano | SIIII | IIIII | IISII | Oval Keychain, Grand Piano, Personalized Engraving | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 36 | absent | sourdough starter live culture | SISSS | IISSI | SSISS | Cultures for Health Kefir Starter Culture / No Mai | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 37 | misspelled | bluetoth headphnes | IIIII | CSIIS | CSICI | Sunmns 6 Pairs Silicone Eartips Eargels Ear Tips G | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 38 | misspelled | iphone chargr cable | EEEEE | EIEEI | EEEEE | SHARLLEN iPhone Charger Cable (3 Pack 3FT) Fast US | ltr:ranking |
| 39 | misspelled | wireles mouse | IEECE | ESCES | EESCC | Wireless Mouse, 2.4G Noiseless Mouse with USB Rece | bm25:ranking |
| 40 | misspelled | zapatilas deportivas | ECCEE | EEEEE | EEEEE | Nike Wearallday, Zapatillas Deportivas, Negro, 27  |  |

What the table shows:
- Common and Spanish queries are mostly fine in all three (Exact 0.7-0.83).
- **Negation is not understood**: "dog food no chicken" is IIIII in every system and the top hit is
  a chicken dog food. Units and model numbers are weak: "64gb micro sd card" returns 1 TB cards
  (Substitute), "anker power bank 20000mah" returns 13,000 mAh, "1/4 inch drill bit" has one
  Exact in five. Hard-query Exact share is 0.175-0.25.
- **Misspellings**: BM25 has no fuzzy matching; "bluetoth headphnes" is IIIII for bm25 and gets
  ear tips from the rankers (the dense side). "wireles mouse" and "zapatilas deportivas" recover
  through the dense side.
- **`ltr` has its own ranking failures that `ltr_open` mostly fixes**: "funda movil samsung"
  EIIII (`ltr`) vs EIEEE (`ltr_open`); "iphone chargr cable" EIEEI vs EEEEE. This is the
  train/serve skew found in M ("parque de bolas"), seen again on new queries.
- **Absent products**: "harley davidson exhaust pipe" and "steinway grand piano" are all I with
  no signal that nothing fits; the page shows five confident wrong results.

UI complaints mapped to the four causes:

| Complaint (source) | Cause | Evidence |
|---|---|---|
| L3b page shows the method before showing that search got better (Decision log 2026-12-14, recruiter-eye review) | UI | Layout order; the ranking is not involved. L3c "Design rules" already reorder the page. |
| "parque de bolas": two books at #4 and #5 under `ltr` (Decision log 2026-12-14) | ranking | Train/serve skew in rank and `n_candidates` features; R2 shows the same pattern on new queries (`ltr` I share 0.25, ranking 10 slots; `ltr_open` 0.165, ranking 6). |
| 49-56% of top-5 slots unjudged on the demo (M3) | not a bad result; measurement | Unjudged is not wrong: the judge labels them here, and only 0.165-0.25 of slots are I. The page should not show "Not judged" as if it were a miss. |
| Five confident wrong results for a product the sample does not have (R2 "absent") | coverage (and a UI gap) | No Exact in candidates or probes for "harley davidson exhaust pipe", "steinway grand piano"; the page has no "nothing close" state. |
| Misspellings and negation ("bluetoth headphnes", "dog food no chicken") | retrieval | Matching products are in the sample (title counts above) but not in the served 100; BM25 has no fuzzy match and no query understanding for "no". |
| Known breaks in L3c (decoration, fonts that never load, rotating cloud, `href="#"`) | UI | Styling and markup only; L3c removes them. |
| First call after a fresh image took 51 s (R.md, why) | UI / operations | Cold start; measured again in T-OPS2. |

## R3: train/serve skew and the cost of the full catalogue

**(i) BM25 statistics, demo vs full index** (`skew.bm25_demo_vs_full_index`, the 1,195 test
queries the demo covers, served candidates): median Spearman per field bm25_all 0.9993, title
0.9994, bullets 0.9997, brand 1.0, desc 0.9999; no query below 0.9 in any field. With full-index
BM25 features in place of the demo's, `ltr` keeps 0.9702 [0.966, 0.9742] of its top 5
(`ltr_top5_overlap_full_bm25`). The rebuilt features reproduced the served scores (0 mismatches).
The sample's own IDF and lengths are not what goes wrong.

**(ii) What a visitor gets: setting (b) on the demo** (`skew.setting_b_on_demo` vs
`setting_b_full_index_same_queries`, same 1,195 queries, top 5, `all`):

| System | Exact, demo | Exact, full index | Top-1 Exact, demo | Top-1 Exact, full | Unjudged, demo | Unjudged, full |
|---|---|---|---|---|---|---|
| bm25 | 0.4089 | 0.2671 | 0.5172 | 0.3766 | 0.322 | 0.5816 |
| ltr | 0.4624 | 0.3059 | 0.5925 | 0.4285 | 0.3028 | 0.5682 |
| ltr_open | 0.4924 | 0.3474 | 0.6226 | 0.4661 | 0.2382 | 0.4924 |

`ltr_open` minus `ltr`: on the demo Exact +0.03 [0.0214, 0.0387], top-1 Exact +0.0301 [0.01,
0.0502], Irrelevant +0.0134 [0.0087, 0.0182]; on the full index Exact +0.0415 [0.0331, 0.0497],
top-1 Exact +0.0377 [0.0184, 0.0569]. The skew that matters is the **sample's make-up**, not its
statistics: half of the 50,000 products are these queries' own judged candidates, so the demo
shows more Exact and fewer unjudged slots on them than the full catalogue would (Exact 0.4624 vs
0.3059 for `ltr`). The demo flatters the system on test queries; R2's new queries are the fairer
view of the page.

**(iii) Cost of serving the full catalogue** (`cost`, local WSL2 CPU, not deployed): on disk the
demo index is 156.6 MB; the full catalogue needs BM25 987.6 MB, dense 482.8 MB (fp16) and
products 261.2 MB. Load: demo 0.91 s, about 356 MB RSS; full 10.87 s, about 2,966 MB RSS (RSS is
approximate; the dense fp32 array alone is 952 MB). Retrieval without query encoding, 200
queries: demo p50 9.7 ms / p95 24.3 ms; full (482,105 us + 167,761 es products) p50 37.9 ms / p95
65.5 ms. Image: current Lambda image 4,001.1 MB, full-catalogue estimate 5,576.1 MB against the
10 GB limit. The deployed function peaked at 1,879 MB of its 3,008 MB (`reports/aws_live.json`),
so the full catalogue needs memory raised to roughly 5 GB or more, and about 10 s more load on
each cold start.

Options:
- **Global IDF on the sample.** Measured gain is close to nothing: features already correlate
  0.999 with the full index and `ltr` keeps 97% of its top 5. Not worth the work.
- **Full catalogue.** Removes the flattering sample and lets any query find any ESCI product. Cost:
  image +1.6 GB (estimate 5,576.1 MB, inside 10 GB), memory 3,008 MB to about 5 GB or more (Lambda
  cost per second rises with it), cold-start load about 11 s against under 1 s, retrieval p95 65.5
  ms against 24.3 ms. Not measured on Lambda.
- **Keep the sample and say so.** No cost. The page must say the demo is a 50,000-product sample
  and that test-query results there look better than the measured system (R2 and T-DOC cover the
  wording).

## Phase 3: operations and live checks

**T-OPS1 live API probe** (`reports/review.json` `live`): 20 edge probes against the function URL,
0 failed: empty, blank and 1,000-character queries, k 0 and 101 and an unknown locale answer 422;
POST answers 405; `/docs`, `/openapi.json` and `/metrics` answer 404; an emoji-only query and
Spanish stopwords ("de la") answer 200 with no results; accents and emoji with a word answer 200.
Content-Security-Policy, X-Content-Type-Options, Referrer-Policy and Strict-Transport-Security are
on every answer (200, 404, 405, 422). 429 was not provoked on purpose. Local concurrency on the
real demo index (in-process app, CPU, not the Lambda): 4 clients x 200 distinct test queries, 800
requests, 0 errors, p50 693.1 ms, p95 1,007.2 ms, 5.5 requests/s. Under 4 clients the median is
several times the single-client latency because query encoding runs under one lock (API-7); on
Lambda each environment serves one request at a time, so this matters for the Compose API only.

**T-OPS2 cold start** (`reports/review.json` `observations`): first requests of the day at
12:10 UTC: page 1.592566 s, first search 21.203165 s (the index and e5 load inside that request, API-2),
next search 0.313348 s. During the wait the page shows "Loading results" with no timeout (F-5). Not
done: the Init/Duration split from CloudWatch and confirming the idle period (no AWS login in
this session; the AWS CLI needs `aws sso login --profile psr` by the user).

**T-OPS3 drift, cost, runbook**: not done, same reason (`terraform plan`, Cost Explorer and alarm
state need the AWS login). `terraform fmt -check` and `validate` pass locally.

**T-F1 frontend, findings only** (input to L3c): Lighthouse 12 on the live page with Playwright's
Chromium: mobile performance 90, accessibility 100, best practices 96; desktop 100 / 100 / 96.
The mobile performance loss is the rotating cloud's endless animation loop (F-B1), which L3c
removes; the best-practices loss is a `favicon.ico` 404 (F-B2). At 375 px: no horizontal
overflow, keyboard Tab order is search box, Search, US, ES, examples, result buttons, all with a
visible focus ring; Enter runs a search; one target below 24 px (F-B3). `ecc:a11y-architect`
added F-1 to F-12 (no blocker). Chrome DevTools MCP could not start (no Chrome in WSL), so the
browser checks used Playwright's cached Chromium and Lighthouse through npx.

**T-CI**: GitHub Actions `ci` green on main for the last 5 pushes, including the R Phase 1 commit;
`terraform fmt -check`, `terraform validate` and `actionlint` pass locally; base gate at
Checkpoint A (153 passed) and again at Checkpoint B.

## R STOP: decisions for the user (in this order)

1. **Chunk F scope** (draft `tasks/chunks/F.md`). Recommendation: F0 (account id, DOC-1), F1
   (silent-failure fixes and the six missing tests), F2 (tokenizer: plural/`'s`, negation, units,
   spelling; candidates 100 -> 200 with `ltr_open` retrained), F3 (the ML-1 control and the ML-2
   re-count), F4 (load at init, 429 wording, Terraform/IAM cleanups). F5, fine-tuned e5 (RAG-3),
   is the biggest lever on the measured NDCG but costs a GPU run and a retrain: choose it now or
   after F2's numbers. A query-product cross-encoder feature only after F5.
2. **After F**: re-run R2 on `tasks/review_queries.csv` (about 40 Gemini calls) and R1/R3 where F
   changed retrieval or features; before/after in this file.
3. **The M STOP** (`ltr` or `ltr_open` on the demo): wait for F3. R2 favours `ltr_open` on new
   queries (Exact 0.53 vs 0.49, Irrelevant 0.165 vs 0.25, 40 queries, no CI), and so does
   setting (b), but ML-1 may explain part of the gain.
4. **L3c** inputs from R (for the L3c plan, not edited here): DOC-1/3/4/9 page wording; F-1 to F-12
   and F-B1 to F-B3 (status messages, `lang="es"`, focus after search, cloud alternative, loading
   and timeout, labels, contrast of control edges, list semantics, the CI table, phone nav,
   favicon, target size); R2 "absent" queries need a "nothing close" state.

Also now: the repo is public and holds the AWS account id (SEC-5, SAN-2). Recommendation: mask it
in the tree, make the repo private until L4, and decide on a history rewrite before L4.
