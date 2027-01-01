"""References resolve only to an item whose recorded identity agrees in full."""

import re

import pytest
from octryx_code_intelligence.source_resolution import (
    BUILT_IN,
    KeyTracker,
    Repository,
    SourceRecord,
    SourceResolver,
    github_target,
    lookup_keys,
    matches_source,
)

GITHUB = {"remote_url": "https://github.com/acme/shop.git", "provider": "github"}
GITLAB = {"remote_url": "git@git.example.com:team/web/shop.git", "provider": "gitlab"}
BITBUCKET = {"remote_url": "https://bitbucket.org/acme/shop.git", "provider": "bitbucket"}
AZURE = {"remote_url": "https://acme@dev.azure.com/acme/My%20Shop/_git/api", "provider": "azure_devops"}

GITHUB_URL = "https://github.com/acme/shop/issues/7"
GITLAB_URL = "https://git.example.com/team/web/shop/-/issues/7"
BITBUCKET_URL = "https://bitbucket.org/acme/shop/issues/7"
AZURE_URL = "https://dev.azure.com/acme/My%20Shop/_workitems/edit/7"
JIRA_URL = "https://jira.example.com/browse/APP-123"


def matches(reference, repository, key, kind, *, instance="default", project="", url=""):
    return matches_source(
        reference, **repository, source_key=key, source_type=kind, source_instance=instance,
        source_project_key=project, source_url=url,
    )  # fmt: skip


@pytest.mark.parametrize(("reference", "expected"), [
    ("APP-123", ("APP-123",)),
    ("INC0012345", ("INC0012345",)),
    ("#7", ("#7", "7")),
    ("AB#7", ("AB#7", "7", "#7")),
    ("acme/shop#7", ("acme/shop#7", "7", "#7")),
    ("team/web/shop#7", ("team/web/shop#7", "7", "#7")),
    (GITHUB_URL, (GITHUB_URL, "7", "#7", "acme/shop#7")),
    (GITLAB_URL, (GITLAB_URL, "7", "#7", "team/web/shop#7")),
    (BITBUCKET_URL, (BITBUCKET_URL, "7", "#7", "acme/shop#7")),
    (AZURE_URL, (AZURE_URL, "7", "#7", "AB#7")),
    (JIRA_URL, (JIRA_URL, "APP-123")),
])  # fmt: skip
def test_lookup_keys(reference, expected):
    assert lookup_keys(reference) == expected


@pytest.mark.parametrize("reference", [
    "", " ", None, 7, "7", "#0", "#07", "#1234567890", "#7 ", "#7\n", "#\u0667", "app-123", "APP-0", "APP-123\n",
    "INC12", "inc0012345", "ab#7", "AB#", "shop#7", "../shop#7", "acme/..#7", "/acme/shop#7", "acme//shop#7",
    "http://github.com/acme/shop/issues/7", "javascript://github.com/acme/shop/issues/7",
    "//github.com/acme/shop/issues/7", "https://user:pw@github.com/acme/shop/issues/7",
    "https://github.com@evil.example/acme/shop/issues/x", "https://github.com\\@evil.example/acme/shop/issues/7",
    GITHUB_URL + "?a=1", GITHUB_URL + "?", GITHUB_URL + "#c", GITHUB_URL + "/", GITHUB_URL + "\n",
    "https://github.com/acme/shop/pull/7", "https://github.com/acme/../shop/issues/7",
    "https://github.com/acme/%2e%2e/issues/7", "https://github.com/a/b/shop/issues/7",
    "https://github.com:bad/acme/shop/issues/7", "https://github.com:/acme/shop/issues/7",
    "https://localhost/acme/shop/issues/7", "https://[::1]/acme/shop/issues/7",
    "https://gitlab.com/acme/shop/issues/7", "https://github.com/acme/shop/-/issues/7",
    "https://github.com/" + "a" * 600 + "/shop/issues/7", "https://g\u0456thub.com/acme/shop/issues/7",
])  # fmt: skip
def test_unusable_references_are_refused(reference):
    assert lookup_keys(reference) == ()
    assert not matches(reference, GITHUB, "7", "github", url=GITHUB_URL)
    assert github_target(reference, **GITHUB) is None


