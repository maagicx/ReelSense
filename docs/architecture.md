# ReelSense 1.6 architecture

This describes the released application. [Setup](../README.md#deploy), [operations](release-1-operations.md) and [security reporting](../SECURITY.md) have separate owners in the documentation.

## Request and data flow

1. A client reaches the HTTP MCP endpoint at `/mcp` through an HTTPS ingress. The application listens on container port 8010. The unauthenticated `/healthz` route returns a small readiness response. Use authenticated `health` for identity, build, policy and job counts.
2. `signin.py` builds the provider and checks optional restrictions. `server.py` registers the [14 tools](../README.md#tools), applies middleware and tracks work. `access.py` resolves the caller and propagates context to workers. Sign-in, access to a job and permission to use platform credentials are distinct decisions.
3. `admission.py` limits active and queued calls globally and by caller. It serves waiting callers in rotation. Help, health and transcript polling bypass the work queue. A response timeout may return a job ID while processing continues. A disconnected client can leave a worker occupying its slot until completion. Never infer idleness from HTTP readiness.
4. `media.py` handles URL checks, platform metadata, extraction, subprocesses and temporary media. `cookie_store.py` filters the server-side jar. [Credential boundaries](release-1-b5.md#extraction-boundaries) vary by platform. `pipeline.py` probes metadata and resolves chapters or times before transcript lookup. On a miss it downloads audio and calls Deepgram through `deepgram.py`. Clip timestamps are shifted back to the video clock once.
5. `on_screen.py` selects frames using transcript evidence. `embeddings.py` supports semantic matching with Voyage. A semantic match can miss a slide that was never spoken. The released path does not index screen pixels or run OCR. `music_id/` handles music identification and track lookups separately.
6. `telemetry.py` distinguishes cache and provider activity. Provider attempts are not verified charges. The client may render cards from `static/`. Treat metadata, comments, returned text, links and imagery as untrusted. Contract references are [the fixture](../tests/contracts.json) and [contract code](../tests/contracts.py).

## State and lifetime

| State | Location and implications |
|---|---|
| Admission, jobs and recent results | Process memory. Use the same caller to poll. Drain before replacement. A persistent transcript does not restore a job ID. |
| OAuth and SQLite state | Docker deployments mount `/data`. Preserve the corresponding provider registration, public URL, client credentials and signing key. Use a single application writer. |
| Whole-video transcript and vectors | `transcript_cache.py` stores transcripts and derived vectors in `transcript_cache.sqlite`. Model, language and processing settings affect the key. Private reuse includes caller and credential context. Cache hits still consume hourly slots. Sections and chapters bypass transcript caching. |
| Music and usage | `music_cache.sqlite` includes usage records. Clearing results must preserve accounting. Current quota checks cannot guarantee a hard concurrent spend ceiling. |
| Disposable data | Private RAM-backed `/scratch` shares the container memory ceiling. The filtered credential copy lasts for the container session. Per-request cookie changes are discarded. Media is cleaned up after processing. |
| Expiry | Reads enforce TTL. `cache_maintenance.py` prunes in bounded batches on startup and periodically. Backups and free SQLite pages have separate retention implications. |

## Build and runtime boundary

`Dockerfile` installs Python and media dependencies. `build_info.py` reports available source metadata. Normal builds prefer a local approved extractor override. The [qualified reference](extractor-review/2026-12-22.qualified.txt) records one reviewed release set. A tag, an image ID, an extractor manifest and a deployment overlay answer different provenance questions.

`entrypoint.sh` runs `egress_guard.py` before readiness. `storage-init.sh` prepares storage, drops privileges and starts the process reaper and application. The per-container nftables rules restrict new outbound traffic across IPv4 and IPv6, allow embedded DNS and permitted web destinations, and preserve replies and a narrow local health exception. [Security limitations](../SECURITY.md#runtime-boundaries) still apply.

`release.ps1` implements the repository Windows launchers. `preflight.py` checks the candidate and emits its manifest. `smoke.sh` exercises anonymous extraction. Compose is an independent deployment method. A host-specific scheduler, its recovery journal and an idle reservation overlay are outside the Git release. Consult the installation's own runbook before replacing a running instance.
