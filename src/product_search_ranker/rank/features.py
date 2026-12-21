"""LTR features per (query, product) row (SPEC 5.4). Nothing here reads `label`.

Features for a split are cached in `<processed>/features_<split>.parquet`; each BM25 field and the
dense score are cached on their own first, so a crashed build resumes where it stopped.
"""

import json
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from product_search_ranker import config
from product_search_ranker.retrieval import bm25, dense, hybrid
from product_search_ranker.text import TOKEN_RE, TOKENIZER_VERSION, normalize, tokenize

TEXT_COLUMNS = [
    "product_title",
    "product_brand",
    "product_color",
    "product_bullet_point",
    "title_raw_len",
    "bullet_raw_len",
    "description_raw_len",
]
KEY_COLUMNS = ["query_id", "query", "locale", "product_id"]

FEATURES = [
    "bm25_all",
    "bm25_title",
    "bm25_bullets",
    "bm25_brand",
    "bm25_desc",
    "bm25_rank",
    "dense_cos",
    "dense_rank",
    "rrf_score",
    "title_jaccard",
    "query_tokens_in_title",
    "brand_in_query",
    "color_in_query",
    "number_match",
    "title_len",
    "has_description",
    "bullet_len",  # SPEC lists n_bullets; `prepare` flattens bullets, so their length stands in
    "query_len",
    "n_candidates",
    "locale_es",
]
NUMBER_RE = re.compile(r"\d+")


def features_path(split: str, fixtures: bool = False) -> Path:
    return config.processed_dir(fixtures) / f"features_{split}.parquet"


def _cached(path: Path, compute, n_rows: int) -> np.ndarray:
    """`compute()` saved at `path`, or the saved copy if it holds one value per row."""
    if path.exists():
        values = np.load(path)
        if len(values) != n_rows:
            raise SystemExit(f"{path}: {len(values)} values for {n_rows} rows; delete its folder")
        return values
    values = np.asarray(compute(), dtype=np.float64)
    tmp = path.with_name(path.stem + ".tmp.npy")
    np.save(tmp, values)
    tmp.rename(path)
    return values


def _phrase(s: str | None) -> str:
    return " " + " ".join(TOKEN_RE.findall(normalize(s or ""))) + " "


def text_features(df: pd.DataFrame) -> pd.DataFrame:
    """Overlap and shape features computed from the query and the product's own fields."""
    queries = df[["query_id", "query", "locale"]].drop_duplicates("query_id")
    q_tok = {qid: set(tokenize(q, loc)) for qid, q, loc in queries.values}
    q_phrase = {qid: _phrase(q) for qid, q, _ in queries.values}
    rows = []
    for r in df.itertuples(index=False):
        q = q_tok[r.query_id]
        title = set(tokenize(r.product_title, r.locale))
        inter, union = len(q & title), len(q | title)
        brand, color = _phrase(r.product_brand), _phrase(r.product_color)
        nums = {t for t in q if NUMBER_RE.fullmatch(t)}
        if nums:
            body = title | set(tokenize(r.product_bullet_point, r.locale))
            num_match = len(nums & body) / len(nums)
        else:
            num_match = np.nan  # no number in the query: the feature does not apply
        rows.append(
            (
                inter / union if union else 0.0,
                inter / len(q) if q else 0.0,
                float(brand.strip() != "" and brand in q_phrase[r.query_id]),
                float(color.strip() != "" and color in q_phrase[r.query_id]),
                num_match,
            )
        )
    cols = ["title_jaccard", "query_tokens_in_title", "brand_in_query", "color_in_query"]
    out = pd.DataFrame(rows, columns=[*cols, "number_match"], index=df.index)
    out["title_len"] = df.title_raw_len.astype(float)
    out["has_description"] = (df.description_raw_len.astype(float) > 0).astype(float)
    out["bullet_len"] = df.bullet_raw_len.astype(float)
    out["query_len"] = df.query_id.map(lambda qid: len(q_tok[qid])).astype(float)
    out["n_candidates"] = df.groupby("query_id").product_id.transform("size").astype(float)
    out["locale_es"] = (df.locale == "es").astype(float)
    return out


def assemble(df: pd.DataFrame, scores: dict) -> pd.DataFrame:
    """The FEATURES for `df`'s rows from their BM25 field scores and `dense_cos`.

    Training (`build`) and serving (`serve/demo_index.py`) both go through here, so ranks, RRF and
    `n_candidates` are always taken within the candidate set `df` holds.
    """
    out = df[["query_id", "locale", "product_id"]].copy()
    for name in [*(f"bm25_{f}" for f in bm25.FIELDS), "dense_cos"]:
        out[name] = np.asarray(scores[name], dtype=np.float64)
    out["bm25_rank"] = hybrid.ranks(df, out.bm25_all)
    out["dense_rank"] = hybrid.ranks(df, out.dense_cos)
    out["rrf_score"] = 1 / (hybrid.K_RRF + out.bm25_rank) + 1 / (hybrid.K_RRF + out.dense_rank)
    return out.join(text_features(df))


