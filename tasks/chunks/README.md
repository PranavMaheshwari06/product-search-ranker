# Chunk plans

One file per chunk. `STATE.md` says which chunk is next; `/build` reads that chunk's file only.

## Order (from 2026-12-16)
| Chunk | File | State |
|---|---|---|
| L3, L3b | `done/L3_L3b.md` | done |
| M | `M.md` | M1-M3 done; its STOP waits for the R STOP |
| R | `R.md` | all phases done; R STOP open (`tasks/review.md`) |
| F | `F.md` | draft written at the R STOP; waits for the user's approval of its scope; ends by re-running R2 for the before/after |
| M STOP | `M.md` | answered after F's re-run |
| L3c | `L3c.md` | UI, after R, F and the M answer; "Inputs from R" filled at the R STOP |
| L4 | (written after L3c) | final README numbers; user reviews before the repo goes public |

## What every chunk file has
1. Why: the problem, with numbers from `reports/*.json` or `STATE.md`.
2. Decisions: logged in `STATE.md` Decision log, dated, before the first task.
3. Tasks: each with Accept and Check lines; checkpoints between phases; STOP lines.
4. Skills and reviewers, in order (one workflow skill at a time, per `CLAUDE.md`).
5. Gates (from `docs/CHECKS.md` plus the chunk's own).
6. Risks.
7. End-of-session message: done (commits), numbers (report keys), caveats and UNVERIFIED,
   decisions for the user, next chunk's starting prompt.
8. Starting prompt: pasted into a new session (`/check`, then `/build`).

Keep a chunk file under about 250 lines; a finished chunk moves to `done/`.
