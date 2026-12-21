# ShineEye backend image: WhatsApp bot, certstream hunter, page scanner, takedown packs, sync.
# One image, several roles; docker/entrypoint.sh picks the role from its first argument:
#   docker run IMAGE bot | hunter | sync | <any command, e.g. shineeye scan URL>
#
# Build arguments:
#   INSTALL_CLIP=true    CLIP visual similarity for scans (CPU-only PyTorch and torchvision,
#                        installed together so PyPI's CUDA build never gets pulled in).
#                        With false, scans use the lightweight "thumbnail" embedder.
#   INSTALL_VOICE=false  Meta MMS text-to-speech packages. Off by default to keep the image
#                        small: recorded native-speaker clips (voices/) and ffmpeg still work,
#                        and replies without recorded clips go out as text.
# No model weights are baked in. CLIP and MMS weights download on first use into
# $HF_HOME, which lives on the persistent /data volume. Health checks are left to the
# platform: Container Apps probes the bot's GET /health.

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

ARG INSTALL_CLIP=true
ARG INSTALL_VOICE=false
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    SHINEEYE_DATA=/data \
    SHINEEYE_REFERENCES=/app/references \
    SHINEEYE_VOICES_DIR=/app/voices \
    SHINEEYE_BOT_DB=/data/bot/shineeye_bot.db \
    HF_HOME=/data/cache/huggingface \
    SHINEEYE_HAS_CLIP=${INSTALL_CLIP}

# libatomic1: Playwright's bundled Node.js needs it before `playwright install --with-deps` can run.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg tini libatomic1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements*.txt ./
RUN pip install -r requirements.txt -r requirements-bot.txt -r requirements-sync.txt \
        playwright mmh3 numpy pillow \
    && if [ "$INSTALL_CLIP" = "true" ] || [ "$INSTALL_VOICE" = "true" ]; then \
        pip install --extra-index-url "$TORCH_INDEX" torch torchvision; fi \
    && if [ "$INSTALL_CLIP" = "true" ]; then pip install open_clip_torch; fi \
    && if [ "$INSTALL_VOICE" = "true" ]; then pip install transformers; fi \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY shineeye_hunter ./shineeye_hunter
COPY references ./references
COPY voices ./voices
COPY docker/entrypoint.sh /usr/local/bin/shineeye-entrypoint
RUN pip install --no-deps . \
    && chmod 0755 /usr/local/bin/shineeye-entrypoint \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin shineeye \
    && mkdir -p /data \
    && chown shineeye:shineeye /data

USER shineeye
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8000

ENTRYPOINT ["tini", "--", "shineeye-entrypoint"]
CMD ["bot"]
