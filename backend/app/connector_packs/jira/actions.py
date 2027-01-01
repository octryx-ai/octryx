JIRA_CREATE_ISSUE = "jira.create_issue"
JIRA_COMMENT = "jira.comment"
JIRA_TRANSITION = "jira.transition"


def actions(action_spec, text_sources):
    specs = {
        JIRA_CREATE_ISSUE: action_spec(
            JIRA_CREATE_ISSUE,
            "deliver",
            frozenset({"issue_type", "project_key", "summary_from", "description_from", "follow_up"}),
            frozenset({"issue_type"}),
            (("summary_from", text_sources), ("description_from", text_sources)),
            label="Create the Jira issue",
        ),
        JIRA_COMMENT: action_spec(
            JIRA_COMMENT,
            "deliver",
            frozenset({"text_from"}),
            frozenset({"text_from"}),
            (("text_from", text_sources),),
            label="Comment on the Jira issue",
        ),
        JIRA_TRANSITION: action_spec(
            JIRA_TRANSITION,
            "deliver",
            frozenset({"work_state"}),
            frozenset({"work_state"}),
            label="Move the Jira issue",
        ),
    }

    return {key: (spec, "app.services.workflow_runs.platform.jira:" + key.split(".")[1]) for key, spec in specs.items()}
