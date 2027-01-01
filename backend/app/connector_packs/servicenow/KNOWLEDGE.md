# ServiceNow source sync

| Connector | Listing token | Notes |
|---|---|---|
| ServiceNow | `<target index>:<offset>` | `kb_knowledge` for the configured knowledge bases first, then each configured record table, paged by `sysparm_offset`. The scripted source uses the same form. |
