FROM python:3.12-slim

# ffmpeg for the audio transcode; Deno because yt-dlp's YouTube extractor needs a
# JavaScript runtime to solve player challenges. Deno is pinned: bump the tag to update.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg nftables tini \
    && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno

# The server runs as this user (entrypoint.sh drops to it): yt-dlp, ffmpeg and Deno handle
# media from anywhere, so a bug in one of them shouldn't get root in the container.
RUN useradd --create-home --uid 10001 --user-group app

WORKDIR /app

# Locked deps (see lock.sh): this layer stays cached across yt-dlp refreshes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Normal builds use the recorded extractor. Only explicit refreshes resolve a candidate.
COPY extractor*.lock ./
ARG YTDLP_BUILD=0
RUN if [ "$YTDLP_BUILD" = 0 ]; then \
        lock=extractor.lock; if [ -f extractor.approved.lock ]; then lock=extractor.approved.lock; fi; \
        test -s "$lock" && pip install --no-cache-dir -c requirements.txt -r "$lock"; \
    else \
        pip install --no-cache-dir -c requirements.txt --pre "yt-dlp[default,curl-cffi]"; \
    fi && pip check && pip freeze > /app/resolved.txt

COPY build_info.py telemetry.py preflight.py server.py access.py admission.py idle_gate.py cache_maintenance.py media.py deepgram.py consent_page.py signin.py pipeline.py transcript_cache.py on_screen.py embeddings.py ./
COPY music_id/ ./music_id/
COPY static/ ./static/
COPY entrypoint.sh /entrypoint.sh
COPY storage-init.sh cookie_store.py egress_guard.py ./
LABEL reelsense.egress="v1" reelsense.idle="v1"
COPY smoke.sh ./
RUN --network=none --mount=type=bind,source=.,target=/check \
    cd /check && python -m unittest discover tests

# Keep Git history and the host environment out of the image.
ARG GIT_SHA
RUN --network=none python build_info.py

# OAuth client registrations and encrypted session tokens live here; the launchers mount a
# named volume so rebuilds and extractor refreshes don't sign everyone out.
ENV PYTHONUNBUFFERED=1 FASTMCP_HOME=/data
RUN mkdir -p /data && chown app:app /data
EXPOSE 8010
ENTRYPOINT ["sh", "/entrypoint.sh"]
CMD ["python", "server.py"]
