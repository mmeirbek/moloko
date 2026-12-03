# syntax=docker/dockerfile:1
# moloko render service (apps/render): ffmpeg behind a small internal API (#68).
# Build context: repository root. linux/amd64 and linux/arm64.
# FFmpeg is Debian's build (GPL, with libx264 and libass), run as an unmodified program;
# Montserrat (SIL OFL 1.1) has Cyrillic for the captions. See THIRD_PARTY_NOTICES.md.

FROM python:3.12.16-slim AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
COPY apps/render/pyproject.toml apps/render/uv.lock apps/render/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/render/render_server ./render_server
RUN uv sync --frozen --no-dev

FROM python:3.12.16-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    MEDIA_ROOT=/data/media \
    RENDER_FONTS_DIR=/usr/share/fonts/truetype/montserrat \
    RENDER_FONT=Montserrat
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-montserrat \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data/media && chown app:app /data/media
WORKDIR /app
COPY --from=builder --chown=root:root /app /app
USER app
EXPOSE 8100
ENTRYPOINT ["python", "-m", "render_server"]
