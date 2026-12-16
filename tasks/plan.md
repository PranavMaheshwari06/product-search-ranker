# L3 plan: deploy the demo to AWS, verify it, record what was measured

Chunk L3 of `STATE.md`. Read `STATE.md`, `CLAUDE.md` and `docs/CHECKS.md` first; they win over this file,
except for the model split below, which the user changed for this chunk on 2026-12-09.
Offline evaluation on a public dataset, said plainly: nothing here is a user study.

## Goal
Keep the demo reachable at a public function URL, with total spend under 10 EUR a month and a tested way
to stop it. Clear every L3 line in UNVERIFIED with a measured value, or say it stayed unverified.

## Decisions (log each in `STATE.md` Decision log, dated, before the first apply)
- Budget: 10 EUR a month for the whole project, users included. Supersedes the 2026-11-16 line (5 EUR
  total). AWS Budgets takes USD, so `budget_limit_usd = 10`, slightly under 10 EUR at any rate above 1.0.
  The kill switch fires at 80% of actual spend (8 USD).
- Account `Pranav06`, region `eu-central-1`, SSO profile `psr` (`AdministratorAccess` via IAM Identity
  Center). No access keys anywhere. `export AWS_PROFILE=psr`; the user runs `aws sso login --profile psr`.
- Alert address goes only in `deploy/terraform/aws/terraform.tfvars` (git-ignored). Never in a committed
  file, a log, or an outside service.
- Terraform state stays local (`*.tfstate` is git-ignored). Copy it outside the repo after each apply.
  Ceiling: one machine, one operator; move to an S3 backend if that changes.
- Stays public and running while the budget holds. Destroy only if the kill switch trips again and again,
  or the user decides to retire it.
- Model split for L3 only (user decision, overrides the Sonnet rule in `CLAUDE.md`): subagents that
  review or write run as Opus 5.5 where judgment matters; `gatecheck` stays Haiku.
- 2026-12-14: L3 deploys the plain page that is committed. The redesigned page (design artifact) is
  chunk L3b, after L3, before L4; the video moves to L3b. L3 also writes `docs/notes/aws-deploy.md`
  (T5.5). Both are in `STATE.md` Decision log.

## Execution model: one main session, parallel inside it
Why not several sessions: the path login, stage 1, push, stage 2, verify is sequential, and Terraform
state has one writer. Parallelism is only for work that does not touch AWS state.

- **Main session (Opus)** owns every `aws`, `terraform` and `docker push` command, `STATE.md`, README,
  decisions, STOP lines, the commit. Two `terraform` commands never run at once.
- **Background jobs** (`nohup ... > logs/<job>.log 2>&1 &`): the image build and push.
- **Subagents** (Agent tool, `model: "opus"` unless the table says otherwise): read-only reviews and
  self-contained writing. Rules for every one:
  - Spawn a wave's agents in ONE message so they run in parallel. At most 3 at a time.
  - The prompt is self-contained: the task, the exact files it may write (its ownership; no overlap with
    another agent or with main), the plan section, the gate to run, and the line "Do not commit, push,
    edit STATE.md, run terraform, or call AWS."
  - Its report is a claim, not proof: main reads the diff or output before acting on it.
  - Findings come back ranked; main fixes or logs a reason, then re-runs the check that found it.

### Models and skills per job
| Job | Agent / skill | Model | Why |
|---|---|---|---|
| Session start | `/check`, then `/build` | main | project commands |
| Security review of `main.tf`, `kill_switch.py` | `ecc:security-reviewer` | Opus | public URL, IAM, SNS policy: judgment |
| Write `deploy/verify_aws.py` and its offline test | `impl` agent with `model: "opus"`; skill `agent-skills:test-driven-development` | Opus | self-contained, measures what the README will cite |
| Review that script | `ecc:silent-failure-hunter` | Opus | a swallowed error would give a wrong number |
| Review that script for style and types | `ecc:python-reviewer` | Sonnet | checklist work |
| Adversarial check of the stage 2 plan; later of README claims against evidence | `agent-skills:doubt-driven-development` in a fresh-context agent | Opus | highest-stakes points |
| README, STATE text and `aws-deploy.md` | `ecc:comment-analyzer` | Sonnet | checklist work |
| Banned words, numbers vs reports, base gate | `gatecheck` | Haiku | mechanical |
| Terraform, provider or CLI doubt | `agent-skills:source-driven-development` | main | read the docs, do not guess flags |
| Any `.tf` or script edit | `agent-skills:incremental-implementation` | main | thin verified steps |
| Anything fails or surprises | `agent-skills:debugging-and-error-recovery` | main | root cause, one fix |
| Before the commit | `agent-skills:code-review-and-quality`, then `agent-skills:git-workflow-and-versioning` | main | |
| Launch close | `agent-skills:shipping-and-launch` | main | rollback, monitoring |
One workflow skill at a time in the main session; name it in one line when loaded. Not used: `ecc:plan`,
`ecc:prp-*`, `ecc:orch-*`, `ecc:feature-dev`, `ecc:multi-*`, `ecc:gan-*`.

### Rules for the session
- Stop at every STOP line and ask. Nothing is applied without the plan output shown and an explicit OK.
  Never `-auto-approve`.
