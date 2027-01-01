"""An invalid row must not turn an incomplete page into a trusted, empty listing."""

import pytest
from fastapi import HTTPException

from app.services.secure_work.tracker_read import rows_of


@pytest.mark.parametrize("rows", [[None], [{"id": "1"}, "login"], [False]])
def test_malformed_entries_invalidate_the_whole_page(rows):
    with pytest.raises(HTTPException) as refused:
        rows_of({"issues": rows}, "issues")
    assert refused.value.detail["code"] == "tracker_answer_unusable"


def test_a_valid_empty_listing_is_still_empty():
    assert rows_of({"issues": []}, "issues") == []
