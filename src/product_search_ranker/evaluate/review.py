"""`psr review`: chunk R measurements, merged block by block into `reports/review.json`.

Measure only: nothing here changes a model, an index or what the API serves.
"""

import hashlib
import json
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from product_search_ranker import config
from product_search_ranker.evaluate import metrics, run, stats

# What `ranking/launch-predictions-task1.sh` in esci-data runs: trec_eval `ndcg` (whole judged
# list, -J) with `ndcg.1=0,2=0.01,3=0.1,4=1` over E->4, S->2, C->3, I->1, i.e. S 0.01, C 0.1.
SCRIPT_GAINS = {"E": 1.0, "S": 0.01, "C": 0.1, "I": 0.0}
CONVENTIONS = {
    "ndcg@10_paper_gains": (config.K, config.GAINS),  # the project metric
    "ndcg_full_paper_gains": (None, config.GAINS),  # paper section 3.1 gains, no cutoff
    "ndcg_full_script_gains": (None, SCRIPT_GAINS),  # what the published 0.83 was scored with
}
BENCHMARK_SYSTEMS = ("bm25", "dense", "ltr", "ltr_open")

README = "https://github.com/amazon-science/esci-data#results"
SCRIPT = (
    "https://raw.githubusercontent.com/amazon-science/esci-data/main/ranking/"
    "launch-predictions-task1.sh"
)
PAPER = "https://arxiv.org/pdf/2206.06588"
BLOG = (
    "https://www.amazon.science/blog/"
    "amazon-product-query-competition-draws-more-than-9-200-submissions"
)
# Copied by hand from the sources (read 2026-12-16); the code does not compute these.
PUBLISHED = {
    "esci_data_readme_task1": {
        "ndcg": 0.83,
        "test_set": "released test split, small_version, us + es + jp pooled (14,496 queries)",
        "model": "fine-tuned cross-encoders on query + product title: ms-marco-MiniLM-L-12-v2 "
        "(us), all-mpnet-base-v1 (es, jp), one model per locale",
        "metric": "terrier trec_eval -c -J -m 'ndcg.1=0,2=0.01,3=0.1,4=1': whole judged list, "
        "gains E 1, S 0.01, C 0.1, I 0",
        "source": [README, SCRIPT],
    },
    "paper_table4_task1": {
        "test_set": "public test half only (15% of queries); the released test split holds "
        "public + private",
        "cross_encoder": {"all": 0.852, "us": 0.857, "es": 0.849, "jp": 0.84},
        "bm25_terrier_default": {"all": 0.563, "us": 0.675, "es": 0.697, "jp": 0.136},
        "metric": "nDCG, gains E 1.0, S 0.1, C 0.01, I 0.0 (section 3.1); cutoff not stated",
        "note": "the paper text says 0.852 vs 0.551 for BM25, its table says 0.563",
        "source": PAPER,
    },
    "kdd_cup_2022_task1": {
        "baseline": 0.8503,
        "winner": 0.9043,
        "test_set": "KDD Cup private test, us + es + jp",
        "source": BLOG,
    },
}


def report_path(fixtures: bool = False) -> Path:
    return config.eval_reports_dir(fixtures) / "review.json"


def write_block(name: str, block: dict, fixtures: bool = False) -> Path:
    """Replace one top-level block of review.json and keep the others."""
    path = report_path(fixtures)
    report = json.loads(path.read_text()) if path.exists() else {}
    report[name] = {"updated": date.today().isoformat(), "git_sha": run.git_sha(), **block}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    tmp.rename(path)  # a crash mid-write never loses the other blocks
    return path


