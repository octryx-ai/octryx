# syntax=docker/dockerfile:1
# octryx-runner: the platform's server runner. The same launcher, Codex driver and hooks as a device; one image for
# every repository, language toolchains are the customer's layer on top (see README.md here).
# Build from the repository root: docker build -f docker/runner/Dockerfile -t octryx-runner .
# Build only pure Python wheels on the native builder. No build tools or backend code enter the runner.
FROM --platform=$BUILDPLATFORM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS runner-packages
WORKDIR /build
COPY backend/uv.lock backend/uv.lock
RUN python - <<'PYTHON'
import subprocess, sys, tomllib
from pathlib import Path
lock = tomllib.loads(Path("backend/uv.lock").read_text())
[backend] = [package for package in lock["package"] if package["name"] == "setuptools"]
hashes = " ".join("--hash=" + wheel["hash"] for wheel in backend["wheels"])
Path("build.txt").write_text(f"setuptools=={backend['version']} {hashes}\n")
subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:", "--no-deps",
                "--require-hashes", "-r", "build.txt"], check=True)
PYTHON
COPY backend/knowledge-sdk/ backend/knowledge-sdk/
COPY backend/code-intelligence-sdk/ backend/code-intelligence-sdk/
COPY backend/workflow-sdk/ backend/workflow-sdk/
COPY backend/review-sdk/ backend/review-sdk/
COPY backend/scripts/ingest_claude_session.py backend/scripts/mcp_session_ingest_common.py \
     backend/scripts/transcript_secrets.py backend/scripts/secret_patterns.py backend/scripts/
COPY clients/octryx-claude/LICENSE clients/octryx-claude/NOTICE clients/octryx-claude/
COPY clients/octryx-claude/pyproject.toml clients/octryx-claude/setup.py clients/octryx-claude/
COPY clients/octryx-claude/octryx_claude/ clients/octryx-claude/octryx_claude/
RUN --network=none python -m pip wheel --no-deps --no-build-isolation --no-index -w /wheels \
    ./clients/octryx-claude ./backend/knowledge-sdk ./backend/code-intelligence-sdk ./backend/workflow-sdk ./backend/review-sdk

FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS runner

