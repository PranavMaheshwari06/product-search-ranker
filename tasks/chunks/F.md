# Chunk F: engineering fixes from chunk R (draft, written at the R STOP; the user approves it)
Model: Opus (main session) for anything coupled across retrieval, features and LTR; `impl` (Sonnet)
for fully specified single-file tasks. One or two sessions; commit per phase.

Why (2026-12-16, `tasks/review.md`): R found 1 blocker, 34 major and 58 minor findings. The ones
that change what a visitor sees or what a number means:
- The page labels the measured 0.742 as "this demo" and as "full catalogue" (DOC-1, blocker).
- Retrieval loses what the ranker never sees: recall@100 0.641; the cut at 100 holds it (RAG-1:
  0.652 at 100, 0.723 at 200 on a 1,600-query sample, not in a report yet); negation words are
  deleted ("dog food no chicken" all Irrelevant in R2; RAG-4); no plural or `'s` handling (RAG-5);
  units glued or spaced do not match (RAG-7); misspellings fall to dense only (RAG-6).
- Silent wrong-answer paths in the build: stale feature arrays reused (REL-1), half-labelled judge
  file read as complete (REL-2), reports stamped with today's sha over old runs (REL-3), indexes
  never checked against data (REL-4); six mutations no test caught (QA-1 to QA-6).
- The `ltr_open` vs `ltr` comparison has an untested confound (ML-1) and a biased LLM check (ML-2):
  the M STOP needs both settled first.
- Operations: a visitor can trip the kill switch (SEC-1); no reserved concurrency (SEC-2); the
  first search loads the index inside the request (API-2: 21.203165 s idle-cold in R T-OPS2); every
  429 is shown as "paused by the cost limit" (API-1).

### Decisions (to confirm at the R STOP; logged in `STATE.md` before F1)
- Scope: phases F1-F4 below; F5 (fine-tuned e5) only if the user chooses it (L, one GPU run).
- Served code, models and the image change in F; every change is measured before and after, and
  a step that does not help is reported as such and reverted or kept off.
- Page text: DOC-1 is fixed in F0 (one wording change on the live page); the rest of the page
  work stays in L3c, which gets the T-F1 findings.
- No new dependency (a Snowball stemmer would need a Decision log line; the plural rule is plain
  Python).

### F0: before anything else (main, needs the user's OK at the R STOP)
- [ ] Mask the AWS account id, account name and SSO profile in the tree (SEC-5, SAN-2); the user
  makes the repo private until L4 (GitHub setting) and decides on a history rewrite (force push
  is blocked for Claude).
- [ ] DOC-1 page wording, then redeploy only if the user approves an image push now; otherwise it
  waits for L3c's deploy. Accept: `test_docs.py` and the page test pass.

### F1: correctness and tests (no number changes expected)
- [ ] REL-1 `features.build` uses `_fresh`; `_cached` checks length. REL-4 `meta.json` per index
  (data_sha, fields, tokenizer version, model), checked on build and load. REL-2 open labels:
  drop NaN rows, count unlabelled top-k slots. REL-3 per-run sha sidecar; raise on data_sha
  mismatch. REL-5 raise on unknown labels.
- [ ] Tests for QA-1 to QA-6 (each must fail on the mutation R used), QA-10 (real key-leak
  check), API-9 (Mangum v2 event, concurrent first load, SystemExit at request time).
- [ ] API-3/4/6: SystemExit at request becomes 503; import inside the try; `Retry-After`.
Accept: base gate; every new test fails on its R mutation (logged). Check: `ecc:silent-failure-hunter`.

### F2: retrieval and tokenizer (indexes, features, both models rebuilt)
- [ ] `tokenize`: plural and `'s` strip (RAG-5), number+unit split (RAG-7), "in" out of `UNITS`
  (QA-7); negation: the term after no/not/sin/without leaves the BM25 query and a
  `neg_term_in_title` feature is added (RAG-4). One test per rule, both locales.
