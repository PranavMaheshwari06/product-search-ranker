"""Reciprocal rank fusion of bm25 and dense within each query's candidates (SPEC 5.3), and the
fused full-index retrieval that picks the candidates the demo serves (SPEC 12)."""

from collections import defaultdict

import numpy as np
import pandas as pd

from product_search_ranker.retrieval import bm25, dense

K_RRF = 60
N_RETRIEVE = 200  # per retriever
N_RERANK = 100  # fused candidates scored by LTR


def ranks(df: pd.DataFrame, scores) -> np.ndarray:
    """1-based rank within each query; same order as metrics.per_query (ties by product_id)."""
    d = pd.DataFrame(
        {
            "query_id": df.query_id.to_numpy(),
            "product_id": df.product_id.to_numpy(),
            "score": np.asarray(scores),
        }
    )
    d = d.sort_values(["query_id", "score", "product_id"], ascending=[True, False, True])
    out = np.empty(len(d))
    out[d.index.to_numpy()] = d.groupby("query_id").cumcount().to_numpy() + 1
    return out


def rrf(df: pd.DataFrame, *score_arrays, k: int = K_RRF) -> np.ndarray:
    return sum(1.0 / (k + ranks(df, s)) for s in score_arrays)


def score(df: pd.DataFrame, fixtures: bool = False) -> np.ndarray:
    return rrf(df, bm25.score(df, fixtures), dense.score(df, fixtures))


def _top(scores: np.ndarray, ids: np.ndarray, n: int, positive_only: bool = False) -> np.ndarray:
    """Rows of the n highest scores, ties broken by product_id (as in evaluation)."""
    rows = np.flatnonzero(scores > 0) if positive_only else np.arange(len(scores))
    if len(rows) > n:
        kth = np.partition(scores[rows], len(rows) - n)[len(rows) - n]  # the n-th largest
        rows = rows[scores[rows] >= kth]
    return rows[np.lexsort((ids[rows], -scores[rows]))][:n]


def fuse(b: np.ndarray, d: np.ndarray, ids: np.ndarray, n: int = N_RETRIEVE):
    """-> (bm25 top n, dense top n, their RRF fusion), as index rows, best first.

    BM25 keeps only products that match a query word: a zero score is no evidence, and filling
    the list with zero-score ties would rank them by product_id alone.
    """
    b_top, d_top = _top(b, ids, n, positive_only=True), _top(d, ids, n)
    rrf: dict[int, float] = defaultdict(float)
    for top in (b_top, d_top):
        for rank, row in enumerate(top.tolist(), 1):
            rrf[row] += 1.0 / (K_RRF + rank)
    rows = np.fromiter(rrf.keys(), dtype=np.int64, count=len(rrf))
    s = np.fromiter(rrf.values(), dtype=np.float64, count=len(rrf))
    return b_top, d_top, rows[np.lexsort((ids[rows], -s))]


def serving_rows(b: np.ndarray, d: np.ndarray, ids: np.ndarray) -> np.ndarray:
    """Index rows of the candidates the demo ranks: the fused top N_RERANK, best first."""
    return fuse(b, d, ids)[2][:N_RERANK]
