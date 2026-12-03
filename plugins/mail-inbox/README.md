# Shared mailbox

A shared mailbox, such as a support or orders address, can be a source for a team's flows. It can also be a change
that starts them. Each new mail becomes an item with these fields:

- its subject;
- the organization it came from, taken from the sender's domain;
- when it arrived.

The item never carries a person's name or address, and never the mail body. A flow can then write a brief from the
new mail, ask before it goes on, and post it to Teams.

What this plugin brings:

| Part | In Octryx |
|---|---|
| Source `inbox` | Work › Flows › Sources: "Shared mailbox", connected by a Workspace admin |
| Event `mail.received` | A flow's Start: "Also start when… A mail arrives", with the usual filters (kind, status, status before, customer, assignee, title contains) |

Content from a mailbox is external: a flow that posts it needs an approval step first.

## The mail bridge

Octryx does not log in to your mail server. The bridge (`bridge/`) is a small companion service that runs next to
Octryx and is the only part that holds the mailbox credentials. It does two jobs:

- It answers Octryx's source reads over MCP (`https://<bridge>:8443/mcp`, the tool `source_list_items`).
- It watches the mailbox and pushes each new mail to Octryx as a signed event (`POST /api/v1/plugin-events/<install>`).

When it starts for the first time, the bridge only notes how far the mailbox goes: mail that is already there starts
no flow. After that it pushes every new mail once, oldest first. If Octryx does not take a mail, the bridge tries it
again on its next pass.

### Run it

1. Build the image: `docker build -t mail-bridge plugins/mail-inbox/bridge`.
2. Give it a TLS certificate for the host name in the manifest (`mail-bridge.internal`, or your own: change
   `contributes.mcp_servers[0].url` and `permissions.egress` in your copy of the plugin). Octryx must trust the CA
   that signed the certificate.
3. Switch the plugin on in the Workspace that owns this mailbox (Admin › Plugins). Switching it on shows the
   activation's MCP access token once; in the plugin's panel, under "Events", issue the event secret (also shown once).
4. Mount a secret file (JSON) into the bridge:

   ```json
   {"install_id": "<from the plugin's panel>", "event_secret": "<shown once>", "imap_password": "<the mailbox's>",
    "mcp_tokens": ["<the activation's MCP access token>"]}
   ```

   The bridge serves one mailbox, and only to the activations whose token is in `mcp_tokens`: any other caller gets
   401 `mcp_token_unknown` and no mail. Another Workspace that switches the plugin on is refused until an admin puts
   its token here on purpose. The bridge reads the file again every few seconds, so a replaced token (Replace in the
   plugin's panel) is added without a restart; keep the old one listed only until the new one is in. The mailbox
   password and Graph secret are read again on every pass too.
   For Microsoft 365, the file holds `graph_client_secret` instead of `imap_password`.
5. Set the environment:

| Variable | Meaning |
|---|---|
| `MAIL_BRIDGE_PROVIDER` | `imap` (default) or `graph` |
| `MAIL_BRIDGE_MAILBOX` | the shared address, e.g. `support@example.com` |
| `MAIL_BRIDGE_FOLDER` | the folder to watch (default `INBOX`) |
| `MAIL_BRIDGE_IMAP_HOST`, `MAIL_BRIDGE_IMAP_PORT`, `MAIL_BRIDGE_IMAP_USER` | IMAP over TLS (port 993) |
| `MAIL_BRIDGE_GRAPH_TENANT`, `MAIL_BRIDGE_GRAPH_CLIENT_ID` | an app registration with the application permission `Mail.Read`, limited to this mailbox by an application access policy |
| `MAIL_BRIDGE_OCTRYX_URL` | Octryx's address, e.g. `https://octryx.example.com`: https, or plain http only to this host |
| `MAIL_BRIDGE_ALLOW_PLAIN_HTTP` | `1` allows plain http to another host (test setups only: the event secret's signatures travel in clear) |
| `MAIL_BRIDGE_SECRETS` | the path of the secret file |
| `MAIL_BRIDGE_TLS_CERT`, `MAIL_BRIDGE_TLS_KEY` | the bridge's certificate and key |
| `MAIL_BRIDGE_HOSTS` | the host names Octryx calls it by (default `mail-bridge.internal:8443`) |
| `MAIL_BRIDGE_ORGANIZATIONS` | optional JSON, domain → organization, e.g. `{"acme.example": "ACME Retail"}` |
| `MAIL_BRIDGE_LINK_TEMPLATE` | optional link to a mail in your web mail, with `{id}` and `{mailbox}` |
| `MAIL_BRIDGE_POLL_SECONDS` | how often to look for new mail (default 30, at least 5) |
| `MAIL_BRIDGE_STATE` | where it keeps how far it has read (default `/var/lib/mail-bridge/state.json`, a volume) |

6. Connect the source in Work › Flows › Sources, then add "A mail arrives" to a flow's Start.

Keep the bridge on the network between Octryx and your mail server and do not publish its port: it answers only the
activation tokens it is given, but it is not meant to face the internet.
