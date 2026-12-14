"""Demo index and the search path behind the API (SPEC 12).

`psr build-demo` writes `indexes/demo/`: per locale the product table, the five BM25 field indexes
and the e5 embeddings (sliced from the full dense index, so no new embedding job), plus a 3-D PCA
of those embeddings for the page's background cloud (`cloud.json`, `projection.npz`). It then writes
`demo.json`: recall@100 of the retrieval stage on the *full* locale indexes over every test query
(SPEC 3 "full-index retrieval"), and `/search` latency on the demo index.
"""

import json
import os
import shutil
import threading
import time
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from product_search_ranker import config
from product_search_ranker.evaluate import stats
from product_search_ranker.rank import features, ltr
from product_search_ranker.retrieval import bm25, dense
from product_search_ranker.retrieval.hybrid import K_RRF
from product_search_ranker.text import tokenize

N_RETRIEVE = 200  # per retriever
N_RERANK = 100  # fused candidates scored by LTR
K_RECALL = 100
N_LATENCY = 500
N_CLOUD = 900  # background points on the demo page
SHOWN = ["product_title", "product_brand", "product_color"]
# HF fast tokenizers are not safe to call from two threads at once (FastAPI sync endpoints).
_ENCODE_LOCK = threading.Lock()


def demo_dir(fixtures: bool = False) -> Path:
    return config.indexes_dir(fixtures) / "demo"


def select(n_products: int, fixtures: bool = False) -> tuple[dict[str, pd.DataFrame], list]:
    """Products per locale and the test queries whose candidates are all in them.

    Test queries in seeded random order add their candidates while those fit in half the budget;
    seeded random products fill the rest, so the queries do not compete only with each other.
    """
    processed = config.processed_dir(fixtures)
    test = pd.read_parquet(processed / "test.parquet", columns=["query_id", "locale", "product_id"])
    rng = np.random.default_rng(config.SEED)
    groups = test.groupby("query_id")[["locale", "product_id"]]
    chosen: set[tuple[str, str]] = set()
    query_ids = []
    for qid in rng.permutation(np.sort(test.query_id.unique())).tolist():
        g = groups.get_group(qid)
        new = set(zip(g.locale, g.product_id, strict=True)) - chosen
        if len(chosen) + len(new) > n_products // 2:
            break
        chosen |= new
        query_ids.append(qid)
    products = {
        loc: pd.read_parquet(processed / f"products_{loc}.parquet") for loc in config.LOCALES
    }
    rest = sorted({(loc, p) for loc, df in products.items() for p in df.product_id} - chosen)
    fill = rng.choice(len(rest), size=min(n_products - len(chosen), len(rest)), replace=False)
    chosen |= {rest[i] for i in fill}
    out = {}
    for loc, df in products.items():
        keep = {p for lo, p in chosen if lo == loc}
        out[loc] = df[df.product_id.isin(keep)].sort_values("product_id").reset_index(drop=True)
    if sum(len(df) for df in out.values()) != len(chosen):
        raise SystemExit("test candidates missing from or duplicated in the product tables")
    return out, sorted(query_ids)


