"""The rendered parse pod waits for the migrated schema before its containers start."""

import pytest

from tests.deployment.test_helm_api_deployment import HELM, ON_DEMAND_PARSER, RELEASE, _named, _render

pytestmark = pytest.mark.skipif(HELM is None, reason="helm is required to render the chart")


@pytest.mark.parametrize("database", [(), ("database.internal=false",)], ids=["internal", "external"])
def test_the_parse_pod_waits_for_the_schema_with_the_worker_configuration(tmp_path, database):
    manifests = _render(tmp_path, *ON_DEMAND_PARSER, *database)
    deployment = next(
        item for item in manifests if item["kind"] == "Deployment" and item["metadata"]["name"] == f"{RELEASE}-parse"
    )
    pod = deployment["spec"]["template"]["spec"]
    wait, worker = _named(pod["initContainers"], "wait-for-schema"), _named(pod["containers"], "parse-worker")
    assert wait["command"] == [*worker["command"], "--wait-for-schema"]
    for key in ("image", "imagePullPolicy", "env", "securityContext", "resources", "volumeMounts"):
        assert wait[key] == worker[key]
