import pytest
from octryx_code_intelligence.rationale import MAX_QUOTE_CHARS, extract_rationale


def extract(text, refuse=lambda value: False):
    rows = extract_rationale(text, refuse=refuse)
    for row in rows:
        assert set(row) == {"kind", "quote", "line"}
        assert row["quote"] in text
        assert 0 < len(row["quote"]) <= MAX_QUOTE_CHARS
        assert text.split("\n")[row["line"] - 1].find(row["quote"].split("\n")[0].rstrip("\r")) >= 0
    kinds = [row["kind"] for row in rows]
    assert len(kinds) == len(set(kinds))
    return {row["kind"]: (row["quote"], row["line"]) for row in rows}


def test_wiki_sections_with_crlf_and_inline_formatting():
    text = (
        "h2. Problem\r\n\r\nThe *import* fails for {{large}} files.\r\nUsers see an empty page.\r\n\r\n"
        "h2. Root cause\r\nThe {color:red}buffer{color} is too small.\r\n\r\n"
        "h2. Solution\r\n# Stream the file in parts.\r\n# Keep the old endpoint.\r\n\r\nh2. Steps\r\nOpen the page.\r\n"
    )
    assert extract(text) == {
        "problem": ("The *import* fails for {{large}} files.\r\nUsers see an empty page.", 3),
        "cause": ("The {color:red}buffer{color} is too small.", 7),
        "decision": ("# Stream the file in parts.\r\n# Keep the old endpoint.", 10),
    }


@pytest.mark.parametrize(
    "text",
    [
        "## Problem\nThe job stops early.\n\n## Root Cause:\nThe lock expires.\n\n## Fix\nRenew the lock.",
        "Problem: The job stops early.\nRoot cause: The lock expires.\nSolution: Renew the lock.",
        "*Problem:* The job stops early.\n*Cause*: The lock expires.\n*Decision* Renew the lock.",
        "**Problem**\nThe job stops early.\n\n**Cause**\nThe lock expires.\n\n**Fix**\nRenew the lock.",
        "- Problem - The job stops early.\n- Reason: The lock expires.\n- Fix: Renew the lock.",
        "Problem\n-------\nThe job stops early.\n\nCause\n-----\nThe lock expires.\n\n"
        "Solution\n--------\nRenew the lock.",
        "h3. *1. Problem / Impact*\nThe job stops early.\nh3. {color:red}Cause{color}\nThe lock expires.\n"
        "h3. Resolution\nRenew the lock.",
    ],
)
def test_label_styles(text):
    assert {kind: quote for kind, (quote, _) in extract(text).items()} == {
        "problem": "The job stops early.",
        "cause": "The lock expires.",
        "decision": "Renew the lock.",
    }


def test_german_sections_and_causal_wording():
    text = "h2. Fehlerbild\nDer Export bricht ab.\nh2. Ursache\nDer Index fehlt.\nh2. Lösung\nWir legen den Index an."
    assert extract(text) == {
        "problem": ("Der Export bricht ab.", 2),
        "cause": ("Der Index fehlt.", 4),
        "decision": ("Wir legen den Index an.", 6),
    }
    text = "Der Grund ist ein leerer Wert. Wir haben uns für UTF-8 entschieden."
    assert extract(text) == {
        "cause": ("Der Grund ist ein leerer Wert.", 1),
        "decision": ("Wir haben uns für UTF-8 entschieden.", 1),
    }


def test_explicit_section_wins_over_earlier_causal_wording():
    text = "It is slow because the disk is full.\n\nCause: The cleanup job never runs."
    assert extract(text)["cause"] == ("The cleanup job never runs.", 3)


def test_causal_wording_quotes_only_its_sentence():
    text = "Some context here.\nThe outage is caused\nby a missing index. We decided to add it. Please review."
    assert extract(text) == {
        "cause": ("The outage is caused\nby a missing index.", 2),
        "decision": ("We decided to add it.", 3),
    }


