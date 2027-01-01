"""Clearly omitted subquestions: recognised from salted marks, silent whenever the answer is ambiguous."""

from __future__ import annotations

import re

import pytest

from octryx_claude.answer_quality_parts import missing_part, request_parts
from octryx_claude.answer_quality_request import guide_job, instructions
from octryx_claude.state import read_json

DE = "Was ist der Anlass? Was ist der Grund für die zweite Prüfung?"
EN = "What triggered the change? Why add the second check?"
SHARED_EN = "What are the limits for Alpha and Beta?"
SHARED_DE = "Warum wurden der Import und der Export geändert?"
KEY = "a" * 32 + ":7"


def _missing(prompt, answer, salt="turn"):
    return missing_part(answer, {"parts": request_parts(prompt, salt)}, salt)


@pytest.mark.parametrize(("prompt", "answer"), [
    (DE, "Ein Abbruch war der Anlass."),
    (DE, f"Ein Abbruch war der Anlass {KEY}."),
    (DE, f"## Antwort\n\nEin Abbruch war der Anlass.\n\nQuelle: {KEY}"),
    (EN, "A timeout triggered the change."),
    (EN, "A timeout triggered the change. The timeout lasted three minutes."),
    (EN, "A timeout triggered the change because the disk was full."),
    ("What triggered the change and why was the second check added?", "A timeout triggered the change."),
    ("1. What triggered the change?\n2. Why add the second check?", "A timeout triggered the change."),
    (SHARED_EN, "The limit for Alpha is 5."),
    (SHARED_EN, "The limit for Beta is 7."),
    ("What are the limits for Alpha, Beta and Gamma?", "Alpha allows 5 and Gamma allows 7."),
    ("Why do the importer and the exporter fail?", "The importer fails after a timeout."),
    (SHARED_DE, "Der Import wurde nach einem Abbruch geändert."),
])
def test_a_clearly_omitted_subject_is_reported(prompt, answer):
    assert _missing(prompt, answer)


@pytest.mark.parametrize(("prompt", "answer"), [
    (DE, "Der Grund für die zweite Prüfung ist in der geöffneten Quelle nicht belegt."),
    (DE, "Ein Abbruch war der Anlass. Der Grund für die zweite Prüfung ist in der geöffneten Quelle nicht belegt."),
    (DE, "Ein Abbruch war der Anlass. Der Grund ist nicht belegt."),
    (EN, "A timeout triggered the change. The reason for the second check is not documented."),
    (SHARED_EN, "Alpha allows 5 and Beta allows 7."),
    (SHARED_DE, "Import und Export wurden nach einem Abbruch geändert."),
])
def test_answered_or_openly_unknown_subjects_are_accepted(prompt, answer):
    assert not _missing(prompt, answer)


@pytest.mark.parametrize(("prompt", "answer"), [
    # Combined and very short answers
    (EN, "A timeout."), (EN, "A timeout caused both."), (DE, "Beides geht auf einen Abbruch zurück."),
    (DE, "Ein Abbruch war für beides der Anlass."), (SHARED_EN, "5 and 7."),
    (SHARED_EN, "Alpha allows 5, the other allows 7."),
    (EN, "1. The change: a timeout.\n2. Flakiness."),
    # Pronouns
    (EN, "A timeout triggered the change. It guards against flaky runs."),
    (DE, "Ein Abbruch war der Anlass. Sie soll Fehler früher zeigen."),
    # Paraphrases, inflection and compounds
    (EN, "A timeout triggered the change. Flaky runs are now repeated."),
    (EN, "A timeout triggered the change, so a rerun confirms results."),
    (EN, "A timeout triggered the change. Checking again exposes flaky runs."),
    (DE, "Ein Abbruch war der Anlass. Deshalb wird nun doppelt geprüft."),
    (DE, "Ein Abbruch war der Anlass, die Zweitprüfung zeigt Fehler früher."),
    # A general statement about the evidence
    (DE, "Ein Abbruch war der Anlass. Mehr ist nicht belegt."),
    (EN, "A timeout triggered the change. Nothing else is documented."),
])
def test_ambiguous_answers_are_not_reported(prompt, answer):
    assert not _missing(prompt, answer)


