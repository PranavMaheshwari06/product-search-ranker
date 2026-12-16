# Chunk R in plain words: what we learned and what each finding means

A reader's guide to `tasks/review.md` for the owner. Every number here is copied from
`tasks/review.md` or `reports/review.json`. Nothing here is new. Decisions go in
`tasks/r_stop_decisions.md`.

## 1. Did chunk R help, and with what?

Yes. It helped by **stopping wrong claims** and by **showing where fixing pays off**. It did not
improve any number, by design: R only measured and reviewed.

What we know now that we did not know before:

| What R found | Why it matters |
|---|---|
| The gap between our 0.742 and the published 0.83 is mostly **how the score is computed**. On the published script's own method our ranker scores 0.8339 (us + es only). | We can make an honest comparison instead of looking 9 points worse. We still must not claim "we match the paper": they include Japanese and a fine-tuned model we don't have. |
| The live page says the 0.742 score is "this demo" and "full catalogue". Both are wrong (DOC-1). | A wrong claim is on a public page right now. This is the one blocker. |
| The demo **flatters** test queries: `ltr` Exact share 0.4624 on the demo against 0.3059 on the full index. | Half the 50,000-product demo is the test queries' own candidates, so the page looks better than the system is. |
| Our docs blame the small sample's word statistics (BM25 IDF) for demo problems. Measured: they match the full index (Spearman 0.999) and `ltr` keeps 0.9702 of its top 5. | Our own docs state a wrong cause (DOC-2). And a "global IDF" fix would gain almost nothing, so we skip that work. |
| The full catalogue would fit in Lambda: image estimate 5,576.1 MB against a 10 GB limit, load 10.87 s, retrieval p95 65.5 ms. | A real choice with real costs, not a guess (decision D3). |
| On 40 new queries a visitor might type, real failures with examples: "dog food no chicken" returns chicken dog food, misspellings fail ("bluetoth headphnes"), units are ignored ("64gb micro sd card" returns 1 TB cards). | Chunk F gets a target list backed by evidence. |
| Silent failure paths in the build: stale files reused, half-finished label files read as complete, reports stamped with the wrong code version. Six deliberate code breaks went unnoticed by every test. | A future number could be wrong without anyone noticing. |
| `ltr_open` beats `ltr` on new queries (Exact 0.53 vs 0.49), but the comparison has a confound (ML-1). | We must not pick the served model (M STOP) until that is checked. |
| Operations: the first search after idle took 21.203165 s; a visitor can trip the cost kill switch; every "busy" answer is shown as "paused by the cost limit". | Things a visitor feels, with fixes sized. |
| The AWS account id is in a public repo. | A privacy fix (decision D7). |

What R did **not** do:
- Fix anything.
- Measure the AWS side (it needs your login, see the steps in `tasks/r_stop_decisions.md`).
- Prove its smaller numbers. R2 covers 40 queries judged by Gemini, whose agreement with humans is
  kappa 0.41 (moderate), so it shows direction only. A few numbers come from reviewers' scratch
  scripts; F re-measures them before any claim.

## 2. What blocker, major and minor mean

| Level | In working terms | In engineering terms | What we do |
|---|---|---|---|
| **Blocker** | Something public is wrong **now**: the live page or a published claim misleads a reader. | Wrong content shipped. | Fix before anything else goes out. |
| **Major** | A visitor gets clearly worse results, or a number we publish could be wrong or is not proven, or something could fail without anyone noticing. | A correctness, measurement or reliability defect with real impact. | Fix in chunk F, or decide on purpose to accept it and say so. |
| **Minor** | Cleanup, wording, a small missing guard, or a test gap with a small blast radius. | Hygiene; low risk if left. | Batch them where they are cheap; skip the rest. |

Size: **S** is under an hour or two, **M** is about half a day to a day, **L** is a GPU run plus
retraining.

## 3. The blocker and the 34 majors

Each finding: **What happens** (what a visitor or a reader of our numbers sees), **Why**
(engineering), **Fix**, **If skipped**.

### 3.1 Page and docs say things that are not true

