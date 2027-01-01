"""Omitted subquestions when request and answer mix English and German."""

from __future__ import annotations

import pytest

from octryx_claude.answer_quality_parts import missing_part, request_parts

DE = "Warum wurden Mengen- und Preis-Prüfungen gefordert? Wer hat die Änderung gemeldet?"
EN = "Why require quantity and price checks? Who reported the change?"
DE_RUNTIME = "Warum wurden Laufzeit- und Preisprüfungen gefordert? Wer hat die Änderung gemeldet?"
EN_RUNTIME = "Why require runtime and price checks? Who reported the change?"
DE_PLAIN = "Was ist der Anlass? Was ist der Grund für die zweite Prüfung?"
EN_PLAIN = "What triggered the change? Why add the second check?"


def _missing(prompt, answer):
    return missing_part(answer, {"parts": request_parts(prompt, "turn")}, "turn")


@pytest.mark.parametrize(("prompt", "first", "second", "reporter"), [
    (DE, "The quantity exceeded the limit.", "Zum Preis fehlt die Begründung.", "Der Support meldete die Änderung."),
    (DE, "Die Menge überschritt die Grenze.", "The price was wrong.", "Support reported the change."),
    (DE, "Quantities exceeded the limit.", "Prices were wrong.", "Support reported the change."),
    (EN, "Die Menge überschritt die Grenze.", "The reason for the price is missing.", "Support reported the change."),
    (EN, "The quantity exceeded the limit.", "Zum Preis fehlt die Begründung.", "Der Support meldete die Änderung."),
    (EN, "Mengenprüfungen verhindern Fehler.", "Preisprüfungen ebenso.", "Der Support meldete die Änderung."),
    (DE_RUNTIME, "The runtime exceeded the limit.", "The price was wrong.", "Der Support meldete die Änderung."),
    (EN_RUNTIME, "Die Laufzeit war zu hoch.", "Der Preis war falsch.", "Der Support meldete die Änderung."),
    (EN_RUNTIME, "Es gab eine Laufzeitüberschreitung.", "The price was wrong.", "Support reported the change."),
])
def test_each_modifier_must_be_answered_in_either_language(prompt, first, second, reporter):
    assert not _missing(prompt, f"{first} {second} {reporter}")
    assert _missing(prompt, f"{second} {reporter}")
    assert _missing(prompt, f"{first} {reporter}")
    assert _missing(prompt, reporter)


@pytest.mark.parametrize(("prompt", "partial", "rest"), [
    (DE_PLAIN, "A timeout was the trigger.", "The second check catches errors."),
    (EN_PLAIN, "Ein Abbruch war der Anlass.", "Die zweite Prüfung zeigt Fehler."),
])
def test_separate_questions_are_matched_across_languages(prompt, partial, rest):
    assert _missing(prompt, partial)
    assert not _missing(prompt, f"{partial} {rest}")


def test_a_language_change_alone_does_not_waive_the_check():
    assert _missing(DE, "The colour was wrong. Support reported the change.")
    assert _missing(EN, "Die Farbe war falsch. Der Support meldete die Änderung.")


def test_translated_prefix_is_not_a_shared_subject():
    prompt = "Warum wurden Sicherheits- und Preis-Prüfungen gefordert? Wer hat die Änderung gemeldet?"
    assert _missing(prompt, "Backups were missing. The price was wrong. Support reported the change.")
    assert not _missing(prompt, "Security failed. The price was wrong. Support reported the change.")