def _summary(pq: pd.DataFrame) -> dict:
    kept = pq[~pq.excluded]
    if kept.ndcg.isna().any():
        raise SystemExit("NaN NDCG on a kept query: a label is missing from the gains")
    lo, hi = stats.ci95(kept.ndcg)
    return {
        "ndcg": round(float(kept.ndcg.mean()), 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "n_queries": len(kept),
        "n_excluded": int(pq.excluded.sum()),
    }


def _same_as_saved(pq: pd.DataFrame, name: str, fixtures: bool) -> dict:
    """Per-query NDCG@10 against the committed run: the numbers are that system's only if equal."""
    saved = pd.read_parquet(run.runs_dir("test", fixtures) / f"{name}.parquet")
    here = pq.set_index("query_id").ndcg
    there = saved.set_index("query_id").ndcg.reindex(here.index)
    diff = (here - there).abs().fillna(0).where(here.isna() == there.isna(), np.inf)
    return {
        "same_query_set": set(here.index) == set(saved.query_id),
        "n_queries_differ": int((diff > 1e-9).sum()),
        "max_abs_diff": None if np.isinf(diff.max()) else round(float(diff.max()), 6),
        "mean_diff": round(float((here - there).mean()), 6),
    }


def benchmark(systems=BENCHMARK_SYSTEMS, fixtures: bool = False) -> Path:
    """R1: our test runs under our metric and under the published baseline's conventions."""
    df = run.load_split("test", fixtures)
    out = {}
    for name in (*systems, "random"):
        if name == "random":  # the floor: full-list NDCG is high even for a random order
            scores = np.random.default_rng(config.SEED).random(len(df))
        else:
            scores = run.score_system(name, df, fixtures, "test")
        per = {c: metrics.per_query(df, scores, k, g) for c, (k, g) in CONVENTIONS.items()}
        out[name] = {
            c: {
                **{loc: _summary(pq[pq.locale == loc]) for loc in config.LOCALES},
                "all": _summary(pq),
            }
            for c, pq in per.items()
        }
        if name != "random":
            out[name]["saved_run_check"] = _same_as_saved(
                per["ndcg@10_paper_gains"], name, fixtures
            )
        print(f"benchmark {name}: done", flush=True)
    block = {
        "conventions": {c: {"cutoff": k, "gains": g} for c, (k, g) in CONVENTIONS.items()},
        "locales": "ours: us + es (jp not in this project); published: us + es + jp",
        "random": f"uniform random scores, seed {config.SEED}",
        "dense_note": "dense re-encodes test queries on the CPU here; the committed run used the "
        "GPU (fp16), so near-tied cosines can order differently: see saved_run_check",
        "systems": out,
        "published": PUBLISHED,
    }
    path = write_block("benchmark", block, fixtures)
    print(f"wrote {path}")
    return path


def _spearman(a, b) -> float:
    """Rank correlation without scipy (not a direct dependency); NaN if either side is constant."""
    ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _demo_queries(fixtures: bool) -> pd.DataFrame:
    from product_search_ranker.serve.demo_index import demo_dir

    meta = json.loads((demo_dir(fixtures) / "demo_meta.json").read_text())
    test = pd.read_parquet(
        config.processed_dir(fixtures) / "test.parquet",
        columns=["query_id", "query", "locale", "product_id", "label"],
    )
    return test[test.query_id.isin(meta["test_query_ids"])]


def skew(fixtures: bool = False) -> Path:
    """R3 (i) and (ii) on the demo's own test queries (about 1,200 on the real data).

    (i) BM25 field scores of the served candidates from the demo index (sample IDF and lengths)
    vs the full index, and what `ltr` would rank in its top 5 with full-index BM25 features.
    (ii) Setting (b) top-5 shares on what the demo serves, next to the full-index open table for
    the same queries (what Chunk M measured).
    """
    from product_search_ranker.evaluate import open_retrieval as op
    from product_search_ranker.rank import features, ltr
    from product_search_ranker.retrieval import bm25
    from product_search_ranker.serve.demo_index import DemoIndex

    judged = _demo_queries(fixtures)
    labels = judged.set_index(["query_id", "product_id"]).label
    queries = judged.drop_duplicates("query_id").sort_values("query_id")
    index = DemoIndex(fixtures)
    ltr_open = ltr._load("ltr_open", fixtures)
    full = {
        loc: {f: bm25.Bm25Index(loc, f, fixtures) for f in bm25.FIELDS} for loc in config.LOCALES
    }
    corr, top5_same, served, skipped = [], [], [], []
    n_mismatch = 0  # rebuilt demo features must give the served ltr score, or (i) is off
    for qid, query, loc in queries[["query_id", "query", "locale"]].itertuples(index=False):
        feat = index.candidates(query, loc)[0]
        if feat.empty:  # no query word left after tokenization: the demo shows nothing
            skipped.append(int(qid))
            continue
        df = index.products[loc].loc[feat.product_id].reset_index(drop=True)
        df.insert(0, "query_id", qid)
        df.insert(1, "query", query)
        demo_scores = {f"bm25_{f}": feat[f"bm25_{f}"].to_numpy() for f in bm25.FIELDS}
        full_scores = {f"bm25_{f}": i.scores(query, feat.product_id) for f, i in full[loc].items()}
        row = {"query_id": qid, "locale": loc}
        for name in demo_scores:
            row[name] = _spearman(demo_scores[name], full_scores[name])
            # Constant on one side only is skew too (a query word the sample's vocabulary lacks).
            row[f"{name}:const"] = "".join(
                side for side, v in (("d", demo_scores[name]), ("f", full_scores[name]))
                if np.ptp(v) == 0
            )  # fmt: skip
        corr.append(row)
        dense_cos = feat.dense_cos.to_numpy()
        again = ltr.predict(
            index.booster, features.assemble(df, {**demo_scores, "dense_cos": dense_cos})
        )
        n_mismatch += int(not np.allclose(again, feat.score.to_numpy(), rtol=0, atol=1e-9))
        with_full = features.assemble(df, {**full_scores, "dense_cos": dense_cos})
        s_full = ltr.predict(index.booster, with_full)
        top_full = set(op.rank(with_full, s_full).query("rank <= 5").product_id)
        top5_same.append(len(top_full & set(feat.product_id.head(5))) / min(5, len(feat)))
        pairs = pd.MultiIndex.from_arrays([np.full(len(feat), qid), feat.product_id])
        served.append(
            feat[["product_id", "bm25_all", "score"]].assign(
                query_id=qid,
                locale=loc,
                label=labels.reindex(pairs).to_numpy(),
                ltr_open=ltr.predict(ltr_open, feat),
            )
        )
    if n_mismatch:
        raise SystemExit(
            f"{n_mismatch} queries: rebuilt demo features do not give the served score"
        )
    corr = pd.DataFrame(corr)
    by_feature = {}
    for name in [c for c in corr.columns if c.startswith("bm25_") and ":" not in c]:
        v = corr[name].dropna()
        const = corr[f"{name}:const"]
        by_feature[name] = {
            "spearman_median": round(float(v.median()), 4) if len(v) else None,
            "spearman_mean": round(float(v.mean()), 4) if len(v) else None,
            "share_below_0.9": round(float((v < 0.9).mean()), 4) if len(v) else None,
            "n_queries": len(v),
            "n_constant_both": int((const == "df").sum()),
            "n_constant_demo_only": int((const == "d").sum()),
            "n_constant_full_only": int((const == "f").sum()),
        }
    lo, hi = stats.ci95(top5_same)
    table = pd.concat(served, ignore_index=True)
    ranked = {
        "bm25": op.rank(table, table.bm25_all),
        "ltr": op.rank(table, table.score),
        "ltr_open": op.rank(table, table.ltr_open),
    }
    locale = table.drop_duplicates("query_id").set_index("query_id").locale
    on_demo = op._block({n: op.slot_shares(r, op.K) for n, r in ranked.items()}, locale)
    full_ranked = {
        n: r[r.query_id.isin(set(table.query_id))] for n, r in op.ranked_tables(fixtures).items()
    }
    on_full = op._block({n: op.slot_shares(r, op.K) for n, r in full_ranked.items()}, locale)
    block = {
        "queries": "the demo's own test queries (demo_meta.json test_query_ids) with candidates",
        "n_demo_test_queries": int(len(queries)),
        "n_queries": int(len(corr)),
        "n_skipped_no_candidates": len(skipped),
        "n_rebuilt_features_mismatch": n_mismatch,
        "bm25_demo_vs_full_index": {
            "what": "per query, Spearman of each BM25 field score over the served candidates, "
            "demo index (sample IDF and lengths) vs full index; lists constant on either side "
            "are counted, not correlated",
            "features": by_feature,
        },
        "ltr_top5_overlap_full_bm25": {
            "what": "share of ltr's served top 5 that stays in its top 5 when the BM25 features "
            "come from the full index (same candidates, same dense scores)",
            "mean": round(float(np.mean(top5_same)), 4),
            "ci95": [round(lo, 4), round(hi, 4)],
            "n_queries": len(top5_same),
        },
        "setting_b_on_demo": {"k": op.K, **on_demo},
        "setting_b_full_index_same_queries": {"k": op.K, **on_full},
    }
    path = write_block("skew", block, fixtures)
    print(f"wrote {path}")
    return path


LAMBDA_LIMITS = "https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html"
N_COST_QUERIES = 200


def _rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return float("nan")


def _disk_mb(*paths: Path) -> float:
    if missing := [str(p) for p in paths if not p.exists()]:
        raise SystemExit(f"missing: {missing}")
    files = [f for p in paths for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()]
    return round(sum(f.stat().st_size for f in files) / 2**20, 1)


def _loaded(load) -> tuple[object, dict]:
    import gc

    gc.collect()
    rss, t = _rss_mb(), time.perf_counter()
    obj = load()
    return obj, {
        "load_s": round(time.perf_counter() - t, 2),
        "rss_added_mb": round(_rss_mb() - rss, 1),
    }


def _image_mb() -> tuple[float | None, str | None]:
    """(MB, error): uncompressed size of the newest local `psr` image (found by repository name,
    never written out: the tag holds the account id)."""
    import subprocess

    def docker(*args):
        out = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=30)
        if out.returncode:
            raise OSError(out.stderr.strip()[:200])
        return out.stdout

    try:
        lines = docker("image", "ls", "--format", "{{.Repository}}\t{{.CreatedAt}}\t{{.ID}}")
        rows = [r.split("\t") for r in lines.splitlines()]
        rows = [r for r in rows if r[0] == "psr" or r[0].endswith("/psr")]
        if not rows:
            return None, "no local image named psr"
        newest = max(rows, key=lambda r: r[1])  # CreatedAt is "YYYY-MM-DD HH:MM:SS +zone"
        return round(
            int(docker("image", "inspect", "--format", "{{.Size}}", newest[2])) / 2**20, 1
        ), None
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return None, f"{type(e).__name__}: {e}"


