"""The accounts Bitbucket names people by: an Atlassian account (Cloud) or a username (Server / Data Center)."""

from app.services.linked_accounts.offer import ACCOUNT_ID, USERNAME, AccountLookup, IdForm, Platform, WorkSource

_SEARCH = "search_bitbucket_users"

PLATFORMS = (
    Platform(
        key="atlassian",
        label="Atlassian Cloud",
        identifier=ACCOUNT_ID,
        description="Your Atlassian account ({products}) by its account id.",
        order=0,
        products=("Bitbucket Cloud",),
        id_name="An Atlassian account id",
        id_forms=(IdForm(r"\d+:[0-9a-fA-F-]{36}", "'<number>:<uuid>'"), IdForm(r"[0-9a-f]{24}", "24 hex characters"),
                  IdForm(r"\{[0-9a-fA-F-]{36}\}", "'{<uuid>}'")),
        lookups=(AccountLookup(_SEARCH, lambda value: {"account_id": value}, ("account_id", "uuid"), exact=True),),
        scm_provider="bitbucket",
        scm_cloud=True,
    ),
    Platform(
        key="bitbucket_server",
        label="Bitbucket Server / Data Center",
        identifier=USERNAME,
        description="Your Bitbucket Server username.",
        order=2,
        lookups=(AccountLookup(_SEARCH, lambda value: {"query": value, "limit": 50}, ("name", "key", "slug")),),
        work=WorkSource("bitbucket_server", "bitbucket", _SEARCH),
        scm_provider="bitbucket",
    ),
)
