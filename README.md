<p align="center"><img src=".github/readme/logo.svg" alt="Octryx AI logo" width="96"></p>

# Octryx AI

**The layer above your coding agents.** Your developers keep Claude Code or Codex.
Octryx AI gives the whole team one process, one set of rules and one record, from an idea in chat to a reviewed pull
request. Open source, self-hosted.

- Website: <https://octryx.ai>
- Documentation: <https://octryx.ai/docs/>
- Benchmark: <https://github.com/octryx-ai/octryx-bench>

## What it looks like

The team asks in chat; answers cite the Workspace's own documents and code.

![A chat in the Demo Shop Workspace: the agent searches the Workspace knowledge and answers with cited sources](.github/readme/chat-with-knowledge.png)

A ticket runs through a workflow your team defines, with the review step you choose. The review comes back as findings
you answer before anything ships.

| Workflow | Review findings |
|---|---|
| ![The Ticket delivery workflow: preparation, spec check, implement, CI pipeline, review, wrap-up](.github/readme/workflow.png) | ![A review asking for changes, with one high and one medium finding to answer](.github/readme/review-findings.png) |

## Status: v0.0.4-alpha

Early and changing: expect rough edges and breaking changes. Do not run this alpha with production data or expose it
to the internet. See the [known limitations](#known-limitations).

> **No warranty — use at your own risk.** Octryx is provided "AS IS", without warranties or conditions of any kind. You use it at your own risk and are responsible for its use, including what its agents do in connected systems. To the extent permitted by applicable law, the authors and contributors are not liable for any damages arising from its use (Apache License 2.0, sections 7 and 8). This alpha is not intended for production data or production systems.

## Start with a team

Use a fresh checkout, a terminal with Bash, Docker Compose 2.23 or newer, at least 4 GB
of Docker memory and 25 GB free disk. Have your model ID and provider credentials ready.
A compatible local server can run without a key if Docker can reach it.

```sh
git clone https://github.com/octryx-ai/octryx.git
cd octryx
bash scripts/start-team.sh
```

The installer creates a private local `.env` and starts the Compose project `team` on
loopback with a Codex runner for server chat. It leaves existing settings and installations alone. Downloads and the first build
can take several minutes. Follow the printed instructions to open setup and retrieve the
one-time code locally. Keep the code and `.env` private.

[Get your first answer](deployment/TEAM.md#your-first-answer) with the built-in Assistant.
You can add external accounts later. Requests may incur provider charges.

- [Install, operate and recover one instance](deployment/RECOVERY.md)
- [Use a Workspace, check an answer and review a change](deployment/TEAM.md)
- [Build and remove a connector in its own package](backend/connector-sdk/README.md)

## Try it: the local demo

A Workspace to click through on your own machine: a sample app on a local fake GitHub, its docs as Knowledge, a PR
review bot and two work items. You need Docker with `docker compose` 2.23+ (at least 4 GB memory and 25 GB free disk)
and access to one model (Anthropic, an OpenAI-compatible endpoint or AWS Bedrock). The first start takes about 5
minutes plus the image download.

Before the first `up`, set one model block in `.env`: `LLM_PROVIDER`, `AGENT_DEFAULT_MODEL` and its key or AWS
credentials. Compose requires the provider and model names. A successful configuration check does not verify the credentials or model access.

```bash
git clone https://github.com/octryx-ai/octryx.git && cd octryx
umask 077
cp .env.example .env        # set LLM_PROVIDER, AGENT_DEFAULT_MODEL and the key of ONE model block
docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.demo.yml logs api | grep "setup code"
```

Open <http://localhost:8000/chat/setup>, enter the setup code and create your administrator, then open the Workspace
**Demo Shop**. Everything listens on `127.0.0.1` only.

The full walkthrough (the three ways to try the demo, pairing Claude Code, ports, stopping and starting over):
[local demo](https://octryx.ai/docs/start/first-run). Installs without the demo: [Docker](https://octryx.ai/docs/install/docker),
[Kubernetes](https://octryx.ai/docs/install/kubernetes), [upgrade and backup](https://octryx.ai/docs/install/upgrade),
[troubleshooting](https://octryx.ai/docs/start/troubleshooting).

### Upgrading an existing installation

Follow the [installation and recovery guide](deployment/RECOVERY.md) for a cold Compose backup,
restore into a separate project and rollback checks.

Pause writes and verify a consistent backup before migrating. A downgrade stops if it would discard integration
settings, the Workspace a draft belongs to or the process that owns a running chain. Keep the newer database
intact. To roll back, restore the matching pre-upgrade backup separately and reconcile any later changes before
switching traffic. Use READ COMMITTED for PostgreSQL downgrades. Never clear those fields to force a downgrade.

Force a rebuild of existing code graphs after upgrading to include unresolved SQL references and runtime paths in the totals.
The warning list shows a bounded sample. One warning can describe multiple unresolved paths.

## Learn more

- [Run a coding agent through Octryx AI](https://octryx.ai/docs/install/launcher)
- [Sensitive content handling](https://octryx.ai/docs/security/sensitive-content)
- [Architecture](https://octryx.ai/docs/concepts/architecture) and [repository layout](https://octryx.ai/docs/contribute/dev-setup#the-parts-of-the-repository)
- [HTTP API](https://octryx.ai/docs/admin/api)

## Known limitations

The alpha's known limitations are listed in the documentation:
[known limitations](https://octryx.ai/docs/start/known-limitations).

**Security note:** 0.0.2 fixes [GHSA-h4xh-8wqf-rxj4](https://github.com/octryx-ai/octryx/security/advisories/GHSA-h4xh-8wqf-rxj4):
in v0.0.1-alpha the Codex device mode applied a repository's own Codex configuration. Upgrade from v0.0.1-alpha.

## Contributing

Issues and pull requests are welcome; please read [CONTRIBUTING.md](CONTRIBUTING.md) first. Everyone taking part
follows the [Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).

## Reporting a vulnerability

Report security problems **privately** on GitHub: **Security › Report a vulnerability**. Never open a public issue for
a security problem. Details: [security policy](https://octryx.ai/docs/contribute/report#security-issues).

## Licence

[Apache License 2.0](LICENSE).
