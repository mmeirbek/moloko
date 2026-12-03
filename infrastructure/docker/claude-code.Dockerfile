# syntax=docker/dockerfile:1
# The `claude-code` service (apps/api/app/claude_code_service/server.py): Anthropic's official
# Claude Code CLI, signed in with the owner's Claude subscription, running agents' coding tasks
# in their workspace (issue #63). Build context: repository root. linux/amd64 and linux/arm64.
#
# The same tools as the codex image (Python 3.12, Node.js 22, git, make, gh, ripgrep) so the
# commands Claude Code runs find them. The CLI is the npm package @anthropic-ai/claude-code,
# pinned with a committed lockfile (sha512 of the wrapper and of every platform build); its
# postinstall only picks the platform binary — nothing is fetched or updated at run time, and
# the binary is used as published. The sign-in lives in the claude-code-home volume, never here.
FROM node:22.23.4-trixie-slim AS cli
WORKDIR /opt/claude-code
COPY infrastructure/docker/claude-code/package.json infrastructure/docker/claude-code/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund \
    && ./node_modules/.bin/claude --version

FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/claude-home \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    DISABLE_AUTOUPDATER=1
COPY --from=cli /usr/local/bin/node /usr/local/bin/node
COPY --from=cli /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
COPY --from=cli /opt/claude-code /opt/claude-code
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && ln -s /opt/claude-code/node_modules/.bin/claude /usr/local/bin/claude \
    && apt-get update \
    && apt-get install -y --no-install-recommends git make ca-certificates ripgrep gh openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /claude-home --shell /usr/sbin/nologin app \
    && mkdir -p /claude-home /opt/moloko && chown app:app /claude-home \
    && claude --version && node --version && git --version && gh --version | head -1
COPY --chown=root:root apps/api/app/claude_code_service/server.py /opt/moloko/claude_code_server.py
USER app
WORKDIR /data/workspaces
EXPOSE 8096
CMD ["python", "/opt/moloko/claude_code_server.py"]
