# R STOP: decisions for the owner

Read `tasks/review_explained.md` first: it explains each finding id in plain words. For each
decision below, write your choice on the `Your answer:` line. **A blank answer means "take my
recommendation".** Then tell Claude, here or in a new chat:
"read tasks/r_stop_decisions.md; my answers are in it".

What happens next:
1. Claude rewrites `tasks/chunks/F.md` from your answers and logs them in `STATE.md`.
2. Chunk F starts in a new session, with the prompt at the end of F.md.

F is not planned for good until you answer: its scope is the set of findings you accept here.

## D1. Chunk F scope

For each phase write **accept**, **defer** (later chunk) or **drop**. You can also drop single
ids, for example "F1 accept, but drop REL-3".

| Phase | What it fixes (ids) | Size | Changes served code? | My recommendation |
|---|---|---|---|---|
| F0 | Account details masked (SEC-5, SAN-2; done at this STOP); DOC-1 page wording | S | Page text only | accept |
| F1 | Silent failures REL-1 to REL-5; missing tests QA-1 to QA-6, QA-10, API-9; API-3, API-4, API-6 | M | Error handling only, no ranking change | accept |
| F2 | Tokenizer: plurals and `'s` (RAG-5), number+unit (RAG-7), "in" as unit (QA-7), negation (RAG-4), misspelling correction (RAG-6); 100 to 200 candidates (RAG-1); rebuild everything | M-L | Yes: search results change | accept |
| F3 | Model comparison: ML-1 control model, ML-2 re-count, ML-7 extra comparisons | M | No | accept |
| F4 | API-2 load at start-up, API-1 429 text, SEC-3, SEC-4, SEC-8, SEC-1 text; measure cold start on AWS | M | Yes (needs your OK for image push and `terraform apply`) | accept |
| Docs | DOC-2 to DOC-12, numbers from reports | M | No | accept, done last |
| Minors not listed above | SEC-6/7/9, ML-3/4/5/6/8/9/10, RAG-8, API-5/7/8, QA-8/9/11/12, SIMP-1 to SIMP-5, REL-6/7/8, SAN-1/3 | S each | Small | accept the cheap ones inside F1 and the docs phase; defer the rest |

Why this order: F1 first, because F2 rebuilds indexes and features, exactly where the silent
failures and the test holes are. F3 needs F2's rebuilt features. F4 is independent.

Your answer:

## D2. F5: fine-tune e5 (RAG-3)

- **(a) Now**, as part of F. One GPU run, then re-embed and retrain. This is the biggest lever on
  the measured NDCG, and adds about a day.
- **(b) After F2's numbers.** Decide once we see how much the cheap tokenizer and candidate fixes
  gave.
- **(c) Never.** Say in the docs that e5 is used off the shelf.

My recommendation: **(b)**. Cheap fixes first, then a decision with numbers in hand.

Your answer:

## D3. Full catalogue or the 50,000-product sample on the demo

- **(a) Keep the sample and say so.** Costs nothing. The page says it is a sample and that results
  on test queries there look better than the measured system.
- **(b) Full catalogue.** Any query can find any ESCI product, and the flattering sample is gone.
  Costs: image +1.6 GB (estimate 5,576.1 MB of 10 GB), Lambda memory from 3,008 MB to about 5 GB or
  more (cost per second rises with it), cold-start load about 11 s against under 1 s, retrieval
  p95 65.5 ms against 24.3 ms. Not measured on Lambda yet.

My recommendation: **(a) for now**. Revisit after F2, when retrieval is better, since a larger
index helps more once matching works.

Your answer:

## D4. Re-run the visitor audit after F

The same 40 queries and about 40 Gemini calls give a before/after table in `tasks/review.md`.

My recommendation: **yes**. It is the only test with queries a visitor would type.

Your answer:

## D5. Which model the demo serves (the M STOP)

- **(a) Wait for F3** (the control model), then choose.
- **(b) Choose `ltr_open` now.** R2 favours it (Exact 0.53 vs 0.49, Irrelevant 0.165 vs 0.25, 40
  queries, no confidence interval).

My recommendation: **(a)**. ML-1 may explain part of the gain.

Your answer:

## D6. Page findings go to L3c

DOC-1/3/4/9 wording; F-1 to F-12 and F-B1 to F-B3 (accessibility, loading, cloud, favicon); a
"nothing close" message for products the sample lacks. You are rewriting the L3c plan in another
session, so Claude does not edit `tasks/chunks/L3c.md`. You copy these ids in.

My recommendation: **yes**. Add them to your L3c plan.