- Anything that creates or deletes AWS resources, pushes an image, or switches the function off is named
  in one line first.
- Never print or write a credential, token or the SSO cache. Redact any that appear in output.
- Numbers in README and docs come from `reports/*.json`. Live measurements go to
  `reports/aws_live.json` first, with date, region, memory setting and how each number was taken.
- Wording: none of the words banned in `CLAUDE.md`. Say "not measured" where it is not.
- Teach as you go (the user is learning AWS). Before each AWS or Terraform step, in at most 4 lines:
  what the service or command is, what it will create or change, what the expected outcome is, what
  it costs. After it, what actually came back, in plain words, and whether it matched. Save each
  command's output (credentials and the SSO cache redacted) to `logs/l3_<step>.log` (git-ignored),
  so the learning note quotes real output, not memory. A surprise is explained, not skipped.
- Subagents never commit, push or edit `STATE.md`.

## Waves (the order of work; the critical path is bold)

### Wave 1: start of session, all at once
- **Main: T0.1 log decisions and set variables.** Edit the `STATE.md` Decision log (the lines above). Set
  `budget_limit_usd = 10` and the alert address in `terraform.tfvars`; fix its comment (it says 5 USD).
  The L3 budget STOP is already answered by the user's starting message; log it, do not ask again. Add
  one line to `STATE.md` pointing at `tasks/plan.md` (it is untracked until the Wave 5 commit, which
  includes it).
  Accept: no `REPLACE` left (`grep -c REPLACE deploy/terraform/aws/terraform.tfvars` prints 0); the file
  is not tracked.
- **Main: T0.2 identity.** User runs `! aws sso login --profile psr`. Accept: `aws sts get-caller-identity
  --profile psr` shows account 481749174318 and an `AdministratorAccess` role. `aws lambda
  get-account-settings --profile psr` shows the concurrency quota; if it is 10, set
  `reserved_concurrency = -1` (the variable explains) and log it.
- **Background: T2.1 image build**, started at once because it needs only local files:
  `docker build -f deploy/docker/Dockerfile.lambda -t psr-lambda .` log `logs/lambda_build.log`. Record the
  size (`docker image inspect`). Stop and ask if it is over 8 GB (Lambda's limit is 10 GB) or the estimated
  ECR cost (check the current price page) is over 1 EUR a month.
- **Agent 1, Opus, `ecc:security-reviewer`.** Read-only on `deploy/terraform/aws/*.tf` and `kill_switch.py`:
  public URL without auth, bucket policy, IAM scope (logs plus bucket read), SNS topic policy (source
  account condition), kill-switch role (only sets concurrency on the search function), budget-to-SNS path.
  Returns findings ranked high, medium, low.
- **Agent 2, Opus, `impl`, `agent-skills:test-driven-development`.** Owns only `deploy/verify_aws.py` and
  `tests/test_verify_aws.py`. Self-contained: stdlib plus boto3 (already a dependency; add none). It
  measures, never judges, and writes JSON where each number has a `how` string:
  - T4.1: status codes for `/`, `/health`, three `/search` queries (one Spanish), `/docs`; headers CSP,
    nosniff, HSTS, absence of CORS.
  - T4.2: REPORT lines from CloudWatch Logs (log group name from `main.tf`): Init Duration, Duration, Max
    Memory Used, plus any read-only-filesystem errors.
  - T4.3: first-call time, then 10 sequential warm `/search` calls: min, median, max, including this
    network path.
  - Pure functions `parse_report_line` and `summarize_latency` with an offline test on a real-shaped
    REPORT line and fixed timings. No kill-switch test inside it (main runs that by hand).
  - Gate: base gate. Output flags: `--function-url --function-name --profile --out`.
- **Main: T0.3 local gates.** Base gate, run in the background with a log. The last `/check` run took
  4 min 35 s against 47 s in the last logged run and the cause is unknown: if it is still slow, look at
  `pytest --durations=10` and at whether the image build is competing for CPU, and note it in STATE.md.
  Do not treat the slowdown as a failure. Then `terraform -chdir=deploy/terraform/aws fmt -check`, `init`,
  `validate`; `docker info`; the image inputs exist (`models/ltr.txt`, `models/ltr_meta.json`,
  `indexes/demo`).

### Wave 2: while the build runs
- **Agent 3, Opus, `ecc:silent-failure-hunter`**, and **Agent 4, Sonnet, `ecc:python-reviewer`**, both
  read-only on the verify script and its test. (Agents 1 and 2 are done by now, so 3 agents at most.)
- **Main:** apply Agent 1's findings with `agent-skills:incremental-implementation` (each fix has a test
  or a `terraform validate`; no open high or medium finding, or the user accepts it in the Decision log).
  Then **T1.2 stage 1 plan**, targets: S3 bucket and its configs, ECR repository and policy, budget, SNS
  topic and its policy (the budget publishes to it). The plan output decides the final target list.
  Accept: only those resources, nothing destroyed.

**STOP 1.** One stop for everything before the first apply: T0 results, review findings and what was
fixed, image size so far, stage 1 plan. User approves.

- **Main: T1.3 stage 1 apply.** Copy the state file outside the repo. Accept: `aws budgets describe-budget`
  shows 10 USD; storage resources exist. Rollback: `terraform destroy` with the same targets.

