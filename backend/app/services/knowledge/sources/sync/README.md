# Source Sync listing tokens

A listing pass resumes from `SyncCursor.token` (`cursor.py`), at most `MAX_TOKEN_CHARS` characters. The token is
the connector's own and opaque to the runner; `None` starts a pass, and a page with no next token ends it.

| Connector | Token | Notes |
|---|---|---|
| Kubernetes | `<offset>` | The position in the namespace list, sorted by name. |
| git (`remote_git`) | `<commit sha>:<offset>` | The pass resolves `ref` once; every later page carries that sha, so a pass over several runs never mixes two commits. |

A `local_snapshot` repository has no listing token: its pass state is the cursor's `snapshot` entry
(`repository_snapshot/protocol_types.py`).

An incremental change listing keeps its own token in `incremental_token`, in the form of the connector's header
listing.

## Installed source providers

Each provider documents its own listing tokens in the pack's KNOWLEDGE.md.
The runner keeps cursors opaque. The registered source reader validates each next link
against the connection used for the listing. A read-only POST requires a fixed path
declared by the same provider through knowledge.read_search.

The knowledge.origin hook derives a display container from stored identifiers and scope.
When the hook is absent, indexed evidence remains available without a guessed container.
Source instances come from the connection used for the read, never from a response link.