def build(n_products: int, fixtures: bool = False) -> Path:
    """Write the demo index to a temp folder, then swap it in."""
    from product_search_ranker.evaluate.run import data_sha

    out = demo_dir(fixtures)
    tmp = out.with_name("demo.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    products, query_ids = select(n_products, fixtures)
    for loc, p in products.items():
        p.to_parquet(tmp / f"products_{loc}.parquet", index=False)
        for field in bm25.FIELDS:
            bm25.write_index(p, loc, field, tmp / f"bm25_{loc}_{field}")
        full = dense.DenseIndex(loc, fixtures)
        rows = np.fromiter((full.row[pid] for pid in p.product_id), dtype=np.int64)
        (tmp / f"dense_{loc}").mkdir()
        np.save(tmp / f"dense_{loc}" / "embeddings.npy", np.asarray(full.emb[rows]))
        (tmp / f"dense_{loc}" / "product_ids.txt").write_text("\n".join(p.product_id))
    meta = {
        "built": date.today().isoformat(),
        "data_sha": data_sha(fixtures),
        "dense_model": dense.MODEL,
        "seed": config.SEED,
        "n_products": {loc: len(p) for loc, p in products.items()},
        "n_test_queries": len(query_ids),
        "test_query_ids": query_ids,
    }
    meta["cloud"] = _write_cloud(tmp, products)
    (tmp / "demo_meta.json").write_text(json.dumps(meta))
    old = out.with_name("demo.old")
    shutil.rmtree(old, ignore_errors=True)
    if out.exists():
        out.rename(old)  # two renames, so a reader never finds a half-deleted index
    tmp.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    print(f"wrote {out} ({sum(meta['n_products'].values()):,} products, {len(query_ids)} queries)")
    return out


def _write_cloud(path: Path, products: dict[str, pd.DataFrame]) -> dict:
    """PCA of all demo embeddings to 3-D; a seeded sample of N_CLOUD points goes to `cloud.json`,
    the projection to `projection.npz` so /search can place the query and its results."""
    from sklearn.decomposition import PCA

    emb = np.concatenate([np.load(path / f"dense_{loc}" / "embeddings.npy") for loc in products])
    pca = PCA(n_components=3, random_state=config.SEED).fit(emb)
    xyz = pca.transform(emb)
    scale = float(np.abs(xyz).max())  # points land in [-1, 1]
    np.savez(path / "projection.npz", mean=pca.mean_, components=pca.components_, scale=scale)
    rng = np.random.default_rng(config.SEED)
    sample = rng.choice(len(emb), size=min(N_CLOUD, len(emb)), replace=False)
    cloud = {
        "variance_3d": round(float(pca.explained_variance_ratio_.sum()), 4),
        "n_points": len(sample),
    }
    points = np.round(xyz[np.sort(sample)] / scale, 3).tolist()
    (path / "cloud.json").write_text(json.dumps({**cloud, "points": points}))
    return cloud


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


def _query_vectors(queries: list[str]) -> np.ndarray:
    with _ENCODE_LOCK:
        return dense.encode([f"query: {q}" for q in queries]).astype(np.float32)


def _json_value(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else v


class DemoIndex:
    """The loaded demo index and LTR model; `search` and `explain` back the API."""

    def __init__(self, fixtures: bool = False, path: Path | None = None):
        path = path or demo_dir(fixtures)
        if not (path / "demo_meta.json").exists():
            raise SystemExit(f"{path} is missing: run `psr build-demo` first")
        if not (path / "projection.npz").exists():
            raise SystemExit(f"{path} predates the page's cloud: rerun `psr build-demo`")
        self.booster = ltr._load("ltr", fixtures)
        self.products, self.bm25, self.emb, self.ids = {}, {}, {}, {}
        for loc in config.LOCALES:
            p = pd.read_parquet(path / f"products_{loc}.parquet")
            self.products[loc] = p.set_index("product_id", drop=False)
            self.bm25[loc] = {
                f: bm25.Bm25Index(loc, f, path=path / f"bm25_{loc}_{f}") for f in bm25.FIELDS
            }
            d = dense.DenseIndex(loc, path=path / f"dense_{loc}")
            self.emb[loc] = np.asarray(d.emb, dtype=np.float32)
            self.ids[loc] = np.asarray(d.ids)
            aligned = [d.ids, *(i.ids for i in self.bm25[loc].values())]
            if any(ids != p.product_id.tolist() for ids in aligned):
                raise SystemExit(f"{path}: {loc} indexes are not aligned; rerun `psr build-demo`")
        with np.load(path / "projection.npz") as proj:
            self.proj = (proj["mean"], proj["components"].T / float(proj["scale"]))
        # /explain usually follows a /search for the same query: reuse its candidates.
        self.candidates = lru_cache(maxsize=128)(self._candidates)

    def _xyz(self, vectors: np.ndarray) -> list:
        mean, components = self.proj
        return np.round((vectors - mean) @ components, 3).tolist()

    def _candidates(self, query: str, locale: str) -> tuple[pd.DataFrame, list | None]:
        """Fused candidates with their FEATURES, LTR `score` and cloud `xyz`, best first, and the
        query's cloud position; no candidates when no query word survives tokenization (e.g.
        only stopwords or punctuation)."""
        if not tokenize(query, locale):
            cols = ["product_id", *features.FEATURES, "score", "xyz", *SHOWN]
            return pd.DataFrame(columns=cols), None
        b = self.bm25[locale]["all"].all_scores(query)
        qv = _query_vectors([query])[0]
        d = self.emb[locale] @ qv
        rows = fuse(b, d, self.ids[locale])[2][:N_RERANK]
        df = self.products[locale].iloc[rows].reset_index(drop=True)
        df.insert(0, "query_id", 0)
        df.insert(1, "query", query)
        scores = {"bm25_all": b[rows], "dense_cos": d[rows]}
        for field, index in self.bm25[locale].items():
            if field != "all":
                scores[f"bm25_{field}"] = index.all_scores(query)[rows]
        feat = features.assemble(df, scores)
        feat["score"] = ltr.predict(self.booster, feat) if len(feat) else []
        feat = feat.join(df[SHOWN])
        feat["xyz"] = self._xyz(self.emb[locale][rows])
        feat = feat.sort_values(["score", "product_id"], ascending=[False, True], ignore_index=True)
        return feat, self._xyz(qv[None])[0]

    def query_xyz(self, query: str, locale: str = "us") -> list | None:
        return self.candidates(query, locale)[1]

    def search(self, query: str, locale: str = "us", k: int = 10) -> list[dict]:
        feat = self.candidates(query, locale)[0].head(k)
        return [
            {
                "rank": i + 1,
                "product_id": r.product_id,
                "title": _json_value(r.product_title),
                "brand": _json_value(r.product_brand),
                "color": _json_value(r.product_color),
                "score": float(r.score),
                # Ranks among the fused candidates; a product no query word matched has none.
                "bm25_rank": int(r.bm25_rank) if r.bm25_all > 0 else None,
                "dense_rank": int(r.dense_rank),
                "xyz": r.xyz,
            }
            for i, r in enumerate(feat.itertuples(index=False))
        ]

    def explain(self, query: str, locale: str, product_id: str) -> dict | None:
        """Per-feature contributions (LightGBM pred_contrib) to the product's score; None if the
        product is not among the query's candidates."""
        feat = self.candidates(query, locale)[0]
        hit = feat.index[feat.product_id == product_id]
        if not len(hit):
            return None
        row = feat.loc[hit, features.FEATURES]
        it = self.booster.best_iteration or None
        contrib = self.booster.predict(row, pred_contrib=True, num_iteration=it)[0]
        return {
            "product_id": product_id,
            "rank": int(hit[0]) + 1,
            "score": float(feat.score.iloc[hit[0]]),
            "bias": float(contrib[-1]),
            "contributions": dict(zip(features.FEATURES, map(float, contrib[:-1]), strict=True)),
            "values": {f: _json_value(float(v)) for f, v in row.iloc[0].items()},
        }


def _summary(values) -> dict:
    lo, hi = stats.ci95(values)
    mean = float(np.mean(values))
    return {
        "recall": round(mean, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "n_queries": len(values),
    }


def recall(fixtures: bool = False) -> dict:
    """Recall@100 of bm25, dense and their RRF fusion on the full locale indexes, test split."""
    path = config.processed_dir(fixtures) / "test.parquet"
    test = pd.read_parquet(path, columns=["query_id", "query", "locale", "product_id", "label"])
    rows, n_excluded = [], {}
    for loc, part in test.groupby("locale", sort=False):
        bi, di = bm25.Bm25Index(loc, "all", fixtures), dense.DenseIndex(loc, fixtures)
        if bi.ids != di.ids:
            raise SystemExit(f"bm25 and dense {loc} indexes list products in different orders")
        emb, ids = np.asarray(di.emb, dtype=np.float32), np.asarray(di.ids)
        exact = part[part.label == "E"].groupby("query_id").product_id.agg(list)
        queries = part.drop_duplicates("query_id")
        n_excluded[loc] = int((~queries.query_id.isin(exact.index)).sum())
        queries = queries[queries.query_id.isin(exact.index)]
        t0 = time.time()
        for start in range(0, len(queries), 128):
            batch = queries.iloc[start : start + 128]
            dmat = _query_vectors(batch["query"].tolist()) @ emb.T
            for j, (qid, q) in enumerate(zip(batch.query_id, batch["query"], strict=True)):
                e = {bi.row[p] for p in exact[qid]}
                tops = fuse(bi.all_scores(q), dmat[j], ids)
                rows.append((loc, *(len(e & set(t[:K_RECALL].tolist())) / len(e) for t in tops)))
        print(f"recall {loc}: {len(queries):,} queries, {time.time() - t0:.0f} s", flush=True)
    df = pd.DataFrame(rows, columns=["locale", "bm25", "dense", "rrf"])
    parts = {**dict(tuple(df.groupby("locale", sort=False))), "all": df}
    out = {s: {loc: _summary(p[s]) for loc, p in parts.items()} for s in ("bm25", "dense", "rrf")}
    comparisons = []
    for a, b in (("rrf", "bm25"), ("rrf", "dense")):
        delta, (lo, hi) = stats.paired_diff(df[a], df[b])
        comparisons.append(
            {
                "a": a, "b": b, "locale": "all", "delta": round(delta, 4),
                "ci95": [round(lo, 4), round(hi, 4)],
                "p_value": round(stats.sign_flip_p(df[a], df[b]), 4), "n_queries": len(df),
            }
        )  # fmt: skip
    return {"recall@100": out, "comparisons": comparisons, "n_excluded_no_exact": n_excluded}


def latency(index: DemoIndex, fixtures: bool = False, k: int = 10) -> dict:
    """Wall time of `search` for up to N_LATENCY of the demo's test queries, after a warm-up."""
    import torch

    meta = json.loads((demo_dir(fixtures) / "demo_meta.json").read_text())
    test = pd.read_parquet(
        config.processed_dir(fixtures) / "test.parquet", columns=["query_id", "query", "locale"]
    )
    q = test[test.query_id.isin(meta["test_query_ids"])].drop_duplicates(["query", "locale"])
    q = q.sample(n=min(N_LATENCY, len(q)), random_state=config.SEED)
    for _, first in q.groupby("locale").head(1).iterrows():  # loads e5, touches each index
        index.search(first["query"], first.locale, k)
    index.candidates.cache_clear()  # every timed query is computed, never served from the cache
    ms = []
    for query, loc in zip(q["query"], q.locale, strict=True):
        t = time.perf_counter()
        index.search(query, loc, k)
        ms.append((time.perf_counter() - t) * 1000)
    return {
        "p50": round(float(np.percentile(ms, 50)), 1),
        "p95": round(float(np.percentile(ms, 95)), 1),
        "mean": round(float(np.mean(ms)), 1),
        "n_queries": len(ms),
        "k": k,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "cpu_count": os.cpu_count(),
        "torch_threads": torch.get_num_threads(),
    }


def report(fixtures: bool = False) -> Path:
    from product_search_ranker.evaluate.run import data_sha, git_sha

    meta = json.loads((demo_dir(fixtures) / "demo_meta.json").read_text())
    out = {
        "updated": date.today().isoformat(),
        "git_sha": git_sha(),
        "data_sha": data_sha(fixtures),
        "split": "test",
        "retrieve_per_system": N_RETRIEVE,
        "rerank": N_RERANK,
        **recall(fixtures),
        "demo_index": {k: meta[k] for k in ("n_products", "n_test_queries", "built", "cloud")},
        "latency_ms": latency(DemoIndex(fixtures), fixtures),
    }
    path = config.eval_reports_dir(fixtures) / "demo.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {path}")
    return path
