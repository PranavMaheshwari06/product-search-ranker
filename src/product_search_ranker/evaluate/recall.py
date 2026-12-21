"""Recall@100 of each candidate list on the full locale indexes: the retrieval stage.

Per query: the share of its Exact products in the bm25 top 100, the dense top 100 and the RRF
fusion of both top 200s (`hybrid.fuse`, as the demo serves). Queries with no Exact product are
excluded; queries with no word left after tokenization are skipped (the demo shows nothing for
them) and counted.
"""

import time

import numpy as np
import pandas as pd

from product_search_ranker import config
from product_search_ranker.evaluate import stats
from product_search_ranker.retrieval import bm25, dense
from product_search_ranker.retrieval.hybrid import fuse
from product_search_ranker.text import tokenize

K_RECALL = 100
LISTS = ("bm25", "dense", "rrf")


def query_vectors(queries: list[str], split: str, locale: str, fixtures: bool) -> np.ndarray:
    """e5 query vectors for a split, cached per model (the tokenizer does not touch them)."""
    path = config.processed_dir(fixtures) / f"qvec_{split}_{locale}.npy"
    key = path.with_suffix(".json")
    want = f"{dense.MODEL}|{dense.device()}|{len(queries)}"
    if path.exists() and key.exists() and key.read_text() == want:
        return np.load(path)
    vectors = dense.encode([f"query: {q}" for q in queries]).astype(np.float32)
    np.save(path, vectors)
    key.write_text(want)
    return vectors


def per_query(split: str = "test", fixtures: bool = False) -> tuple[pd.DataFrame, dict]:
    """One row per query with an Exact product: recall of each list. Also the counts left out."""
    df = pd.read_parquet(
        config.processed_dir(fixtures) / f"{split}.parquet",
        columns=["query_id", "query", "locale", "product_id", "label"],
    )
    rows, counts = [], {"n_excluded_no_exact": {}, "n_skipped_empty": {}}
    for loc, part in df.groupby("locale", sort=False):
        exact = part[part.label == "E"].groupby("query_id").product_id.agg(list)
        queries = part.drop_duplicates("query_id").sort_values("query_id")
        counts["n_excluded_no_exact"][loc] = int((~queries.query_id.isin(exact.index)).sum())
        queries = queries[queries.query_id.isin(exact.index)]
        # Encoded before the tokenizer filter (the cache then holds across tokenizer steps) and
        # before the indexes load: e5 and both indexes at once did not fit in RAM (F2, 3.2 GB).
        qv = query_vectors(queries["query"].tolist(), split, loc, fixtures)
        dense.model.cache_clear()
        empty = np.array([not tokenize(q, loc) for q in queries["query"]], dtype=bool)
        counts["n_skipped_empty"][loc] = int(empty.sum())
        queries, qv = queries[~empty], qv[~empty]
        bi, di = bm25.Bm25Index(loc, "all", fixtures), dense.DenseIndex(loc, fixtures)
        if bi.ids != di.ids:
            raise SystemExit(f"bm25 and dense {loc} indexes list products in different orders")
        emb, ids = np.asarray(di.emb, dtype=np.float32), np.asarray(di.ids)
        t0 = time.time()
        for j, (qid, q) in enumerate(zip(queries.query_id, queries["query"], strict=True)):
            e = {bi.row[p] for p in exact[qid]}
            tops = fuse(bi.all_scores(q), emb @ qv[j], ids)
            rows.append((qid, loc, *(len(e & set(t[:K_RECALL].tolist())) / len(e) for t in tops)))
        took = time.time() - t0
        del bi, di, emb  # one locale's indexes at a time
        print(f"recall {split} {loc}: {len(queries):,} queries, {took:.0f} s", flush=True)
    return pd.DataFrame(rows, columns=["query_id", "locale", *LISTS]), counts


def summary(values) -> dict:
    lo, hi = stats.ci95(values)
    return {
        "recall": round(float(np.mean(values)), 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "n_queries": len(values),
    }


def paired(a: pd.Series, b: pd.Series) -> dict:
    delta, (lo, hi) = stats.paired_diff(a, b)
    return {
        "delta": round(delta, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "p_value": round(stats.sign_flip_p(a, b), 4),
        "n_queries": len(a),
    }


def block(pq: pd.DataFrame, counts: dict) -> dict:
    """Recall per list and locale, and the fusion against each list it fuses (all locales)."""
    parts = {**{loc: g for loc, g in pq.groupby("locale", sort=False)}, "all": pq}
    return {
        f"recall@{K_RECALL}": {s: {loc: summary(g[s]) for loc, g in parts.items()} for s in LISTS},
        "comparisons": [
            {"a": "rrf", "b": b, "locale": "all", **paired(pq.rrf, pq[b])}
            for b in ("bm25", "dense")
        ],
        **counts,
    }


STEPS_KEY = "retrieval_steps"


def steps(tag: str, against: str | None = None, split: str = "test", fixtures: bool = False):
    """One measured tokenizer/retrieval step (chunk F2): bm25 NDCG@10 on the judged candidates
    and recall@100 of each list, saved per query under `tag`, with paired CIs against the
    step `against` (the last kept one). Written to metrics.json under `retrieval_steps`."""
    import json
    from datetime import date

    from product_search_ranker.evaluate import metrics
    from product_search_ranker.evaluate import run as ev
    from product_search_ranker.text import TOKENIZER_VERSION

    out = ev.runs_dir(split, fixtures) / "steps"
    out.mkdir(parents=True, exist_ok=True)
    df = ev.load_split(split, fixtures)
    nd = metrics.per_query(df, bm25.score(df, fixtures))
    rec, counts = per_query(split, fixtures)
    nd.to_parquet(out / f"{tag}_ndcg.parquet", index=False)
    rec.to_parquet(out / f"{tag}_recall.parquet", index=False)

    locs = (*config.LOCALES, "all")

    def by_loc(frame, loc):
        return frame if loc == "all" else frame[frame.locale == loc]

    entry = {
        "updated": date.today().isoformat(),
        "git_sha": ev.git_sha(),
        "tokenizer_version": TOKENIZER_VERSION,
        "bm25_ndcg@10": {loc: ev.summary(by_loc(nd, loc)) for loc in locs},
        **block(rec, counts),
    }
    if against:
        nd0 = pd.read_parquet(out / f"{against}_ndcg.parquet")
        m = rec.merge(pd.read_parquet(out / f"{against}_recall.parquet"), on=["query_id", "locale"])
        entry["vs"] = against
        entry["paired"] = [
            {"metric": "bm25_ndcg@10", "locale": loc,
             **ev.compare(by_loc(nd, loc), by_loc(nd0, loc))}
            for loc in locs
        ] + [
            {"metric": f"recall@{K_RECALL} {s}", "locale": loc,
             **paired(by_loc(m, loc)[f"{s}_x"], by_loc(m, loc)[f"{s}_y"])}
            for s in ("bm25", "rrf") for loc in locs
        ]  # fmt: skip
    path = ev.report_path(split, fixtures)
    report = json.loads(path.read_text()) if path.exists() else {}
    report.setdefault(STEPS_KEY, {})[tag] = entry
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {path} [{STEPS_KEY}][{tag}]", flush=True)
    return path
