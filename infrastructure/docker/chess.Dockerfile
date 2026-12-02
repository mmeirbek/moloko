# syntax=docker/dockerfile:1
# The `chess` service (apps/chess): chess.js (BSD-2-Clause) for the rules and the official
# Stockfish release binary (GPL-3.0) as a separate program, spoken to over UCI. Nothing of
# Stockfish is copied into or linked with moloko's code. Build context: repository root.
# linux/amd64 and linux/arm64. The image is built on the owner's machine, not distributed.
FROM node:22.23.4-trixie-slim AS stockfish
ARG TARGETARCH
ARG STOCKFISH_VERSION=sf_19
ARG STOCKFISH_SHA256_AMD64=9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f
ARG STOCKFISH_SHA256_ARM64=fe26cfd1d9db4c8af3d21e24d9ff34cacb31c1f940085a7583da11796f2bac01
RUN set -eu; \
    case "${TARGETARCH:-amd64}" in \
      amd64) name=stockfish-linux-x86-64-universal; sum="$STOCKFISH_SHA256_AMD64" ;; \
      arm64) name=stockfish-linux-arm64-universal; sum="$STOCKFISH_SHA256_ARM64" ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    node -e "fetch(process.argv[1]).then(async r => { if (!r.ok) throw new Error(r.status); require('fs').writeFileSync('/tmp/sf.tar.gz', Buffer.from(await r.arrayBuffer())); })" \
      "https://github.com/official-stockfish/Stockfish/releases/download/${STOCKFISH_VERSION}/${name}.tar.gz"; \
    echo "$sum  /tmp/sf.tar.gz" | sha256sum -c -; \
    mkdir /tmp/sf && tar -xzf /tmp/sf.tar.gz -C /tmp/sf; \
    bin="$(find /tmp/sf -type f -name "${name}*" ! -name '*.*' | head -n1)"; \
    test -n "$bin"; \
    install -m 0755 "$bin" /usr/local/bin/stockfish; \
    mkdir -p /licenses/stockfish; \
    find /tmp/sf -maxdepth 3 -type f \( -iname 'Copying.txt' -o -iname 'COPYING*' -o -iname 'AUTHORS' \) -exec cp {} /licenses/stockfish/ \; ; \
    echo "uci" | /usr/local/bin/stockfish | grep -q uciok

FROM node:22.23.4-trixie-slim AS deps
WORKDIR /app
COPY apps/chess/package.json apps/chess/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM node:22.23.4-trixie-slim
ENV NODE_ENV=production
COPY --from=stockfish /usr/local/bin/stockfish /usr/local/bin/stockfish
COPY --from=stockfish /licenses /licenses
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY apps/chess/package.json ./
COPY apps/chess/src ./src
RUN rm -f src/*.test.ts
USER node
EXPOSE 8097
CMD ["node", "src/server.ts"]