**DOC-1 (blocker)**
- What happens: the live page labels 0.742 as "Ranker (this demo)" and "offline results on the
  full catalogue".
- Why: 0.742 comes from re-ranking each test query's judged candidate list. It is not the demo's
  50,000-product search, and not a shop catalogue.
- Fix (S): relabel it "Ranker (ltr, as measured)" and say what it measures. Goes live with the next
  image push.
- If skipped: anyone who reads the page is misled.

**DOC-2**
- What happens: README, decision memo and the serving note blame BM25 word statistics (IDF) of
  the small sample for demo quality.
- Why: R3 measured that cause and ruled it out (Spearman 0.999, top-5 overlap 0.9702). The real
  cause is the sample's make-up.
- Fix (M): replace that sentence with the measured cause.
- If skipped: the docs teach a wrong cause.

**DOC-3**
- What happens: README, page and data card call the judged-product index the "full catalogue".
- Why: `prepare.py` keeps only products that were judged for some query (ML-8).
- Fix (S): say "full index of judged products, not a shop catalogue".
- If skipped: the wording overstates the data.

**DOC-4**
- What happens: the page's limits card does not say half the demo sample is the test queries'
  own candidates.
- Why: that is the reason the demo looks better than the system (R3).
- Fix (S): add one sentence.
- If skipped: visitors over-read the results.

**DOC-5**
- What happens: README and memo never mention `ltr_open` or its results.
- Why: it was built in chunk M after the docs were written.
- Fix (M): add an "Open candidates" subsection with its numbers, including what did not help.
- If skipped: the docs skip work that was done.

**DOC-6**
- What happens: 0.742 is shown with nothing about the published 0.83 and how it is computed.
- Why: R1 is new.
- Fix (S): one paragraph with the R1 numbers, no "match" claim.
- If skipped: readers compare unlike numbers.

**DOC-7**
- What happens: the README's AWS section cites the first deploy only.
- Why: the L3b redeploy changed the image (`aws_live_l3b.json`).
- Fix (S): add one line with the L3b values.
- If skipped: stale deploy facts.

**DOC-8**
- What happens: the serving note says the full catalogue is "too large to bake into a Lambda image".
- Why: R3 estimated 5,576.1 MB against the 10 GB limit.
- Fix (S): replace it with the measured estimate.
- If skipped: a wrong technical claim stays.

### 3.2 Search quality: why visitors get wrong results

**RAG-1**
- What happens: good products never reach the ranker.
- Why: retrieval passes only 100 candidates on (`hybrid.py` `N_RERANK = 100`). A reviewer's sample
  shows recall 0.652 at 100, 0.723 at 200 and 0.753 at 300; these figures are not yet in a report.
- Fix (M): raise the cut to 200 or 300, retrain `ltr_open`, and measure whether Irrelevant results
  grow.
- If skipped: the ranker can't fix what it never sees.

**RAG-2**
- What happens: readers think better retrieval raises 0.742. It doesn't.
- Why: 0.742 re-ranks judged lists and never passes through retrieval. Retrieval fixes move only
  setting (b) and the demo.
- Fix (S): the docs say which lever moves which number.
- If skipped: future claims get mixed up.

**RAG-3**
- What happens: the meaning-based search (dense) misses products.
- Why: e5-small is used off the shelf, not trained on ESCI. In the reviewer's sample, dense recall
  is 0.80 at 1,000 candidates and 0.59 at 100.
- Fix (L): fine-tune e5 on ESCI train, re-embed, retrain (F5, decision D2).
- If skipped: this is the biggest lever on quality left unused.

**RAG-4**
- What happens: "dog food no chicken" gives chicken dog food; "sin" in Spanish is ignored.
- Why: the tokenizer drops "no", "not" and "sin" as stopwords, so the query becomes "dog food
  chicken". On the negation slice `ltr` scores 0.599 against 0.742 overall.
- Fix (S-M): drop the negated word from the BM25 query, and add a feature "negated word is in the
  title".
- If skipped: negated queries stay wrong.