ARG TARGETARCH
ARG CODEX_VERSION=0.169.0
ARG CODEX_SHA256_ARM64=97b97d87eea075c5cb7709c7f6156a451622a7667953ecda40e0276637196f3f
ARG CODEX_SHA256_AMD64=9af4d751fce183faedea629437d5252dbf458eeb04130cf4f97be844621ea985

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash bubblewrap ca-certificates coreutils curl findutils git patch \
    procps ripgrep tini xz-utils \
 && rm -rf /var/lib/apt/lists/*

RUN case "$TARGETARCH" in \
      arm64) arch=aarch64; sum="$CODEX_SHA256_ARM64" ;; \
      amd64) arch=x86_64; sum="$CODEX_SHA256_AMD64" ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/codex.tar.gz \
    "https://github.com/openai/codex/releases/download/rust-v${CODEX_VERSION}/codex-${arch}-unknown-linux-musl.tar.gz" \
 && echo "${sum}  /tmp/codex.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/codex.tar.gz -C /tmp \
 && install -m 0755 "/tmp/codex-${arch}-unknown-linux-musl" /usr/local/bin/codex \
 && rm -f /tmp/codex.tar.gz "/tmp/codex-${arch}-unknown-linux-musl"

# The launcher's own dependencies at the versions it pins, without claude-agent-sdk: it bundles the Claude Code CLI,
# which may not be redistributed, and a runner only drives Codex.
COPY docker/runner/requirements.txt /tmp/runner-requirements.txt
RUN python -m venv /opt/octryx/venv \
 && /opt/octryx/venv/bin/pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/runner-requirements.txt
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
# Both browser clients use headless Chromium. Drop the virtual display installed by Playwright.
RUN /opt/octryx/venv/bin/playwright install --with-deps chromium \
 && apt-get purge -y xvfb xserver-common \
 && rm -rf /var/lib/apt/lists/* /root/.cache

# A run phase's browser (launcher browser_mcp): the Playwright MCP server at the versions of browser-mcp/package-lock.json,
# installed here because a runner has no internet; its Chromium shares the folder above. Node from nodejs.org, pinned.
ARG NODE_VERSION=22.23.4
ARG NODE_SHA256_ARM64=6287aa46b6c375d816e63ae66d024fbbfd70404825aabdfdf898a970871d2f4b
ARG NODE_SHA256_AMD64=1805bcd35e6815559bd2eb97db438d3fdb0eb3a5e6a977b7c1badca76337e9ce
COPY docker/runner/browser-mcp/package.json docker/runner/browser-mcp/package-lock.json /opt/octryx/browser-mcp/
RUN case "$TARGETARCH" in \
      arm64) arch=arm64; sum="$NODE_SHA256_ARM64" ;; \
      amd64) arch=x64; sum="$NODE_SHA256_AMD64" ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/node.tar.xz "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${arch}.tar.xz" \
 && echo "${sum}  /tmp/node.tar.xz" | sha256sum -c - \
 && mkdir -p /opt/node && tar -xJf /tmp/node.tar.xz -C /opt/node --strip-components=1 && rm -f /tmp/node.tar.xz \
 && ln -s /opt/node/bin/node /usr/local/bin/node \
 && cd /opt/octryx/browser-mcp \
 && /opt/node/bin/npm ci --ignore-scripts --no-audit --no-fund \
 && ln -s /opt/ms-playwright /opt/octryx/browser-mcp/browsers \
 && node node_modules/playwright/cli.js install chromium \
 && rm -rf /opt/node/lib/node_modules/npm /opt/node/bin/npm /opt/node/bin/npx /opt/node/bin/corepack /root/.npm /root/.cache

# Keep the launcher outside the agent's normal import path. Install the independent SDKs in the venv.
RUN --network=none --mount=type=bind,from=runner-packages,source=/wheels,target=/wheels \
    /opt/octryx/venv/bin/pip install --no-deps --no-index /wheels/octryx_code_intelligence-*.whl \
    /wheels/octryx_knowledge-*.whl /wheels/octryx_review-*.whl /wheels/octryx_workflow-*.whl \
 && /opt/octryx/venv/bin/pip install --no-deps --no-index --target /opt/octryx/lib /wheels/octryx_claude-*.whl \
 && /opt/octryx/venv/bin/python -I -c 'import octryx_code_intelligence, octryx_knowledge, octryx_review, octryx_workflow' \
 && /opt/octryx/venv/bin/octryx-impact --help >/dev/null
COPY docker/runner/split.py /opt/split/runner.py
COPY docker/runner/entry.sh /opt/octryx/entry.sh

# The launcher's account owns the state; the agent's account runs Codex, its tools and hooks and cannot change the
# launcher, its interpreter or the session's Codex configuration.
RUN groupadd --gid 10001 octryx && groupadd --gid 10002 agent \
 && useradd --uid 10001 --gid octryx --groups agent --no-create-home --shell /usr/sbin/nologin octryx \
 && useradd --uid 10002 --gid agent --no-create-home --shell /bin/bash agent \
 && python -m compileall -q /opt/octryx/lib \
 && chmod -R a+rX,a-w /opt/octryx/lib /opt/split /opt/octryx/entry.sh \
 && find /opt/octryx /opt/node /usr/local/bin/codex ! -type l -perm /022 -exec chmod go-w {} +

ENV PATH=/opt/octryx/venv/bin:/usr/local/bin:/usr/bin:/bin \
    OCTRYX_CLAUDE_HOME=/var/lib/octryx \
    OCTRYX_WORKSPACE=/workspace \
    OCTRYX_CLAUDE_AUTO_UPDATE=0 \
    OCTRYX_CODEX_CONTAINER_BOUNDARY=1 \
    OCTRYX_CODEX_PATH=/usr/local/bin/codex \
    OCTRYX_BROWSER_MCP_DIR=/opt/octryx/browser-mcp \
    HOME=/tmp/home

WORKDIR /workspace
USER 10001:10001
ENTRYPOINT ["/opt/octryx/entry.sh"]
