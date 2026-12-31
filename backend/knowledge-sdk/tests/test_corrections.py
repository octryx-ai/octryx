import pytest
from octryx_knowledge.corrections import check_answer

KEY = "a" * 32 + ":9"
OTHER = "b" * 32 + ":8"
OLD = "The interval is 2 seconds"
NEW = "The interval is 2 minutes"


@pytest.mark.parametrize(("answer", "expected"), [
    (f"{NEW} [{KEY}].", "matched"),
    (f"{NEW}. [[{KEY}]]", "matched"),
    (f"- {NEW} (`{KEY}`)", "matched"),
    (f"{OLD} {KEY}", "contradicted"),
    (f"{NEW} {KEY}. {OLD}.", "contradicted"),
    (f"{NEW} {OTHER}. Other claim {KEY}.", "inconclusive"),
    (f"False: {NEW} {KEY}.", "inconclusive"),
    (f"{NEW} {KEY}0", "inconclusive"),
    (f"> {NEW} {KEY}", "inconclusive"),
    (f"```\n{NEW} {KEY}\n```", "inconclusive"),
    (f"{NEW}. Another statement {KEY}.", "inconclusive"),
    (f"{NEW}?", "inconclusive"),
    (NEW, "inconclusive"),
    ("x" * 100_001, "inconclusive"),
])
def test_regression(answer, expected):
    assert check_answer(quote=OLD, correction=NEW, answer=answer, evidence_key=KEY) == expected


@pytest.mark.parametrize("quote", [f"- {OLD}", f"{OLD} [{KEY}]", f"{OLD} [Guide](https://example.invalid)"])
def test_same_claim_with_markers(quote):
    assert check_answer(quote=quote, correction=NEW, answer=quote, evidence_key=KEY) == "contradicted"


def test_key_inside_unverified_url_is_not_a_citation():
    answer = f"{NEW} [Source](https://example.invalid/{KEY})"
    assert check_answer(quote=OLD, correction=NEW, answer=answer, evidence_key=KEY) == "inconclusive"
