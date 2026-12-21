"""`psr publish`: copy the model, its metrics and the demo index to a local folder.

The Airflow DAG publishes there and gates against it. The Lambda image carries its own model and
index, so nothing reads a published copy from S3 (the S3 target was dropped, decision D11).
"""

import json
import shutil
from pathlib import Path

from product_search_ranker import config
from product_search_ranker.evaluate.gate import ndcg_all

PUBLISHED_METRICS = "published_metrics.json"


def parse_target(target: str) -> Path:
    """`local:<abs dir>` -> the folder."""
    # Relative paths would resolve against each Airflow task's temp cwd: always "first run".
    if target.startswith("local:") and Path(target[6:]).is_absolute():
        return Path(target[6:])
    raise SystemExit(f"bad target {target!r}: expected local:<abs dir>")


def files_to_publish(fixtures: bool) -> dict[str, Path]:
    """Published name -> local file, metrics last. The demo index is included once P7 builds it."""
    models = config.models_dir(fixtures)
    # The gate compares the next candidate with this, so it must be the candidate's own run.
    metrics = config.candidate_dir(fixtures) / "metrics.json"
    files = {"ltr.txt": models / "ltr.txt", "ltr_meta.json": models / "ltr_meta.json"}
    missing = [str(p) for p in (*files.values(), metrics) if not p.exists()]
    if missing:
        raise SystemExit(f"missing: {', '.join(missing)} (run train and eval --candidate)")
    if metrics.stat().st_mtime < files["ltr.txt"].stat().st_mtime:
        raise SystemExit(f"{metrics} is older than the model: rerun `psr eval --candidate`")
    if ndcg_all(json.loads(metrics.read_text())) is None:
        raise SystemExit(f"{metrics} has no ltr NDCG@10: run `psr eval --systems ltr --candidate`")
    demo = config.indexes_dir(fixtures) / "demo"
    if demo.is_dir():
        for p in sorted(demo.rglob("*")):
            if p.is_file():
                files[f"demo/{p.relative_to(demo).as_posix()}"] = p
    # Last, so a failed copy never leaves a new baseline next to a half-published model.
    files[PUBLISHED_METRICS] = metrics
    return files


def read_published(target: str) -> dict | None:
    """The metrics of the last publish, or None on the first run."""
    path = parse_target(target) / PUBLISHED_METRICS
    return json.loads(path.read_text()) if path.exists() else None


def publish(target: str, fixtures: bool = False, dry_run: bool = False) -> None:
    where = parse_target(target)
    for name, src in files_to_publish(fixtures).items():
        dest = where / name
        if dry_run:
            print(f"would copy {src} -> {dest}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        print(f"wrote {dest}")
