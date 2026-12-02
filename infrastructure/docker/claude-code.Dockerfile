# syntax=docker/dockerfile:1
# The `claude-code` service (apps/api/app/claude_service/server.py): Anthropic's official,
# unmodified Claude Code CLI, signed in with the owner's own Claude subscription, running agents'
# coding tasks in their workspace. Build context: repository root. linux/amd64 and linux/arm64.
#
# The same tools as the agents' command image (Python 3.12, Node.js 22, git, make). Claude Code
# is the npm package @anthropic-ai/claude-code at a pinned version (npm checks the registry's
# integrity hash); its licence is Anthropic's own terms (owner's decision 2026-12-02). Nothing is
# installed at run time. The sign-in lives in the claude-home volume, never in the image.
FROM node:22.23.4-trixie-slim AS node

FROM python:3.12.16-slim
ARG CLAUDE_CODE_VERSION=2.1.334
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/claude-home \
    CLAUDE_CONFIG_DIR=/claude-home/.claude \
    DISABLE_AUTOUPDATER=1
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && apt-get update \
    && apt-get install -y --no-install-recommends git make ca-certificates ripgrep gh openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g --no-audit --no-fund "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
    && npm cache clean --force \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /claude-home --shell /usr/sbin/nologin app \
    && mkdir -p /claude-home /opt/moloko && chown app:app /claude-home \
    && claude --version && node --version && git --version
COPY --chown=root:root apps/api/app/claude_service/server.py /opt/moloko/claude_server.py
# Non-root: Claude Code refuses bypassPermissions as root.
USER app
WORKDIR /data/workspaces
EXPOSE 8096
CMD ["python", "/opt/moloko/claude_server.py"]
