"""The named-entity detectors: the Presidio adapter's mapping and budget, the scanner pass, the final-check boundary."""

from __future__ import annotations

import re
from dataclasses import dataclass

import pytest

from app.services.content_detection import ner
from app.services.content_detection.examination import RequestBudget
from app.services.content_detection.final_check import FinalCheck
from app.services.content_detection.scanner import DetectorSet, scan_text

NAMES = {"PERSON": re.compile(r"Anna Keller|James Turner"), "LOCATION": re.compile(r"Zürich|Leeds")}


@dataclass
class _Result:
    entity_type: str
    start: int
    end: int


class _Engine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def analyze(self, text: str, *, language: str, entities: list[str], score_threshold: float) -> list[_Result]:
        self.calls.append((language, tuple(entities)))
        return [_Result(entity, match.start(), match.end()) for entity in entities
                for match in NAMES[entity].finditer(text)]


@pytest.fixture
def engine(monkeypatch) -> _Engine:
    fake = _Engine()
    monkeypatch.setattr(ner, "_engine", lambda _lang: fake)
    return fake


def test_person_and_place_findings_come_from_the_enabled_detectors_only(engine):
    text = "Kundin Anna Keller aus Zürich"
    both = ner.find_ner(text, ("de",), frozenset({"person_name", "location"}))
    assert [(item.detector, text[item.start:item.end]) for item in both] == [
        ("location", "Zürich"), ("person_name", "Anna Keller")]
    names = ner.find_ner(text, ("de",), frozenset({"person_name"}))
    assert [item.detector for item in names] == ["person_name"]
    assert engine.calls[-1] == ("de", ("PERSON",))


def test_each_chosen_language_runs_in_turn(engine):
    ner.find_ner("James Turner in Leeds", ("de", "en"), frozenset({"person_name"}))
    assert [language for language, _ in engine.calls] == ["de", "en"]


def test_a_segment_outside_the_budget_or_without_languages_is_unfinished(engine):
    with pytest.raises(ner.NerUnfinishedError):
        ner.find_ner("x" * (ner.MAX_SEGMENT_CHARS // 2 + 1), ("de", "en"), frozenset({"person_name"}))
    with pytest.raises(ner.NerUnfinishedError):
        ner.find_ner("Anna Keller", (), frozenset({"person_name"}))
    assert engine.calls == []


def test_a_language_without_its_model_is_unfinished(monkeypatch):
    monkeypatch.setattr(ner, "installed_languages", lambda: ())
    monkeypatch.setattr(ner, "_engines", {})
    with pytest.raises(ner.NerUnfinishedError):
        ner.find_ner("Anna Keller", ("de",), frozenset({"person_name"}))


def test_without_presidio_no_language_is_installed(monkeypatch):
    monkeypatch.setenv(ner.LANGUAGES_ENV, "de,en")
    monkeypatch.setattr(ner.importlib.util, "find_spec", lambda _name: None)
    assert ner.installed_languages() == ()


def test_the_instance_offers_only_the_languages_it_enables(monkeypatch):
    monkeypatch.setattr(ner.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.delenv(ner.LANGUAGES_ENV, raising=False)
    assert ner.installed_languages() == ()
    monkeypatch.setenv(ner.LANGUAGES_ENV, "de")
    assert ner.installed_languages() == ("de",)


def test_the_scanner_runs_the_pass_only_for_named_entity_kinds(engine):
    detectors = DetectorSet(builtin=frozenset({"person_name", "email"}), ner_languages=("de",))
    report = scan_text("Anna Keller, anna@example.org", "prompt", detectors)
    assert report.complete and report.detected == frozenset({"person_name", "email"})
    scan_text("Anna Keller", "prompt", DetectorSet(builtin=frozenset({"email"}), ner_languages=("de",)))
    assert len(engine.calls) == 1


def test_a_person_and_a_place_are_masked_as_numbered_tokens_of_their_kind(engine):
    from app.services.content_detection.masking import Masker, mask_text

    detectors = DetectorSet(builtin=frozenset({"person_name", "location"}), ner_languages=("de",))
    text = "Anna Keller aus Zürich, wieder Zürich"
    report = scan_text(text, "prompt", detectors)

    masked = mask_text(text, report.findings[0], detectors=detectors, mask=frozenset({"person_name", "location"}),
                       style=None, masker=Masker())

    assert masked.text == "[PERSON #1] aus [LOCATION #2], wieder [LOCATION #2]"


def test_an_unfinished_pass_leaves_the_scan_unfinished(engine):
    detectors = DetectorSet(builtin=frozenset({"person_name"}), ner_languages=())
    report = scan_text("Anna Keller", "prompt", detectors)
    assert report.unfinished and not report.complete and report.detected == frozenset()


def test_the_final_byte_check_leaves_named_entity_kinds_to_the_message_stage():
    check = FinalCheck(keep_out=frozenset({"person_name", "email"}), budget=RequestBudget(),
                       reported=frozenset({"location"}))
    assert check.detectors.builtin == frozenset({"email"})


def test_a_model_that_fails_to_load_is_remembered_and_no_longer_offered(monkeypatch):
    builds: list[str] = []

    def broken(lang: str):
        builds.append(lang)
        raise OSError("model files missing")

    monkeypatch.setenv(ner.LANGUAGES_ENV, "de")
    monkeypatch.setattr(ner.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(ner, "_engines", {})
    monkeypatch.setattr(ner, "_failed", set())
    monkeypatch.setattr(ner, "_build", broken)
    for _ in range(2):
        with pytest.raises(ner.NerUnfinishedError):
            ner.find_ner("Anna Keller", ("de",), frozenset({"person_name"}))
    assert builds == ["de"]
    assert ner.installed_languages() == ()


class _Failing:
    def analyze(self, *_args, **_kwargs):
        raise ValueError("tokenizer broke")


class _Unknown:
    def analyze(self, text: str, **_kwargs):
        return [_Result("NRP", 0, 4), _Result("PERSON", 0, len(text))]


def test_a_failing_analysis_is_unfinished_and_an_unknown_entity_is_skipped(monkeypatch):
    monkeypatch.setattr(ner, "_engine", lambda _lang: _Failing())
    with pytest.raises(ner.NerUnfinishedError):
        ner.find_ner("Anna Keller", ("de",), frozenset({"person_name"}))
    monkeypatch.setattr(ner, "_engine", lambda _lang: _Unknown())
    assert [item.detector for item in ner.find_ner("Anna", ("de",), frozenset({"person_name"}))] == ["person_name"]



def test_the_policy_engine_does_not_accept_named_entity_kinds_but_findings_are_named():
    from app.services.content_detection.vocabulary import builtin_detector, known_detector

    assert builtin_detector("person_name") is None and builtin_detector("location") is None
    assert known_detector("person_name").token == "PERSON"
