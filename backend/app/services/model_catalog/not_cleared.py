"""A model call refused because the Workspace's model is not cleared for its data class names that model, the class,
and where an admin clears it, instead of a bare "no model"."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMModel, LLMProvider, Project
from ..data_policy_contract import DATA_POLICY_CONFIG_KEY
from ..model_access.policy import POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED
from ..model_gateway.data_policy.classification import resolve_data_classification
from ..model_gateway.litellm.runtime_admission import ADMISSION_DENIAL_KEY
from .clearance import GATEWAY_DRIVER, cleared_for

CATALOG_LINK = "/chat?area=admin&tab=modelCatalog"


@dataclass(frozen=True)
class NotCleared:
    model: str
    data_class: str

    def message(self) -> str:
        return (f"The model {self.model} is not cleared for {self.data_class} data. An admin sets its clearance in "
                f"Admin › Models › Catalog ({CATALOG_LINK}).")


class ModelNotClearedError(Exception):
    def __init__(self, refused: NotCleared) -> None:
        super().__init__(refused.message())
        self.refused = refused


async def not_cleared(db: AsyncSession, admission: Any, project_id: str | None) -> NotCleared | None:
    if str(getattr(admission, "reason", "") or "") != POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED:
        return None
    runtimes = getattr(admission, "runtimes", ()) or ()
    refused = next((runtime for runtime in runtimes if runtime.get(ADMISSION_DENIAL_KEY)), None)
    project = await db.get(Project, project_id) if project_id else None
    policy = dict(project.config or {}).get(DATA_POLICY_CONFIG_KEY) if project is not None else None
    level = resolve_data_classification(project_data_policy=policy).classification
    model = str((refused or {}).get("model") or "")
    if level and model and await _cleared_in_catalog(db, model, level):
        # Refused for this class although the catalog clears it: raising the clearance would not help.
        return None
    return NotCleared(model or "the Workspace's model", level or "its")


async def _cleared_in_catalog(db: AsyncSession, alias: str, level: str) -> bool:
    clearances = (await db.execute(select(LLMModel.cleared_up_to).join(
        LLMProvider, LLMProvider.id == LLMModel.provider_id).where(
        LLMProvider.driver == GATEWAY_DRIVER, LLMModel.model_id == alias, LLMModel.is_active.is_(True)))).scalars()
    return any(cleared_for(cleared, level) for cleared in clearances)


async def refuse_not_cleared(db: AsyncSession, admission: Any, project_id: str | None) -> None:
    # A model that is there but not cleared for the Workspace's data is named, instead of "no model".
    if (refused := await not_cleared(db, admission, project_id)) is not None:
        raise ModelNotClearedError(refused)


__all__ = ["CATALOG_LINK", "ModelNotClearedError", "NotCleared", "not_cleared", "refuse_not_cleared"]
