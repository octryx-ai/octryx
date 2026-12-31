"""One head, revision, Workspace and source-permission check for every reader."""

from sqlalchemy import and_, func, select

from ....models.project.knowledge_evidence import (
    REVISION_STATE_PROJECTED,
)
from ....models.project.knowledge_evidence import (
    KnowledgeEvidenceSource as Source,
)
from ....models.project.knowledge_evidence import (
    KnowledgeEvidenceSpan as Span,
)
from ....models.project.knowledge_evidence import (
    KnowledgeSourceHead as Head,
)
from ....models.project.knowledge_evidence import (
    KnowledgeSourceRevision as Revision,
)
from ..access.source_acl import visible_source


def current_revisions(project_id, principal_keys):
    return (
        select(Revision.id)
        .join(Head, and_(Head.current_revision_id == Revision.id, Head.source_id == Revision.source_id))
        .join(Source, Source.id == Head.source_id)
        .where(
            Revision.project_id == project_id,
            Head.project_id == project_id,
            Source.project_id == project_id,
            Revision.state == REVISION_STATE_PROJECTED,
            visible_source(project_id, Source.source_key, principal_keys),
        )
    )


def readable_spans(project_id, principal_keys):
    return (
        current_revisions(project_id, principal_keys)
        .join(Span, Span.revision_id == Revision.id)
        .where(Span.project_id == project_id)
        .with_only_columns(Span.id, Span.revision_id, Span.span_ordinal, Span.text, maintain_column_froms=True)
    )


def first_mentions(auth, query):
    return (
        readable_spans(auth.project_id, auth.principal_keys)
        .where(func.lower(Span.text).contains(query.lower(), autoescape=True))
        .with_only_columns(Span.revision_id, func.min(Span.span_ordinal).label("ordinal"))
        .group_by(Span.revision_id)
    )