**RAG-5**
- What happens: "men's" and "shoe" vs "shoes" don't match well.
- Why: `tokenize("men's")` gives `men`, `s`, and there is no plural merge. In the reviewer's sample,
  a crude strip lifts BM25 recall by 0.035.
- Fix (S): strip plurals and `'s`, then rebuild indexes and models.
- If skipped: easy matches are missed.

### 3.3 Silent failures in the build: numbers that could be wrong without warning

**REL-1**
- What happens: after a crash, a rebuild can mix old and new feature files and still say "fresh".
- Why: `features.build` checks the version stamp only when the final file exists, reuses old
  `.npy` arrays without a length check, then writes the new stamp.
- Fix (S): use `_fresh()` in the build and check array lengths.
- If skipped: the model can train on stale features with no error.

**REL-2**
- What happens: a half-finished LLM label file is read as if complete.
- Why: `judge.py:286` writes the file with empty labels before it raises; the reader counts the
  empty ones as "unjudged".
- Fix (S): drop empty rows, count missing ones, raise or report.
- If skipped: the `ltr_open` numbers could rest on missing labels.

**REL-3**
- What happens: a report says "made at commit X" when some of its rows came from other code or
  data.
- Why: `run.py` stamps today's version on a summary of every run file on disk.
- Fix (M): one version stamp per run, and raise if the data version differs.
- If skipped: you can't trust which code made which number.

**REL-4**
- What happens: an old index is used after the data or the tokenizer changed.
- Why: `bm25.py` and `dense.py` skip the build whenever an index folder exists, with no check.
- Fix (M): a `meta.json` per index, compared on load and build.
- If skipped: F's tokenizer change could silently run on old indexes.

### 3.4 Tests that miss bugs

R broke the code on purpose (a "mutation") and ran the tests. Each of these breaks passed every
test, so a real bug of the same kind would also pass.
- **QA-1**: BM25 queries tokenized without the language. No test fails; Spanish stopwords and
  accents can break unseen. Fix (S): a test comparing Spanish scores.
- **QA-2**: the empty-query guard ignores the language. Fix (S): tests with "de la", "sin" and
  "the of".
- **QA-3**: text features ignore the language. Fix (S-M): run the parity tests over both
  languages.
- **QA-4**: the feature cache ignores its version stamp, so stale files are reused silently (pairs
  with REL-1). Fix (S): change the stamp and expect a rebuild.
- **QA-5**: the open-label step stops re-asking missing labels, and a torn last cache line crashes
  resume. Fix (S-M): a re-ask test and a torn-line test.
- **QA-6**: the model's feature-list check is disabled, so a model with shuffled features would
  load and rank nonsense. Fix (S): a test that expects a refusal (/health 503).

If skipped: F changes exactly these areas (tokenizer, features), so breaks would go unnoticed.

### 3.5 The model comparison (which model to serve, the M STOP)

**ML-1**
- What happens: `ltr_open` looks better than `ltr`, but part of that may come from how they are
  tested, not from the model.
- Why: `ltr` trains on judged lists (21.6 rows on average) yet is scored on 100-row lists. Its
  strongest feature (`dense_rank`, 46.7% of its gain) is a rank inside the list, so on longer lists
  it sees values it never trained on.
- Fix (M): a control model trained on served lists with unjudged rows dropped, scored beside both.
- If skipped: we may serve the wrong model, for the wrong reason.

**ML-2**
- What happens: the LLM check for `ltr_open` counts only queries where an unjudged product reached
  the top 5 (137 of 150).
- Why: that selects on the outcome, and it mixes strict human labels with a more lenient judge.
- Fix (S): report on all 150, with human-only numbers on the same queries.
- If skipped: a biased number feeds the M STOP.

### 3.6 Serving and security: what a visitor feels

**SEC-1**
- What happens: anyone hammering the search can trip the cost kill switch, and the demo stays off
  until you restore it by hand.
- Why: the switch fires on total compute time (over 150 s in 5 min); there is no per-visitor limit.
- Fix (S): say so on the page. Optional (M): automatic restore when the alarm clears (decision D9).
- If skipped: the demo can go dark until you notice.

**SEC-2**
- What happens: under a flood the kill-switch function itself can be throttled, so the switch may
  not fire.
