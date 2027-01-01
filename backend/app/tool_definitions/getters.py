"""The getter of every built-in tool definition domain, in catalog order."""

from __future__ import annotations

from app.connector_registry import providers, resolve
from app.tool_contracts.optional_sdks import OFFICE_AVAILABLE

from .admin import get_admin_definitions
from .cicd import get_cicd_definitions
from .clarification import get_clarification_definitions
from .connectors import get_connectors_definitions
from .database import get_database_definitions
from .development import get_development_definitions
from .diagram import get_diagram_definitions
from .discovery import get_discovery_definitions
from .execution import get_execution_definitions
from .git import get_git_definitions
from .hr import get_hr_definitions
from .incident_management import get_incident_management_definitions
from .infrastructure import get_infrastructure_definitions
from .installed import installed_only
from .instructions import get_instruction_definitions
from .integrations import get_integrations_definitions
from .knowledge import get_knowledge_definitions
from .knowledge_evidence import get_knowledge_evidence_definitions
from .knowledge_memory import get_knowledge_memory_definitions
from .mcp import get_mcp_definitions
from .observability import get_observability_definitions
from .planning import get_orchestration_definitions, get_planning_definitions
from .quality import get_quality_definitions
from .secure_work import get_client_work_definitions, get_secure_work_definitions
from .session_children import get_session_children_definitions
from .session_platform import get_session_run_definitions
from .skills import get_skills_definitions
from .specification_outputs import get_specification_output_definitions
from .workflow_outputs import get_workflow_output_definitions
from .workspace import get_workspace_definitions
from .write_plan import get_write_plan_definitions

if OFFICE_AVAILABLE:
    from .document import get_document_definitions
    from .office import get_office_definitions
    from .presentation import get_presentation_definitions

_CORE = (
    get_admin_definitions,
    get_clarification_definitions,
    get_write_plan_definitions,
    None,
    None,
    get_connectors_definitions,
    get_instruction_definitions,
    get_database_definitions,
    get_diagram_definitions,
    get_discovery_definitions,
    get_document_definitions if OFFICE_AVAILABLE else None,
    get_cicd_definitions,
    get_development_definitions,
    get_hr_definitions,
    get_incident_management_definitions,
    get_infrastructure_definitions,
    get_integrations_definitions,
    get_observability_definitions,
    get_office_definitions if OFFICE_AVAILABLE else None,
    get_presentation_definitions if OFFICE_AVAILABLE else None,
    get_quality_definitions,
    get_execution_definitions,
    get_git_definitions,
    None,
    None,
    None,
    None,
    get_knowledge_definitions,
    get_knowledge_evidence_definitions,
    get_knowledge_memory_definitions,
    None,
    None,
    get_mcp_definitions,
    get_planning_definitions,
    get_orchestration_definitions,
    None,
    get_secure_work_definitions,
    get_client_work_definitions,
    get_session_run_definitions,
    get_session_children_definitions,
    get_skills_definitions,
    get_workspace_definitions,
    get_workflow_output_definitions,
    get_specification_output_definitions,
)


def _getters():
    contributions = sorted(p.definitions for p in providers().values() if p.definitions)
    slots = [getter and installed_only(getter) for getter in _CORE]
    for index, target in contributions:
        getter = resolve(target)
        if index >= len(slots):
            slots.append(getter)
        elif slots[index] is None:
            slots[index] = getter
        else:
            raise ValueError("Duplicate tool definition slot")
    return tuple(item for item in slots if item is not None)


DEFINITION_GETTERS = _getters()
