"""Response aliases used by clients of the original issue integration."""

PREVIEW_ALIAS = "jira_sync_preview"
UPDATED_AT_ALIAS = "source_jira_updated_at"
PROJECT_KEYS_ALIAS = "jira_project_keys"
LINKED_ITEMS_ALIAS = "linked_jira_keys"
LINK_ALIAS = "jira_url"
CLOSE_ALIAS = "jira"
SYNC_ALIAS = "jira_sync"

# The neutral reason code -> the code these clients know.
REASON_ALIASES = {
    "source_write_back_unsupported": "not_a_jira_item",
    "source_changed_since_sync": "jira_changed_since_sync",
}

# ``<word>_key`` names an identifier, not a secret, after these words.
IDENTIFIER_KEY_WORDS = ("jira",)
