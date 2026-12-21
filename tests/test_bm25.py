import json

import bm25s
import numpy as np
import pandas as pd
import pytest

from product_search_ranker import config
from product_search_ranker.cli import main
from product_search_ranker.evaluate import run
from product_search_ranker.retrieval import bm25
from product_search_ranker.text import tokenize


def test_candidate_scores_match_a_full_index_retrieval(home):
    main(["--fixtures", "prepare"])
    df = pd.read_parquet(config.processed_dir(True) / "test.parquet")
    us = df[df.locale == "us"]
    query = us["query"].iloc[0]
    index = bm25.Bm25Index("us", fixtures=True)
    top_ids, top_scores = index.retriever.retrieve(
        [index.retriever.get_tokens_ids(tokenize(query, "us"))], k=5, show_progress=False
    )
    ids = (bm25.index_dir("us", fixtures=True) / "product_ids.txt").read_text().split("\n")
    got = index.scores(query, [ids[i] for i in top_ids[0]])
    np.testing.assert_allclose(got, top_scores[0], rtol=1e-6)
    assert isinstance(index.retriever, bm25s.BM25)


def test_query_with_only_stopwords_scores_zero(home):
    main(["--fixtures", "prepare"])
    index = bm25.Bm25Index("us", fixtures=True)
    pid = next(iter(index.row))
    assert index.scores("the of and", [pid]).tolist() == [0.0]


def test_eval_writes_us_es_all_and_keeps_other_systems(home):
    main(["--fixtures", "eval", "--systems", "bm25", "--split", "test"])
    path = run.report_path("test", fixtures=True)
    report = json.loads(path.read_text())
    assert set(report["systems"]["bm25"]) == {"us", "es", "all"}
    rows = report["systems"]["bm25"]
    allq = rows["all"]
    for key in ("n_queries", "n_excluded"):
        assert allq[key] == rows["us"][key] + rows["es"][key]
    lo, hi = allq["ci95"]
    assert lo <= allq["ndcg@10"] <= hi
    assert report["gains"] == config.GAINS and report["split"] == "test"
    assert "bm25" in report["slices"]["len_1_2"]
    # Fixture runs never write the committed reports/.
    assert not (config.reports_dir() / "metrics.json").exists()

    report["systems"]["other"] = {"all": {"ndcg@10": 0.5}}
    path.write_text(json.dumps(report))
    main(["--fixtures", "eval", "--systems", "bm25"])
    assert json.loads(path.read_text())["systems"]["other"] == {"all": {"ndcg@10": 0.5}}


def test_comparisons_are_paired_over_shared_queries(home, monkeypatch):
    main(["--fixtures", "eval", "--systems", "bm25"])
    runs = run.runs_dir("test", fixtures=True)
    pq = pd.read_parquet(runs / "bm25.parquet")
    pq.assign(ndcg=pq.ndcg.where(pq.excluded, 1.0)).to_parquet(runs / "ltr.parquet")
    (runs / "ltr.json").write_text((runs / "bm25.json").read_text())
    monkeypatch.setattr(config, "COMPARISONS", (("ltr", "bm25"),))
    main(["--fixtures", "eval", "--systems", "bm25"])
    comps = json.loads(run.report_path("test", True).read_text())["comparisons"]
    allc = next(c for c in comps if c["locale"] == "all")
    kept = pq[~pq.excluded]
    assert allc["delta"] == round(float((1.0 - kept.ndcg).mean()), 4)
    assert allc["n_queries"] == len(kept)
    assert {c["locale"] for c in comps} == {"us", "es", "all"}


def test_es_queries_are_tokenized_as_spanish(tmp_path):
    """QA-1: a query keeps the index's locale (stopwords, accents) when it is scored."""
    products = pd.DataFrame(
        {"product_id": ["a", "b"], "product_title": ["funda this movil", "cordon rojo"]}
    )
    index = bm25.Bm25Index(
        "es", "title", path=bm25.write_index(products, "es", "title", tmp_path / "i")
    )
    # "this" is an English stopword only: Spanish tokenization keeps it on both sides.
    assert index.all_scores("this")[0] > 0
    assert index.all_scores("cordón")[1] == index.all_scores("cordon")[1] > 0
    assert index.all_scores("de la sin").tolist() == [0.0, 0.0]


def test_index_meta_is_checked_on_build_and_load(home, monkeypatch):
    """REL-4: an index built by another tokenizer is rebuilt by `build` and refused on load."""
    main(["--fixtures", "prepare"])
    path = bm25.build("us", "title", fixtures=True)
    meta = json.loads((path / "meta.json").read_text())
    assert meta["tokenizer"] == bm25.TOKENIZER_VERSION and meta["data_sha"] == run.data_sha(True)
    monkeypatch.setattr(bm25, "TOKENIZER_VERSION", bm25.TOKENIZER_VERSION + 1)
    with pytest.raises(SystemExit, match="tokenizer"):
        bm25.Bm25Index("us", "title", path=path)
    bm25.build("us", "title", fixtures=True)
    assert json.loads((path / "meta.json").read_text())["tokenizer"] == bm25.TOKENIZER_VERSION
    (path / "meta.json").unlink()
    with pytest.raises(SystemExit, match="no meta.json"):
        bm25.Bm25Index("us", "title", path=path)


def test_eval_refuses_a_run_scored_on_other_data(home):
    """REL-3: every saved run carries its data sha; a mismatch or a missing stamp stops eval."""
    main(["--fixtures", "eval", "--systems", "bm25"])
    runs = run.runs_dir("test", fixtures=True)
    stamp = json.loads((runs / "bm25.json").read_text())
    assert stamp["data_sha"] == run.data_sha(True)
    report = json.loads(run.report_path("test", True).read_text())
    assert report["runs"]["bm25"] == stamp
    (runs / "other.parquet").write_bytes((runs / "bm25.parquet").read_bytes())
    with pytest.raises(SystemExit, match="other.json is missing"):
        main(["--fixtures", "eval", "--systems", "bm25"])
    (runs / "other.json").write_text(json.dumps({**stamp, "data_sha": "x"}))
    with pytest.raises(SystemExit, match="other data"):
        main(["--fixtures", "eval", "--systems", "bm25"])
