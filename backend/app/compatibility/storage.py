"""Immutable names of columns, aliases and preview fields from existing databases."""

from sqlalchemy import JSON, Column, DateTime
from sqlalchemy.orm import declared_attr, synonym

PREVIEW_COLUMN = "jira_sync_preview_json"
PROJECT_KEYS_COLUMN = "jira_project_keys_json"
LINKED_ITEMS_COLUMN = "linked_jira_keys_json"

# Keys of a stored transition preview, its audit record and its conflict.
PREVIEW_KEY = "jira_sync_preview"
WRITES_KEY = "will_mutate_jira"
UPDATED_AT_KEY = "source_jira_updated_at"

PAGE_REFERENCES_KEY = "confluence_pages"

# The provider of a repository or pull request row written without one.
UNNAMED_REPOSITORY_PROVIDER = "bitbucket"
UNNAMED_PAGE_PROVIDER = "confluence"


class StoredPreviewNames:
    # The column's former attribute name, for installed providers that still write it.

    jira_sync_preview_json = declared_attr(lambda cls: synonym("source_sync_preview_json"))


class StoredProjectKeyNames:
    jira_project_keys_json = declared_attr(lambda cls: synonym("source_project_keys_json"))


class StoredLinkedItemNames:
    linked_jira_keys_json = declared_attr(lambda cls: synonym("linked_item_keys_json"))


class StoredReviewerAccounts:
    # A reviewer's account names, one column per source.

    jira_usernames_json = Column(JSON, default=list, nullable=False)
    bitbucket_usernames_json = Column(JSON, default=list, nullable=False)
    github_usernames_json = Column(JSON, default=list, nullable=False)
    gitlab_usernames_json = Column(JSON, default=list, nullable=False)


class StoredScan:
    last_source_scan = Column("last_jira_scan", DateTime, nullable=True)
    last_jira_scan = declared_attr(lambda cls: synonym("last_source_scan"))
