# Chunk R: whole-pipeline review before the UI work (after M3, before the M STOP and L3c)
Model: Opus (main session). One session; if context runs short, commit at Checkpoint A and
resume Phase 2 in the next session with the same starting prompt.
Why (2026-12-16): before the page is redesigned, check that the system under it is right and good
enough. Three things the M3 numbers raised: (1) the dataset's own published baseline for this task
is nDCG 0.83 (fine-tuned cross-encoders, query + title; esci-data README), the KDD Cup 2022 baseline
0.8503 and the winner 0.9043 (Amazon Science blog), against our best 0.742 NDCG@10, and nobody has
checked how comparable those numbers are; (2) recall@100 is 0.641, so about a third of Exact
products never reach the ranker; (3) the demo is not the measured system (50,000-product sample,
half from 1,195 test queries' candidates, its own BM25 statistics; 49-56% of top-5 slots
unjudged), and the first call after a fresh image took 51 s. R measures and reviews; it does not
fix. Fixes are chosen at the R STOP and planned as their own chunk.

### Decisions (Decision log, dated, before R1)
- **Measure and review only.** No change to code under `src/`, models, the image or AWS in R, with
  one exception: a leaked secret or an exploitable hole is reported at once and fixed with the
  user's OK, before anything else. Small measurement code (a cutoff option, an audit command) is
  allowed, with tests, because the numbers must come from code.
- **The M STOP waits for R.** R2 and R3 can change which model the demo should serve.
- **L3c is not touched.** The user is rewriting its UI plan; R's frontend findings (T-F1) go to that
  plan as input, with no page edits.
- **New numbers go to reports by code.** `reports/review.json` (new report): R1 `benchmark`, R2
  audit summary, R3 `skew`, T-OPS `live`. Published numbers from papers/blogs go in a `published`
  block, copied by hand, each with its `source` URL (same rule as `aws_live.json` `observations`).
- **Owner per job:** main session (Opus) for R1-R3 (coupled: features, candidates, evaluation) and
  every `aws`/`terraform` command; reviewers run as Sonnet subagents, read-only, at most 3 per wave;
  `gatecheck` (Haiku) runs gates. Subagents never commit, push or edit `STATE.md`.
- **Cost:** no GPU job, no training. One small Gemini judge run in R2 (about 40 queries x up to 15
  distinct products, about 40-60 calls). AWS: a few dozen live calls and read-only
  `terraform plan` / Cost Explorer.

### Phase 1: measure (main session)
- [ ] **R1 Research: fair comparison with the published baseline.**
  Read the ESCI paper's baseline section (arXiv:2206.06588, via Firecrawl) and the esci-data
  `ranking/` scripts: cutoff (full list or @10), gains (paper E1/S0.1/C0.01 vs the script's
  swapped S/C), locales (theirs include jp), split, input fields. Re-score our test runs the
  same way (`evaluate/metrics.py` with a cutoff option; models and `features_test` as they are)
  for bm25, dense, ltr, ltr_open, us/es/all.
  Accept: `reports/review.json` `benchmark` has our numbers under both conventions with CIs and the
  `published` block; one paragraph in `tasks/review.md` says how far apart we are on matched terms
  and what the published setup has that we do not (a fine-tuned query-product model).
  Check: hand-worked test for the full-list nDCG on 2 queries; base gate.
- [ ] **R2 Visitor-eye audit (search relevance + data teams).**
  A committed list of about 40 queries a visitor would type, not taken from the test set: 10
  common, 8 hard (negation, units, brand), 8 Spanish, 6 long-tail, 4 likely absent from the 50k
  sample, 4 misspelled. The user may add queries before the run. Each goes through `DemoIndex` on
  the real demo index with bm25 order, `ltr` and `ltr_open`; top 5 side by side. The Gemini judge
  labels the distinct (query, product) pairs (a direction check, kappa 0.41). Every bad result
  gets one cause: coverage (the sample has nothing good), retrieval (good products exist in the
  sample but are not in the top 100), ranking (in the top 100, ranked low), or UI (correct but
  shown badly).
  Accept: `reports/review_queries.parquet` (per slot) and a summary in `reports/review.json`; a
  readable side-by-side table in `tasks/review.md`; the user's UI complaints mapped to the same
  four causes. Check: resumable (judge cache), 0 missing labels reported; base gate.
