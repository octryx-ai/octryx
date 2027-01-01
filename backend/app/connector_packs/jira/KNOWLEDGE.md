# Jira source sync

| Connector | Listing token | Notes |
|---|---|---|
| Jira Server/Data Center | `<offset>` | `GET /rest/api/2/search`, paged by `startAt`. |
| Jira Cloud | `c:<nextPageToken>` | `POST /rest/api/3/search/jql`, paged by Jira's opaque token. A token of the other API never pages on. |
| Jira releases | `r:<project index>:<offset>` | After the last issue page, when a release configuration is active (`jira_releases.py`). Starts at `r:0:0`. |