@pytest.mark.parametrize(
    "text",
    [
        "",
        None,
        "Add a button to the page.",
        "h1. Export fails because of the index",
        "h2. Problem\n\nh2. Cause\nTBD\n\nh2. Solution\nto be defined",
        "Maybe it fails because the disk is full.",
        "Does it fail because the disk is full?",
        "It was not decided to change the format.",
        "The release is due to be shipped on Monday.",
        "h2. Problem and solution\nThe text covers both parts.",
        "h2. Proposed solution\nUse a larger buffer.",
        "h2. Problem\nh2. Steps to reproduce\nOpen the start page.",
        "Problem:\nSteps:\nOpen the start page.",
        "fix_me later in the module",
    ],
)
def test_nothing_is_guessed(text):
    assert extract_rationale(text, refuse=lambda value: False) == []


@pytest.mark.parametrize(
    "noise",
    [
        "{code:java}\nfail because of this one\n{code}",
        "{noformat}\nCause: wrong text here\n{noformat}",
        "```\nh2. Solution\nwrong text here\n```",
        "2026-01-02 10:11:12 failed because of this",
        "ERROR failed because of this one",
        "java.lang.IllegalStateException: closed because of this\n    at com.example.Main.run(Main.java:3)",
        'Traceback (most recent call last):\n  File "a.py", line 3, in run',
    ],
)
def test_code_and_logs_are_skipped(noise):
    text = f"h2. Problem\n{noise}\nThe service stops at night."
    line = text.count("\n") + 1
    assert extract(text) == {"problem": ("The service stops at night.", line)}


def test_unclosed_code_hides_the_rest_but_inline_monospace_does_not():
    assert extract("Problem: The job stops.\n{code}\nCause: The lock expires.") == {"problem": ("The job stops.", 1)}
    assert extract("Problem: The {{code}} field is lost.")["problem"] == ("The {{code}} field is lost.", 1)


def test_unsafe_paragraphs_are_withheld_as_a_whole():
    text = "h2. Problem\nThe login fails. We used hunter2 there.\n\nUsers cannot sign in."
    assert extract(text, refuse=lambda value: "hunter2" in value) == {"problem": ("Users cannot sign in.", 4)}
    assert extract("Cause: The login used password=hunter2 in the job.") == {}
    assert extract("Ursache: Das Passwort lautet geheim im Job.") == {}
    hidden = "Cause: " + "The queue is full. " * 40 + "marker"
    assert extract(hidden, refuse=lambda value: "marker" in value) == {}


def test_long_text_is_cut_at_a_sentence_or_a_word():
    quote, _ = extract("Problem: " + "The queue is full. " * 40)["problem"]
    assert quote.endswith("full.") and len(quote) > MAX_QUOTE_CHARS - 20
    quote, _ = extract("Problem: " + "queue " * 200)["problem"]
    assert quote.endswith("queue")
    assert extract("Problem: The job stops.\n" + "x" * 100_000)["problem"] == ("The job stops.", 1)
    assert extract("x" * 100_000) == {}


def test_paragraph_continues_after_a_colon():
    text = "h2. Problem\nTwo things fail:\n\n* the export\n* the import\n\nMore text."
    assert extract(text)["problem"] == ("Two things fail:\n\n* the export\n* the import", 2)


@pytest.mark.parametrize(
    "text",
    [
        "Root cause: Could be an expired lease?",
        "Solution: Should we use a queue?",
        "Decision: We are still investigating.",
        "Ursache: Wird noch untersucht.",
    ],
)
def test_a_heading_alone_does_not_confirm_a_hypothesis(text):
    assert not extract(text)


@pytest.mark.parametrize(
    "text",
    [
        "Root cause:\n\nPlease attach logs before submitting.",
        "Cause:\n{code}example{code}\nThe customer called today.",
        "Root cause: Probably an expired lease.",
        "Cause: Unknown at this point.",
        "Ursache: Vermutlich ein Fehler.",
        "h2. Proposed solution\nThe solution is to use a larger buffer.",
        "Priority is high because the customer escalated.",
        "The issue was fixed in release 4.",
        "- ~~~\nCause: the disk failed\n~~~",
        "> ~~~\nCause: the disk failed\n> ~~~",
    ],
)
def test_unrelated_or_speculative_source(text):
    assert not extract(text)


def test_numbered_list_after_label():
    assert extract("*Solution:*\n# Stream the file in parts.")["decision"] == ("Stream the file in parts.", 2)
