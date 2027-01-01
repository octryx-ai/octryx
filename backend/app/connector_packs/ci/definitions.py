"""Ordered tool schemas contributed by this provider."""

from app.connector_registry import providers

DEFINITIONS = {}

ORDERED = (
    ("cicd", 0, {
        "get_job_logs": {
            "type": "function",
            "function": {
                "name": "get_job_logs",
                "description": "Get raw CI job logs from GitHub Actions or GitLab CI",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "job_id": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                    "required": ["job_id"],
                },
            },
        },
    }),
    ("cicd", 1, {
        "get_pipeline_logs": {
            "type": "function",
            "function": {
                "name": "get_pipeline_logs",
                "description": "Aggregate CI pipeline or workflow logs from GitHub Actions, GitLab CI or Azure DevOps",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github, gitlab or azure_devops"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "run_id": {"type": "string"},
                        "pipeline_id": {"type": "string"},
                        "limit": {"type": "integer"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("cicd", 2, {
        "trigger_workflow": {
            "type": "function",
            "function": {
                "name": "trigger_workflow",
                "description": "Trigger a GitHub Actions workflow or a GitLab pipeline",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "workflow_id": {"type": "string"},
                        "ref": {"type": "string"},
                        "branch": {"type": "string"},
                        "inputs": {"type": "object"},
                        "variables": {"type": "array", "items": {"type": "object"}},
                    },
                },
            },
        },
    }),
    ("cicd", 3, {
        "retry_job": {
            "type": "function",
            "function": {
                "name": "retry_job",
                "description": "Retry a GitHub Actions or GitLab CI job",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "job_id": {"type": "string"},
                    },
                    "required": ["job_id"],
                },
            },
        },
    }),
    ("cicd", 4, {
        "cancel_pipeline": {
            "type": "function",
            "function": {
                "name": "cancel_pipeline",
                "description": "Cancel a GitHub Actions workflow run or GitLab pipeline",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "run_id": {"type": "string"},
                        "pipeline_id": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("cicd", 5, {
        "list_artifacts": {
            "type": "function",
            "function": {
                "name": "list_artifacts",
                "description": "List CI artifacts for a GitHub Actions run or GitLab pipeline",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "run_id": {"type": "string"},
                        "pipeline_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("cicd", 6, {
        "get_artifact": {
            "type": "function",
            "function": {
                "name": "get_artifact",
                "description": "Get metadata or download details for a GitHub Actions or GitLab artifact",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "artifact_id": {"type": "string"},
                        "job_id": {"type": "string"},
                    },
                },
            },
        },
    }),
    ("cicd", 7, {
        "get_test_results": {
            "type": "function",
            "function": {
                "name": "get_test_results",
                "description": "Summarize CI test results for a GitHub Actions run or GitLab pipeline",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "github or gitlab"},
                        "repository": {"type": "string"},
                        "owner": {"type": "string"},
                        "project": {"type": "string"},
                        "run_id": {"type": "string"},
                        "pipeline_id": {"type": "string"},
                        "limit": {"type": "integer"},
                        "include_cases": {"type": "boolean", "description": "Also return the per-test results: "
                                          "GitHub's JUnit test-report artifacts, GitLab's pipeline test report"},
                        "artifact": {"type": "string", "description": "GitHub: the artifact holding the JUnit report"},
                    },
                },
            },
        },
    }),
)

def _installed_schemas():
    enabled = {row[1] for row in providers()["ci"].tools}
    for domain, position, block in ORDERED:
        for name, definition in block.items():
            if name not in enabled:
                continue
            options = ("github", "gitlab", "azure_devops") if name == "get_pipeline_logs" else ("github", "gitlab")
            offered = [key for key in options if key in providers()]
            if len(offered) < len(options):
                function = definition["function"]
                function["description"] = name.replace("_", " ").capitalize() + " (" + ", ".join(offered) + ")"
                fields = function["parameters"]["properties"]
                fields["provider"] = {"type": "string", "enum": offered}
                for field in fields.values():
                    if any(key in field.get("description", "").lower() for key in set(options) - set(offered)):
                        field.pop("description", None)
            yield domain, position, {name: definition}


ORDERED = tuple(_installed_schemas())
