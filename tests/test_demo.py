import json
import shutil

import numpy as np
import pandas as pd
import pytest

from product_search_ranker import config
from product_search_ranker.cli import main
from product_search_ranker.rank import features
from product_search_ranker.retrieval import bm25, dense, hybrid
from product_search_ranker.serve import demo_index

from .conftest import FIXTURE, fake_encode

N = 600


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """Fixture data, a trained fixture model and a 600-product demo index, built once."""
    root = tmp_path_factory.mktemp("home")
    (root / "tests" / "fixtures").mkdir(parents=True)
    shutil.copy(FIXTURE, root / "tests" / "fixtures" / FIXTURE.name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PSR_HOME", str(root))
        mp.setattr(dense, "encode", fake_encode)
        main(["--fixtures", "prepare"])
        main(["--fixtures", "train"])
        main(["--fixtures", "build-demo", "--n-products", str(N)])
        yield root


def test_selection_keeps_whole_queries_and_fills_to_size(demo):
    products, query_ids = demo_index.select(N, fixtures=True)
    assert sum(len(p) for p in products.values()) == N
    test = pd.read_parquet(config.processed_dir(True) / "test.parquet")
    chosen = test[test.query_id.isin(query_ids)]
    keys = {(loc, pid) for loc, p in products.items() for pid in p.product_id}
    assert set(zip(chosen.locale, chosen.product_id, strict=True)) <= keys
    assert chosen[["locale", "product_id"]].drop_duplicates().shape[0] <= N // 2
    assert demo_index.select(N, fixtures=True)[1] == query_ids  # seeded


def test_demo_index_files_are_aligned(demo):
    path = demo_index.demo_dir(True)
    meta = json.loads((path / "demo_meta.json").read_text())
    assert sum(meta["n_products"].values()) == N
    for loc in config.LOCALES:
        ids = pd.read_parquet(path / f"products_{loc}.parquet").product_id.tolist()
        for field in bm25.FIELDS:
            assert bm25.Bm25Index(loc, field, path=path / f"bm25_{loc}_{field}").ids == ids
        d = dense.DenseIndex(loc, path=path / f"dense_{loc}")
        full = dense.DenseIndex(loc, fixtures=True)
        assert d.ids == ids
        assert np.array_equal(d.emb, full.emb[[full.row[p] for p in ids]])


def test_search_returns_k_sorted_and_is_deterministic(demo):
    index = demo_index.DemoIndex(fixtures=True)
    hits = index.search("usb cable", "us", k=5)
    assert len(hits) == 5
    scores = [h["score"] for h in hits]
    assert scores == sorted(scores, reverse=True)
    assert [h["rank"] for h in hits] == [1, 2, 3, 4, 5]
    assert index.search("usb cable", "us", k=5) == hits
    assert index.search("usb cable", "es", k=3)[0]["product_id"] in index.products["es"].index


def test_candidate_features_match_the_training_list(demo):
    index = demo_index.DemoIndex(fixtures=True)
    feat = index.candidates("usb cable", "us")[0]
    assert list(feat[features.FEATURES].columns) == features.FEATURES
    assert len(feat) <= demo_index.N_RERANK
    assert (feat.n_candidates == len(feat)).all()


def test_explain_contributions_add_up_to_the_score(demo):
    index = demo_index.DemoIndex(fixtures=True)
    top = index.search("usb cable", "us", k=1)[0]
    why = index.explain("usb cable", "us", top["product_id"])
    assert set(why["contributions"]) == set(features.FEATURES)
    total = why["bias"] + sum(why["contributions"].values())
    assert total == pytest.approx(top["score"], abs=1e-6)
    assert index.explain("usb cable", "us", "not-a-product") is None


def test_fuse_ranks_bm25_hits_and_dense_neighbours():
    ids = np.array(["a", "b", "c", "d"])
    b = np.array([0.0, 2.0, 1.0, 0.0])  # only b and c match any query word
    d = np.array([0.9, 0.1, 0.5, 0.2])
    b_top, d_top, fused = hybrid.fuse(b, d, ids, n=3)
    assert ids[b_top].tolist() == ["b", "c"]
    assert ids[d_top].tolist() == ["a", "c", "d"]
    assert ids[fused].tolist()[0] == "c"  # second in both lists beats first in one


def test_fuse_breaks_ties_by_product_id():
    ids = np.array(["d", "b", "c", "a"])
    b = np.array([1.0, 1.0, 0.0, 1.0])
    d = np.zeros(4)
    b_top, d_top, fused = hybrid.fuse(b, d, ids, n=3)
    assert ids[b_top].tolist() == ["a", "b", "d"]
    assert ids[d_top].tolist() == ["a", "b", "c"]


@pytest.mark.parametrize(
    "query, locale", [("!!! ??", "us"), ("the of", "us"), ("de la", "es"), ("sin", "es")]
)
def test_query_without_words_has_no_candidates(demo, query, locale):
    """QA-2: the empty-query guard tokenizes in the query's locale."""
    index = demo_index.DemoIndex(fixtures=True)
    assert index.search(query, locale) == []
    assert index.explain(query, locale, "B000000000") is None


@pytest.mark.parametrize("locale", ["us", "es"])
def test_serving_features_equal_the_training_scorers(demo, locale):
    """Same rows scored by the functions `features.build` uses give the same feature values,
    in both locales (QA-3)."""
    index = demo_index.DemoIndex(fixtures=True)
    path = demo_index.demo_dir(True)
    # An es query that keeps a Spanish stopword, so a locale mix-up changes the features.
    title = index.products["es"].product_title.iloc[0]
    q = "usb cable" if locale == "us" else " de ".join(title.split()[:2])
    feat = index.candidates(q, locale)[0]
    df = index.products[locale].loc[feat.product_id].reset_index(drop=True)
    df.insert(0, "query_id", 0)
    df.insert(1, "query", q)
    scores = {
        f"bm25_{f}": bm25.Bm25Index(locale, f, path=path / f"bm25_{locale}_{f}").scores(
            q, df.product_id
        )
        for f in bm25.FIELDS
    }
    scores["dense_cos"] = dense.score(df[features.KEY_COLUMNS], fixtures=True)
    expected = features.assemble(df, scores)[features.FEATURES]
    got = feat[features.FEATURES].reset_index(drop=True)
    pd.testing.assert_frame_equal(got, expected, check_dtype=False, atol=1e-6)


def test_report_has_recall_and_latency(demo):
    report = json.loads((config.eval_reports_dir(True) / "demo.json").read_text())
    for system in ("bm25", "dense", "rrf"):
        row = report["recall@100"][system]["all"]
        assert 0.0 <= row["ci95"][0] <= row["recall"] <= row["ci95"][1] <= 1.0
        assert row["n_queries"] > 0
    assert report["latency_ms"]["p50"] <= report["latency_ms"]["p95"]
    assert report["latency_ms"]["n_queries"] > 0
    cloud = report["demo_index"]["cloud"]
    assert 0.0 < cloud["variance_3d"] <= 1.0 and cloud["n_points"] > 0


def test_steps_pairs_a_step_with_the_one_before(demo):
    """The same tokenizer measured twice: every paired delta is exactly 0 and the entry lands
    in metrics.json; QA-style mutation: comparing a step with itself must not show a gain."""
    main(["--fixtures", "steps", "--tag", "s0"])
    main(["--fixtures", "steps", "--tag", "s1", "--against", "s0"])
    report = json.loads((config.eval_reports_dir(True) / "metrics.json").read_text())
    s1 = report["retrieval_steps"]["s1"]
    assert s1["vs"] == "s0" and "s0" in report["retrieval_steps"]
    assert {p["metric"] for p in s1["paired"]} == {
        "bm25_ndcg@10", "recall@100 bm25", "recall@100 rrf"
    }  # fmt: skip
    assert all(p["delta"] == 0 and p["n_queries"] > 0 for p in s1["paired"] if p["locale"] == "all")
