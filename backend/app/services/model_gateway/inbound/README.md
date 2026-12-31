# Inbound model gateway

Model routes of launcher-started coding agents. Governed routes (`service`, `openai_service`) relay to the LiteLLM
gateway; seat routes (`seat`, `codex_seat`) relay to the person's own subscription.

## Invariants

- Governed calls authenticate upstream with the provider's virtual key; of the client's request headers only
  `anthropic-version` and `anthropic-beta` are forwarded (`upstream.py`).
- Seat relays forward only allowlisted request headers, over clients with `trust_env=False` and no redirects
  (`seat_upstream.py`, `codex_seat_upstream.py`).
- The content decision these routes use, `content_security.enforcement_inbound.enforce_inbound`, applies the
  Workspace's content handling as on the platform's own model calls: refuse, mask, reroute to the governance alias
  (a Claude Code seat request then goes to the company route; a ChatGPT seat refuses), or send unchanged and record.
- A governed call that ends before the response headers, a cancelled one included, is closed and never repeated; one the
  provider may have charged is recorded once as `cost_unknown` (`unanswered.py`, `charge_state.py`).

## Diagnosing served_model_not_admitted

A governed response must identify the admitted model group or one of the
alias's explicit `served_model_ids`. The Messages and Responses endpoints
can report different identifiers for the same upstream route. For an HTTP
502 with this reason, compare the logged alias and observed ID against the
provider's configured deployment and region. If confirmed, append that
exact ID to the alias while retaining its other approved IDs. Never strip
prefixes, infer equivalence from a suffix or automatically trust a response.
Retest both endpoints and verify that an unrelated model is still refused.