- [ ] **R3 Train/serve skew, measured (ML engineering).**
  (i) For the test queries the demo covers (1,195), features from the demo index vs the full
  index for the same products: rank correlation per `bm25_*` feature. (ii) Setting (b) re-run on
  the demo index itself (what a visitor gets), `ltr` vs `ltr_open`. (iii) Cost of serving the full
  catalogue instead of the sample: index and embedding sizes on disk and in RAM, image size against
  the 10 GB Lambda limit, cold-start load estimated from the local load time (not deployed).
  Accept: `reports/review.json` `skew` block; one paragraph per option (global IDF on the sample /
  full catalogue / keep) with measured costs. Check: base gate.

**Checkpoint A** (main session): R1-R3 numbers in `STATE.md`; `gatecheck` runs the base gate and
`tests/test_docs.py`; commit and push. Findings so far go into the reviewer prompts below.

### Phase 2: team reviews (Sonnet subagents, read-only, waves of 3)
Each reviewer gets the files in scope, the SPEC sections, the Checkpoint A findings and the question
below. Each returns findings as id / severity (blocker, major, minor) / evidence (file:line or
command output) / proposed fix / size. The main session checks every blocker and major against the
code before it goes into `tasks/review.md`.
- Wave 1
  - [ ] **T-ML** `ecc:mle-reviewer`: data split, leakage, label handling (unjudged = I), grid and
    early stopping on val, evaluation settings (a)/(b), reproducibility from saved models.
  - [ ] **T-RAG** `ecc:rag-pipeline-reviewer`: retrieval (BM25 fields, e5 prefixes, RRF), recall
    ceiling, R1-R3 results; what would raise recall and NDCG most for the effort.
  - [ ] **T-SEC1** `ecc:security-reviewer`: `serve/`, `deploy/` (Dockerfiles, Terraform, IAM,
    `kill_switch.py`, `verify_aws.py`), `.github/workflows/`; public surface, IAM least
    privilege, input limits, headers/CSP, worst-case cost of a flood.
- Wave 2
  - [ ] **T-SEC2** `ecc:opensource-sanitizer`: full git history and tree for secrets, keys, the
    account id, e-mail and other PII before the repo goes public (L4). Main session also runs
    `uvx pip-audit` on the `cpu` group and `git log --all -- .env` (must be empty).
  - [ ] **T-API** `ecc:fastapi-reviewer`: `serve/app.py`, `demo_index.py`, `lambda_handler.py`:
    locking, failed-load behaviour, validation, error paths, thread safety under concurrency.
  - [ ] **T-QA** `agent-skills:test-engineer`: which important behaviour has no test (serving vs
    training feature parity on real data, model load failure, Spanish accents and empty-token
    queries, open-table resume); tests that pass without checking anything.
- Wave 3
  - [ ] **T-REL** `ecc:silent-failure-hunter` on `serve/`, `evaluate/`, `rank/`, `retrieval/`:
    swallowed errors, fallbacks that hide a wrong answer.
  - [ ] **T-DOC** `ecc:comment-analyzer`: README, `docs/decision_memo.md`, `docs/notes/*`, page
    copy: every claim against `reports/*.json` and against what the demo actually serves (does
    any text let a reader think the demo is the measured system?).
  - [ ] **T-SIMP** `ponytail:ponytail-review` on `src/`: what to delete before the repo is public.

### Phase 3: operations and live checks (main session; owns every `aws` and `terraform` command)
- [ ] **T-OPS1 Live API probe (backend + security).** Against the function URL: `verify_aws.py`;
  edge inputs (empty, 1,000-character, unicode/accents, emoji, `k` 0/101, unknown locale, POST
  where GET is expected, `/docs`, `/metrics`), the four security headers on 200/404/422/429.
  Locally on the real demo index: 4 concurrent clients x 200 queries, no 5xx, p95 recorded.
  Accept: results in `reports/review.json` `live`; each failure is a finding.
- [ ] **T-OPS2 Cold start and what the visitor sees (SRE).** After at least 30 min idle, the first
  request is `/` then `/search`, timed, and Init/Duration read from CloudWatch (settles the
  UNVERIFIED cold-start line). Note what the page shows during the wait (feeds the UI plan).
- [ ] **T-OPS3 Drift, cost, runbook (SRE).** `terraform plan` (expect no changes); month-to-date
  cost from Cost Explorer; alarms in OK; `docs/notes/aws-deploy.md` runbook steps still match
  the deployed resources.
- [ ] **T-F1 Frontend audit, findings only (frontend).** Lighthouse (accessibility, performance,
  best practices) on the live page, keyboard-only use, 375 px width, and `ecc:a11y-architect`
  (read-only) on `serve/static/`. Handed to the user's L3c UI plan; no edits. Skip findings on
  the look that L3c "Design rules" already remove (listed there under "Known breaks").