@pytest.mark.parametrize(("reference", "key", "kind"), [
    ("APP-123", "APP-123", "jira"),
    ("APP-123", "APP-123", "platform"),
    ("APP-123", "APP-123", "custom_rest"),
    *((f"{prefix}0012345", f"{prefix}0012345", "servicenow") for prefix in ("INC", "CHG", "RITM", "TASK", "PRB")),
])  # fmt: skip
def test_plain_keys_need_no_repository(reference, key, kind):
    assert matches(reference, {"remote_url": "", "provider": ""}, key, kind)
    assert not matches(reference, GITHUB, key + "4", kind)
    assert not matches(reference, GITHUB, key.lower(), kind)
    assert not matches(reference, GITHUB, key, "github")
    assert not matches(reference, GITHUB, key, "unknown")


def test_a_plain_key_is_refused_when_the_record_contradicts_itself():
    assert matches("APP-123", GITHUB, "APP-123", "jira", project="APP", url=JIRA_URL)
    assert matches("APP-123", GITHUB, "APP-123", "jira", project="My project")
    assert matches("APP-123", GITHUB, "APP-123", "jira", url="https://jira.example.com/rest/api/3/issue/10001")
    assert not matches("APP-123", GITHUB, "APP-123", "jira", project="OPS")
    assert not matches("APP-123", GITHUB, "APP-123", "jira", url="https://jira.example.com/browse/APP-124")


def test_null_columns_are_unknown_values():
    assert matches("APP-123", {"remote_url": None, "provider": None}, "APP-123", "jira", project=None, url=None)
    assert not matches("#7", {"remote_url": None, "provider": None}, "7", "github", project=None, url=None)
    assert not matches("APP-123", GITHUB, None, "jira")


def test_a_jira_url_needs_the_same_site():
    def check(url="", instance="default", reference=JIRA_URL, kind="jira"):
        return matches(reference, GITHUB, "APP-123", kind, url=url, instance=instance)

    assert check(JIRA_URL)
    assert check(JIRA_URL, kind="custom_rest")
    assert check("https://jira.example.com/rest/api/3/issue/10001")
    assert check(instance="jira.example.com")
    assert check(instance="https://jira.example.com/")
    assert not check()
    assert not check(kind="platform")
    assert not check(instance="jira.example.com", kind="custom_rest")
    assert not check("https://other.example.com/browse/APP-123")
    assert not check("https://jira.example.com:8443/browse/APP-123")
    assert not check("https://jira.example.com/second/browse/APP-123")
    assert not check("https://jira.example.com/browse/APP-124")
    assert not check("not a url", instance="jira.example.com")
    assert not check(JIRA_URL, instance="other.example.com")
    nested = "https://jira.example.com/jira/browse/APP-123"
    assert check(nested, reference=nested)
    assert check(instance="jira.example.com/jira", reference=nested)
    assert not check(instance="jira.example.com/second", reference=nested)