- Why: the account allows only 10 concurrent Lambda runs, with none reserved. The cost if never
  stopped is about 1.76 USD/h.
- Fix (M): ask AWS for a higher quota, then reserve slots (decision D8).
- If skipped: a small risk, bounded by the budget alarm.

**API-1**
- What happens: when Lambda is just busy, the page says "paused by its cost limit ... restored by
  hand".
- Why: `app.js` maps every 429 answer to the kill-switch text.
- Fix (S): "busy or paused, try again in a few seconds".
- If skipped: visitors think the demo is dead.

**API-2**
- What happens: the first search after idle takes 21.203165 s.
- Why: the index and the e5 model load inside the first request, not during Lambda's start-up
  phase.
- Fix (S): load at import, still answering 503 on failure; then measure on AWS.
- If skipped: a slow first impression.

**F-1**
- What happens: the page opens the first "Why here?" panel by itself after every search; screen
  readers aren't told it is loading.
- Why: `app.js` auto-clicks it and has no status message.
- Fix (S): in L3c.
- If skipped: an accessibility failure (WCAG 4.1.3).

**F-2**
- What happens: Spanish text is read aloud with English pronunciation.
- Why: there is no `lang="es"`.
- Fix (S): in L3c.
- If skipped: WCAG 3.1.2.

**F-3**
- What happens: after a search, results sit 680 px below and the page doesn't scroll to them.
- Fix (S): in L3c.
- If skipped: visitors may think nothing happened.

**F-4**
- What happens: the rotating cloud carries information only in pixels and turns by dragging only.
- Fix (M): in L3c, a figure with a caption and turn buttons.
- If skipped: WCAG 2.5.7 and 1.1.1.

**F-5**
- What happens: the 20 s cold start shows only "Loading results", with no timeout.
- Fix (M): in L3c, one status line, a timeout and a busy flag.
- If skipped: visitors wait forever on an error.

**F-B1**
- What happens: on phones the page is slower to respond (Lighthouse performance 90, against 100 on
  desktop).
- Why: the cloud animation never stops: 97.5 s of main-thread work, page interactive at 15.2 s.
- Fix (S): L3c removes the auto-rotation.
- If skipped: battery and CPU drain on phones.

## 4. The 58 minors, one line each

**Security and the repo**
- SEC-3: a Terraform default (2) does not match the live setting (none). Make it -1.
- SEC-4: the Lambda may read an S3 bucket it never uses. Drop the grant.
- SEC-5: the account id is in the repo, which is public. Mask it (decision D7).
- SEC-6: Docker base images and the e5 model are not pinned to an exact version.
- SEC-7: CI actions are not pinned by hash; no dependency audit runs in CI (it is clean today).
- SEC-8: no per-request log line; add one without the query text.
- SEC-9: the cost alarms and budget were never tested by firing them.
- SAN-1: your e-mail is in commit metadata (normal for git). Accept it, or use the GitHub noreply
  address from now on.
- SAN-2: the account name and role are named next to the id. Mask them with SEC-5.
- SAN-3: two committed report files hold ESCI text; list them in the data card with the licence.
- SAN-4: no LICENSE file in a public repo. You pick a licence (decision D10).

**Measurement and models**
- ML-3: the cached dense scores were made on GPU, while serving runs on CPU; add the device to the
  cache stamp.
- ML-4: the quality gate checks only `ltr`, on test data; `ltr_open` is never gated.
- ML-5: 0.8339 vs 0.83 is easy to over-read; wording only.
- ML-6: R2's 40-query shares have no confidence intervals; call them a direction check.
- ML-7: two useful model comparisons (`ltr`-`dense`, `dense`-hybrid) are missing from the report.
- ML-8: the "full catalogue" is only judged products (see DOC-3).
- ML-9: training stops early on LightGBM's own metric, not ours; the best settings sit at the
  edge of the search grid.
- ML-10: reports were made from different, uncommitted code states; re-run on a clean tree before
  release.

**Retrieval**
- RAG-6: unknown words are dropped silently; 6.4% of test queries have one. Fix: correct to the
  nearest known word.
