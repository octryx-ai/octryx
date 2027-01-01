from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from jinja2 import Environment, StrictUndefined
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import NotificationTemplate

TEMPLATE_ENV = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True, undefined=StrictUndefined)


async def select_template(
    db: AsyncSession,
    *,
    event_type: str,
    channel_type: str,
    project_id: str | None,
    template_id: str | None,
) -> NotificationTemplate | None:
    if template_id:
        template = await db.get(NotificationTemplate, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Notification template not found")
        return template
    rows = (
        (
            await db.execute(
                select(NotificationTemplate).where(
                    NotificationTemplate.is_active.is_(True),
                    NotificationTemplate.channel_type == channel_type,
                    or_(NotificationTemplate.event_type == event_type, NotificationTemplate.event_type == "*"),
                    or_(NotificationTemplate.project_id == project_id, NotificationTemplate.project_id.is_(None)),
                )
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return None
    rows = sorted(
        rows,
        key=lambda item: (
            0 if item.project_id == project_id and item.project_id is not None else 1,
            0 if item.event_type == event_type else 1,
            item.created_at.isoformat() if item.created_at else "",
        ),
    )
    return rows[0]


def render_template(value: str | None, context: dict[str, Any]) -> str | None:
    if value is None:
        return None
    rendered = TEMPLATE_ENV.from_string(value).render(**context)
    return str(rendered).strip()