- [ ] **T-CI CI and gates (QA).** Latest GitHub Actions run on `main` green (`gh run list`); base
  gate, `terraform fmt -check`/`validate`, `actionlint` locally.

**Checkpoint B:** every task above checked, or marked not done with the reason; `gatecheck` passes.

### R STOP: findings and decisions
`tasks/review.md`: one table of all findings (id, team, severity, evidence, proposed fix, size),
blockers first, then the R1-R3 summary. The user decides, in this order:
1. Chunk F (engineering fixes): which findings, and which method for the weakest stage R found
   (retrieval is the expected one: fine-tuned e5 on the ESCI train split; a query-product
   cross-encoder score as an LTR feature if R1 shows the gap is real). R writes
   `tasks/chunks/F.md` in this file's format, from the findings; the user approves it.
2. After F: re-run R2 on the same committed query list (and R1/R3 where F changed retrieval or
   features), so the before/after comes from the same audit. It is the last phase of `F.md`.
3. The M STOP: which model the demo serves, now with R2/R3 and the re-run in hand.
4. Then L3c (`tasks/chunks/L3c.md`; its "Design rules" are written; R2 and T-F1 findings are
   added to T4-T7 where they apply, as one line each under "Inputs from R").

### Risks
| Risk | Impact | Mitigation |
|---|---|---|
| R1 shows the published setup is not comparable at all | Med | Report what differs; no "below/above" claim in the repo |
| Reviewers return long generic lists | Med | Severity + evidence required; main session verifies blockers/majors |
| Gemini overload (503) in R2 | Low | Cached and resumable; R2's other outputs do not need it |
| Live probes spend compute | Low | A few dozen calls; alarms and kill switch stay on |
| Scope creep into fixing | High | R writes findings only; fixes wait for chunk F |

Commits: Checkpoint A (R1-R3 reports + `STATE.md`), then the R STOP document; push after each.


### Skills and reviewers, in this order (one workflow skill at a time, per `CLAUDE.md`)
1. R1: `agent-skills:source-driven-development` (paper and esci-data scripts read first, cited),
   then `agent-skills:test-driven-development` for the cutoff option (hand-worked test first).
2. R2, R3: `agent-skills:incremental-implementation` with `agent-skills:test-driven-development`
   for any new function; `impl` (Sonnet) may build a fully specified piece (audit command, CSV
   reader). Review of changed code: `ecc:python-reviewer`, `ecc:silent-failure-hunter`.
3. Phase 2: the reviewers named per task, Sonnet, read-only, 3 per wave; the main session
   verifies every blocker and major against the code before it enters `tasks/review.md`.
4. Phase 3: `agent-skills:browser-testing-with-devtools` for T-F1 (Chrome DevTools MCP:
   Lighthouse, 375 px, keyboard); `ecc:a11y-architect` read-only.
5. Before each commit: `agent-skills:code-review-and-quality`, then
   `agent-skills:git-workflow-and-versioning`. Stage files by name, never `git add -A` (another
   session may have work in the tree).

### Gates
Base gate (`docs/CHECKS.md`) at Checkpoints A and B through `gatecheck`; `tests/test_docs.py`;
`terraform fmt -check`/`validate`; `actionlint`. Never `terraform apply`; never read `.env` or
print a key.

### End-of-session message (print this, filled in)
- Done: tasks checked, with commits (sha + message).
- Numbers: every new value and the `reports/*.json` key it sits under.
- Findings: count by severity; the blockers in one line each.
- Caveats: what was not run or not verified (also in `STATE.md` UNVERIFIED), and why.
- Decisions for the user: the four R STOP questions above, with a recommendation each.
- Next: the starting prompt of the next chunk (`tasks/chunks/F.md`, once approved).

### Starting prompt (paste into a new session)
```
/check
Then /build: chunk R. Follow tasks/chunks/R.md exactly: Phase 1 (R1, R3, then R2), Checkpoint A,
Phase 2 in waves of 3, Phase 3, Checkpoint B, then the R STOP. Measure and review only: no change
to served code, models, the image or AWS. The Gemini judge for R2 is approved (about 40-60
calls); stop and tell me if it errors or hits a limit. Long jobs in the background with logs.
Load the skills in the order "Skills and reviewers" gives. Stage files by name. Never read .env
or print a key; never terraform apply. End with the "End-of-session message" and stop for me.
```
