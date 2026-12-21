"""Per-query NDCG@k and reciprocal rank over each query's judged candidates (SPEC 3)."""

import numpy as np
import pandas as pd

from product_search_ranker import config


def dcg(gains, k: int | None = config.K) -> float:
    g = np.asarray(gains, dtype=np.float64)[:k]
    return float((g / np.log2(np.arange(2, len(g) + 2))).sum())


def ndcg(gains_in_rank_order, k: int | None = config.K) -> float | None:
    """None when IDCG is 0 (no candidate with gain > 0): the caller excludes and counts it."""
    idcg = dcg(sorted(gains_in_rank_order, reverse=True), k)
    if idcg == 0:
        return None
    return dcg(gains_in_rank_order, k) / idcg


def reciprocal_rank(labels_in_rank_order) -> float:
    """1 / rank of the first Exact candidate in the whole list, 0 if there is none."""
    for i, label in enumerate(labels_in_rank_order):
        if label == "E":
            return 1.0 / (i + 1)
    return 0.0


def per_query(
    df: pd.DataFrame, scores, k: int | None = config.K, gains: dict = config.GAINS
) -> pd.DataFrame:
    """One row per query: query_id, locale, ndcg (NaN if excluded), rr, excluded.

    Candidates are sorted by score, descending, ties broken by product_id so runs are
    deterministic. Excluded queries keep rr = NaN too, so both means use the same queries.
    `k=None` scores the whole list and `gains` swaps the label gains: both only for comparing
    with published numbers (R1); the project metric stays NDCG@10 with `config.GAINS`.
    """
    d = df[["query_id", "locale", "product_id", "label"]].assign(score=np.asarray(scores))
    d = d.sort_values(["query_id", "score", "product_id"], ascending=[True, False, True])
    d["gain"] = d.label.map(gains)
    if d.gain.isna().any():  # a NaN gain would give a NaN ndcg that is not marked excluded
        raise ValueError(f"labels without a gain: {sorted(map(str, set(d.label[d.gain.isna()])))}")
    if d.locale.isna().any():
        raise ValueError(f"{int(d.locale.isna().sum())} rows have no locale")
    rows = []
    for (qid, locale), g in d.groupby(["query_id", "locale"], sort=False):
        n = ndcg(g.gain.to_numpy(), k)
        rr = reciprocal_rank(g.label.to_numpy()) if n is not None else np.nan
        rows.append((qid, locale, np.nan if n is None else n, rr, n is None))
    return pd.DataFrame(rows, columns=["query_id", "locale", "ndcg", "rr", "excluded"])
