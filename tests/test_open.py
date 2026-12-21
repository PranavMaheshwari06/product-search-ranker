"""Chunk M: feature tables over the candidates the demo serves (`features.build_open`)."""

import json
import shutil

import numpy as np
import pandas as pd
import pytest

from product_search_ranker import config
from product_search_ranker.cli import main
from product_search_ranker.evaluate import metrics
from product_search_ranker.rank import features, ltr
from product_search_ranker.retrieval import dense, hybrid
from product_search_ranker.serve import demo_index

from .conftest import FIXTURE, fake_encode


@pytest.fixture(scope="module")
def opened(tmp_path_factory):
    """Fixture data, the fixture model, a demo index of every fixture product, open tables."""
    root = tmp_path_factory.mktemp("home")
    (root / "tests" / "fixtures").mkdir(parents=True)
    shutil.copy(FIXTURE, root / "tests" / "fixtures" / FIXTURE.name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PSR_HOME", str(root))
        mp.setattr(dense, "encode", fake_encode)
        main(["--fixtures", "prepare"])
        main(["--fixtures", "train"])
        main(["--fixtures", "build-demo", "--n-products", "100000"])
        main(["--fixtures", "features", "--open"])
        yield {s: pd.read_parquet(features.open_path(s, True)) for s in config.SPLITS}


def test_open_test_candidates_equal_what_the_demo_serves(opened):
    test = opened["test"]
    index = demo_index.DemoIndex(fixtures=True)
    for qid in test.query_id.unique()[:5]:
        rows = test[test.query_id == qid]
        locale = rows.locale.iloc[0]
        query = (
            pd.read_parquet(config.processed_dir(True) / "test.parquet")
            .set_index("query_id")
            .loc[qid, "query"]
            .iloc[0]
        )
        served = index.candidates(query, locale)[0]
        assert len(rows) == len(served) <= hybrid.N_RERANK
        got = rows.sort_values("product_id")[features.FEATURES].reset_index(drop=True)
        want = served.sort_values("product_id")[features.FEATURES].reset_index(drop=True)
        pd.testing.assert_frame_equal(got, want, check_dtype=False, atol=1e-5)


def test_every_split_holds_only_served_rows_with_their_judged_labels(opened):
    for split in config.SPLITS:
        judged = pd.read_parquet(config.processed_dir(True) / f"{split}.parquet")
        table = opened[split]
        assert table.groupby("query_id").size().max() <= hybrid.N_RERANK
        assert table.n_candidates.max() <= hybrid.N_RERANK
        assert table[["bm25_rank", "dense_rank"]].max().max() <= hybrid.N_RERANK
        assert not table.duplicated(["query_id", "product_id"]).any()
        merged = table.merge(
            judged[["query_id", "product_id", "label"]],
            how="left",
            on=["query_id", "product_id"],
            suffixes=("", "_judged"),
        )
        assert (merged.label.fillna("-") == merged.label_judged.fillna("-")).all()
        assert table.label.notna().any() and table.label.isna().any()


def test_open_features_do_not_depend_on_labels(opened, home, fake_dense):
    main(["--fixtures", "prepare"])
    path = config.processed_dir(True) / "val.parquet"
    df = pd.read_parquet(path)
    df["label"] = np.random.default_rng(1).permutation(df.label.to_numpy())
    df.to_parquet(path, index=False)
    before = features.build_open("val", fixtures=True)
    # Same rows, same order; features computed without reading labels.
    assert (before.query_id.to_numpy() == opened["val"].query_id.to_numpy()).all()
    pd.testing.assert_frame_equal(before[features.FEATURES], opened["val"][features.FEATURES])


def test_killed_open_build_resumes_from_its_shards(home, fake_dense, monkeypatch):
    main(["--fixtures", "prepare"])
    monkeypatch.setattr(features, "OPEN_SHARD", 20)
    full = features.build_open("train", fixtures=True)
    path = features.open_path("train", True)
    shards = sorted(path.with_suffix("").glob("us_*.parquet"))
    assert len(shards) > 1
    path.unlink()
    shards[-1].unlink()
    kept = shards[0].stat().st_mtime_ns
    again = features.build_open("train", fixtures=True)
    assert shards[0].stat().st_mtime_ns == kept  # finished shard reused
    pd.testing.assert_frame_equal(full, again)


def test_shuffled_labels_on_open_tables_score_at_random_level(opened):
    """No feature carries the label: with train and val labels both shuffled, the model is no better
    than random order. (Real val labels would not do here: on open tables BM25 order already beats
    random order, so early stopping on them could keep a lucky noise model.)"""
    rng = np.random.default_rng(config.SEED)
    train, val = (
        t.assign(label=rng.permutation(t.label.fillna("I").to_numpy()))
        for t in (opened["train"], opened["val"])
    )
    random_level = np.mean(
        [metrics.per_query(val, rng.random(len(val))).ndcg.mean() for _ in range(50)]
    )
    params = {"num_leaves": 31, "learning_rate": 0.1, "min_data_in_leaf": 5}
    booster = ltr.fit(train, val, params)
    assert abs(ltr.val_ndcg(booster, val) - random_level) < 0.1


def test_train_open_writes_its_model_and_eval_compares_it_with_ltr(opened):
    meta = ltr.train(fixtures=True, name="ltr_open")
    saved = json.loads((config.models_dir(True) / "ltr_open_meta.json").read_text())
    assert saved["features"] == features.FEATURES and saved["val_ndcg10"] == meta["val_ndcg10"]
    assert (config.eval_reports_dir(True) / "ltr_open_importance.png").exists()
    main(["--fixtures", "eval", "--systems", "ltr,ltr_open", "--split", "test"])
    report = json.loads((config.eval_reports_dir(True) / "metrics.json").read_text())
    assert report["systems"]["ltr_open"]["all"]["n_queries"] > 0
    pairs = {(c["a"], c["b"]) for c in report["comparisons"]}
    assert ("ltr_open", "ltr") in pairs


def test_eval_open_writes_shares_and_the_llm_check_resumes(opened, monkeypatch):
    from product_search_ranker.evaluate import open_retrieval
    from product_search_ranker.judge import judge

    if not (config.models_dir(True) / "ltr_open.txt").exists():
        ltr.train(fixtures=True, name="ltr_open")
    calls = []

    def fake(prompt, provider=None, model=None, record=False):
        ids = [line.split('"product_id": "')[1].split('"')[0] for line in prompt.splitlines()
               if line.startswith('{"product_id"')]  # fmt: skip
        calls.append(len(ids))
        return [{"product_id": p, "label": "E"} for p in ids], {"input_tokens": 1}

    monkeypatch.setattr(judge, "complete_json", fake)
    picked = judge.run_open(fixtures=True, provider="gemini")
    assert len(calls) == picked.query_id.nunique() and picked.label_judge.eq("E").all()
    judge.run_open(fixtures=True, provider="gemini")
    assert len(calls) == picked.query_id.nunique()  # second run read the cache

    main(["--fixtures", "eval-open"])
    block = json.loads((config.eval_reports_dir(True) / "metrics.json").read_text())
    block = block["open_retrieval"]
    shares = block["systems"]["ltr_open"]["all"]
    total = sum(shares[c]["mean"] for c in ("exact", "sub_comp", "irrelevant", "unjudged"))
    assert abs(total - 1) < 1e-3 and shares["n_queries"] == opened["test"].query_id.nunique()
    assert {(c["a"], c["b"]) for c in block["comparisons"]} == set(open_retrieval.PAIRS)
    llm = block["with_llm_labels"]["systems"]["ltr"]["all"]
    assert llm["unjudged"]["mean"] == 0 and llm["top1_unjudged"]["mean"] == 0  # judge filled all
    assert block["systems"]["ltr"]["all"]["top1_unjudged"]["mean"] >= 0


def test_open_build_under_another_fingerprint_rebuilds_its_shards(home, fake_dense, monkeypatch):
    """QA-4: `_fresh` clears shards cached under another fingerprint."""
    main(["--fixtures", "prepare"])
    monkeypatch.setattr(features, "OPEN_SHARD", 20)
    good = features.build_open("val", fixtures=True)
    path = features.open_path("val", True)
    shard = sorted(path.with_suffix("").glob("us_*.parquet"))[0]
    pd.read_parquet(shard).assign(bm25_all=-1.0).to_parquet(shard)
    path.unlink()
    (path.with_suffix("") / "fingerprint.json").write_text("{}")
    pd.testing.assert_frame_equal(features.build_open("val", fixtures=True), good)


def test_llm_check_asks_again_for_missing_labels_and_counts_unlabelled_slots(opened, monkeypatch):
    """QA-5, REL-2: a reply that misses a product is asked again on the next run; until then
    the label file holds only labelled pairs and eval-open counts the unlabelled top-5 slots."""
    from product_search_ranker.judge import judge

    if not (config.models_dir(True) / "ltr_open.txt").exists():
        ltr.train(fixtures=True, name="ltr_open")
    judge.open_cache_path(True).unlink(missing_ok=True)
    calls, drop = [], [True]

    def fake(prompt, provider=None, model=None, record=False):
        ids = [line.split('"product_id": "')[1].split('"')[0] for line in prompt.splitlines()
               if line.startswith('{"product_id"')]  # fmt: skip
        calls.append(len(ids))
        kept = ids[:-1] if drop[0] else ids
        return [{"product_id": p, "label": "E"} for p in kept], {"input_tokens": 1}

    monkeypatch.setattr(judge, "complete_json", fake)
    with pytest.raises(SystemExit, match="no judge label"):
        judge.run_open(fixtures=True, provider="gemini")
    n_queries = len(calls) // 2  # each query asked twice: the first call and its retry
    assert pd.read_parquet(judge.open_labels_path(True)).label_judge.notna().all()
    main(["--fixtures", "eval-open"])
    report = json.loads((config.eval_reports_dir(True) / "metrics.json").read_text())
    assert sum(report["open_retrieval"]["with_llm_labels"]["n_unlabelled_slots"].values()) > 0

    drop[0] = False
    calls.clear()
    judge.run_open(fixtures=True, provider="gemini")
    assert len(calls) == n_queries  # every batch with a missing label was asked again
    main(["--fixtures", "eval-open"])
    report = json.loads((config.eval_reports_dir(True) / "metrics.json").read_text())
    assert set(report["open_retrieval"]["with_llm_labels"]["n_unlabelled_slots"].values()) == {0}
