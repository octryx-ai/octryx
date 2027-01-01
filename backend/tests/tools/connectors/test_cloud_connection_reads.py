"""The public reads a connection test uses keep each cloud's endpoint, credentials and paging."""

from __future__ import annotations

import pytest

from app.tools.connectors import aws_core, azure, gcp, gcp_core
from app.tools.context import ToolContext


def _context(**config) -> ToolContext:
    return ToolContext(user_id="u", project_ids=[], roles=["admin"], session_id="s", project_config=config)


def _record(answer, calls):
    async def http_json(method, url, **kwargs):
        calls.append((method, url, kwargs["headers"], kwargs["params"]))
        return answer

    return http_json


async def _token(_context):
    return "tok"


HEADERS = {"Authorization": "Bearer tok", "Accept": "application/json"}


@pytest.mark.asyncio
async def test_aws_reads_the_caller_identity(monkeypatch):
    calls = []

    async def aws_json(_context, service, command):
        calls.append((service, command))
        return {"Account": "1"}

    monkeypatch.setattr(aws_core, "_aws_json", aws_json)
    assert await aws_core.read_aws_caller_identity(_context()) == {"Account": "1"}
    assert calls == [("sts", ["get-caller-identity"])]


@pytest.mark.asyncio
@pytest.mark.parametrize(("config", "base"), [
    ({}, "https://management.azure.com"),
    ({"azure_management_url": " https://azure.example.test/ "}, "https://azure.example.test"),
])
async def test_azure_counts_the_visible_resource_groups(monkeypatch, config, base):
    calls = []
    monkeypatch.setattr(azure, "_azure_token", _token)
    monkeypatch.setattr(azure, "_http_json", _record({"value": [{}, {}]}, calls))
    assert await azure.count_azure_resource_groups(_context(**config), "sub-1") == 2
    assert calls == [("GET", f"{base}/subscriptions/sub-1/resourcegroups", HEADERS, {"api-version": "2021-04-01"})]


@pytest.mark.asyncio
@pytest.mark.parametrize(("config", "base"), [
    ({}, "https://cloudresourcemanager.googleapis.com"),
    ({"gcp_resourcemanager_url": " https://gcp.example.test/ "}, "https://gcp.example.test"),
])
async def test_gcp_probes_one_visible_project(monkeypatch, config, base):
    calls = []
    monkeypatch.setattr(gcp_core, "_gcp_access_token", _token)
    monkeypatch.setattr(gcp, "_http_json", _record({"projects": [{}]}, calls))
    context = _context(**config)
    headers = await gcp_core.gcp_json_headers(context)
    assert await gcp.probe_gcp_projects(context, headers) == 1
    assert calls == [("GET", f"{base}/v1/projects", HEADERS, {"pageSize": 1})]
