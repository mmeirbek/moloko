# syntax=docker/dockerfile:1
# The `chess` service (apps/chess): chess.js (BSD-2-Clause) for the rules, the official
# Stockfish release binary (GPL-3.0) for analysis and the teacher, and Lc0 (GPL-3.0) with the
# Maia weights (GPL-3.0) for the human-like opponent. Both engines are separate programs spoken
# to over UCI; nothing of them is copied into or linked with moloko's code.
# Build context: repository root.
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

# Lc0 has no Linux release binary: it is built here from a pinned tag (the commit is checked)
# with the CPU "blas" backend on Eigen (header-only, portable: no -march=native).
FROM node:22.23.4-trixie-slim AS lc0
ARG LC0_TAG=v0.32.1
ARG LC0_COMMIT=fd71a2d921b689c5f479d3227c3806c8e272d9c5
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git g++ meson ninja-build pkg-config libeigen3-dev zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*
RUN set -eu; \
    git clone --depth 1 --branch "$LC0_TAG" --recurse-submodules --shallow-submodules https://github.com/LeelaChessZero/lc0.git /src/lc0; \
    test "$(git -C /src/lc0 rev-parse HEAD)" = "$LC0_COMMIT"; \
    cd /src/lc0; \
    meson setup build --buildtype=release -Dnative_arch=false -Dispc=false -Dgtest=false \
      -Dblas=true -Dopenblas=false -Dmkl=false -Ddnnl=false -Donednn=false -Dopencl=false -Dcudnn=false -Dplain_cuda=false -Donnx=false; \
    ninja -C build lc0; \
    install -m 0755 build/lc0 /usr/local/bin/lc0; \
    mkdir -p /licenses/lc0; cp COPYING /licenses/lc0/; \
    echo uci | /usr/local/bin/lc0 | grep -q uciok

# Maia (CSSLab, GPL-3.0): Lc0 networks trained on human games of one rating band each.
# Only the bands the levels use (apps/api/app/chess/coach.py), from a pinned commit, checked.
FROM node:22.23.4-trixie-slim AS maia
ARG MAIA_COMMIT=749204cf5979ce7f8b0412e804a4ee7c83c49ff8
RUN set -eu; \
    mkdir -p /opt/maia /licenses/maia; \
    for item in \
      1100:e1cf1cd0c96b8a4fa6a275f4b9fd54ed1ffebf9fe44641b9fceded310e9619c4 \
      1300:36195f87bf4761834baa0bf87472b18509a7261a9d7d6f1a8443261369a733f2 \
      1400:d5353ea6766356dad2d28920c6692f37a5f30963767f1a3105d33b4d0af011e8 \
      1500:35ab6f20421d59e1df3b17c5a5016947af4c6761368ef84044a9a9c7619a9a00 \
      1700:d277eacd792d340a30abb464dc65127254e65cac57abca17facc469889b96478 \
      1900:e2f565f42d7cd9f122557e6dc4eb84e5bbaedceda1d404dc485d3611c7c97a12; do \
      rating="${item%%:*}"; sum="${item#*:}"; \
      node -e "fetch(process.argv[1]).then(async r => { if (!r.ok) throw new Error(r.status); require('fs').writeFileSync(process.argv[2], Buffer.from(await r.arrayBuffer())); })" \
        "https://raw.githubusercontent.com/CSSLab/maia-chess/${MAIA_COMMIT}/maia_weights/maia-${rating}.pb.gz" "/opt/maia/maia-${rating}.pb.gz"; \
      echo "$sum  /opt/maia/maia-${rating}.pb.gz" | sha256sum -c -; \
    done; \
    node -e "fetch(process.argv[1]).then(async r => { if (!r.ok) throw new Error(r.status); require('fs').writeFileSync(process.argv[2], Buffer.from(await r.arrayBuffer())); })" \
      "https://raw.githubusercontent.com/CSSLab/maia-chess/${MAIA_COMMIT}/LICENSE" /licenses/maia/LICENSE

FROM node:22.23.4-trixie-slim AS deps
WORKDIR /app
COPY apps/chess/package.json apps/chess/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM node:22.23.4-trixie-slim
ENV NODE_ENV=production
COPY --from=stockfish /usr/local/bin/stockfish /usr/local/bin/stockfish
COPY --from=stockfish /licenses /licenses
COPY --from=lc0 /usr/local/bin/lc0 /usr/local/bin/lc0
COPY --from=lc0 /licenses /licenses
COPY --from=maia /opt/maia /opt/maia
COPY --from=maia /licenses /licenses
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY apps/chess/package.json ./
COPY apps/chess/src ./src
RUN rm -f src/*.test.ts
USER node
EXPOSE 8097
CMD ["node", "src/server.ts"]
