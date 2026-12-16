# Chunk L3c: make the demo page explain itself (after M, before L4; its own session)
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

### Skills and reviewers, in this order (one workflow skill at a time, per `CLAUDE.md`)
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
5. T8 (deploy): `agent-skills:shipping-and-launch`. Stage files by name, never `git add -A`.

### Gates
Base gate (`docs/CHECKS.md`) at Checkpoints B and C through `gatecheck`, including
`test_page_design_rules` and `test_security_headers_and_no_inline_code`; `tests/test_docs.py`;
`gatecheck` number match on the page against `reports/*.json`; the 8 Checkpoint C items. T8 only:
`terraform fmt -check`/`validate`, `terraform plan` shows only the function image, **STOP** before
apply, never `-auto-approve`; `deploy/verify_aws.py` passes. Never read `.env` or print a key.

### End-of-session message (print this, filled in)
- Done: tasks checked, with commits (sha + message).
- Numbers: every new value (top-1 Exact share, chip coverage, Lighthouse, CLS, TBT) and the
  `reports/*.json` key or check it comes from.
- Checkpoint C: the 8 items, pass or fail with the fix, one line each.
- Design: the 20-item self-review and the design decisions with their reasons.
- Caveats: what was not run or not verified (also in `STATE.md` UNVERIFIED), and why.
- Decisions for the user: the open STOP (10-second test, terraform apply, or live review).
- Next: the T8 resume prompt if Phase D moved to a new session, else the L4 starting prompt.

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
Then /build: chunk L3c. Follow tasks/chunks/L3c.md exactly, Phases B, C, D in order, STOP
lines respected. First apply the lines under "Inputs from R". Phase C follows "Design rules" and
"Behaviour rules for app.js"; they override the mock and the L3b look, and nothing in them is to
be re-decided. Read the mock artifact for content only. Load the skills and run the reviewers in
the order "Skills and reviewers" gives. Do every Checkpoint C item and report each as pass or
fail with the fix; anything not run goes to UNVERIFIED. Never read .env or print a key. Then stop
for me. Show every terraform plan and wait for my OK before apply; never -auto-approve.
```
