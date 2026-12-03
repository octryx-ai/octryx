"""A flow's Post step: the composed brief, marked as AI-written, to a place bound to the Workspace, with a link to the
brief page (signed in only). No model; a refused or failed post stops the step visibly, and a post is sent once."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AuditLog, ChannelConfig, FlowPostTarget, Task, WorkflowRun
from ....models.project.task import WORKFLOW_RUN_BINDING
from ....time_utils import utc_now
from ..graph import FAILED, SUCCEEDED, PhasedNode
from ..platform.dispatch import ToolOutcome
from .compose import COMPOSED_KEY
from .gather import gathered_view
from .post_approval import POST_NEEDS_APPROVAL, unseen_posts
from .team_trends_block import posted_trends
from .team_view import posted_section

POSTED_KEY = "posted"


def _brief(run: WorkflowRun, step: Any) -> dict[str, Any] | None:
    composed = dict(dict(run.context or {}).get(COMPOSED_KEY) or {})
    if step:
        return dict(composed[step]) if isinstance(step, str) and step in composed else None
    return dict(list(composed.values())[-1]) if composed else None


async def flow_of_run(db: AsyncSession, run: WorkflowRun) -> Task | None:
    from ...flows.dispatch_guard import is_flow
    from ...flows.views import flow_key

    tasks = (await db.execute(select(Task).where(Task.project_id == run.project_id,
                                                 Task.dispatch_binding == WORKFLOW_RUN_BINDING))).scalars()
    return next((task for task in tasks if is_flow(task) and flow_key(task) == run.workflow_key), None)


def brief_link(flow_id: str, run_id: str) -> str:
    return f"/chat?area=work&work_view=flows&flow_id={flow_id}&run_id={run_id}"


async def _message(db: AsyncSession, run: WorkflowRun, brief: str, responsible: str) -> str:
    from ...ai_marking import MarkingFacts, with_marker
    from ...knowledge.episodes.policy import public_origin

    flow = await flow_of_run(db, run)
    title = flow.name if flow is not None else "Brief"
    origin = public_origin()
    where = (f"[Open it in Octryx]({origin}{brief_link(flow.id, run.id)})" if origin and flow is not None
             else "Open it in Octryx under Work › Flows.")
    return with_marker(f"**{title}**\n\n{brief}\n\n{where}", MarkingFacts(responsible=responsible))


async def _external_unseen(db: AsyncSession, run: WorkflowRun, step: str) -> bool:
    from ..graph import graph_for_run

    # An internal source can still hand on single external items (a service-desk Work item): what this run gathered
    # decides, not only the source's key the definition was checked with.
    external = [name for name, entry in gathered_view(run).items() if dict(entry).get("external")]
    return bool(external) and step in unseen_posts(await graph_for_run(db, run), external)


async def post(db: AsyncSession, run: WorkflowRun, params: dict[str, Any],
               node: PhasedNode | None) -> tuple[ToolOutcome, str]:
    from ....plugins import plugin_manager
    from ....plugins.channels.teams_plugin_info import TEAMS_PLUGIN_ID
    from ...ai_marking_responsible import responsible_name
    from ...flows.post_targets import post_target_refusal

    step = node.id if node is not None else "post"
    if step in dict(dict(run.context or {}).get(POSTED_KEY) or {}):
        return ToolOutcome(SUCCEEDED, {"already_posted": True}, ""), SUCCEEDED
    brief = _brief(run, params.get("from"))
    if brief is None or not str(brief.get("brief") or "").strip():
        return ToolOutcome(FAILED, {"code": "post_input_missing"}, "Nothing to post: no brief was written."), FAILED
    if await _external_unseen(db, run, step):
        return ToolOutcome(FAILED, {"code": POST_NEEDS_APPROVAL},
                           "Items from outside the company were gathered and nobody let the brief on."), FAILED
    # Checked again at run time: a target removed or a Workspace reclassified since publishing never gets the post.
    if refusal := await post_target_refusal(db, params.get("target"), run.project_id):
        return ToolOutcome(FAILED, {"code": refusal["code"]}, refusal["message"]), FAILED
    target = await db.get(FlowPostTarget, str(params["target"]))
    config = await db.get(ChannelConfig, target.channel_config_id) if target.channel_config_id else None
    # The bot is checked again now: switched off or moved to another Workspace since it was bound, it never posts.
    if config is None or not config.enabled or config.project_id != run.project_id:
        return ToolOutcome(FAILED, {"code": "post_channel_unavailable"},
                           f"The Octryx Teams bot of {target.name} is off or no longer this Workspace's."), FAILED
    plugin = plugin_manager.get_channel(str(config.id))
    if plugin is None or str(getattr(plugin, "plugin_id", "")) != TEAMS_PLUGIN_ID:
        return ToolOutcome(FAILED, {"code": "post_channel_unavailable"},
                           f"The Octryx Teams bot that serves {target.name} is not running."), FAILED
    # A post reaches a whole channel, so it always names the person who answers for it.
    responsible = await responsible_name(db, run=run, own_admins_only=True)
    if not responsible:
        return ToolOutcome(FAILED, {"code": "post_responsible_missing"},
                           "Nobody answers for this run, so its brief is not posted."), FAILED
    text = "\n\n".join(part for part in (str(brief["brief"]), posted_section(run), posted_trends(run)) if part)
    if not await plugin.send_message(target.reference, await _message(db, run, text, responsible)):
        return ToolOutcome(FAILED, {"code": "post_failed"}, f"Teams did not take the post to {target.name}."), FAILED
    entry = {"target_id": target.id, "target": target.name, "at": utc_now().isoformat()}
    run.context = {**dict(run.context or {}),
                   POSTED_KEY: {**dict(dict(run.context or {}).get(POSTED_KEY) or {}), step: entry}}
    db.add(AuditLog(user_id=run.requested_by, action="flow_brief_posted", resource_type="workflow_run",
                    resource_id=run.id, project_id=run.project_id,
                    details={"target_id": target.id, "node_id": step, "cited": len(brief.get("cited") or [])}))
    return ToolOutcome(SUCCEEDED, {"target": target.name}, ""), SUCCEEDED


def posted_view(run: WorkflowRun) -> list[dict[str, Any]]:
    return list(dict(dict(run.context or {}).get(POSTED_KEY) or {}).values())


__all__ = ["POSTED_KEY", "brief_link", "flow_of_run", "post", "posted_view"]
