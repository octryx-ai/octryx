"""Resolve the enabled operation at call time, including the installed package version."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import RestApiDefinition, RestApiOperation
from .common import split_tool_name
from .sdk import allowed as sdk_allowed


async def find_operation(db: AsyncSession, tool_name: str) -> tuple[RestApiDefinition, RestApiOperation] | None:
    parts = split_tool_name(tool_name)
    if parts is None:
        return None
    definition_key, op_name = parts
    rows = (await db.execute(
        select(RestApiDefinition, RestApiOperation)
        .join(RestApiOperation, RestApiOperation.definition_id == RestApiDefinition.id)
        .where(RestApiDefinition.key == definition_key, RestApiDefinition.is_active.is_(True),
               RestApiOperation.enabled.is_(True))
    )).all()
    for definition, operation in rows:
        if (operation.llm_name or operation.op_key) == op_name and sdk_allowed(definition, operation):
            return definition, operation
    return None
