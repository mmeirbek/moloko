# syntax=docker/dockerfile:1
# moloko local speech output with Russian (apps/tts-piper): Piper voices on the CPU behind an
# OpenAI-compatible /v1/audio/speech. Build context: repository root. linux/amd64 and arm64.
# The voices are baked in at build time from voices.lock (fixed Hugging Face commit, every
# file checked against its SHA-256); the running container needs no internet.
# Piper (piper-tts, GPL-3.0-or-later) runs unmodified as its own process inside the image;
# moloko's code talks to it over HTTP on 127.0.0.1 and never imports it.

FROM python:3.12.16-slim AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
COPY apps/tts-piper/pyproject.toml apps/tts-piper/uv.lock apps/tts-piper/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/tts-piper/tts_piper ./tts_piper
RUN uv sync --frozen --no-dev
COPY apps/tts-piper/voices.lock ./voices.lock
RUN /app/.venv/bin/python -m tts_piper fetch voices.lock /voices

FROM python:3.12.16-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    PIPER_VOICES_DIR=/voices
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder --chown=root:root /app /app
COPY --from=builder --chown=root:root /voices /voices
USER app
EXPOSE 8890
ENTRYPOINT ["python", "-m", "tts_piper"]
CMD ["serve"]