def _fingerprint(fixtures: bool) -> dict:
    """What cached features depend on besides the split: data, feature list, tokenizer, e5."""
    from product_search_ranker.evaluate.run import data_sha

    return {
        "data_sha": data_sha(fixtures),
        "features": FEATURES,
        "tokenizer": TOKENIZER_VERSION,
        "model": dense.MODEL,
        "device": dense.device(),
    }


def build(split: str, fixtures: bool = False) -> pd.DataFrame:
    """Feature table for a split, rows in the order of the split's parquet file.

    A stale cache (other fingerprint) is cleared before anything is reused, and each cached
    score array must hold one value per row, so a crashed build resumes only from its own work.
    """
    path = features_path(split, fixtures)
    cache = path.with_suffix("")
    # ponytail: an index rebuilt with the same data, tokenizer and model is assumed to give the
    # same scores (bm25s and e5 are deterministic); delete features_* by hand otherwise.
    if _fresh(path, _fingerprint(fixtures)) and path.exists():
        return pd.read_parquet(path)
    df = pd.read_parquet(
        config.processed_dir(fixtures) / f"{split}.parquet",
        columns=[*KEY_COLUMNS, "label", *TEXT_COLUMNS],
    )
    keys = df[KEY_COLUMNS]
    scores = {}
    for field in bm25.FIELDS:
        scores[f"bm25_{field}"] = _cached(
            cache / f"bm25_{field}.npy", lambda f=field: bm25.score(keys, fixtures, f), len(df)
        )
        print(f"{split}: bm25_{field} ready", flush=True)
    scores["dense_cos"] = _cached(
        cache / "dense_cos.npy", lambda: dense.score(keys, fixtures), len(df)
    )
    print(f"{split}: dense_cos ready", flush=True)
    out = assemble(df, scores)
    out.insert(3, "label", df.label.to_numpy())
    tmp = path.with_name(path.stem + ".tmp.parquet")
    out.to_parquet(tmp, index=False)
    tmp.rename(path)
    print(f"wrote {path} ({len(out):,} rows)", flush=True)
    return out


OPEN_SHARD = 1_000  # queries per resumable shard of an open table


def open_path(split: str, fixtures: bool = False) -> Path:
    return config.processed_dir(fixtures) / f"features_{split}_open.parquet"


def _fresh(path: Path, fp: dict) -> bool:
    """True if `path`'s cache folder holds `fp`; otherwise clear both and start over."""
    cache, fp_path = path.with_suffix(""), path.with_suffix("") / "fingerprint.json"
    if fp_path.exists() and json.loads(fp_path.read_text()) == fp:
        return True
    if path.exists() or cache.exists():
        print(f"{path.name}: cache is stale, rebuilding", flush=True)
    path.unlink(missing_ok=True)
    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    fp_path.write_text(json.dumps(fp))
    return False


def _query_vectors(path: Path, queries: list[str]) -> np.ndarray:
    """e5 query vectors as `DemoIndex` makes them, cached: the one step that uses the GPU."""
    if not path.exists():
        vectors = dense.encode([f"query: {q}" for q in queries]).astype(np.float32)
        tmp = path.with_name(path.stem + ".tmp.npy")
        np.save(tmp, vectors)
        tmp.rename(path)
    vectors = np.load(path)
    if len(vectors) != len(queries):
        raise SystemExit(f"{path}: {len(vectors)} vectors for {len(queries)} queries; delete it")
    return vectors


def _open_shard(qs: pd.DataFrame, qv, emb, ids, indexes):
    """Candidate rows and their BM25 field and dense scores for the queries in `qs`."""
    keys, scores = [], {name: [] for name in [*(f"bm25_{f}" for f in bm25.FIELDS), "dense_cos"]}
    for qid, query, qv_row in qs[["query_id", "query", "qv_row"]].itertuples(index=False):
        field_scores = {f: index.all_scores(query) for f, index in indexes.items()}
        # One query at a time, as `DemoIndex`: a batched matmul rounds differently and flips
        # near-tied dense ranks.
        d = emb @ qv[qv_row]
        if not np.isfinite(d).all():
            raise SystemExit(f"query {qid}: non-finite dense scores")
        rows = hybrid.serving_rows(field_scores["all"], d, ids)
        keys.append(pd.DataFrame({"query_id": qid, "query": query, "product_id": ids[rows]}))
        for f, s in field_scores.items():
            scores[f"bm25_{f}"].append(s[rows])
        scores["dense_cos"].append(d[rows])
    return pd.concat(keys, ignore_index=True), {k: np.concatenate(v) for k, v in scores.items()}


