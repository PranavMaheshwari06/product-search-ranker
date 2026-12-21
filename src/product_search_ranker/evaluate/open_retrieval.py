"""Open-retrieval evaluation: what share of the top-k slots holds judged and unjudged products.

Candidates come from the full catalogue, so many were never judged. Unjudged means unknown and is
reported on its own, never counted as wrong.
"""

import json
from datetime import date
from pathlib import Path

import pandas as pd

from product_search_ranker.evaluate import stats
from product_search_ranker.retrieval.hybrid import N_RERANK, ranks

COLUMNS = ["exact", "sub_comp", "irrelevant", "unjudged", "top1_exact", "top1_unjudged"]
_BUCKET = {"E": "exact", "S": "sub_comp", "C": "sub_comp", "I": "irrelevant"}


def rank(table: pd.DataFrame, scores) -> pd.DataFrame:
    out = table.reset_index(drop=True)  # hybrid.ranks writes by index position
    out["rank"] = ranks(out, scores).astype(int)
    return out


def slot_shares(ranked: pd.DataFrame, k: int = 5) -> pd.DataFrame:
    labels = ranked.label.where(ranked.label.notna(), None)
    bad = set(labels.dropna()) - set(_BUCKET)
    if bad:
        raise ValueError(f"unknown ESCI labels: {sorted(bad)}")
    bucket = labels.map(_BUCKET).fillna("unjudged")
    top = ranked.assign(bucket=bucket)[ranked["rank"] <= k]
    shares = pd.crosstab(top.query_id, top.bucket, normalize="index")
    out = shares.reindex(columns=COLUMNS[:4], fill_value=0.0).astype(float)
    first = ranked[ranked["rank"] == 1].set_index("query_id").label
    out["top1_exact"] = (first == "E").astype(float).reindex(out.index)
    # An unjudged top-1 is unknown, not wrong: counted here, not as a miss of top1_exact.
    out["top1_unjudged"] = first.isna().astype(float).reindex(out.index)
    return out.sort_index()


def summarize(per_query: pd.DataFrame) -> dict:
    out: dict = {"n_queries": len(per_query)}
    for col in COLUMNS:
        lo, hi = stats.ci95(per_query[col])
        out[col] = {
            "mean": round(float(per_query[col].mean()), 4),
            "ci95": [round(lo, 4), round(hi, 4)],
        }
    return out


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    if set(a.index) != set(b.index):
        raise ValueError("a and b must cover the same queries")
    b = b.loc[a.index]
    out: dict = {"n_queries": len(a)}
    for col in COLUMNS:
        delta, (lo, hi) = stats.paired_diff(a[col], b[col])
        out[col] = {
            "delta": round(delta, 4),
            "ci95": [round(lo, 4), round(hi, 4)],
            "p_value": round(stats.sign_flip_p(a[col], b[col]), 4),
        }
    return out


K = 5
# bm25: BM25 order within the served candidates. They hold BM25's own top 200, so this is BM25's
# full-index top 5 whenever at least 5 products match a query word.
SYSTEMS = ("bm25", "ltr", "ltr_open")
PAIRS = (("ltr_open", "ltr"), ("ltr", "bm25"), ("ltr_open", "bm25"))


def ranked_tables(fixtures: bool = False) -> dict[str, pd.DataFrame]:
    """The test open table (what the demo would serve per test query), ranked by each system."""
    from product_search_ranker.rank import features, ltr

    table = features.build_open("test", fixtures)
    scores = {"bm25": table.bm25_all.to_numpy()}
    for name in SYSTEMS[1:]:
        scores[name] = ltr.predict(ltr._load(name, fixtures), table)
    return {name: rank(table, s) for name, s in scores.items()}


def unjudged_top(ranked: dict[str, pd.DataFrame], query_ids, k: int = K) -> pd.DataFrame:
    """Unjudged products in any system's top k for `query_ids`: the rows the LLM judge labels."""
    rows = pd.concat(
        r[(r["rank"] <= k) & r.label.isna() & r.query_id.isin(query_ids)] for r in ranked.values()
    )
    return rows.drop_duplicates(["query_id", "product_id"])[["query_id", "locale", "product_id"]]


def _block(per_query: dict[str, pd.DataFrame], locale: pd.Series) -> dict:
    """Summaries per system and locale, and the paired PAIRS per locale."""
    from product_search_ranker import config

    out: dict = {"systems": {}, "comparisons": []}
    locales = [lo for lo in config.LOCALES if (locale == lo).any()]
    for name, pq in per_query.items():
        loc = locale.reindex(pq.index)
        out["systems"][name] = {
            **{lo: summarize(pq[loc == lo]) for lo in locales},
            "all": summarize(pq),
        }
    for a, b in PAIRS:
        for lo in [*locales, "all"]:
            keep = per_query[a].index
            if lo != "all":
                keep = keep[locale.reindex(keep).to_numpy() == lo]
            pa, pb = per_query[a].loc[keep], per_query[b].loc[keep]
            out["comparisons"].append({"a": a, "b": b, "locale": lo, **compare(pa, pb)})
    return out


def evaluate(fixtures: bool = False) -> Path:
    """Write the `open_retrieval` block of the test metrics.json (setting (b) of Chunk M).

    Human labels only in `systems`; with `psr judge --open` done, `with_llm_labels` repeats the
    shares on the judged sample with LLM labels filling the unjudged top-5 slots. LLM labels are
    a sensitivity check (see `reports/judge.json` for its agreement with humans), not human E.
    """
    from product_search_ranker.evaluate import run
    from product_search_ranker.judge import judge

    path = run.report_path("test", fixtures)
    if not path.exists():
        raise SystemExit(f"{path} is missing: run `psr eval` first")
    ranked = ranked_tables(fixtures)
    locale = ranked["bm25"].drop_duplicates("query_id").set_index("query_id").locale
    block: dict = {
        "updated": date.today().isoformat(),
        "git_sha": run.git_sha(),
        "k": K,
        "candidates": f"fused top {N_RERANK} of the full locale index, as the demo serves",
        "p_values": "exploratory, not corrected for the number of comparisons",
        **_block({n: slot_shares(r, K) for n, r in ranked.items()}, locale),
    }
    labels = judge.open_labels_path(fixtures)
    if labels.exists():
        llm = pd.read_parquet(labels).set_index(["query_id", "product_id"]).label_judge
        sampled = set(llm.index.get_level_values(0))
        filled, unlabelled = {}, {}
        for name, r in ranked.items():
            r = r[r.query_id.isin(sampled)]
            fill = llm.reindex(pd.MultiIndex.from_frame(r[["query_id", "product_id"]])).to_numpy()
            # Only top-k rows were sent to the judge; lower rows stay unjudged and do not count.
            r = r.assign(label=r.label.fillna(pd.Series(fill, index=r.index)))
            filled[name] = slot_shares(r, K)
            unlabelled[name] = int((r.label.isna() & (r["rank"] <= K)).sum())
        block["with_llm_labels"] = {
            "note": "human label where judged, else the LLM judge's label; LLM E is not human E",
            # Top-k slots of the sampled queries that neither humans nor the judge labelled.
            "n_unlabelled_slots": unlabelled,
            **_block(filled, locale),
        }
    report = json.loads(path.read_text())
    report["open_retrieval"] = block
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote open_retrieval to {path}", flush=True)
    return path