### Wave 3: push, then the service
- **Main, background: T2.2 push** as soon as the build is done and ECR exists: ECR login through `psr`,
  tag, push, read the digest from `aws ecr describe-images`. Accept: `image_uri` is
  `<repo>@sha256:<digest>`, not a tag.
- The 2-minute video script is not part of L3: it moves to L3b, so it shows the redesigned page.
- **Main: T3.1 stage 2 plan.** Digest into `terraform.tfvars`, full `terraform plan`. Accept: adds the
  function, function URL, log groups, IAM roles, alarm, kill-switch function and subscription; no
  unexpected change to stage 1 resources.
- **Agent 6, Opus, `agent-skills:doubt-driven-development`, fresh context:** given only the plan output
  and `main.tf`, finds anything that can spend money, expose data, or leave the function unstoppable.

**STOP 2.** Show the stage 2 plan and Agent 6's findings. User approves.

- **Main: T3.2 apply.** Copy the state file again. Accept: `terraform output function_url` returns a URL;
  `curl --max-time 70 <url>/health` returns 200 (the first call is a cold start; about 20 s locally, AWS
  may differ). If reserved concurrency is rejected: set `-1`, re-plan, log it. Rollback: `aws lambda
  put-function-concurrency --function-name psr --reserved-concurrent-executions 0`, or `terraform destroy`.
  The URL is not shared until Wave 4 passes.

### Wave 4: verify (one script, then the destructive test alone)
- **Main: T4.1 to T4.3** by one run of `deploy/verify_aws.py` into `reports/aws_live.json`. Nothing else
  runs while it times latency.
- **Main, in parallel with reading results: T4.4 publish path.** `uv run psr publish --target
  s3://<bucket>/models --dry-run`, then the real run; `aws s3 ls --recursive`; object versions exist.
- **Main, last and alone: T4.5 kill switch end to end.** Name it first: it switches the public URL off for
  a minute. `aws cloudwatch set-alarm-state --alarm-name psr-compute-per-hour --state-value ALARM
  --state-reason test` (tests alarm, SNS, kill-switch function). Expect reserved concurrency 0 and the URL
  answering 429. Then `terraform apply` (plan shown first) and expect the set concurrency back and 200.
- **Main: T4.6 budget notification path.** `describe-notifications-for-budget` and
  `describe-subscribers-for-notification` show the email and the SNS topic. AWS has no test budget alert,
  so delivery stays UNVERIFIED unless a threshold is crossed. Write exactly that.
- Accept: every item has a pasted value or is moved to UNVERIFIED with the reason. A failing check goes to
  `agent-skills:debugging-and-error-recovery`; no second guess before the first is measured.

### Wave 5: record, review in parallel, commit
- **Main: T5.1 memory.** If Max Memory Used is far below 3008 MB, test one lower setting (memory also sets
  CPU, so latency can get worse). Keep a change only if the numbers are no worse for the user; if changed,
  redo the GB-s arithmetic in the variable description and `STATE.md`, and re-run the verify script.
- **Main: T5.2 to T5.3.** Add the measured values to `reports/aws_live.json`; rewrite README "AWS (not
  applied yet)" into what was measured; fix the Limitations line "Latency is this laptop's CPU" and the
  "Not yet run" list; update `STATE.md` (UNVERIFIED lines cleared or reworded, Results, "Next: L3b").
- **Main: T5.5 AWS learning note** `docs/notes/aws-deploy.md`, same headings as the other notes
  (Problem, Options considered, Decision, Evidence, Limits). Write it from `logs/l3_*.log` and
  `reports/aws_live.json`, after the run, not before. Under Decision, one short section per step
  0 to 9 of the run: what the AWS service is (Identity Center, S3, ECR, SNS, Budgets, Lambda,
  function URL, CloudWatch, IAM, Terraform state), the command, what came back, what went wrong and
  the fix, the cost. Plain words, a reader who has never used AWS. Every number of 1,000 or more or
  with decimals must be in `reports/*.json`, or `tests/test_docs.py` fails; commands go in code
  blocks. Say "not measured" where it is. Add one link to it from README. It is committed with
  Wave 5.
- **In parallel, one message:** `gatecheck` (Haiku: base gate, banned words, every number in README and
  docs against `reports/*.json`, `uv run pytest -q tests/test_docs.py`), `ecc:comment-analyzer` (Sonnet) on
  the changed text, and a fresh-context Opus `agent-skills:doubt-driven-development` agent that checks each
  README and STATE claim against `reports/aws_live.json` and the command output, e.g. "kill switch tested"
  must name what was and was not exercised.
- **Main: T5.4** fix findings, re-run what found them, `agent-skills:code-review-and-quality`, then commit
  ("L3: ...", short imperative) and `git push`.

### Wave 6: launch close (`agent-skills:shipping-and-launch`)
- Rollback and stop commands in README still match; where the bill is (Billing console, monthly), the alarm
  names, the alert address; teardown runbook: empty S3 (all versions) and ECR images, then `terraform
  destroy`.
- `STATE.md` says "Next: L3b".

**STOP 3.** User reviews the live page and `docs/notes/aws-deploy.md`. L3b and L4 are separate sessions.

