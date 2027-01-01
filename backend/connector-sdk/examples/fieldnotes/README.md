# Field notes

This standalone Python package consumes a local, operator-published notebook. It does not
contact a remote service. The host discovers the package through the `octryx.providers`
entry point in `pyproject.toml`. No host registration or image rebuild is required.

| Extension | What the host can do |
|---|---|
| Work | Treat an imported item with source `fieldnotes` and issue type `escalation` as an incident. Its text remains external. |
| Workflow | Watch `fieldnotes.state` with a `work_state` parameter. Check the linked item's source and workspace when polling. |
| Knowledge | Configure `kind=fieldnotes` and `fieldnotes_ids`, a list of 1–20 note IDs. Sync only these notes, in pages, with content version markers. |
| Review | Supply a linked item's note as a specification when the run, item and notebook belong to the same workspace. |
| Code Intelligence | Resolve references such as `FN-1` against a selected repository. A read requires the caller's Work scope and an exact workspace and repository match. |

The package does not create Work items or provide a browser form. Import or create the
source item through your existing trusted ingestion process. Installation alone creates
no records, schedules or grants.

## Build and verify

Use Python 3.12 or later. Build in a separate working copy with setuptools 77 or newer.
With the build dependencies already installed, run these commands from this directory.

```sh
python -m pip wheel --no-deps --no-index --no-build-isolation --wheel-dir dist .
python -m pip hash dist/*.whl
```

Approve the SHA-256 digest through a separate trusted channel before installation. A digest
copied from the same unverified download cannot authenticate its author. Native providers run
with the server's privileges, including during validation. Never accept user-uploaded packages.

## Install on an existing host

The installer needs pip and the matching host, SDK, dependencies and startup configuration.
Use an operator-owned parent directory outside the application tree. The target must not
exist. Never share a target between wheels. The CLI supports a pure Python `py3-none-any`
wheel up to 64 MiB compressed and uncompressed, with one top-level package named
`octryx_provider_<key>`, a single entry point `<key> = "octryx_provider_<key>:PROVIDER"`,
and no scripts, path hooks, bundled dependencies or separate data directories.

Set `APPROVED_SHA256` to the reviewed hexadecimal digest. From the host environment run

```sh
wheel=dist/octryx_provider_fieldnotes-0.1.0-py3-none-any.whl
target=/opt/providers/fieldnotes-0.1.0
octryx-connector provider install "$wheel" --target "$target" --sha256 "$APPROVED_SHA256"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$target${PYTHONPATH:+:$PYTHONPATH}" octryx-connector provider check
```

The installer copies and hashes the artifact, stages it with pip offline using
`--no-index --no-deps`, validates its contracts in a fresh process and publishes the
directory by rename. It leaves site-packages and the running server unchanged. Use the
same interpreter for the host and CLI. Existing baked-in providers must have different keys.

Mount the directory read-only and add it to `PYTHONPATH` for each server and worker. Use
`PYTHONDONTWRITEBYTECODE=1` to keep the managed directory unchanged. Restart the processes
to refresh discovery. For updates, validate the new directory separately and switch the
mount and search path at restart. Keep the old directory until rollback is no longer needed.

## Supply the notebook

Set `FIELDNOTES_CATALOG` to an absolute, read-only path controlled by the operator. Publish
one UTF-8 JSON document, limited to 2 MB. The following illustrates the file structure.

```json
{
  "workspace": "workspace-id",
  "repository": "https://example.org/team/project",
  "notes": [{"id": "FN-1", "title": "Compatibility", "text": "Keep the public operation stable."}]
}
```

Use the exact workspace ID and canonical HTTPS repository URL without a trailing slash,
credentials, port, query or fragment. The repository must serve links under
`/notes/<id>`. Each ID is unique and has the form `FN-` plus one to nine digits with no
leading zero. Titles and bodies are limited to 200 and 8,000 characters respectively.

Only publish notes that may be read throughout that workspace and included in its reviews.
The export is the operator's grant for the workspace. The Knowledge ID list narrows one
sync job and is not a per-user ACL for the other hooks. The example does not support private
notes. No export means there are no notes to read. Replace the file atomically for updates.

## Verify and remove

From the backend checkout run
`python -m pytest tests/services/secure_work/test_example_provider.py`. The test exercises
all five consumers in a fresh process and verifies that a second process sees no package
after removal. It uses local test inputs and substitutes the database boundary.

Stop dependent watchers, schedules and in-flight jobs. Remove the path from service
configuration, restart the processes, then run the command below as the installing operator.

```sh
octryx-connector provider remove fieldnotes --target "$target"
```

Removal checks the ownership marker, key and directory inventory. A modified directory or
a symlink is refused. Inspect discrepancies manually. Removing a wheel does not delete
persisted Work items, indexed content, configuration, or the original notebook.