def _retrieval_ms(bm25s_: dict, emb, ids, queries: pd.DataFrame) -> dict:
    """Wall time of the retrieval stage the demo runs per query (5 BM25 fields, dense, fusion);
    query vectors are encoded beforehand, so this is the part that grows with the catalogue."""
    from product_search_ranker.retrieval.hybrid import serving_rows

    ms = []
    for query, loc, qv in queries[["query", "locale", "qv"]].itertuples(index=False):
        t = time.perf_counter()
        b = {f: i.all_scores(query) for f, i in bm25s_[loc].items()}
        serving_rows(b["all"], emb[loc] @ qv, ids[loc])
        ms.append((time.perf_counter() - t) * 1000)
    return {
        "p50": round(float(np.percentile(ms, 50)), 1),
        "p95": round(float(np.percentile(ms, 95)), 1),
        "n_queries": len(ms),
    }


def cost(fixtures: bool = False) -> Path:
    """R3 (iii): what serving the full catalogue instead of the 50,000-product sample would cost.

    Measured locally, nothing deployed. Each part is loaded on its own and its RSS growth noted
    (one process, so approximate); the full products tables are freed before the next part.
    """
    from product_search_ranker.retrieval import bm25, dense
    from product_search_ranker.serve.demo_index import _query_vectors, demo_dir

    demo = demo_dir(fixtures)
    idx, processed = config.indexes_dir(fixtures), config.processed_dir(fixtures)
    disk = {
        "demo_index": _disk_mb(demo),
        "full_bm25": _disk_mb(
            *(bm25.index_dir(lo, f, fixtures) for lo in config.LOCALES for f in bm25.FIELDS)
        ),  # fmt: skip
        "full_dense": _disk_mb(*(idx / f"dense_{lo}" for lo in config.LOCALES)),
        "full_products": _disk_mb(*(processed / f"products_{lo}.parquet" for lo in config.LOCALES)),
    }
    image, image_error = _image_mb()
    full_assets = disk["full_bm25"] + disk["full_dense"] + disk["full_products"]
    q = _demo_queries(fixtures).drop_duplicates("query_id").sort_values("query_id")
    q = q.sample(n=min(N_COST_QUERIES, len(q)), random_state=config.SEED)
    q = q.assign(qv=list(_query_vectors(q["query"].tolist())))

    parts, latency = {}, {}
    for name, where in (("demo", demo), ("full", None)):
        tables, parts[f"{name}_products"] = _loaded(
            lambda d=where or processed: [
                pd.read_parquet(d / f"products_{lo}.parquet") for lo in config.LOCALES
            ]
        )
        del tables
        indexes, parts[f"{name}_bm25"] = _loaded(lambda w=where: {
            lo: {f: bm25.Bm25Index(lo, f, fixtures, path=(w / f"bm25_{lo}_{f}") if w else None)
                 for f in bm25.FIELDS} for lo in config.LOCALES})  # fmt: skip

        def load_dense(w=where):  # as DemoIndex: ids and row lookup, then an fp32 copy
            d = {lo: dense.DenseIndex(lo, fixtures, path=(w / f"dense_{lo}") if w else None)
                 for lo in config.LOCALES}  # fmt: skip
            return {lo: (np.asarray(i.emb, dtype=np.float32), np.asarray(i.ids))
                    for lo, i in d.items()}  # fmt: skip

        loaded, parts[f"{name}_dense_fp32"] = _loaded(load_dense)
        emb = {lo: e for lo, (e, _) in loaded.items()}
        ids = {lo: i for lo, (_, i) in loaded.items()}
        # RSS in one process undercounts reused memory; the array size is exact.
        parts[f"{name}_dense_fp32"]["array_mb"] = round(
            sum(e.nbytes for e in emb.values()) / 2**20, 1
        )
        n = {lo: len(v) for lo, v in ids.items()}
        _retrieval_ms(indexes, emb, ids, q.head(4))  # warm-up
        latency[name] = {"n_products": n, **_retrieval_ms(indexes, emb, ids, q)}
        del indexes, emb, loaded
        print(f"cost {name}: done", flush=True)

    def total(name):
        return {
            k: round(sum(parts[f"{name}_{p}"][k] for p in ("products", "bm25", "dense_fp32")), 2)
            for k in ("load_s", "rss_added_mb")
        }

    block = {
        "how": "local WSL2 laptop CPU; each part loaded on its own in one process, RSS growth "
        "from /proc/self/status (approximate: freed memory is reused, so it can undercount; "
        "dense array_mb is exact); retrieval timed without query encoding",
        "disk_mb": disk,
        "load": parts,
        "load_total": {"demo": total("demo"), "full": total("full")},
        "retrieval_ms": latency,
        "image": {
            "current_lambda_image_mb": image,
            "error": image_error,
            "full_catalogue_image_mb_estimate": (
                round(image - disk["demo_index"] + full_assets, 1) if image else None
            ),
            "how": "current image - demo index + full BM25, dense and products files on disk",
            "lambda_limits": {
                "image_uncompressed_gb": 10,
                "memory_mb_max": 10240,
                "source": LAMBDA_LIMITS,
            },  # fmt: skip
        },
    }
    path = write_block("cost", block, fixtures)
    print(f"wrote {path}")
    return path