Your answer:

## D7. Account privacy

The account id and account name are masked in the files at this STOP. They are still in the git
history, and the repo is public.

- **(a) Make the repo private now; rewrite the history before it goes public again at L4.**
- (b) Make it private now and never rewrite.
- (c) Rewrite the history now and keep the repo public.

My recommendation: **(a)**. The account id is not a password; nobody can log in with it. But you
asked to keep it private, and a rewrite means a force push and re-cloning every copy, which is
best done once, just before going public.

Your answer:

## D8. Lambda concurrency quota (SEC-2)

- **(a) Ask AWS for more** (Step D below). Then F4 reserves slots so the kill switch can always
  run.
- **(b) Accept the risk** and write it down. The budget alarm still bounds the cost.

My recommendation: **(a)**. It is free to ask, and approval usually takes hours to days.

Your answer:

## D9. Kill switch restore (SEC-1)

- **(a) Wording only.** The page says a burst of use can pause the demo until it is restored.
- **(b) Automatic restore** once the alarm returns to OK (M size, Terraform plus a small function
  change).

My recommendation: **(a)** now; (b) only if the demo gets real traffic.

Your answer:

## D10. Code licence (SAN-4)

The data is Apache-2.0 (ESCI). Pick one for the code: **MIT** (short, permissive), **Apache-2.0**
(permissive, with a patent clause, matches the data) or none (all rights reserved).

My recommendation: **Apache-2.0**, to match the data, plus a one-line ESCI NOTICE.

Your answer:

## D11. Drop the unused S3 publish path (SIMP-6, SEC-4)

Nothing reads it: the Lambda image carries the model.

My recommendation: **drop it** (in F4, together with the unused S3 permission).

Your answer:

---

## AWS: what you run, what you tell Claude, what comes next

None of these steps changes the deployed demo. Claude never runs `terraform apply`.

### Step A (you): make the repo private
GitHub: the repo page, then Settings, Danger Zone, "Change repository visibility", Private. Or in
a terminal in the repo:
```
gh repo edit --visibility private --accept-visibility-change-consequences
```
Tell Claude: **"repo private"**.

Only if D7 says rewrite (do it once, just before going public). Run it in a fresh clone; it
rewrites every commit:
```
pip install git-filter-repo
echo 'YOUR_12_DIGIT_ID==><account id>' > ~/psr-replace.txt
echo 'YOUR_ACCOUNT_NAME==><account name>' >> ~/psr-replace.txt
git filter-repo --replace-text ~/psr-replace.txt
git remote add origin <your repo URL>
git push --force --all && git push --force --tags
rm ~/psr-replace.txt
```
Afterwards, re-clone every other copy (this laptop's folder included). Claude cannot do this
step: force push is blocked for it.

### Step B (you): log in to AWS
```
aws sso login --profile psr
```
A browser opens: approve it. Tell Claude: **"logged in"**. The login lasts some hours. If a later
command says the token expired, run it again.

### Step C (Claude, read-only, after "logged in")
Claude runs these in the background, keeps the outputs in `logs/` (not committed) and never prints
the account id:

| Check | Commands |
|---|---|
| Who is logged in (id masked) | `aws sts get-caller-identity` |
| Cold start split: was the 21.203165 s mostly start-up or the first request? | CloudWatch `REPORT` lines of `/aws/lambda/psr` around 12:10 UTC on 2026-12-16 |
| Is the deployed setup what Terraform says? | `terraform plan -lock=false` (plan only) and `terraform state list` against `docs/aws-deploy.md` |
| Alarms | `aws cloudwatch describe-alarms` |
| Concurrency quota and reservation | `aws lambda get-account-settings`, `get-function-concurrency` |
| Budget and spend this month | `aws budgets describe-budgets`, one `aws ce get-cost-and-usage` call (Cost Explorer charges 0.01 USD per call) |

Results go into `reports/review.json` and the Phase 3 section of `tasks/review.md`; the open
UNVERIFIED lines in `STATE.md` close. Then Claude commits and pushes.

### Step D (you, only if D8 = a): ask for a higher concurrency quota
AWS console: Service Quotas, AWS Lambda, "Concurrent executions", Request increase, 100, region
eu-central-1. Or:
```
aws service-quotas request-service-quota-increase --service-code lambda --quota-code L-B99A9384 --desired-value 100 --profile psr --region eu-central-1
```
Tell Claude **"quota approved"** when AWS e-mails you. Reserving slots then goes into F4.

### Next step
Steps A and B, then your answers above. Claude then rewrites F.md and you start chunk F in a new
session.