- RAG-7: "64gb" and "64 gb" don't match (about 1% of queries). Fix: split number and unit.
- RAG-8: Spanish has a short stopword list and no stemming; no action now.

**API behaviour**
- API-3: a failure during a request escapes as an odd error instead of a clean 503.
- API-4: an import failure gives a bare 500 on every request.
- API-5: `/health` triggers the full load and waits on it.
- API-6: a 503 answer gives no "retry after" hint.
- API-7: query encoding runs under one lock (measured locally: p50 693.1 ms with 4 clients). This
  matters for the Compose API only, not Lambda.
- API-8: the response echoes the requested k even when there are fewer results.
- API-9: three missing API tests (Lambda event shape, two first requests at once, a failure at
  request time).

**Tests**
- QA-7: "shoes in black" counts as a units query because "in" is listed as a unit.
- QA-8: no test states that negation is ignored.
- QA-9: one leak test cannot detect the leak it is named for.
- QA-10: the key-leak test is always true, so it checks nothing.
- QA-11: an audit test checks only the fake it feeds in.
- QA-12: one model cache is not reset between tests.

**Code to delete (net -78 lines possible)**
- SIMP-1: an HTML-stripping helper no code uses.
- SIMP-2: the unused `ollama` LLM provider.
- SIMP-3: a cost function that always returns nothing.
- SIMP-4: a wrapper used only by tests.
- SIMP-5: two settings for the same gate margin.
- SIMP-6: an S3 publish path nothing reads (decision D11).

**Silent failures (small)**
- REL-5: an unknown label becomes a blank score instead of an error.
- REL-6: the demo's recall and latency include queries it answered with nothing.
- REL-7: a stopword-only query returns an empty list with no note.
- REL-8: the demo does not check that its data matches the model's data.

**Docs**
- DOC-9: the page says "after a quiet spell" for a delay that came from a redeploy.
- DOC-10: a doc says a scoring variant was not run; R1 ran it.
- DOC-11: a memo heading uses wording the repo rules forbid (an online-test claim).
- DOC-12: the README headline lacks "re-ranking judged candidates"; a browser note is out of date.

**Page and accessibility (all go to L3c)**
- F-6: the search box has no visible label; "US"/"ES" buttons are unclear.
- F-7: the button name changes instead of its open/closed state.
- F-8: list semantics are lost in Safari; the rank number is read twice.
- F-9: control borders have low contrast (about 1.65:1).
- F-10: the reduced-motion setting is read only once, at page load.
- F-11: the confidence-interval plot isn't a real table for screen readers.
- F-12: the two nav links vanish on phones.
- F-B2: `favicon.ico` is missing (the only console error); no compression; no cache headers.
- F-B3: the "Back to search" link is under 24 px tall.

## 5. Glossary

- **NDCG@10**: a score from 0 to 1 for how good the top 10 order is. Exact products count 1,
  Substitute 0.1, Complement 0.01 (the paper's weights).
- **E / S / C / I**: Exact (what was asked for), Substitute (close), Complement (goes with it),
  Irrelevant.
- **Recall@100**: the share of good products that make it into the 100 candidates the ranker sees.
- **Setting (a)**: re-rank each test query's judged list; this gives 0.742.
- **Setting (b)**: search the whole index, then judge the top 5 as a visitor would.
- **BM25**: keyword search. **Dense**: meaning-based search with the e5 model. **RRF**: the way the
  two candidate lists are merged.
- **`ltr`**: the ranking model trained on judged lists. **`ltr_open`**: the same model type
  trained on the candidates the demo actually serves.
- **Judge kappa 0.41**: how often Gemini's labels agree with human labels beyond chance; 0.41 is
  moderate, good enough for direction, not for fine comparisons.
- **Cold start**: the first request after Lambda has been idle, when everything loads.
- **Kill switch**: our function that turns the demo off when compute use passes a cost limit.
- **Mutation test**: break the code on purpose; if no test fails, the tests miss that kind of bug.
- **M STOP**: the pending decision on which model (`ltr` or `ltr_open`) the demo serves.