AUDIT_SYSTEMS = ("bm25", "ltr", "ltr_open")
N_PROBES = 5  # sample products outside the top 100 that share the most query words with the title
N_POOL = 15  # each system's top 15 is labelled, so an E it ranked 6-15 can show as a ranking miss


def queries_path() -> Path:
    return config.root() / "tasks" / "review_queries.csv"


def audit_cache_path(fixtures: bool = False) -> Path:
    return config.llm_cache_dir(fixtures) / "review_judge.jsonl"


def attribute(slots: pd.DataFrame, candidate_e: dict, probe_e: dict) -> pd.Series:
    """One cause per judged-I slot (None otherwise), from the query's judge labels.

    ranking: an E sits among the labelled candidates (any system's top N_POOL) but this system
    left it out of its top 5. retrieval: no such E, but an E outside the served candidates (a
    probe). coverage: no further E found. Only labelled products count, so ranking and retrieval
    are lower bounds and coverage an upper bound.
    `candidate_e`/`probe_e`: query id -> set of product ids the judge called E.
    """
    out = []
    for r in slots.itertuples(index=False):
        if r.label_judge != "I":
            out.append(None)
            continue
        shown = set(slots.product_id[(slots.id == r.id) & (slots.system == r.system)])
        if candidate_e.get(r.id, set()) - shown:
            out.append("ranking")
        elif probe_e.get(r.id):
            out.append("retrieval")
        else:
            out.append("coverage")
    return pd.Series(out, index=slots.index, dtype=object)


