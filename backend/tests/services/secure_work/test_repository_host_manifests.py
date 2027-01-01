"""The repository hosts come from the installed manifests, each with its own addresses and pull request reader."""

from __future__ import annotations

import pytest
from octryx_connectors.provider import Provider

from app.connector_registry import providers
from app.services.pull_request_hosts.clients import client_for, target_error
from app.services.pull_request_hosts.target import HostTarget
from app.services.secure_work.intake.errors import IntakeSourceError, source_error
from app.services.secure_work.intake.overview import content_sources
from app.services.secure_work.pull_requests.host_read import PullRequestHostError
from app.services.secure_work.repositories import run_repository
from app.services.secure_work.repositories.hosts import (
    pull_request_providers,
    pull_request_source,
    repository_connectors,
    repository_host,
)


def _target(provider: str, deployment: str) -> HostTarget:
    return HostTarget(provider, deployment, "acme", "pay", "7", "w1", "default", None)


def test_every_repository_provider_names_its_host_and_no_other_provider_does():
    packs = providers()
    assert set(repository_connectors()) == {key for key, pack in packs.items() if pack.repository}
    assert set(repository_connectors()) == {"bitbucket", "github", "gitlab"}
    assert set(pull_request_providers()) == {"bitbucket", "github"}
    positions = [repository_host(key).position for key in repository_connectors()]
    assert len(set(positions)) == len(positions)


def test_the_connection_choice_names_the_installed_hosts_in_their_order():
    assert run_repository._choose_connection() == (
        "Choose one of this Workspace's GitHub, GitLab or Bitbucket connections.")


@pytest.mark.parametrize(("provider", "config", "deployment", "label"), [
    ("github", {}, "github", "GitHub"),
    ("bitbucket", {"bitbucket_url": "https://scm.example.test"}, "bitbucket_server", "Bitbucket"),
    ("bitbucket", {"bitbucket_deployment": "cloud"}, "bitbucket_cloud", "Bitbucket Cloud"),
])
def test_a_source_answers_its_deployment_client_and_error(provider, config, deployment, label):
    source = pull_request_source(provider)
    assert source.deployment(config) == deployment
    target = _target(provider, deployment)
    assert callable(client_for(target).read)
    error = target_error(target, TimeoutError())
    assert (error.code, error.message) == ("host_unavailable", f"{label} could not be reached (TimeoutError).")


def test_a_target_without_a_source_is_refused():
    for provider in ("gitlab", "unknown", ""):
        with pytest.raises(PullRequestHostError) as refused:
            client_for(_target(provider, provider))
        assert refused.value.code == "provider_unsupported"


def test_the_manifest_refuses_a_malformed_host_target():
    with pytest.raises(ValueError, match="target"):
        Provider(key="sample", label="Sample", repository=True, repository_host="sample.host")


def test_content_sources_are_the_knowledge_connections_without_work():
    assert content_sources() == {"confluence": "Confluence"}


def test_an_adapters_configuration_code_is_registered_with_the_adapter():
    from app.services.secure_work.servicenow import source

    refused = source_error(IntakeSourceError(source.CODE_NOT_CONFIGURED, "no connection"))
    assert refused.status_code == 409
    assert source_error(IntakeSourceError("unknown_failure", "failed")).status_code == 502