- [ ] Unknown-token correction to the nearest vocabulary word, edit distance 1 (RAG-6).
- [ ] Candidates 100 -> 200 (or 300) with `ltr_open` retrained (RAG-1); measure Irrelevant share.
- [ ] Rebuild BM25 indexes, features, `ltr`, `ltr_open`; `psr eval`, `psr eval-open`, recall.
Accept: `reports/metrics.json` recall@100 and setting (b) before/after with paired CIs; NDCG@10
not below its CI; a rule that does not help is reverted and reported. Check: `ecc:rag-pipeline-reviewer`.

### F3: the model comparison the M STOP needs
- [ ] ML-1 control model: served candidates with unjudged rows dropped, scored in (a) and (b).
- [ ] ML-2: LLM check on all 150 sampled queries plus human-only on the same queries.
- [ ] ML-7 add `ltr`-`dense` and `dense`-`hybrid` to `config.COMPARISONS`.
Accept: `reports/metrics.json` blocks with CIs; one paragraph for the M STOP. Check: `ecc:mle-reviewer`.

### F4: serving and operations (image push and `terraform apply` need the user's OK each time)
- [ ] API-2 load at import in `lambda_handler.py` (still 503 on failure); API-1 429 wording.
- [ ] SEC-3 Terraform default -1; SEC-4 drop the unused S3 grant; SEC-8 one log line per request
  without `q`; SEC-1 Limits text (auto-restore only if the user wants it).
- [ ] Measure Init and Duration on a fresh image and after 30 min idle (settles the UNVERIFIED
  cold-start line).

### F5 (optional, user's choice): fine-tune multilingual-e5-small on ESCI train (RAG-3)
E positives, I/C hard negatives, train split only; re-embed, retrain, evaluate; one GPU run.

### Last phase: re-run the R audit (same committed queries)
- [ ] `psr review audit` (same `tasks/review_queries.csv`, Gemini, about 40 calls), `benchmark`,
  `skew` where F changed retrieval or features. Before/after table in `tasks/review.md`.
- [ ] Docs from R (DOC-2 to DOC-12), numbers from reports only.
**STOP (F):** the user reads the before/after, then answers the M STOP.

### Skills and reviewers, in this order
1. F1: `agent-skills:test-driven-development` (mutation first), `agent-skills:debugging-and-error-recovery`.
2. F2-F3: `agent-skills:incremental-implementation` with TDD; `agent-skills:source-driven-development`
   for bm25s/LightGBM APIs.
3. F4: `agent-skills:security-and-hardening`; `agent-skills:shipping-and-launch` before a push.
4. Before each commit: `agent-skills:code-review-and-quality`, then `agent-skills:git-workflow-and-versioning`.

### Gates
Base gate per phase (`gatecheck`), `tests/test_docs.py`, `terraform fmt -check`/`validate`,
`actionlint`. Never read `.env`; never `terraform apply` without the user's OK in that session.

### Risks
| Risk | Impact | Mitigation |
|---|---|---|
| Tokenizer change lowers NDCG@10 | Med | One rule at a time, paired CI, revert what does not help |
| 200 candidates add Irrelevant rows | Med | Measure Irrelevant share before keeping it |
| Rebuilds take hours on the laptop | Med | Background jobs, resumable, one at a time (11.8 GB RAM) |
| Scope grows into L3c | Med | Page work stays in L3c except DOC-1 |

### End-of-session message
Done (commits), Numbers (report keys, before/after), Findings closed (ids), Caveats/UNVERIFIED,
Decisions (M STOP inputs), Next (L3c starting prompt).

### Starting prompt (paste into a new session)
```
/check
Then /build: chunk F. Follow tasks/chunks/F.md as approved at the R STOP (phases listed in
STATE.md). Long jobs in the background with logs. Stage files by name. Never read .env or print a
key; image push and terraform apply only with my OK in this session. End with the End-of-session
message and stop for me.
```