def _probes(index, query: str, loc: str, served: set, k: int = N_PROBES) -> list[str]:
    from product_search_ranker.text import tokenize

    q = set(tokenize(query, loc))
    if not q:
        return []
    p = index.products[loc]
    share = np.array([len(q & set(tokenize(t or "", loc))) / len(q) for t in p.product_title])
    bm = index.bm25[loc]["all"].all_scores(query)
    order = np.lexsort((p.product_id.to_numpy(), -bm, -share))
    return [
        p.product_id.iat[i] for i in order if share[i] > 0 and p.product_id.iat[i] not in served
    ][:k]


def audit(fixtures: bool = False, provider=None) -> Path:
    """R2: the committed visitor queries through `DemoIndex`, top 5 of bm25 / ltr / ltr_open side
    by side, Gemini labels for each system's top N_POOL and the probes, one cause per bad slot.
    Resumable: replies are cached; a query whose batch came back incomplete is asked again."""
    from product_search_ranker.evaluate import open_retrieval as op
    from product_search_ranker.judge import judge
    from product_search_ranker.rank import ltr
    from product_search_ranker.serve.demo_index import DemoIndex

    config.load_dotenv()
    qs = pd.read_csv(queries_path())
    if not qs.id.is_unique:
        raise SystemExit(f"{queries_path()}: query ids must be unique")
    index = DemoIndex(fixtures)
    ltr_open = ltr._load("ltr_open", fixtures)
    slots, asks = [], []
    for r in qs.itertuples(index=False):
        feat = index.candidates(r.query, r.locale)[0].copy()
        if feat.empty:  # no query word left after tokenization: the demo shows nothing
            asks.append((r, [], []))
            continue
        feat["query_id"] = r.id
        scores = {"bm25": feat.bm25_all, "ltr": feat.score, "ltr_open": ltr.predict(ltr_open, feat)}
        pool = set()
        for name, s in scores.items():
            ranked = op.rank(feat, s)
            top = ranked[ranked["rank"] <= 5].sort_values("rank")
            slots.append(top[["product_id", "rank"]].assign(id=r.id, system=name))
            pool |= set(ranked.product_id[ranked["rank"] <= N_POOL])
        probes = _probes(index, r.query, r.locale, set(feat.product_id))
        asks.append((r, sorted(pool), probes))
    slots = pd.concat(slots, ignore_index=True)

    path = audit_cache_path(fixtures)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["key"]] = rec
    labels, n_asked, failed = {}, 0, []
    with path.open("a") as f:
        for r, pool, probes in asks:
            ids = sorted(set(pool) | set(probes))
            if not ids:
                continue
            rows = index.products[r.locale].loc[ids].reset_index(drop=True)
            rows = rows.assign(query_id=r.id, query=r.query, locale=r.locale, label=None)
            # The prompt holds query, locale and every product's text: a change to any of them
            # (or to the prompt itself) is a new key, so an old reply is never reused for it.
            prompt_sha = hashlib.sha256(
                judge.build_prompt(r.query, r.locale, rows).encode()
            ).hexdigest()[:16]
            key = f"review:{r.id}:{prompt_sha}"
            old = rec = done.get(key)
            if rec is None or rec["missing"]:
                rec = judge.judge_query(rows, provider)  # up to 2 API calls (one retry)
                n_asked += 1
                if rec is None:
                    failed.append(int(r.id))
                    print(f"audit: query {r.id} got no reply", flush=True)
                    if old:  # keep what an earlier, incomplete reply did label
                        labels.update({(int(r.id), p): lab for p, lab in old["labels"].items()})
                    continue
                rec.update(key=key, mode="review")
                f.write(json.dumps(rec) + "\n")
                f.flush()
                print(f"audit: query {r.id} labelled ({len(ids)} products)", flush=True)
            labels.update({(int(r.id), p): lab for p, lab in rec["labels"].items()})

    pairs = list(zip(slots.id.astype(int), slots.product_id, strict=True))
    slots["label_judge"] = [labels.get(k) for k in pairs]
    candidate_e, probe_e = {}, {}
    for r, _shown, probes in asks:
        served = set(index.candidates(r.query, r.locale)[0].product_id)
        e = {p for (q, p), lab in labels.items() if q == r.id and lab == "E"}
        candidate_e[r.id], probe_e[r.id] = e & served, e & set(probes)
    slots["cause"] = attribute(slots, candidate_e, probe_e)
    meta = qs.set_index("id")
    slots = slots.join(meta, on="id")
    slots["title"] = [
        index.products[loc].product_title.get(pid)
        for loc, pid in zip(slots.locale, slots.product_id, strict=True)
    ]
    slots = slots[["id", "group", "locale", "query", "system", "rank", "product_id", "title",
                   "label_judge", "cause"]]  # fmt: skip
    out = config.eval_reports_dir(fixtures) / "review_queries.parquet"
    slots.to_parquet(out, index=False)

    n_missing = int(slots.label_judge.isna().sum())
    n_missing_probes = sum(
        (int(r.id), p) not in labels for r, _shown, probes in asks for p in probes
    )
    summary = {}
    for name in AUDIT_SYSTEMS:
        all_slots = slots[slots.system == name]
        s = all_slots[all_slots.label_judge.notna()]  # shares over labelled slots only
        top1 = s[s["rank"] == 1]
        summary[name] = {
            "slots": len(all_slots),
            "unlabelled_slots": len(all_slots) - len(s),
            "label_share": {
                lab: round(float((s.label_judge == lab).mean()), 4) for lab in ("E", "S", "C", "I")
            },
            "top1_exact": round(float((top1.label_judge == "E").mean()), 4),
            "causes_of_I": {k: int(v) for k, v in s.cause.value_counts().items()},
            "by_group_exact_share": {
                g: round(float((p.label_judge == "E").mean()), 4) for g, p in s.groupby("group")
            },
        }
    no_results = [int(r.id) for r, pool, _ in asks if not pool]
    block = {
        "queries": str(queries_path()).removeprefix(f"{config.root()}/"),
        "n_queries": len(qs),
        "n_queries_no_results": len(no_results),
        "no_results_ids": no_results,
        "n_labelled_pairs": len(labels),
        "n_missing_labels": n_missing,
        "n_missing_probe_labels": n_missing_probes,
        "complete": not failed and n_missing == 0 and n_missing_probes == 0,
        "queries_asked_this_run": n_asked,
        "failed_queries": failed,
        "judge": "Gemini, `judge.judge_query` prompt; a direction check (kappa 0.41 vs humans, "
        "reports/judge.json), not human labels",
        "labelled": f"each system's top {N_POOL} of the served candidates, plus up to {N_PROBES} "
        "sample products outside them with the most query words in the title (probes)",
        "causes": "ranking / retrieval / coverage per judged-I slot, see `review.attribute`; "
        "ranking and retrieval are lower bounds, coverage an upper bound",
        "systems": summary,
    }
    path = write_block("audit", block, fixtures)
    print(f"wrote {out} and {path} ({n_missing} missing labels)")
    if failed:
        raise SystemExit(f"{len(failed)} queries got no reply: rerun `psr review audit`")
    return path


