"""The accounts Jira names people by: an Atlassian account (Cloud) or a username (Server / Data Center)."""

from app.services.linked_accounts.offer import (
    ACCOUNT_ID,
    USERNAME,
    AccountLookup,
    EmailLookup,
    IdForm,
    Platform,
    WorkSource,
)

ATLASSIAN = "atlassian"
JIRA_SERVER = "jira_server"
CLOUD_SUFFIX = ".atlassian.net"
_SEARCH = "search_jira_users"

PLATFORMS = (
    Platform(
        key=ATLASSIAN,
        label="Atlassian Cloud",
        identifier=ACCOUNT_ID,
        description="Your Atlassian account ({products}) by its account id.",
        order=0,
        products=("Jira Cloud",),
        id_name="An Atlassian account id",
        id_forms=(IdForm(r"\d+:[0-9a-fA-F-]{36}", "'<number>:<uuid>'"), IdForm(r"[0-9a-f]{24}", "24 hex characters")),
        id_hint=" (Jira: Profile → the id in the address)",
        lookups=(AccountLookup(_SEARCH, lambda value: {"account_id": value}, ("account_id", "uuid"), exact=True),),
        email=EmailLookup(
            tool=_SEARCH,
            account="an Atlassian",
            invalid="Enter the email address of the Atlassian account.",
            unconfigured="Finding an Atlassian account by email needs the Workspace's Jira Cloud connection "
                         "({errors}).",
            ambiguous="The Workspace's Jira connections know different Atlassian accounts with this email; link the "
                      "account by its account id.",
            missing="No single Atlassian account shows this email (an account that hides its email is linked by its "
                    "account id).",
        ),
        work=WorkSource("jira", "jira", _SEARCH, hosted_suffix=CLOUD_SUFFIX, hosted=True),
    ),
    Platform(
        key=JIRA_SERVER,
        label="Jira Server / Data Center",
        identifier=USERNAME,
        description="Your Jira Server username.",
        order=1,
        lookups=(AccountLookup(_SEARCH, lambda value: {"query": value, "limit": 50}, ("name", "key", "slug")),),
        work=WorkSource("jira", "jira", _SEARCH, hosted_suffix=CLOUD_SUFFIX),
    ),
)
