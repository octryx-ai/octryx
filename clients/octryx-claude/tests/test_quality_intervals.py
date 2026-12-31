"""Earlier and current cadences in an answer must match the cited passage, in English and German."""

import json

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
NEIGHBOUR = "a" * 32 + ":8"
OTHER = "b" * 32 + ":2"
EN = "The file is now loaded every 2 minutes instead of every 20 seconds."
DE = "Die Datei wird jetzt alle 2 Minuten statt alle 20 Sekunden geladen."
MIXED = "The file is checked every 20 seconds and loaded every 2 minutes instead of every 20 seconds."


def _read(text, *keys):
    return qa.facts({"state": "ok", "passage_keys": list(keys or (KEY,)), "text": text}, reading=True, salt="s")


def _flagged(answer, *records, key=KEY):
    return "interval_scope" in qa.findings(f"{answer} {key}", list(records), {}, "s")


@pytest.mark.parametrize("source", [EN, DE])
@pytest.mark.parametrize("answer", [
    "Die Datei wird alle 2 statt 20 Sekunden geladen.",
    "Die Datei wird alle 20 Sekunden statt alle 2 Minuten geladen.",
    "Statt alle 2 Minuten wird die Datei alle 20 Sekunden geladen.",
    "Das Ladeintervall der Datei wurde von 2 Minuten auf 20 Sekunden geändert.",
    "Die Datei wird alle 2 Sekunden geladen.",
    "Die Datei wird alle 20 Sekunden geladen.",
    "The file is loaded every 2 instead of every 20 seconds.",
    "The file is loaded every 20 seconds instead of every 2 minutes.",
    "Instead of every 2 minutes, the file is loaded every 20 seconds.",
    "The load interval of the file was changed from 2 minutes to 20 seconds.",
    "The file was previously loaded every 2 minutes and is now loaded every 20 seconds.",
    "The cause is unclear, but the file is loaded every 20 seconds instead of every 2 minutes.",
])
def test_wrong_unit_or_direction_is_flagged(source, answer):
    assert _flagged(answer, _read(source))


@pytest.mark.parametrize("source", [EN, DE])
@pytest.mark.parametrize("answer", [
    "Die Datei wird alle 2 Minuten statt alle 20 Sekunden geladen.",
    "Die Datei wird alle 120 statt 20 Sekunden geladen.",
    "Die Datei wird alle 120 Sekunden geladen.",
    "Statt alle 20 Sekunden wird die Datei alle 2 Minuten geladen.",
    "Das Ladeintervall der Datei wurde von 20 Sekunden auf 2 Minuten erhöht.",
    "The file is loaded every 120 seconds instead of every 20 seconds.",
    "The load interval of the file was raised from 20 to 120 seconds.",
    "The file was previously loaded every 20 seconds and is now loaded every 2 minutes.",
    "The file is now loaded every 2 minutes and was previously loaded every 20 seconds.",
])
def test_equivalent_statement_is_accepted(source, answer):
    assert not _flagged(answer, _read(source))


@pytest.mark.parametrize("answer", [
    # Another operation or subject
    "Die Datei wird alle 20 Sekunden geprüft.",
    "The file is checked every 20 seconds instead of every 2 minutes.",
    "The page is loaded every 20 seconds instead of every 2 minutes.",
    "Die Seite wird alle 20 Sekunden statt alle 2 Minuten geladen.",
    # History
    "Früher wurde die Datei alle 20 Sekunden geladen.",
    "Früher wurde die Datei alle 20 Sekunden statt alle 2 Minuten geladen.",
    "The file was loaded every 20 seconds.",
    # Uncertainty, negation, plans and questions
    "Möglicherweise wird die Datei alle 20 Sekunden statt alle 2 Minuten geladen.",
    "Es ist unklar, ob die Datei alle 20 Sekunden statt alle 2 Minuten geladen wird.",
    "The file is no longer loaded every 20 seconds.",
    "The file should be loaded every 20 seconds instead of every 2 minutes.",
    "Is the file loaded every 20 seconds instead of every 2 minutes?",
    # Not a cadence, or no clear operation
    "The file is loaded in 2 instead of 20 seconds.",
    "Every 20 seconds is shorter than every 2 minutes.",
])
def test_unrelated_or_open_statements_are_not_flagged(answer):
    assert not _flagged(answer, _read(EN))


@pytest.mark.parametrize(("answer", "expected"), [
    ("Die Datei wird alle 20 Sekunden geprüft und alle 2 Minuten statt alle 20 Sekunden geladen.", False),
    ("Die Datei wird alle 20 Sekunden geprüft und alle 20 Sekunden statt alle 2 Minuten geladen.", True),
    ("Die Datei wird alle 20 Sekunden geprüft, aber alle 2 statt 20 Sekunden geladen.", True),
    ("The file is checked every 20 seconds, while it is loaded every 2 minutes.", False),
    ("The file is checked every 20 seconds and loaded every 20 seconds.", True),
])
def test_each_clause_keeps_its_own_operation(answer, expected):
    assert _flagged(answer, _read(MIXED)) is expected


def test_different_subjects_that_share_a_word_stay_apart():
    source = "The log file is loaded every 2 minutes instead of every 20 seconds."
    assert _flagged("The log file is loaded every 20 seconds instead of every 2 minutes.", _read(source))
    assert not _flagged("The font file is loaded every 20 seconds instead of every 2 minutes.", _read(source))


def test_only_the_cited_passage_counts():
    reverse = "The file is loaded every 20 seconds instead of every 2 minutes."
    record = _read(f"[{KEY}]\n{EN}\n[{NEIGHBOUR}]\nThe file has an owner.", KEY, NEIGHBOUR)
    assert _flagged(reverse, record)
    assert not _flagged(reverse, record, key=NEIGHBOUR)
    assert not _flagged(reverse, _read(EN), _read("Unrelated.", OTHER), key=OTHER)
    # A statement in an uncited passage neither raises nor excuses a concern.
    assert _flagged(reverse, _read(EN), _read(reverse, OTHER))
    assert not _flagged(reverse, _read(EN), _read(reverse, OTHER), key=f"{KEY} {OTHER}")


def test_unlabelled_text_of_several_passages_is_not_attributed():
    assert not _flagged("The file is loaded every 20 seconds.", _read(EN, KEY, NEIGHBOUR))


def test_source_without_a_definite_change_raises_no_concern():
    answer = "The file is loaded every 20 seconds instead of every 2 minutes."
    for source in ("The file might be loaded every 2 minutes instead of every 20 seconds.",
                   "The file will be loaded every 2 minutes instead of every 20 seconds.",
                   "The file has an owner."):
        assert not _flagged(answer, _read(source))


def test_marks_are_salted_and_bounded():
    marks = _read(EN)["scope"]["cadences"]
    assert len(marks) == 1
    stored = json.dumps(marks)
    assert not any(word in stored for word in ("file", "minutes", "seconds", "120.0", "20.0"))
    assert marks != qa.scope(EN, "another")["cadences"]
    many = "\n".join(f"The file is loaded every {n} minutes instead of every 20 seconds." for n in range(1, 180))
    assert qa.scope(many, "s")["cadences"] == []


@pytest.mark.parametrize("answer", [
    "The page has its own schedule. It is loaded every 20 seconds.",
    "Das Logo wird alle 20 Sekunden geladen.",
    "The old version loads the file every 20 seconds.",
    "Die alte Version lädt die Datei alle 20 Sekunden.",
])
def test_different_subjects_or_earlier_versions_do_not_conflict(answer):
    assert not _flagged(answer, _read(EN))