## Risks
| Risk | Impact | Mitigation |
|---|---|---|
| Public URL gets flooded | Cost | Concurrency cap, compute alarm, kill switch; T4.5 proves it before the URL is shared |
| Budget data arrives hours late | Overspend before the alert | The hourly compute alarm is the fast guard, the budget the slow one |
| Cold start of about 20 s | Demo feels broken | 60 s timeout set; the page says the first search is slow |
| Image larger than expected | ECR cost, push time | Size recorded in Wave 1 with a stop threshold |
| SSO session expires mid-run | Half-applied state | Re-login, re-run `plan`; Terraform is idempotent |
| Local state lost | Orphaned resources | Copy outside the repo after each apply |
| Budget create fails on billing access | Blocks stage 1 | Console fix by the account's root user: allow IAM access to billing information |
| Function URL answers 403 | Demo unreachable | Provider note in `STATE.md` UNVERIFIED; check in T3.2, fix per provider docs |
| Parallel agents edit the same file | Lost work | File ownership in each prompt; only main edits shared files |
| Agent report is wrong or over-confident | Wrong decision or number | Main verifies diff or output; numbers only from measured output |
| Opus subagents cost more | Spend on the model side | At most 3 at a time, small scoped tasks, read-only where possible |

## Definition of done
- Live URL answers `/health` and `/search`; kill switch tested end to end; budget confirmed 10 USD by
  `describe-budget`.
- `reports/aws_live.json` committed; README and `STATE.md` cite only it and the other reports.
- UNVERIFIED: every L3 line removed or reworded to what is still unknown.
- `docs/notes/aws-deploy.md` written from the run's outputs, linked from README, `test_docs.py` green.
- Base gate green; commit pushed; `STATE.md` says "Next: L3b".

## Chunk L3b: UI redesign (after L3, before L4; its own session)
Target: the design artifact "Product search ranker: demo page design" (slug
`6a28a596-7806-4654-99fa-4d44522db7fc`; read it with `read_artifact`). Only what the artifact shows;
no extra features. Skill: `agent-skills:frontend-ui-engineering`, one workflow skill at a time.

- **U0 Gap list (main).** Read the artifact; list what the built page lacks. Check what `/search` and
  `/explain` already return (keyword rank, meaning rank, reasons) before adding any endpoint. Log the
  scope in the Decision log.
- **U1 Cloud data (main).** Points for the 3D background: a fixed sample of demo products, projected
  to 3 dimensions with scikit-learn (already allowed, SPEC 7), written to a static JSON file by the
  `build-demo` step. The share of variation the projection keeps is computed and stored in
  `reports/demo.json`; the page text cites that value, not "about 11%" from the mock.
- **U2 Page (main).** `index.html`, `app.css`, `app.js` only; no inline script or style (CSP stays
  own-files-only); the cloud on a 2D canvas, drag to turn, "Pause motion", and no motion when
  `prefers-reduced-motion` is set; US/ES toggle; example chips that wrap on a phone (the mock scrolls
  sideways there: fix it); reasons bars from `/explain`; keyboard and contrast checked. "Measured" and
  "Limits" text uses only `reports/*.json` values and none of the words banned in `CLAUDE.md`.
- **U3 Checks.** Existing API tests green; a test that the page has no inline script and the static
  files are served; headless Chromium at desktop and phone widths, screenshots to `docs/img/`.
  Reviewers: `ecc:security-reviewer` (CSP, XSS in how results are written to the page),
  `ecc:a11y-architect`, `ecc:fastapi-reviewer` only if an endpoint changed.
