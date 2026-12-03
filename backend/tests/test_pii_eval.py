"""The PII measurement: the frozen sample, the span scoring and today's detectors on the sample."""

from __future__ import annotations

import sys

import pytest

from tests.pii_eval.pii_run import presidio_engine, today_spans
from tests.pii_eval.pii_sample import build_sample, load_sample
from tests.pii_eval.pii_scoring import Scored, Span, score
from tests.pii_eval.pii_values import ENTITY_TYPES


def test_the_committed_sample_is_what_the_templates_build():
    assert load_sample() == build_sample()


def test_every_label_lies_inside_its_text_and_negatives_carry_none():
    texts = load_sample()["texts"]
    assert len(texts) == 200
    assert {item["lang"] for item in texts} == {"de", "en"}
    for item in texts:
        for span in item["spans"]:
            assert span["type"] in ENTITY_TYPES
            assert 0 <= span["start"] < span["end"] <= len(item["text"])
            assert item["text"][span["start"]:span["end"]].strip()
    assert sum(not item["spans"] for item in texts) == 50


def test_partial_overlap_hits_but_leaves_characters_unmasked():
    gold = (Span("location", 0, 20),)
    report = score([Scored(gold, (Span("location", 15, 20),), "de")])["all"]
    assert report["per_type"]["location"]["recall"] == 1.0
    assert report["characters"]["masked_share"] == 0.25


def test_a_wrong_type_counts_for_any_pii_only():
    report = score([Scored((Span("phone", 0, 10),), (Span("date_of_birth", 0, 10),), "en")])["all"]
    assert report["any_pii"]["recall"] == 1.0
    assert report["per_type"]["phone"]["recall"] == 0.0
    assert report["per_type"]["date_of_birth"]["precision"] == 0.0


def test_a_flagged_negative_is_a_false_alarm():
    report = score([Scored((), (Span("person", 0, 4),), "de"), Scored((), (), "de")])["de"]
    assert report["false_alarms"] == {"negative_texts": 2, "flagged": 1, "rate": 0.5}
    assert report["any_pii"]["precision"] == 0.0


def test_todays_detectors_find_every_email_and_iban_and_no_name():
    texts = load_sample()["texts"]
    report = score(Scored(tuple(Span(**gold) for gold in item["spans"]), tuple(today_spans(item["text"])),
                          item["lang"]) for item in texts)["all"]["per_type"]
    assert report["email"]["recall"] == 1.0
    assert report["iban"]["recall"] == 1.0
    assert report["person"]["recall"] == 0.0


def test_the_runner_says_how_to_make_presidio_importable(monkeypatch):
    monkeypatch.setitem(sys.modules, "presidio_analyzer", None)
    with pytest.raises(SystemExit, match="PYTHONPATH"):
        presidio_engine("md")