@pytest.mark.parametrize("prompt", [
    "", "Why?", "What triggered the change?", "Build the second check and the exporter.",
    "What triggered the change? Answer briefly and use the second source.",
    "What triggered the change? Can you open the second source?",
    "Was ist der Anlass? Kannst du die zweite Quelle öffnen?",
    'What triggered the change? The log says "Why add the second check?".',
    "Was ist der Anlass? Im Protokoll steht „Warum die zweite Prüfung?“.",
    "What triggered the change?\n> Why add the second check?",
    "What triggered the change?\n```\nWhy add the second check?\n```",
    "What triggered the change? The ticket asked: why add the second check?",
    "What triggered it? Why did it stop?",
    "Why did it change? What happens otherwise? Use knowledge_read.",
    "Why was the check added? When was the check added?",
    "What is the difference between Alpha and Beta?",
])
def test_requests_without_distinct_subjects_record_nothing(prompt):
    assert request_parts(prompt, "turn") == []


def test_a_dependent_question_is_never_reported():
    prompt = "What is the retention period? Why was it extended?"
    assert not _missing(prompt, "The retention period is 30 days.")


def test_many_questions_are_left_to_the_reader():
    prompt = " ".join(f"What does the module{n} do?" for n in range(20))
    assert request_parts(prompt, "turn") == []


@pytest.mark.parametrize("flags", [{}, {"read": True}, {"parts": []}])
def test_requests_without_parts_are_never_reported(flags):
    assert not missing_part("A timeout triggered the change.", flags, "turn")


def test_only_salted_marks_are_stored(tmp_path):
    instructions(tmp_path, DE, "one")
    stored = (tmp_path / "quality-request-one.json").read_text().casefold()
    assert not any(word in stored for word in ("anlass", "grund", "zweite", "fung"))
    parts = read_json(tmp_path / "quality-request-one.json")["parts"]
    assert all(set(part) == {"anchors", "named"} for part in parts)
    anchors = {anchor for part in parts for anchor in part["anchors"]}
    assert anchors and all(re.fullmatch(r"[0-9a-f]{16}", anchor) for anchor in anchors)
    other = {anchor for part in request_parts(DE, "two") for anchor in part["anchors"]}
    assert not anchors & other


def test_stored_flags_report_the_omission_in_the_same_turn(tmp_path):
    instructions(tmp_path, DE, "one")
    flags = read_json(tmp_path / "quality-request-one.json")
    assert missing_part("Ein Abbruch war der Anlass.", flags, "one")


def test_guidance_does_not_change_the_recorded_parts(tmp_path):
    prompt = f"{EN} Use knowledge_read."
    guided = guide_job(prompt)
    assert guided != prompt
    instructions(tmp_path, prompt, "one")
    plain = read_json(tmp_path / "quality-request-one.json")
    instructions(tmp_path, guided, "one")
    assert plain["parts"] and read_json(tmp_path / "quality-request-one.json")["parts"] == plain["parts"]


def test_existing_flags_stay_unchanged(tmp_path):
    instructions(tmp_path, "Why does the job stop? Use knowledge_read.", "one")
    flags = read_json(tmp_path / "quality-request-one.json")
    assert flags == {"limit": 0, "why": True, "consequence": False, "keys": False, "read": True, "private": False}


def test_without_a_turn_no_parts_are_recorded(tmp_path):
    instructions(tmp_path, f"{EN} Use knowledge_read.")
    flags = read_json(tmp_path / "quality-request-.json")
    assert flags["read"] and "parts" not in flags


@pytest.mark.parametrize(("prompt", "partial", "complete"), [
    ("Warum gab es Mengen- und Preis-Prüfungen? Wer hat die Änderung gemeldet?",
     "Die Menge überschritt die Grenze. Der Support meldete die Änderung.",
     "Die Menge überschritt die Grenze. Zum Preis fehlt die Begründung. Der Support meldete die Änderung."),
    ("Why require latency and integrity checks? Who reported the change?",
     "Latency was high. Support reported the change.",
     "Latency was high. Integrity checks guard against corruption. Support reported the change."),
])
def test_distinct_modifiers_cannot_be_answered_by_an_unrelated_clause(prompt, partial, complete):
    assert _missing(prompt, partial)
    assert not _missing(prompt, complete)


def test_an_oversized_token_does_not_trigger_partial_word_expansion():
    assert not _missing(EN, "A timeout triggered the change. " + "a" * 500)


def test_shared_compound_can_match_inside_an_answer_word():
    question = "Warum wurden Laufzeit- und Integritätsprüfungen gefordert?"
    assert _missing(question, "Laufzeitprüfungen verhindern eine Überschreitung.")
    assert not _missing(question, "Laufzeit und Integrität werden gemeinsam überwacht.")