def build_open(split: str, fixtures: bool = False) -> pd.DataFrame:
    """Feature table over the candidates the demo serves (setting (b) of the evaluation).

    Per query: the fused top N_RERANK of the full locale index (`hybrid.serving_rows`, as
    `DemoIndex`), so ranks, RRF and `n_candidates` look as they do at serving. Only served rows,
    in every split: judged products retrieval missed are left out, because added rows would sit
    below every served rank, nearly all relevant, and teach the model a pattern serving never
    shows. Queries with no word left after tokenization are skipped (the demo shows nothing).
    `label` is the judged label, None for products nobody judged. Shards of OPEN_SHARD queries
    are cached, so a killed build resumes.
    """
    import hashlib

    path = open_path(split, fixtures)
    processed = config.processed_dir(fixtures)
    judged = pd.read_parquet(processed / f"{split}.parquet", columns=[*KEY_COLUMNS, "label"])
    queries = judged.drop_duplicates("query_id")[["query_id", "query", "locale"]]
    queries = queries[
        [bool(tokenize(q, loc)) for q, loc in zip(queries["query"], queries.locale, strict=True)]
    ]
    queries = queries.sort_values("query_id")
    fp = {
        **_fingerprint(fixtures),
        "queries_sha": hashlib.sha256(queries.to_csv(index=False).encode()).hexdigest(),
        "retrieve": [hybrid.N_RETRIEVE, hybrid.N_RERANK],
        "shard": OPEN_SHARD,
    }
    if _fresh(path, fp) and path.exists():
        return pd.read_parquet(path)
    cache = path.with_suffix("")
    shards = []
    for locale in config.LOCALES:
        qs = queries[queries.locale == locale][["query_id", "query"]]
        if qs.empty:
            continue
        qs = qs.assign(qv_row=np.arange(len(qs)))
        names = [cache / f"{locale}_{i:04d}.parquet" for i in range(-(-len(qs) // OPEN_SHARD))]
        shards += names
        if all(n.exists() for n in names):
            continue
        qv = _query_vectors(cache / f"qvec_{locale}.npy", qs["query"].tolist())
        d_index = dense.DenseIndex(locale, fixtures)
        ids = np.asarray(d_index.ids)
        indexes = {f: bm25.Bm25Index(locale, f, fixtures) for f in bm25.FIELDS}
        if any(index.ids != d_index.ids for index in indexes.values()):
            raise SystemExit(f"{locale}: BM25 and dense indexes list products in different orders")
        emb = np.asarray(d_index.emb, dtype=np.float32)
        products = pd.read_parquet(
            processed / f"products_{locale}.parquet", columns=["product_id", *TEXT_COLUMNS]
        ).set_index("product_id")
        if not products.index.is_unique:
            raise SystemExit(f"products_{locale}.parquet lists a product twice")
        labels = judged[judged.locale == locale].set_index(["query_id", "product_id"]).label
        for i, name in enumerate(names):
            if name.exists():
                continue
            part = qs.iloc[i * OPEN_SHARD : (i + 1) * OPEN_SHARD]
            df, scores = _open_shard(part, qv, emb, ids, indexes)
            df.insert(2, "locale", locale)
            df = df.join(products, on="product_id")
            if df.title_raw_len.isna().any():
                raise SystemExit(f"{locale}: indexed products missing from products_{locale}")
            out = assemble(df, scores)
            pairs = pd.MultiIndex.from_frame(df[["query_id", "product_id"]])
            out.insert(3, "label", labels.reindex(pairs).to_numpy())
            if out.label.isna().all():
                raise SystemExit(f"{name.name}: no served row carries a judged label; keys differ?")
            tmp = name.with_name(name.stem + ".tmp.parquet")
            out.to_parquet(tmp, index=False)
            tmp.rename(name)
            print(f"{split} {locale}: shard {i + 1}/{len(names)} ({len(out):,} rows)", flush=True)
        del emb, indexes, products
    out = pd.concat([pd.read_parquet(n) for n in shards], ignore_index=True)
    if set(out.query_id) != set(queries.query_id):
        raise SystemExit(f"{path.name}: shards do not cover the split's queries; delete {cache}")
    tmp = path.with_name(path.stem + ".tmp.parquet")
    out.to_parquet(tmp, index=False)
    tmp.rename(path)
    print(f"wrote {path} ({len(out):,} rows)", flush=True)
    return out
