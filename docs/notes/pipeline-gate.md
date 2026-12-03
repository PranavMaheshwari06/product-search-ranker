# Pipeline and eval gate

## Problem
A model that is retrained on a schedule can get worse without anyone looking: new data, a changed
index, a bug in a feature. The pipeline has to rebuild, retrain and score the candidate model,
and refuse to publish it when it scores clearly below what is already published. The check has to
run the same way on a laptop, in a test and in Docker, and it has to be small enough to read.

## Options considered
- Compare the candidate with `reports/metrics.json` in the repository: simple, but that file is
  the study's result, written by hand-run commands, not by the DAG. We compare with a copy of the
  metrics the pipeline itself published last.
- Require the candidate to be better than the published model: strict, but it blocks a retrain
  that is equal within noise. We allow a margin and fail only below it.
- Run the whole DAG on real data in tests: slow and needs the data and a GPU embedding job. The
  fixture mode runs the same tasks on the committed sample.

## Decision
`dags/psr_daily.py` (Airflow 3, `@daily`, `catchup=False`, one active run) runs seven
`BashOperator` tasks in a line: `fetch`, `prepare`, `index`, `train`, `eval_candidate`, `gate`,
`publish`. Each calls the `psr` command from its own venv, so Airflow's pins never meet the
project's. With `PSR_DATA_MODE=fixtures`, `psr fetch` does nothing and the DAG runs on the fixture.
There is no embed task: fixtures mode embeds on demand, and real mode expects the precomputed GPU
embeddings, because embedding on CPU takes hours.
`psr eval --systems ltr --candidate` writes under `reports/candidate/` (git-ignored), so the
committed `metrics.json` never changes during a DAG run. `evaluate/gate.py` `decide` fails when the
candidate's ltr NDCG@10 (`all`) is below the published value minus the margin. The margin is the
config value `PSR_GATE_MARGIN`, default `0.005`. It passes when nothing is published yet. It also
fails on a missing ltr score, NaN, or a negative margin.
`pipeline/publish.py` copies the model, its metadata, the demo index and the candidate metrics as
`published_metrics.json`, and uploads the metrics last, so a failed upload never leaves a new
baseline next to a half-published model. It refuses metrics older than the model.
The Lambda function does not read the published files: its image bakes in the model and demo
index (`PSR_BUCKET` is set but unused), so a newly published model reaches the API only through
a new image. The DAG also has no `build-demo` task, so it publishes a demo index only if one was
built by hand.

## Evidence
The gate reads `reports/metrics.json`-shaped files at `systems` → `ltr` → `all` → `ndcg@10`. In
the committed report that value is 0.742 with CI [0.7383, 0.7458] on 11,373 queries.
For scale, `reports/metrics.json` → `comparisons` (ltr_qu vs ltr, all) is +0.004: a drop of that
size would be inside the margin and the gate would pass it.
The DAG run itself is not in a report. In Compose, `airflow dags test psr_daily 2026-01-01` ran
twice on the fixture (logs in `logs/p6_*`, git-ignored). The first run passed the gate as a first
run. The second compared with the first run's published metrics. The import-error check was empty.
On 2026-12-03 the stack ran with `up` from a fresh state (fixture outputs moved aside, no e5
cache): the scheduler's run passed every task, the gate as a first run, and the MLflow server
listed the training runs ([screenshot](../img/l2_airflow_run.png)).
Unit tests cover pass, fail, first run, published-last order, stale metrics and an S3 target with a
fake client.

## Limits
- Each publish becomes the next baseline, so small dips inside the margin can add up over many
  runs. A fixed baseline would avoid this; it was not built.
- The gate checks one number: ltr NDCG@10 over all locales. It does not look at slices, locales,
  or the judge.
- The margin is a chosen value, not derived from the intervals in the reports.
- `train` overwrites the local model and the importance plot before the gate runs. Only the
  published copy is gated.
- The Compose DAG has run on the fixture only. A run on real data and the S3 path against a real
  bucket have not been run.
