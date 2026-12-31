"""Extract structured records from this provider's captured revisions."""

import re

from app.services.knowledge.structured.facts import Extraction
from app.services.knowledge.structured.ops_records import Cite
from app.services.knowledge.structured.profile_types import StructuredProfile

_CONTAINER = re.compile(r"([\w.-]+) \(([^()\s]+)\)")


def _image(reference: str) -> tuple[str, str] | None:
    name = reference.split("@", 1)[0].rsplit("/", 1)[-1]
    repository, _, tag = name.partition(":")
    return (repository, tag) if repository and tag else None


def extract(text: str, cite: Cite, profile: StructuredProfile, pattern=None) -> Extraction:
    extraction = Extraction()
    heading = profile.inventory_namespace_pattern.match(text)
    cluster_match = profile.inventory_cluster_pattern.search(text)
    if heading is None or cluster_match is None:
        extraction.warn("inventory_shape_unknown")
        return extraction
    namespace_name, cluster_name = heading.group("namespace"), cluster_match.group("cluster")
    cluster = extraction.node("Cluster", f"k8s-cluster:{cluster_name}", cluster_name,
                              cite(cluster_match.start("cluster")), name=cluster_name)
    namespace = extraction.node("Namespace", f"k8s-namespace:{cluster_name}/{namespace_name}", namespace_name,
                                cite(heading.start("namespace")), name=namespace_name, cluster=cluster_name)
    extraction.edge("runs_in", namespace, cluster, cite(heading.start("namespace")))
    header: list[str] | None = None
    offset = 0
    for line in text.split("\n"):
        start, offset = offset, offset + len(line) + 1
        if not line.startswith("|"):
            header = None if not line.strip() else header
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] == "Deployment":
            header = cells
            continue
        if header is None or set("".join(cells)) <= set("-: "):
            continue
        row = dict(zip(header, cells, strict=False))
        name = row.get("Deployment", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", name):
            continue
        deployment = extraction.node(
            "Deployment", f"k8s-deployment:{cluster_name}/{namespace_name}/{name}", name, cite(start), name=name,
            namespace=namespace_name, cluster=cluster_name, desired=row.get("Desired replicas"),
            ready=row.get("Ready"), available=row.get("Available"),
        )
        extraction.edge("runs_in", deployment, namespace, cite(start))
        containers = next((value for column, value in row.items() if column.startswith("Containers")), "")
        for container, reference in _CONTAINER.findall(containers):
            parsed = _image(reference)
            if parsed is None:
                continue
            repository, tag = parsed
            image = extraction.node("Version", f"image:{repository}:{tag}", f"{repository}:{tag}", cite(start),
                                    repository=repository, tag=tag)
            extraction.edge("uses_image", deployment, image, cite(start), container=container)
    return extraction
