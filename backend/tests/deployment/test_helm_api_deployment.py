"""The rendered API Deployment: migration, single writer, volumes and probes (`helm template` and `helm lint` only)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import yaml

HELM = shutil.which("helm")
pytestmark = pytest.mark.skipif(HELM is None, reason="helm is required to render the chart")

HELM_ROOT = Path(__file__).resolve().parents[3] / "deployment" / "helm"
CHART = HELM_ROOT / "octryx"
RELEASE = "octryx"
HEALTH_PATH = "/api/v1/health"
ALEMBIC = "python -m alembic upgrade head"

SIDECAR_PARSER = ("parser.enabled=true",)
ON_DEMAND_PARSER = (
    "parser.enabled=true",
    "parser.onDemand.enabled=true",
    "parser.onDemand.scalerSecret=scaler",
    "objectStore.endpoint=https://s3.example.com",
    "objectStore.bucket=knowledge",
)
VARIANTS = {
    "default": (),
    "external-database": ("database.internal=false",),
    "external-gateway": ("model.bundledGateway=false",),
    "external-gateway-and-database": ("model.bundledGateway=false", "database.internal=false"),
    "ephemeral": ("persistence.enabled=false",),
    "sidecar-parser": SIDECAR_PARSER,
    "on-demand-parser": ON_DEMAND_PARSER,
    "external-gateway-sidecar-parser": ("model.bundledGateway=false", *SIDECAR_PARSER),
    "plugins": ("plugins.volume.configMap.name=plugins",),
    "runners": ("runners.enabled=true", "images.runner.repository=registry.example.com/runner"),
}
Manifests = list[dict[str, Any]]


def _helm(tmp_path: Path, *command: str, settings: tuple[str, ...]) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith(("HELM_", "KUBE"))}
    env |= {f"HELM_{name}_HOME": str(tmp_path / name.lower()) for name in ("CACHE", "CONFIG", "DATA")}
    env["KUBECONFIG"] = os.devnull
    overrides = [argument for setting in settings for argument in ("--set", setting)]
    result = subprocess.run(
        [str(HELM), *command, "-f", str(HELM_ROOT / "values.example.yaml"), *overrides],
        capture_output=True, text=True, timeout=60, env=env, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def _render(tmp_path: Path, *settings: str) -> Manifests:
    output = _helm(tmp_path, "template", RELEASE, str(CHART), settings=settings)
    return [document for document in yaml.safe_load_all(output) if document]


def _named(items: list[dict[str, Any]], name: str) -> dict[str, Any]:
    matches = [item for item in items if item["name"] == name]
    assert len(matches) == 1, f"expected exactly one {name}, got {len(matches)}"
    return matches[0]


def _api(manifests: Manifests) -> dict[str, Any]:
    matches = [
        item for item in manifests if item["kind"] == "Deployment" and item["metadata"]["name"] == f"{RELEASE}-api"
    ]
    assert len(matches) == 1
    return matches[0]


def _pod(manifests: Manifests) -> dict[str, Any]:
    return _api(manifests)["spec"]["template"]["spec"]


@pytest.fixture(params=VARIANTS.values(), ids=VARIANTS.keys())
def settings(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


def test_chart_lints(tmp_path: Path, settings: tuple[str, ...]) -> None:
    _helm(tmp_path, "lint", str(CHART), settings=settings)


def test_api_is_a_recreated_singleton(tmp_path: Path, settings: tuple[str, ...]) -> None:
    manifests = _render(tmp_path, *settings)
    spec = _api(manifests)["spec"]

    assert spec["replicas"] == 1
    assert spec["strategy"] == {"type": "Recreate"}
    scalers = [item for item in manifests if item["kind"] in {"HorizontalPodAutoscaler", "ScaledObject"}]
    assert f"{RELEASE}-api" not in {item["spec"]["scaleTargetRef"]["name"] for item in scalers}


def test_every_api_pod_container_is_complete(tmp_path: Path, settings: tuple[str, ...]) -> None:
    pod = _pod(_render(tmp_path, *settings))
    expected = {"api"}
    if "model.bundledGateway=false" not in settings:
        expected.add("litellm")
    if "parser.enabled=true" in settings and "parser.onDemand.enabled=true" not in settings:
        expected.add("parser")

    assert {container["name"] for container in pod["containers"]} == expected
    volumes = {volume["name"] for volume in pod["volumes"]}
    for container in pod["initContainers"] + pod["containers"]:
        assert container.get("image"), f"{container['name']} has no image"
        mounts = container["volumeMounts"]
        assert {mount["name"] for mount in mounts} <= volumes
        paths = [mount["mountPath"] for mount in mounts]
        assert len(paths) == len(set(paths))


def test_api_pod_references_only_rendered_resources(tmp_path: Path, settings: tuple[str, ...]) -> None:
    manifests = _render(tmp_path, *settings)
    pod = _pod(manifests)
    rendered = {(item["kind"], item["metadata"]["name"]) for item in manifests}
    volumes = [volume for volume in pod["volumes"] if volume["name"] != "plugins"]  # the operator's own volume

    for volume in volumes:
        if "configMap" in volume:
            assert ("ConfigMap", volume["configMap"]["name"]) in rendered
        if "persistentVolumeClaim" in volume:
            assert ("PersistentVolumeClaim", volume["persistentVolumeClaim"]["claimName"]) in rendered
    mounted = {
        mount["name"] for item in pod["initContainers"] + pod["containers"] for mount in item["volumeMounts"]
    }
    assert {volume["name"] for volume in pod["volumes"]} == mounted


def test_bundled_gateway_has_its_own_writable_tmp(tmp_path: Path) -> None:
    pod = _pod(_render(tmp_path))
    mounts = _named(pod["containers"], "litellm")["volumeMounts"]

    assert _named(mounts, "litellm-tmp")["mountPath"] == "/tmp"
    assert _named(pod["volumes"], "litellm-tmp")["emptyDir"] == {}


def test_external_gateway_needs_no_bundled_gateway_secret(tmp_path: Path) -> None:
    pod = _pod(_render(tmp_path, "model.bundledGateway=false"))

    assert "LITELLM" not in yaml.safe_dump(pod)


def test_migration_runs_before_the_api_with_its_configuration(tmp_path: Path, settings: tuple[str, ...]) -> None:
    pod = _pod(_render(tmp_path, *settings))
    migrate, api = _named(pod["initContainers"], "migrate"), _named(pod["containers"], "api")
    creates_gateway_database = not {"model.bundledGateway=false", "database.internal=false"} & set(settings)

    if creates_gateway_database:
        bootstrap = "python -m app.services.model_gateway.bundled_litellm"
        assert migrate["command"] == ["sh", "-c", f"{bootstrap} && {ALEMBIC}"]
    else:
        assert migrate["command"] == ALEMBIC.split()
    for key in ("image", "env", "envFrom", "volumeMounts", "securityContext"):
        assert migrate[key] == api[key]


def test_api_data_volumes_are_kept_read_write_once_claims(tmp_path: Path) -> None:
    manifests = _render(tmp_path)
    pod = _pod(manifests)
    mounts = _named(pod["containers"], "api")["volumeMounts"]

    for suffix, path in (("app-data", "/app/data"), ("uploads", "/app/uploads")):
        claim_name = _named(pod["volumes"], suffix)["persistentVolumeClaim"]["claimName"]
        claims = [
            item for item in manifests
            if item["kind"] == "PersistentVolumeClaim" and item["metadata"]["name"] == claim_name
        ]
        assert len(claims) == 1
        assert claims[0]["spec"]["accessModes"] == ["ReadWriteOnce"]
        assert claims[0]["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep"
        assert _named(mounts, suffix)["mountPath"] == path


def test_api_probes_reach_the_health_route_on_the_service_port(tmp_path: Path) -> None:
    manifests = _render(tmp_path)
    api = _named(_pod(manifests)["containers"], "api")
    port = _named(api["ports"], "http")["containerPort"]
    service = next(
        item for item in manifests if item["kind"] == "Service" and item["metadata"]["name"] == f"{RELEASE}-api"
    )

    assert service["spec"]["ports"][0]["targetPort"] == port == 8000
    readiness, liveness = api["readinessProbe"], api["livenessProbe"]
    for probe in (readiness, liveness):
        assert probe["httpGet"] == {"path": HEALTH_PATH, "port": "http"}
        # The route bounds its database check at 2 s and its pool read at 1.5 s.
        assert probe["timeoutSeconds"] >= 5
    assert liveness["initialDelaySeconds"] >= 60
    assert liveness["failureThreshold"] * liveness["periodSeconds"] >= 150


def test_gateway_outage_does_not_take_the_api_out_of_service(tmp_path: Path) -> None:
    gateway = _named(_pod(_render(tmp_path))["containers"], "litellm")

    assert "readinessProbe" not in gateway
    startup = gateway["startupProbe"]
    assert startup["failureThreshold"] * startup["periodSeconds"] >= 300
    for probe in (startup, gateway["livenessProbe"]):
        # The gateway listens on the pod's loopback, which the kubelet cannot reach.
        assert "exec" in probe and "httpGet" not in probe


@pytest.mark.parametrize("ready_after", [0, 3, None])
def test_gateway_startup_tolerates_cold_start_and_outage(tmp_path: Path, ready_after: int | None) -> None:
    api = _named(_pod(_render(tmp_path))["containers"], "api")
    interpreter, flag, script = api["command"]
    assert (interpreter, flag) == ("python", "-c")
    assert api["startupProbe"]["periodSeconds"] * api["startupProbe"]["failureThreshold"] > 300
    attempts = 300 if ready_after is None else ready_after + 1
    with (
        patch("urllib.request.build_opener") as opener,
        patch("time.monotonic", side_effect=[0, *range(301)]),
        patch("time.sleep"),
        patch("os.execv") as launch,
    ):
        probe = opener.return_value.open
        probe.side_effect = [ConnectionRefusedError()] * (attempts - 1) + [
            ConnectionRefusedError() if ready_after is None else MagicMock()
        ]
        exec(compile(script, "<gateway startup>", "exec"), {})
        assert probe.call_count == attempts
        probe.assert_called_with("http://127.0.0.1:4000/health/readiness", timeout=2)
        launch.assert_called_once()
        assert launch.call_args.args[1][1:] == ["-m", "app.main"]


def test_external_gateway_keeps_the_image_entrypoint(tmp_path: Path) -> None:
    external = _named(_pod(_render(tmp_path, "model.bundledGateway=false"))["containers"], "api")
    assert "command" not in external


def test_internal_database_is_ready_before_migrations(tmp_path: Path) -> None:
    wait, migration = _pod(_render(tmp_path))["initContainers"]
    assert [wait["name"], migration["name"]] == ["wait-postgres", "migrate"]
    assert "pg_isready" in wait["args"][0]
    assert "envFrom" not in wait
    assert _named(wait["env"], "PGHOST")["value"].endswith("-postgres")
    external = _pod(_render(tmp_path, "database.internal=false"))
    assert [item["name"] for item in external["initContainers"]] == ["migrate"]


def test_bundled_gateway_is_unprivileged_in_both_installations(tmp_path: Path) -> None:
    gateway = _named(_pod(_render(tmp_path))["containers"], "litellm")
    security = gateway["securityContext"]
    assert security["runAsNonRoot"] is True
    assert security["allowPrivilegeEscalation"] is False
    assert security["capabilities"]["drop"] == ["ALL"]
    uid, gid = security["runAsUser"], security["runAsGroup"]
    assert uid > 0 and gid > 0
    services = yaml.safe_load((HELM_ROOT.parents[1] / "docker-compose.yml").read_text())["services"]
    bundled = services["litellm"]
    assert bundled["user"] == f"{uid}:{gid}"
    assert bundled["group_add"] == ["10001"]
    assert bundled["cap_drop"] == ["ALL"]
    assert bundled["image"].split("@")[1] == gateway["image"].split("@")[1]
    for service in (bundled, services["runner"]):
        assert "no-new-privileges:true" in service["security_opt"]