# T-OPS1 edge inputs for the public API: (case, method, path, expected status).
PROBES = [
    ("empty q", "GET", "/search?q=&locale=us&k=5", 422),
    ("blank q", "GET", "/search?q=%20%20&locale=us&k=5", 422),
    ("1000-character q", "GET", "/search?q=" + "a" * 1000 + "&locale=us&k=5", 422),
    ("200-character q", "GET", "/search?q=" + "a" * 200 + "&locale=us&k=5", 200),
    ("accents, es", "GET", "/search?q=cord%C3%B3n%20zapat%C3%ADllas&locale=es&k=3", 200),
    ("emoji and a word", "GET", "/search?q=%F0%9F%91%9F%20shoes&locale=us&k=3", 200),
    ("emoji only (no results)", "GET", "/search?q=%F0%9F%91%9F&locale=us&k=3", 200),
    ("stopwords only, es (no results)", "GET", "/search?q=de%20la&locale=es&k=3", 200),
    ("k=0", "GET", "/search?q=shoes&locale=us&k=0", 422),
    ("k=100", "GET", "/search?q=shoes&locale=us&k=100", 200),
    ("k=101", "GET", "/search?q=shoes&locale=us&k=101", 422),
    ("unknown locale", "GET", "/search?q=shoes&locale=jp&k=3", 422),
    ("POST /search", "POST", "/search?q=shoes&locale=us&k=3", 405),
    ("/docs", "GET", "/docs", 404),
    ("/openapi.json", "GET", "/openapi.json", 404),
    ("/metrics", "GET", "/metrics", 404),
    ("unknown path", "GET", "/nope", 404),
    ("explain, unknown product", "GET", "/explain?q=shoes&locale=us&product_id=ZZZ", 404),
    ("/health", "GET", "/health", 200),
    ("page", "GET", "/", 200),
]
PROBE_HEADERS = (
    "content-security-policy",
    "x-content-type-options",
    "referrer-policy",
    "strict-transport-security",
)


