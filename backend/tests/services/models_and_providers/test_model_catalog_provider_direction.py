"""Provider sync builds on the model catalog, never the other way round, and both read a listing the same way."""

from __future__ import annotations

import pytest

from app.agent.contracts.runtime_errors import ModelCatalogSyncError
from app.services.model_catalog import listing
from app.services.provider import model_sync


def test_the_provider_sync_contract_still_offers_the_listing_check():
    assert model_sync.normalize_model_catalog_payload is listing.normalize_model_catalog_payload
    assert model_sync.MODEL_SYNC_STATE_VALIDATION_FAILED == "validation_failed"


def test_usable_entries_are_keyed_and_the_others_counted():
    models, ignored = listing.normalize_model_catalog_payload(
        [{"id": " a ", "name": "A"}, {"model_id": "b"}, {"id": ""}, "c"]
    )
    assert models == [{"id": "a", "model_id": "a", "name": "A"}, {"id": "b", "model_id": "b"}]
    assert ignored == 2


@pytest.mark.parametrize(("raw", "error_class"), [(None, "EmptyModelCatalogPayload"), ({}, "dict")])
def test_a_listing_that_is_no_list_is_refused(raw, error_class):
    with pytest.raises(ModelCatalogSyncError) as refused:
        listing.normalize_model_catalog_payload(raw)
    assert (refused.value.sync_state, refused.value.error_class) == ("validation_failed", error_class)
    assert model_sync.classify_model_sync_exception(refused.value) == "validation_failed"
