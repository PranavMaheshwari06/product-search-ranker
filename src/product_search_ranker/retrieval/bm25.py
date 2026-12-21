"""BM25 (bm25s) over each locale's products; one index per (locale, field)."""

import json
import shutil
import time
from pathlib import Path

import bm25s
import numpy as np
import pandas as pd

from product_search_ranker import config
from product_search_ranker.text import TOKENIZER_VERSION, tokenize

# The description is long and noisy, so it stays out of `all` and gets its own index for LTR.
FIELDS = {
    "all": ("product_title", "product_brand", "product_color", "product_bullet_point"),
    "title": ("product_title",),
    "bullets": ("product_bullet_point",),
    "brand": ("product_brand",),
    "desc": ("product_description",),
}


def index_dir(locale: str, field: str = "all", fixtures: bool = False) -> Path:
    return config.indexes_dir(fixtures) / f"bm25_{locale}_{field}"


def _meta(field: str, n_products: int, data_sha: str | None) -> dict:
    """What an index was built from; `meta.json` in its folder."""
    return {
        "field": field,
        "columns": list(FIELDS[field]),
        "tokenizer": TOKENIZER_VERSION,
        "n_products": n_products,
        "data_sha": data_sha,
    }


def mismatch(path: Path, field: str, data_sha: str | None = None) -> str | None:
    """Why the index at `path` does not fit the current code and data, or None if it does.

    `data_sha` None skips the data check (demo indexes record theirs in `demo_meta.json`).
    """
    meta_path = path / "meta.json"
    if not meta_path.exists():
        return "no meta.json"
    meta = json.loads(meta_path.read_text())
    n = len((path / "product_ids.txt").read_text().split("\n"))
    want = _meta(field, n, data_sha if data_sha is not None else meta.get("data_sha"))
    diff = [k for k in want if meta.get(k) != want[k]]
    return f"meta.json differs in {', '.join(diff)}" if diff else None


def write_index(
    products: pd.DataFrame, locale: str, field: str, out: Path, data_sha: str | None = None
) -> Path:
    """Index `products` (rows in this order) into `out`, written atomically, with its meta."""
    t0 = time.time()
    cols = list(FIELDS[field])
    # Token ids are built here so the corpus is never held as millions of token strings.
    vocab: dict[str, int] = {}
    corpus = [
        [vocab.setdefault(t, len(vocab)) for t in tokenize(" ".join(filter(None, row)), locale)]
        for row in products[cols].itertuples(index=False, name=None)
    ]
    retriever = bm25s.BM25()
    retriever.index((corpus, vocab), show_progress=False)
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    retriever.save(tmp, show_progress=False)
    (tmp / "product_ids.txt").write_text("\n".join(products.product_id))
    (tmp / "meta.json").write_text(json.dumps(_meta(field, len(products), data_sha)))
    shutil.rmtree(out, ignore_errors=True)  # a stale index being replaced
    tmp.rename(out)
    print(f"wrote {out} ({len(products):,} products, {time.time() - t0:.0f} s)")
    return out


def build(locale: str, field: str = "all", fixtures: bool = False) -> Path:
    """Build and save one index; skipped when it exists and its meta fits code and data."""
    from product_search_ranker.evaluate.run import data_sha

    out, sha = index_dir(locale, field, fixtures), data_sha(fixtures)
    if (out / "product_ids.txt").exists():
        reason = mismatch(out, field, sha)
        if reason is None:
            print(f"exists {out}")
            return out
        print(f"{out}: {reason}, rebuilding", flush=True)
    path = config.processed_dir(fixtures) / f"products_{locale}.parquet"
    products = pd.read_parquet(path, columns=["product_id", *FIELDS[field]])
    return write_index(products, locale, field, out, sha)


class Bm25Index:
    """A loaded index plus the product_id -> row lookup."""

    def __init__(
        self, locale: str, field: str = "all", fixtures: bool = False, path: Path | None = None
    ):
        sha = None
        if path is None:
            from product_search_ranker.evaluate.run import data_sha

            path, sha = build(locale, field, fixtures), data_sha(fixtures)
        if reason := mismatch(path, field, sha):
            raise SystemExit(f"{path}: {reason}; rebuild it (`psr index` or `psr build-demo`)")
        self.locale = locale
        self.retriever = bm25s.BM25.load(path, show_progress=False)
        self.ids = (path / "product_ids.txt").read_text().split("\n")
        self.row = {pid: i for i, pid in enumerate(self.ids)}
        if (n_docs := self.retriever.scores["num_docs"]) != len(self.ids):
            raise SystemExit(f"{path}: {n_docs} indexed documents for {len(self.ids)} ids")

    def all_scores(self, query: str) -> np.ndarray:
        """BM25 score of `query` for every product of the index, in index order."""
        ids = self.retriever.get_tokens_ids(tokenize(query, self.locale))
        if not ids:
            return np.zeros(len(self.ids), dtype=np.float32)
        return self.retriever.get_scores(ids)

    def scores(self, query: str, product_ids) -> np.ndarray:
        """BM25 score of `query` for each product, read from the full-index score vector."""
        rows = np.fromiter((self.row[p] for p in product_ids), dtype=np.int64)
        return self.all_scores(query)[rows]


def score(df: pd.DataFrame, fixtures: bool = False, field: str = "all") -> np.ndarray:
    """Score every (query, candidate) row of `df`; result is aligned with `df`."""
    df = df.reset_index(drop=True)
    out = np.zeros(len(df), dtype=np.float64)
    for locale, part in df.groupby("locale", sort=False):
        index = Bm25Index(locale, field, fixtures)
        for (_, query), g in part.groupby(["query_id", "query"], sort=False):
            out[g.index] = index.scores(query, g.product_id)
    return out