def _function_url() -> str:
    live_report = json.loads((config.reports_dir() / "aws_live.json").read_text())
    return f"https://{live_report['function_url_host']}"


def _urllib_fetch(base: str):
    import urllib.error
    import urllib.request

    def fetch(method: str, path: str) -> tuple[int, set[str]]:
        req = urllib.request.Request(base + path, method=method)
        try:
            with urllib.request.urlopen(req, timeout=130) as r:
                return r.status, {k.lower() for k in r.headers}
        except urllib.error.HTTPError as e:  # 4xx/5xx still carry status and headers
            return e.code, {k.lower() for k in e.headers}

    return fetch


def _local_concurrency(fixtures: bool, n_clients: int, n_per_client: int) -> dict:
    """`n_clients` threads, each with its own client, send the demo's test queries to the app
    in this process (real demo index unless fixtures); the load happens before the clock."""
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from product_search_ranker.serve import app as api
    from product_search_ranker.serve.demo_index import demo_dir

    meta = json.loads((demo_dir(fixtures) / "demo_meta.json").read_text())
    test = pd.read_parquet(
        config.processed_dir(fixtures) / "test.parquet", columns=["query_id", "query", "locale"]
    )
    q = test[test.query_id.isin(meta["test_query_ids"])].drop_duplicates(["query", "locale"])
    q = q.sample(frac=1, random_state=config.SEED)
    pairs = list(zip(q["query"], q.locale, strict=True))
    n = n_clients * n_per_client
    asks = [pairs[i % len(pairs)] for i in range(n)]  # repeats only if the split is small
    if TestClient(api.app).get("/health").status_code != 200:
        raise SystemExit("the local app did not load its index")
    api.get_index().candidates.cache_clear()

    def one_client(c: int) -> list[tuple[int, float]]:
        client = TestClient(api.app)
        out = []
        for query, loc in asks[c::n_clients]:
            t = time.perf_counter()
            status = client.get("/search", params={"q": query, "locale": loc, "k": 10}).status_code
            out.append((status, (time.perf_counter() - t) * 1000))
        return out

    t0 = time.perf_counter()
    with ThreadPoolExecutor(n_clients) as ex:
        res = [x for part in ex.map(one_client, range(n_clients)) for x in part]
    wall = time.perf_counter() - t0
    ok_ms = [ms for s, ms in res if s == 200]
    return {
        "n_clients": n_clients,
        "n_requests": len(res),
        "n_distinct_queries": len(set(asks)),
        "n_200": len(ok_ms),
        "n_5xx": sum(s >= 500 for s, _ in res),
        "n_other_errors": sum(s != 200 and s < 500 for s, _ in res),
        "p50_ms": round(float(np.percentile(ok_ms, 50)), 1),
        "p95_ms": round(float(np.percentile(ok_ms, 95)), 1),
        "requests_per_s": round(len(res) / wall, 1),
    }