@pytest.mark.parametrize(("repository", "kind", "url", "qualified"), [
    (GITHUB, "github", GITHUB_URL, "acme/shop#7"),
    (GITLAB, "gitlab", GITLAB_URL, "team/web/shop#7"),
    (BITBUCKET, "bitbucket", BITBUCKET_URL, "Acme/Shop#7"),
    (AZURE, "azure_devops", AZURE_URL, None),
])  # fmt: skip
def test_numbers_match_only_in_their_own_project(repository, kind, url, qualified):
    for reference in filter(None, ("#7", url, qualified)):
        for key in filter(None, ("7", "#7", url, qualified)):
            assert matches(reference, repository, key, kind, url=url)
            assert matches(reference, repository, key, "custom_rest", url=url)
        assert not matches(reference, repository, "8", kind, url=url)
        assert not matches(reference, repository, "7", kind, url=url[:-1] + "8")
        assert not matches(reference, repository, "7", kind, url=url.replace("hop", "hop2"))
        assert not matches(reference, repository, "7", kind, url=url.replace("https://", "https://x."))
        assert not matches(reference, repository, "7", kind, url="https://example.com/7")
        assert not matches(reference, repository, "7", kind, url=url, instance="other.example.com")
        assert not matches(reference, repository, "7", kind, url=url, project="other")
        assert not matches(reference, repository, "7", kind)
        assert not matches(reference, repository, "7", "custom_rest", project="acme/shop")
        assert not matches(reference, repository, "7", "jira", url=url)
    assert not matches("#7", {**repository, "provider": "local"}, "7", kind, url=url)
    assert not matches("#7", {**repository, "remote_url": ""}, "7", kind, url=url)


def test_an_item_without_a_url_must_name_host_and_whole_project():
    assert matches("#7", GITHUB, "7", "github", instance="github.com", project="acme/shop")
    assert matches("#7", GITHUB, "acme/shop#7", "github", instance="github.com")
    assert matches("#7", AZURE, "7", "azure_devops", instance="https://dev.azure.com/acme", project="My Shop")
    assert not matches("#7", GITHUB, "7", "github", instance="github.com", project="shop")
    assert not matches("#7", GITHUB, "7", "github", instance="github.com")
    assert not matches("#7", GITHUB, "7", "github", project="acme/shop")
    assert not matches("#7", GITHUB, "acme/shop#7", "github")
    assert not matches("#7", GITHUB, "other/shop#7", "github", instance="github.com")
    assert not matches("#7", GITHUB, "acme/shop#7", "github", instance="github.com", project="acme/other")
    assert not matches("#7", AZURE, "7", "azure_devops", instance="https://dev.azure.com/other", project="My Shop")


def test_a_complete_reference_may_name_another_repository_but_not_another_item():
    other = "https://github.com/acme/tracker/issues/7"
    for reference in ("acme/tracker#7", other):
        assert matches(reference, GITHUB, "7", "github", url=other)
        assert not matches(reference, GITHUB, "7", "github", url=GITHUB_URL)
        assert github_target(reference, **GITHUB) is None
    assert not matches("#7", GITHUB, "7", "github", url=other)
    # A relative reference stays on the host of the repository.
    assert not matches("acme/shop#7", GITLAB, "7", "github", url=GITHUB_URL)


def test_azure_boards_reference_from_another_host():
    assert matches("AB#7", GITHUB, "7", "azure_devops", url=AZURE_URL)
    assert matches("AB#7", GITHUB, "AB#7", "azure-devops")
    assert matches("AB#7", GITHUB, "7", "custom_rest", url=AZURE_URL)
    assert matches("AB#7", AZURE, "7", "azure_devops", url=AZURE_URL)
    assert not matches("AB#7", AZURE, "7", "azure_devops", url=AZURE_URL.replace("/acme/", "/other/"))
    assert not matches("AB#7", AZURE, "7", "azure_devops")
    assert not matches("AB#7", GITHUB, "7", "azure_devops", url="https://dev.azure.com/acme/_boards")
    assert not matches("AB#7", GITHUB, "7", "github", url=GITHUB_URL)
    assert not matches("AB#7", GITHUB, "7", "custom_rest")


def test_bitbucket_links_may_end_with_the_title():
    assert matches("#7", BITBUCKET, "7", "bitbucket", url=BITBUCKET_URL + "/cache-is-stale")


@pytest.mark.parametrize("remote", [
    "https://github.com/acme/shop", "https://github.com/acme/shop.git/", "https://user:pw@github.com/acme/shop.git",
    "https://GitHub.com:443/acme/shop.git", "git@github.com:acme/shop.git", "ssh://git@github.com:22/acme/shop.git",
])  # fmt: skip
def test_github_target(remote):
    for reference in ("#7", "acme/shop#7", "ACME/Shop#7", GITHUB_URL):
        assert github_target(reference, remote_url=remote, provider="GitHub") == ("acme", "shop", 7)


