# Octryx Office (optional)

The default API has no Office engine, authoring tools, template management or
document renderer. Chat uploads, downloads and Knowledge ingestion are independent.
For Knowledge, configure the appropriate parser separately.

## Public modules

- `octryx_office` exports the document API (`api`), template detection (`is_template`)
  and the import path for generated scripts (`IMPORT_ROOT`).

## Authoring

From the repository root, add the Office overlay to the normal Compose command.
Keep the same overlays on subsequent updates.

```sh
docker compose -f docker-compose.yml -f docker-compose.office.yml up -d --build
```

This selects the `api-office` image. It adds the SDK, 19 tools and the associated
web routes. Editing, inspection, validation and HTML views work without a renderer.
The web client discovers capabilities from the API-served page. Reload it after
changing the installation.

For local development, run `uv sync --locked --extra office` in `backend`,
retaining any other extras you use. The full test environment also includes Office.
For standalone Python use, install just `./backend/office-sdk` with pip in a
virtual environment. The engine does not require the application or a database.

```python
from octryx_office import api

result = api.create("report.docx")
if result["success"]:
    print(api.validate("report.docx"))
```

## Optional conversions on Linux

Add one isolated renderer for PDF previews and PNG output. The default for this
extra overlay is LibreOffice. To select ArtCraft instead, export
`OCTRYX_RENDER_TARGET=office-artcraft` before running the command.

```sh
docker compose -f docker-compose.yml -f docker-compose.office.yml \
  -f docker-compose.office-render.yml up -d --build
```

The renderer runs without a network interface beyond loopback. It receives
document bytes via a Unix socket, not a mount of the upload directory. Keep
the socket volume private to the API and renderer. Both run as UID 10001.
The API images contain neither converter. A missing renderer disables PDF
preview. There is no fallback to a network service.

| Renderer | PDF | PNG |
| --- | --- | --- |
| LibreOffice | DOCX, XLSX, PPTX | DOCX, XLSX, PPTX |
| ArtCraft | DOCX, XLSX, PPTX | DOCX, PPTX |

ArtCraft uses pinned WordCraft, GridCraft and DeckCraft CLI builds with SHA-256
verification. GridCraft does not support PNG. Fonts, pagination and spreadsheet
layout may differ between engines. Check representative documents before switching.

To disable conversions, stop and remove only the `office-renderer` service using
the same three Compose files and `rm -sf office-renderer`. Recreate the API with
the first two files. To remove authoring as well, recreate the API using only the
base file. Keep data volumes. Existing documents remain available for download.