def live(fixtures: bool = False, fetch=None, n_clients: int = 4, n_per_client: int = 200):
    """T-OPS1: `PROBES` against the function URL (or `fetch`), then local concurrency."""
    target = "caller's fetch" if fetch else "function URL (aws_live.json function_url_host)"
    fetch = fetch or _urllib_fetch(_function_url())
    probes = []
    for case, method, path, expected in PROBES:
        t = time.perf_counter()
        status, headers = fetch(method, path)
        missing = [h for h in PROBE_HEADERS if h not in headers]
        probes.append(
            {
                "case": case,
                "method": method,
                "expected": expected,
                "status": status,
                "ms": round((time.perf_counter() - t) * 1000, 1),
                "missing_headers": missing,
                "ok": status == expected and not missing,
            }
        )
    block = {
        "probes_target": target,
        "headers_checked": list(PROBE_HEADERS),
        "n_probes": len(probes),
        "n_probes_failed": sum(not p["ok"] for p in probes),
        "probes": probes,
        "not_probed": "429 (needs throttling or the kill switch; not provoked on purpose)",
        "local_concurrency": {
            "how": "in-process app on this machine (CPU), demo index, k=10, "
            "TestClient per thread; not the Lambda",
            **_local_concurrency(fixtures, n_clients, n_per_client),
        },
    }
    path = write_block("live", block, fixtures)
    print(f"wrote {path}: {block['n_probes_failed']} of {len(probes)} probes failed")
    return path
