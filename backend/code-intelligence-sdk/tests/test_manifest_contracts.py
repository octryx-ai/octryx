"""Cross-repository checks require both the checkout and an unambiguous value slot."""

from octryx_code_intelligence import Ref, Snapshot, Workspace
from octryx_code_intelligence.manifest_contracts import manifest_link, manifest_updates

URL = "https://example.org/git/projects/TEAM/repos/config"
SCRIPT = """repo = 'https://example.org/git/scm/team/config.git'
git clone --branch main ${repo} local
cd local
sed -i '/- name: build/{n;s/value: old/value: new/}' env/app.yaml
"""
VALUE = "- name: build\n  value: old\n"
SOURCE = Ref("ci", "a", "pipeline")
TARGET = Ref("config", "b", "manifest")


def link(script=SCRIPT, text=VALUE):
    return manifest_link(SOURCE, TARGET, "Jenkinsfile", manifest_updates(script, URL), "env/app.yaml", text)


def test_verified_change_suggests_the_pipeline():
    def snapshot(ref, path):
        node = {"id": ref.node_id, "node_type": "file", "path": path, "line_start": 1, "line_end": 4}
        return Snapshot(ref.repository, ref.revision, [node], [])

    contract = link()
    assert contract and contract.line == 4
    workspace = Workspace([snapshot(SOURCE, "Jenkinsfile"), snapshot(TARGET, "env/app.yaml")], [contract])
    result = workspace.change_impact([("config", "b", "env/app.yaml")])
    assert [row["path"] for row in result["affected_files"]] == ["Jenkinsfile"]
    assert [row["path"] for row in result["test_candidates"]] == ["Jenkinsfile"]


def test_unresolved_or_ambiguous_edits_are_not_links():
    for before, after in [
        ("example.org", "other.example.org"), ("team", "other"), ("cd local", "cd elsewhere"),
        ("env/", "../env/"), ("git clone", "# git clone"), ("sed -i", "# sed -i"),
        ("cd local", "cd local\ncd .."), ("build", "unknown"),
    ]:
        assert link(SCRIPT.replace(before, after)) is None
    assert not link(text=VALUE * 2)
    assert not link(text="")
    assert not link(SCRIPT * 2)