- **U4 Deploy (main).** Rebuild the Lambda image in the background, push, read the new digest, put it
  in `terraform.tfvars`, `terraform plan` (expect only the function's image to change). **STOP:** show
  the plan; apply only after the OK. Re-run `deploy/verify_aws.py`; keep the first run in
  `reports/aws_live.json` and add the second beside it.
- **U5 Video script.** A Sonnet agent writes `tasks/video_script.md` (2 minutes, shot list, numbers
  only from `reports/*.json`); main reviews it; the user records the video.
- **U6 Record.** README screenshot and link, `STATE.md` ("Next: L4"), base gate green, commit, push.
  **STOP:** user reviews the live page.

## Starting prompt (paste into a new session)
```
/check
Then /build: chunk L3. Follow tasks/plan.md exactly (waves in order, STOP lines respected, the
STATE.md resume point is where we stopped). Teach as you go, per its "Teach as you go" rule: before
each AWS or Terraform step say what it is, what it creates, the expected outcome and the cost; after,
what came back. I run `aws sso login --profile psr` myself when you ask. Show every terraform plan and
wait for my OK before apply; never -auto-approve. Write docs/notes/aws-deploy.md (T5.5) from the
logged outputs. The UI redesign is NOT part of this session (it is L3b). Commit once at the end of
Wave 5 with the base gate green, then push.
```

## Chunk M: train the ranker on the candidates it serves (after L3b, before L3c; Opus, main session)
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

## Chunk R: whole-pipeline review before the UI work (after M3, before the M STOP and L3c)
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
1. Fixes: which findings become chunk F (planned then, one session, with its own gates).
2. Model work: whether to add a fine-tuned query-product model (cross-encoder score as an LTR
   feature, or a fine-tuned e5 for retrieval) to close the gap R1 measures. Its own chunk, GPU.
3. The M STOP: `ltr` or `ltr_open` for the demo, now with R2/R3 in hand.
4. Then L3c (its "Design rules" are written; R2 and T-F1 findings are added to T4-T7 where
   they apply, as one line each under "Inputs from R").

### Risks
| Risk | Impact | Mitigation |
|---|---|---|
| R1 shows the published setup is not comparable at all | Med | Report what differs; no "below/above" claim in the repo |
| Reviewers return long generic lists | Med | Severity + evidence required; main session verifies blockers/majors |
| Gemini overload (503) in R2 | Low | Cached and resumable; R2's other outputs do not need it |
| Live probes spend compute | Low | A few dozen calls; alarms and kill switch stay on |
| Scope creep into fixing | High | R writes findings only; fixes wait for chunk F |

Commits: Checkpoint A (R1-R3 reports + `STATE.md`), then the R STOP document; push after each.

## Chunk L3c: make the demo page explain itself (after M, before L4; its own session)
Why: the L3b page shows the method (ranks, scores, NDCG, a PCA cloud) before it shows that search
got better. A reader in 10 seconds should get: what it does, one before/after, one result in plain
words. The engineer detail stays, one scroll or one click lower. The model is whichever M chose.
The mock (design artifact "Product search ranker: demo page L3c mock", `project/Main.dc.html` and
`project/Phone.dc.html`) gives the content and its order. The look comes from "Design rules"
below: where the mock or the L3b page breaks a rule, the rule wins. No new mock round.

### Design rules (user, 2026-12-16; they override the mock and the L3b look)
The page is rewritten in T4-T7 anyway, so the rules cost no extra pass: they decide how T4-T7 are
built. Skill for Phase C: `agent-skills:frontend-ui-engineering` (one workflow skill).

**Never use (the 20):** arrows on buttons (an arrow only where it means "moved to" or "feeds", as
in a rank change or the pipeline line); "·" separators; eyebrow labels above headings; cream, beige
or off-white backgrounds; one coloured or italic word in a heading; sparkle or "AI" icons; content
in cards (boxes with border and radius); the word "quiet"; numbered sections or steps (01, 02 / 1.,
2.); pulsing "live" dots; blurred glows or gradient washes; Instrument Serif or a serif-italic
headline; cards with a coloured left or top border; three cards in a row as a feature or limits
section; pills or badges above the headline; the word "real"; any number not in `reports/*.json`
(no placeholder may ship); short punchy sentence runs ("Find by meaning. Check the words. Then
rank."); content that fades or slides in on load or on scroll; dithering or halftone dots.

**Known breaks to remove** (mock or L3b): the eyebrow "PRODUCT SEARCH · ENGLISH AND SPANISH"; "·"
in result meta, rank paths and the "a miss" chip; the bordered proof panel; result columns as
bordered rounded boxes; the green-bordered ranker column; "01"-"04" and "1."-"4." step numbers;
Limits as three columns with coloured top borders and big numbers; three accent colours (orange
keyword, blue meaning, lime ranker) and the coloured words in the H1 and lede; the mock's 71% / 63%
(placeholders); the sticky, blurred header; `.rise`, `.reveal` (`animation-timeline`), row
slide-in, bar grow and the skeleton shimmer; the auto-rotating cloud and its "Pause motion"
button; "after a quiet spell"; font names that never load (CSP has no `font-src`, so Space
Grotesk and IBM Plex never reached a browser); the `href="#"` GitHub link (the repo is not public
before L4).

**Decisions, already made (do not re-decide in the session):**
- *Reader and first job.* A hiring manager or engineer opens the link and must see, in 10 seconds,
  what it does and that it ranks better than keyword search. First screen: H1, sub, search box,
  example searches, proof sentence. Results start right under it. Method and numbers come after.
- *One visual idea: the ranked list is the page.* Results are set as ruled rows, like a table: rank,
  product title, brand, label. Movement is the only graphic: in the ranker's list each row shows
  where keyword search had it ("Keyword search: #24", or "#24 → #1" where the arrow means "moved
  to"). No illustration, no decoration.
- *Colour.* Neutral ink on a white or near-black ground, following `prefers-color-scheme`, both
  themes in CSS custom properties. One accent, used only for the ranker (its column heading, its
  rank numbers, "helped" bars, the focus ring, the Search button). Keyword search and meaning search
  are named in words and set in ink or muted ink, not colour. Start values (verify 4.5:1 in both
  themes with a computed check before Checkpoint C):
  light `--bg #ffffff --ink #16191b --mute #5b6368 --rule #dde1e3 --accent #0b6b4f`;
  dark `--bg #0f1113 --ink #e9ecee --mute #a3abb0 --rule #2a2f33 --accent #4fd1a1`.
  Labels (Exact, Substitute, Complement, Irrelevant, Not judged) are words in ink, never colour
  alone.
- *Type.* The system sans stack (`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`) for
  everything, `font-variant-numeric: tabular-nums` for figures, `ui-monospace` only for rank numbers.
  No web fonts: none load under the CSP today, they would need a `font-src` change and add a request
  on cold start, and the product titles are the content. Hierarchy from size and weight: H1
  clamp(30px, 5vw, 46px) / 650, H2 26px / 600, body 17px (16px on phone), small text 14px minimum.
- *Layout.* Phone first, then desktop at 880 px and up. One column, max width 1080 px, prose at most
  68ch. Sections differ in form: first screen (text and search), results (two ruled lists side by
  side on desktop, a two-button switch on phone), "How it ranks" (one flow line, "Keyword search +
  meaning search → merge, keep 100 → ranker orders them", where each arrow means "feeds", then the
  cloud as a captioned figure), "Measured" (one sentence, then a table inside `<details>`),
  "Limits" (a three-row table: limit, value, what it means). Rules and whitespace separate things,
  never boxes. Header: product name and two in-page links, not pinned. Footer: licence and citation.
- *Motion.* Only to show a change of state: after a search, the result points in the cloud ease to
  their places in at most 300 ms. Nothing moves on load or scroll; the cloud is still until dragged.
  Under `prefers-reduced-motion` nothing animates. Loading is a sentence ("Starting up: the first
  search after the function has been idle loads the model, {s} s in one measured start"), not a
  shimmer.
- *Copy and controls.* Full plain sentences, no slogans. Buttons say what they do: "Search",
  "Show reasons" / "Hide reasons", "Try again", "Search for thick socks". Catalogue switch: "US
  English", "Spain Spanish". The losing example says so in words: "thick socks (the ranker does
  worse here)". Touch targets at least 44 px; text readable at 390 px without zoom.
- *Security stays as built.* CSP unchanged (own files only, no inline script, style or style
  attributes; `test_security_headers_and_no_inline_code` stays green); every API value reaches the
  page through `textContent` or CSSOM; the canvas reads colours from the CSS custom properties, so
  no colour is written into markup.

**How the rules are checked:** (1) `tests/test_api.py::test_page_design_rules`, mechanical: across
`index.html`, `app.css`, `app.js` no "·", "✦", "✨"; no "→" in `index.html` outside the "How it
ranks" flow line; no `\bquiet\b` or `\breal\b` (any case) in page or script text; `app.css` has no
`animation-timeline`, `@keyframes`, `backdrop-filter`, `position:sticky`, `@font-face`, `Instrument
Serif`, `Space Grotesk`, and does have `prefers-color-scheme`. (2) `gatecheck` matches every number
in `index.html` and the copy in `app.js` against `reports/*.json`, as P8 did for the docs. (3) At
Checkpoint C the main session reviews the screenshots against the 20 items, one line each, fixes
what fails, and logs which design decisions it made and why (Decision log, one entry).

### Decisions (Decision log in `STATE.md`, dated, before T1)
- **L3b is committed first as it stands** (verified deploy, digest in `terraform.tfvars`). L3c is a
  diff on top; rollback is the L3b digest. Nothing is undone. The L3b video is not recorded: the
  script moves to L3c T9 and is rewritten for the new page.
- **Headline number:** share of test queries whose top result is human-labelled Exact
  (`rr == 1` in `reports/runs/test/*.parquet`, same judged-candidate setting as NDCG@10), per
  system and locale, with a bootstrap CI and the ltr-vs-bm25 paired difference, written to
  `reports/metrics.json` by code. The page cites that key only. No new run, no new dependency.
- **Before/after:** `/search` also returns the keyword-only (BM25) top k on the demo index, so the
  page shows "Keyword search" next to "This ranker" for the same query.
- **Labels on screen only where people judged the pair:** for the example chips, `build-demo`
  stores the ESCI labels of judged (query, product) pairs; every other result says "not labelled".
- **Example chips are chosen by a written rule** (judged coverage in both top 5s, ranker ahead),
  plus one chip where the ranker loses. The page says how the chips were chosen.
- **Cloud leaves the hero** and moves into "How it ranks" step 1 ("what meaning search sees"),
  without the variance figure in the caption (the number stays in `reports/demo.json`).
  (Open question 1.)

### Draft copy (numbers are placeholders filled from `reports/*.json`)
- H1: "Shopping search that understands what you meant."
- Sub: "Type what you want to buy, in English or Spanish. Keyword search matches your words; this
  also matches the meaning, then a trained ranker picks the order. Tested on {n} Amazon searches
  that people judged."
- Proof line: "The top result is an exact match for {ltr}% of searches, up from {bm25}% with
  keyword search alone."
- Result row: "Keyword search had this at #13. The ranker moved it to #1." Score hidden.
- Reasons: plain phrases ("Your words are in the title", "Close in meaning to your search");
  title length, candidate count and other weak signals summed as "Other signals".

### Tasks
Phase A: close L3b
- [x] **A1 Commit L3b (main).** Done: commit cc0149c, L3b marked done in `STATE.md`.

Phase B: what the page will say (backend; main session, coupled through the candidates cache)
- [ ] **T1 Top-1 Exact share.** Files: `evaluate/` (metrics or report writer), its test,
  `reports/metrics.json`. Accept: hand-example test; values equal `mean(rr == 1)` on the run files;
  CI from the existing bootstrap; `test_docs` still green. Size S. (`impl` can build it.)
- [ ] **T2 Example labels and chip rule.** Files: `serve/demo_index.py`, `tests/test_demo.py`,
  `reports/demo.json` (the rule and per-chip coverage). Accept: `examples.json` in the demo index
  holds labels for the chosen chips only; the rule is in code, not hand-picked; the losing chip is
  marked. Size M.
- [ ] **T3 `/search` adds `keyword_results` and `label`.** Files: `serve/demo_index.py`,
  `serve/app.py`, `tests/test_api.py`. Accept: BM25 top k reuses the cached BM25 scores (no
  second scoring); `label` is E/S/C/I or null; existing fields unchanged. Size S.
- [ ] **Checkpoint B:** base gate green; local API returns both lists, with labels for one chip.

Phase C: the page (`index.html`, `app.css`, `app.js` only; CSP own-files-only stays). Rewrite
the three files from the "Design rules" section; do not patch the L3b look. Delete what the rules
remove (auto-spin, "Pause motion", keyframes, sticky header, the three-accent variables).

**Behaviour rules for `app.js` (no flicker, no hang, always responsive).** Each one is checked
at Checkpoint C.
- *No flicker:* old results stay on screen, marked `aria-busy="true"` and with the list's
  `inert` set, until the new answer arrives, then they are swapped in one `replaceChildren` call.
  The loading sentence appears only if the answer takes over 400 ms (as today). Never clear the
  list first and fill it later.
- *No layout shift:* the results area, the reasons panel and the cloud canvas have a reserved
  height (`min-height` or `aspect-ratio`) before data arrives, so nothing below them jumps.
  Target: Cumulative Layout Shift (CLS) under 0.1.
- *No stale or doubled answers:* each search and each "Show reasons" call gets its own
  `AbortController`; a newer search aborts the older one (keep the `seq` check as a second
  guard). Fast clicks on five example searches end on the last one clicked.
- *No endless wait:* each request has a client timeout of 125 s (just over the Lambda's 120 s,
  so a cold start still finishes). After a timeout or a network error the page shows the error
  sentence and a "Try again" button. The search box stays usable the whole time.
- *No frozen main thread:* nothing over 50 ms runs on the main thread after a click. The cloud
  draws only when something changed (as today) and stops drawing while off screen
  (`IntersectionObserver`). Target: Interaction to Next Paint (INP) under 200 ms, Total Blocking
  Time (TBT) under 200 ms in Lighthouse at mobile settings.
- *Every state is reachable and named:* loading, results, empty, 429 (cost limit), 503 (index not
  loaded), other HTTP error, offline. Each has a sentence that says what happened and what to do.
- *Safe by construction:* API values only through `textContent` or CSSOM; no `innerHTML`,
  `insertAdjacentHTML`, `eval` or `new Function`; no inline `style=` or `on*=` in `index.html`;
  query text sent through `encodeURIComponent`; no keys, tokens or URLs of other services in the
  page (it only calls its own origin).

**Skills and reviewers, in this order** (one workflow skill at a time, per `CLAUDE.md`):
1. T1-T3 (backend): `agent-skills:incremental-implementation` with
   `agent-skills:test-driven-development`; `impl` may build T1. Review: `ecc:python-reviewer`,
   `ecc:silent-failure-hunter`, `ecc:fastapi-reviewer` (T3 changes `/search`).
2. T4-T7 (page): `agent-skills:frontend-ui-engineering`.
3. Checkpoint C (verify): `agent-skills:browser-testing-with-devtools`, using the Chrome DevTools
   MCP tools in the session (no new repo dependency). Reviewers, in one parallel wave, Sonnet:
   `ecc:security-reviewer` (XSS, CSP, secrets), `ecc:a11y-architect` (WCAG 2.2 AA),
   `ecc:typescript-reviewer` (on `app.js`: async races, aborts, error paths),
   `agent-skills:web-performance-auditor` (CLS, INP, TBT, long tasks). Main fixes what they
   confirm; `gatecheck` runs the gates.
4. Before each commit: `agent-skills:code-review-and-quality`, then
   `agent-skills:git-workflow-and-versioning` for the commit.
5. T8 (deploy): `agent-skills:shipping-and-launch`.
- [ ] **T4 First screen.** Theme variables (light and dark), type scale, header not pinned; H1,
  sub, search, catalogue switch, example searches, proof sentence; no cloud. Accept: on a 1280 px
  and a 390 px screenshot, in both themes, the proof sentence and the search box are visible
  without scrolling.
- [ ] **T5 Before/after results.** Two ruled lists on desktop, a two-button switch on phone; labels
  as words; the keyword rank on each ranker row (the one visual idea); plain row text; all values
  written with `textContent`; loading, empty and error states as plain text under the heading.
- [ ] **T6 Reasons in words.** Feature-to-phrase map for all 20 features; weak ones summed into
  "Other signals"; "helped" / "hurt" in words next to each bar; bars static, accent for helped,
  muted ink for hurt.
- [ ] **T7 How it ranks, Measured, Limits.** The flow line and the still cloud (drag to turn,
  colours from CSS variables, 300 ms ease after a search only); lead "Measured" with the T1
  sentence, NDCG table inside `<details>` "For engineers: NDCG@10 with 95% intervals"; Limits as a
  table, sentence first, number second. Add `test_page_design_rules` (see "How the rules are
  checked").
- [ ] **Checkpoint C.** Run the local API (`uv run uvicorn` on the demo index, as in L3b) and
  do every item below; write the result of each (pass, or what failed and the fix) in the commit
  summary. Nothing is skipped silently: an item that cannot run goes to UNVERIFIED in `STATE.md`.
  1. Gates: base gate green (includes `test_page_design_rules` and
     `test_security_headers_and_no_inline_code`); `gatecheck` number match on the page.
  2. Secrets: `git diff main --cached` and the three static files contain no key or token
     (`grep -nE 'AIza|AKIA|ASIA|sk-[A-Za-z0-9]|ghp_|-----BEGIN|api[_-]?key|secret' `; the hits
     must be zero or explained); `.env` is not read, not staged, still git-ignored.
  3. Screens: Chrome DevTools device emulation at 390 x 844 and 1280 x 800, light and dark (4
     screenshots to `docs/img/l3c_*.png`); the first screen shows search box and proof sentence
     without scrolling; no sideways scroll at 390 px; text readable without zoom.
  4. Behaviour (DevTools, network throttled to "Slow 4G"): click five example searches fast, the
     last one wins and no old result shows; search while a search is running; open and close
     reasons on three rows fast; switch US/ES mid-search; offline mode shows the offline
     sentence; a forced 429 and 503 (stub the route in a test, or use the TestClient) show their
     sentences; "Try again" works; no console errors or warnings.
  5. Performance: Lighthouse (mobile) on the local page: Performance, Accessibility, Best
     Practices each 90 or more; CLS under 0.1; TBT under 200 ms; one performance trace of a
     search with no long task over 50 ms after the click.
  6. Access: keyboard only (Tab order follows the page, focus always visible, Enter and Space
     work, focus moves to the results heading after a search); `prefers-reduced-motion` on: no
     motion at all; theme contrast computed, 4.5:1 or more for text, 3:1 for bars and focus ring.
  7. Design: the 20-item self-review, one line each, failures fixed; the design decisions and
     the reason for each written to the Decision log.
  8. Reviewers from "Skills and reviewers" step 3, findings verified and fixed or logged.
  **STOP:** the user does the 10-second test on the local page (says what it does from the first
  screen alone), looks at it on a phone (see "Phone view" below), and reads the design decisions.

**Phone view while building:** Chrome DevTools device toolbar (Ctrl+Shift+M, pick a 390 px
phone) on `http://localhost:8000`; for a real phone on the same Wi-Fi, run uvicorn with
`--host 0.0.0.0` and open `http://<laptop LAN IP>:8000` (on WSL2 the port must be forwarded from
Windows first: `netsh interface portproxy add v4tov4 listenport=8000 connectaddress=<WSL IP>
connectport=8000`, then remove it after).

Phase D: deploy and record
- [ ] **T8 Deploy.** `psr build-demo` (adds `examples.json`), image with `--provenance=false`,
  push, digest to `terraform.tfvars`, `terraform plan` (only the function image). **STOP** for the
  apply. `deploy/verify_aws.py`; report beside the earlier ones.
- [ ] **T9 Record.** Video script rewritten for the new page (numbers from `reports/*.json`);
  README screenshot; `STATE.md` Next: L4; gate; commit; push. **STOP:** user reviews the live
  page, then records the video.

### Risks
| Risk | Impact | Mitigation |
|---|---|---|
| Few judged pairs in the demo's top 5s, so most badges say "not labelled" | High | T2 measures coverage per candidate chip and picks by it; if no chip qualifies, drop the badges and let the titles speak |
| Chosen chips read as cherry-picking | Med | Written rule, one losing chip, and the page says the overall number is in "Measured" |
| Top-1 Exact (judged candidates) confused with the demo's full-index results | Med | Proof line names its setting; the "these are offline results, not this demo" note stays |
| New image changes cold start | Low | Same build path as L3b; verify script re-measures |
| Session runs out of context before Phase D | Med | Phase B and C are the core; if needed, commit after Checkpoint C (gate green, `STATE.md` resume point at T8) and run T8-T9 in the next session |

### Open questions
Answered 2026-12-14 (Decision log): cloud moves into "How it ranks"; one losing example; draft copy
approved. Open before T1: the R STOP, chunk F if one is chosen, and the M STOP (which model the
demo serves, `ltr` or `ltr_open`).

### Inputs from R (filled at the R STOP; one line each, the task it changes)
- (none yet)

### Starting prompt (paste into a new session, after the R STOP, chunk F and the M answer)
```
/check
Then /build: chunk L3c. Follow tasks/plan.md "Chunk L3c" exactly, Phases B, C, D in order, STOP
lines respected. First apply the lines under "Inputs from R". Phase C follows "Design rules" and
"Behaviour rules for app.js"; they override the mock and the L3b look, and nothing in them is to
be re-decided. Read the mock artifact for content only. Load the skills and run the reviewers in
the order "Skills and reviewers" gives. Do every Checkpoint C item and report each as pass or
fail with the fix; anything not run goes to UNVERIFIED. Never read .env or print a key. Then stop
for me. Show every terraform plan and wait for my OK before apply; never -auto-approve.
```