@pytest.mark.parametrize(("remote", "provider"), [
    ("https://github.com/acme/shop", "gitlab"), ("https://github.com/acme/shop", ""), ("", "github"), (None, None),
    ("https://github.example.com/acme/shop", "github"), ("https://github.com.evil.example/acme/shop", "github"),
    ("https://github.com:8443/acme/shop", "github"), ("https://gitlab.com/acme/shop", "github"),
    ("https://evil.example/x@github.com/acme/shop", "github"), ("https://github.com/acme/team/shop", "github"),
    ("https://github.com/acme", "github"), ("https://github.com/acme/my%20shop", "github"),
    ("https://github.com/acme/..", "github"), ("https://github.com/acme/shop?x=1", "github"),
    ("https://github.com/ac\nme/shop", "github"), ("http://github.com/acme/shop", "github"),
    ("file:///srv/acme/shop", "github"), ("/srv/acme/shop", "github"),
])  # fmt: skip
def test_github_target_needs_a_github_com_repository(remote, provider):
    assert github_target("#7", remote_url=remote, provider=provider) is None
    assert github_target(GITHUB_URL, remote_url=remote, provider=provider) is None


@pytest.mark.parametrize("reference", ["#8x", "AB#7", "APP-123", "acme/other#7", GITLAB_URL, JIRA_URL])
def test_github_target_refuses_other_references(reference):
    assert github_target(reference, **GITHUB) is None


def test_a_snapshot_takes_its_provider_from_a_public_host_only():
    snapshot = {**GITHUB, "provider": "knowledge_snapshot"}
    assert github_target("#7", **snapshot) == ("acme", "shop", 7)
    assert matches("#7", snapshot, "7", "github", url=GITHUB_URL)
    assert matches("#7", {**BITBUCKET, "provider": "knowledge_snapshot"}, "7", "bitbucket", url=BITBUCKET_URL)
    assert not matches("#7", {**GITLAB, "provider": "knowledge_snapshot"}, "7", "gitlab", url=GITLAB_URL)
    assert github_target("#7", remote_url="https://github.example.com/acme/shop", provider="knowledge_snapshot") is None


def test_a_host_can_add_a_tracker():
    desk = KeyTracker("desk", frozenset({"desk"}), re.compile(r"DESK[0-9]+"))
    resolver = SourceResolver((*BUILT_IN, desk))
    nowhere = Repository("", None)
    assert resolver.lookup_keys("DESK42") == ("DESK42",)
    assert resolver.matches("DESK42", nowhere, SourceRecord("DESK42", "desk"))
    assert not resolver.matches("DESK42", nowhere, SourceRecord("DESK42", "jira"))
    assert resolver.lookup_keys("APP-123") == lookup_keys("APP-123")
    assert lookup_keys("DESK42") == ()
    with pytest.raises(ValueError, match="distinct"):
        SourceResolver((desk, desk))


def test_record_link_preserves_only_a_specific_service_identity():
    from octryx_code_intelligence.history import issue_references

    direct = "https://desk.example.org/incident.do?sys_id=" + "ab" * 16
    nested = "https://desk.example.org/nav_to.do?uri=incident.do%3Fsys_id%3D" + "ab" * 16
    assert issue_references(nested) == [direct]
    assert issue_references(direct + "&extra=private") == []
    assert issue_references(direct.replace("desk.", "user@desk.")) == []
    assert matches(direct, GITHUB, "INC0012345", "servicenow", url=nested)
    assert not matches(direct, GITHUB, "INC0012345", "servicenow", url=nested.replace("desk.", "other."))
    assert not matches(direct, GITHUB, "INC0012345", "servicenow", url=nested[:-1]+"c")
