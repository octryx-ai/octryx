"""Action identity and visibility of workflow-owned text reviews."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.runtime.prompt_template import PROMPT_SCOPE_WORKFLOW, PromptTemplateVersion


def publish_approval_action(version: PromptTemplateVersion) -> str:
    return f"prompt_template.publish:{version.id}:{version.digest}"


async def owned_workflow_publish_actions(db: AsyncSession, user_id: str) -> list[str]:
    from ..models.runtime.flow_definition import FlowDefinition
    from ..models.runtime.governed_revision import REVISION_STATE_IN_REVIEW
    from ..models.runtime.prompt_template import PromptTemplate

    owned = select(FlowDefinition.key).where(FlowDefinition.created_by == user_id)
    versions = (await db.execute(select(PromptTemplateVersion).join(
        PromptTemplate, PromptTemplate.id == PromptTemplateVersion.template_id).where(
        PromptTemplate.scope_type == PROMPT_SCOPE_WORKFLOW, PromptTemplate.scope_id.in_(owned),
        PromptTemplateVersion.state == REVISION_STATE_IN_REVIEW))).scalars().all()
    return [publish_approval_action(version) for version in versions]
