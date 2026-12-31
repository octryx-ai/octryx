# Confluence source sync

| Connector | Listing token | Notes |
|---|---|---|
| Confluence | `<unit index>:<next link>` | A unit is a whole space, then each configured page tree. A unit starts at `<index>:0`. After that the token carries the source's own `_links.next`, followed verbatim relative to the base URL (Cloud pages by opaque cursor, Server/Data Center by offset). A multi-connection connector (`confluence_multi.py`) keeps the same form over its units. |

## Reading a pinned page

`ConfluenceConnector.fetch_pinned_view` reads one published page again at exactly its published version, for the
documentation provenance check (`workflow_runs/documentation/knowledge.py`). It goes through one bounded
compatibility profile (`confluence_pinned.LEGACY_VIEW_PROFILE`): Confluence Cloud only, one endpoint
(`GET /rest/api/content/{id}` with `body.view,version`), so its bytes compare with the ingested revision. A response
outside its strict shape, a version other than the pinned one, or a removed endpoint (404/410) is a refusal. There is
no fallback. The profile records its removal dependency, the deprecation of the v1 content endpoint. The sync's own
`fetch` does not use it.
