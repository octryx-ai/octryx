# Plugin install reads

What other services may ask about installed plugins. `services/plugins` installs, switches and upgrades plugins on top
of the skill catalog and the MCP runtime, so those two cannot import it back; they read the stored state here.

| Module | Answers |
|---|---|
| `source.py` | Whether an install came from the image |
| `skill_reach.py` | Which Workspaces a plugin's skills reach |
| `mcp_credential.py` | Which activation serves an MCP server, and that activation's stored token |

Rules:

- No writes. Issuing, replacing and revoking a token stays in `services/plugins/mcp_credential.py`.
- Import only `app.models` and `services/secret`; never `services/plugins`, the skill catalog or an MCP service.
