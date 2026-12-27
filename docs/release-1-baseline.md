# ReelSense baseline and Release 1 checkpoint

Reviewed 18 December 2026 at `b54079ae3031cda12eca1a67542f95d4406ddd5d`. Local main tracked origin/main. The only initial change was the untracked plan, left intact. No AGENTS.md or GitHub workflow was present. Reviewed README, .env.example, Dockerfile, Compose, entrypoint, lock and smoke scripts, and Windows build, run, deployment, tunnel and update scripts. No production configuration, traffic or host policy was inspected.

## Checks and results

- The supplied virtual environment has Python 3.14.4, FastMCP 3.4.11 and yt-dlp 2026.11.04.232659. Docker targets Python 3.12. These versions describe the test environment only.
- `.venv/bin/python -m unittest discover tests` originally ran 120 tests with five DNS errors in tests/test_listing.py. Isolating DNS in Ranking and Counts made all 120 pass. Subsequent runs passed 124 after the first redirect changes and contracts, 127 after maintenance and 128 after authority validation and client instructions.
- tests/contracts.py, tests/contracts.json and tests/test_contracts.py compare 14 registered input/output schemas and synthetic gate denial, quota, pending progress, foreign job denial, completed compact/full retrieval and card metadata. The fixture invokes handlers with inline thread dispatch and a temporary FastMCP home. This excludes actual transport, thread scheduling, OAuth exchange and browser rendering. No live test_mcp.py, smoke.sh, provider calls, image build, rollout or push.
- Preserve signin.py provider checks, job ownership, absolute section offsets in pipeline.py, card separation, unprivileged entrypoint and named volumes. Compose uses reelsense-data, Windows uses transcribe-mcp-data and staging uses transcribe-mcp-auth-data. They are separate stores. Throughput, actual host capacity and multi-user safety remain unmeasured.

## Findings and acceptance

| ID | Repository evidence and correction | Acceptance at this checkpoint |
|---|---|---|
| SEC-01 | Confirmed, partly mitigated. media.is_public_host already checks mixed answers, mapped IPv4 and multicast. Card images check redirects and slide images restrict hosts. Short-link requests preceded DNS checks. Profile and slideshow pages followed automatic redirects. | media.py now checks each direct page hop, upgrades short links to HTTPS and rejects ambiguous authorities and embedded credentials. tests/test_url_guard.py and the listing, TikTok photo and slide fixtures cover permitted and refused paths. Downstream network isolation remains unverified. |
| SEC-02 | Confirmed when a jar exists. No file already means anonymous. entrypoint.sh copies the mount and media._ytdl copies per invocation, including discovery, comments, probes, audio and frame extraction. YouTube retries with it, other sites use it first. Direct requests have no mounted jar. smoke.sh also retries with it. | Per-call copies prevent concurrent writes, but carry the same permissions. No assigned session or two-user private frame test. README and .env.example now agree on public-only use. |
| SEC-03 | Confirmed. Duration, audio, slide, frame and individual subprocess limits and finally cleanup exist. Compose, run.bat and update.bat lack hard CPU, memory, PID and scratch quotas. /data is separate from temporary media. | No end-to-end deadline or crash recovery proof. Test disk full, process-tree termination, restart and state recovery on disposable storage before choosing host limits. |
| SEC-04 | Confirmed shared scope. pipeline.transcribe_cached probes first and skips caching sections. transcript_cache.key uses extractor ID and language. embeddings._key uses model, dimension and line digest. server._identify also shares music results. | Foreign job lookup denied in fixture. No evidence of actual private disclosure established. Public verification, private and disabled modes, credential revocation, model changes and legacy isolation remain open. |
| SEC-05 | Confirmed, Release 2. server._budget_left reads separately from add_requests. Full scans record an estimate. SQLite increments are atomic individually. Usage read errors return zero. Code defaults to uncapped, sample environment sets 1000. | No concurrent reservation guarantee. Test final credit, rollover, restarts and retries before relying on the cap. SEC-10 preserves usage. |
| SEC-06 | Partly mitigated. requirements.txt locks core packages, Deno and cloudflared have tags. yt-dlp extras float, as do base image and apt inputs. update.bat already tags prev, checks health and extraction and rolls back against the same volume. Compose lacks that sequence. | Candidate isolation, resolved manifests, digests, scans and failed-candidate restore tests remain open. No production image digest inferred from the local environment. |
| SEC-07 | Partly mitigated. media.log_url filters queries and credentials. server logs names and paths, pipeline logs titles, on_screen logs queries, AudD logs messages and deepgram._error can return provider reasons. No rotation in either launch path. | Marker-free errors, pseudonyms, retention and rotation remain open. Existing tests intentionally expect some details. |
| SEC-08 | Partly mitigated. static/card.html uses textContent and checks HTTPS links. No OCR or QR navigation implementation. server.py now explicitly labels third-party sources untrusted in MCP instructions. | Synthetic instruction-like markup stays in its attributed title in compact, full and card data. Client compliance and browser rendering still need verification. |
| SEC-09 | Confirmed. POOL serves transcriptions, visual transcript work and music. asyncio.to_thread also handles frames and metadata, with nested likes workers. MAX_WAIT_S shields ongoing work. Music full-scan quota can be taken before a failed general quota check. | No bounded fair admission or cancellation guarantee. Test all execution paths, refunds and terminal states. |
| SEC-10 | Confirmed and addressed. All three tables already check expiry on read and prune on write. cache_maintenance.py, server.py and Dockerfile add startup and periodic cleanup for the standard entry point. | Passed tests/test_cache_maintenance.py with an idle fake clock, exact expiry, current rows, vectors, music, retained usage, batch limit, absent and broken files. Limit bounds deletes per table, not SQL scan time. |

## Release 1 application pass

The table above records the initial assessment. This matrix supersedes its open statuses. See the [operator checklist](release-1-operations.md) for live checks, configuration, migration and rollback.

| Stage | Full offline suite | Acceptance evidence and remaining work |
|---|---:|---|
| SEC-03 | 130 | Configurable launch ceilings, disposable scratch, size and time guards. Later tests cover no-space cleanup and propagation of remaining processing time. Direct subprocess timeouts apply. Hard termination of all extractor descendants, OOM recovery and restart require further work or verification. |
| SEC-09 | 132 | Round-robin admission and per-user limits pass overflow, queued cancellation, exception and deferred completion tests. Later middleware fixture confirms rejection before job or quota creation and polling while saturated. A disconnected active worker retains capacity until exit. No durable queue. |
| SEC-02 | 133 | Exact owner opt-in, anonymous fallback and worker context reset pass. Later synthetic frame extraction denies a second user. A single mounted account is supported. Workers share a process and OS identity. Dedicated worker sandboxing remains open. |
| SEC-04 | 136 | Private isolation, public reuse, disabled writes, probe denial, changed cookie and model keys and absolute section offsets pass. Vectors stay private. No schema migration. Test real provider visibility changes independently. |
| SEC-07 | 138 | Sensitive marker tests cover extractor messages, progress, provider errors and caller pseudonyms. Docker rotation and Windows parity checked statically. Verify third-party traces, access logs and rotation live. |
| SEC-06 | 140 | Normal builds pin extractor packages. Candidate tag, offline build checks, manifest recording and preserved health, smoke and rollback sequence checked statically. Image digests, vulnerability scanning, recreation and rollback tests pending. |
| SEC-01 | 143 | Direct stream rejection, restricted ffmpeg protocols, cancellation accounting and partial cleanup pass. Egress enforcement remains unverified. |
| SEC-08 and follow-up | 148 | Card uses text nodes and validates HTTPS destinations. Contract captures preserve source markup as data. Added finite-time, frame owner, cookie rotation and failed-copy cleanup, middleware and deadline checks. Browser and client behaviour remain unverified. |
| SEC-10 | Included | Idle expiry, usage preservation and bounded batch tests remain green. |
| SEC-05 | Deferred | Release 2 has not begun. Usage counters remain separate from cache deletion. |

Checked the suite in a filtered copy of the build context with Python socket and DNS audit guards. This does not exercise Docker BuildKit, Windows cmd, real OAuth, network policy or providers. The 14 original MCP schemas and synthetic result fixtures still match. No production data touched.

## Change inventory

- `access.py` handles per-request identity, cookie assignment, worker context, key scopes and pseudonyms. `admission.py` manages queue capacity and deferred release. `server.py` wires middleware, jobs, music, logging and maintenance.
- `media.py` covers URL checks, download guards, ffmpeg, credential copying, worker cleanup and progress. `pipeline.py`, `transcript_cache.py` and `embeddings.py` implement cache policy. `cache_maintenance.py` handles expiry.
- `deepgram.py`, `music_id/audd.py`, `music_id/spotify.py`, `music_id/cache.py` and `on_screen.py` reduce sensitive diagnostics and apply relevant provider deadlines. `static/card.html` validates navigation.
- `Dockerfile`, `.dockerignore`, `extractor.lock` and `requirements.in` control build inputs and candidate testing. `entrypoint.sh`, `docker-compose.yml`, `limits.bat` and `run.bat` handle resource and cookie settings. `build.bat`, `deploy.bat`, `update.bat` and `smoke.sh` handle checkout builds, refresh and recovery.
- `tests/contracts.py`, `tests/contracts.json`, `tests/test_contracts.py`, `tests/test_cache_maintenance.py` and `tests/test_release.py` add offline coverage. Cookie, progress, listing, TikTok photo and slide, and URL guard tests cover changed behaviour.
- `README.md`, `.env.example`, this report and the operator checklist document defaults, migration and residual risk.

## Independent review follow-up to c612ca1

The original Windows deployment saved a mutable tag and removed the old container before reading resource overrides. It lacked automatic deploy rollback, shared cookies with auth staging, and lost refresh pins at the next normal build. The existing update health and live extraction checks were retained. This table supersedes the earlier Windows launcher inventory and acceptance results.

| Review | Implemented and verified offline | Pending runtime evidence |
|---|---|---|
| REV-01 | release.ps1 replaces duplicated cutover logic and limits.bat. Actual container image ID, independent recovery tag and retained original container. Simulated health, identity and smoke failures restore the intended image. | Disposable Desktop rehearsal passed with persistent transcript state. OAuth rollback remains untested. |
| REV-02 | Docker readiness, expected volume, image and offline app checks plus candidate creation precede service stop. Mock failures leave the service running. | Port binding, real identity provider and Docker Desktop runtime. |
| REV-03 | Production cookies.txt and staging cookies.auth.txt are separate. Mocked missing staging file forces anonymous mode. Ignore rules updated. | Inspect real mounts and owner grants. |
| REV-04 | Typed Windows checks reject malformed or duplicate RS_ settings and invalid scratch/memory combinations before stop. | Confirm effective Docker quotas. Direct Compose requires separate operator validation. |
| REV-05 | Documented two-job memory estimate, tmpfs overlap, failure injection and load procedure. | Measure actual host and VM headroom. |
| REV-06 | Successful refresh promotes local pins after smoke. Repeated replacement, failure retention and downgrade refusal tested. | Compare a rebuilt image with a successful live candidate. |
| REV-07 | Remaining budgets cover retry delays, renewed extractor sockets, late results, slide chunks and music lookups. | Blocking calls and descendant processes remain cooperative. |

All 155 Python tests passed, up from 148. The separate Windows PowerShell 5.1 mock harness also passed. No Docker service or production provider was exercised for this follow-up.

## Later work validated against discovery

A and B overlap existing timed speaker segments, chapters, metadata, keyword and optional semantic matching in find_on_screen. No dedicated transcript search, export, comparisons or evidence tool is registered. C already has frame grabs, photo slides and fallback sampling, without OCR, scene or QR processing. D has health, help and per-user usage but no administrator dashboard. E has temporary caches only. F has single-job polling without a batch, list, retry or cancellation API. G uses Deepgram directly with no local provider. Keep the proposed module split and storage changes deferred. No scale evidence calls for a database change.

The plan's arithmetic totals 26–41 days including 3–5 for Release 1. For planning allow roughly 6–10 engineering days for Release 1 including host policy, two deployment paths and lifecycle tests, plus operator validation time. This estimate assumes an available disposable Linux and Docker Desktop test environment.

## Final Release 1 remediation after 62375c9

The operator reported successful Windows staging on 62375c9 with Docker Desktop, tunnel, Entra, 14 tools, health/help, YouTube discovery and comments, short TikTok links, frames, Nova-3, automatic language detection and visual JPEG delivery. Same-user transcript reuse preserved segments and timestamps. Initial and cached calls took 15.60 and 4.20 seconds respectively and each used one slot. Raising the frame fallback from 50 to 256 MiB resolved both failures on the 14-minute TikTok. Semantic matching missed the exact slide. These results predate this patch.

| Finding | Final application assessment | Verification still required |
| --- | --- | --- |
| SEC-01 | Integrated AI-Agent v2 passed. Mandatory per-container rules, unprivileged init, fail-closed startup, dual-stack denials, guarded restart and both rollback paths exercised. | Live staging approval and retest with Entra and Cloudflare. Compose needs its own verification before any Compose rollout. |
| SEC-02 | Exact caller opt-in, jar snapshots, worker reset and anonymous staging pass offline. | Verify actual mounts and two identities. |
| SEC-03 | Global and frame limits combine, smaller formats are selected, completed bytes checked and failed work cleaned up. | Desktop peaks accepted with no OOM kills. Real fragment overhead and forced OOM remain untested. |
| SEC-04 | Private scope, session fingerprint, fresh access probe and TTL remain enforced. Added optional speaker count to compatible payloads. | Private scope and reuse passed in the lab. Verify TTL expiry separately. |
| SEC-05 | Deferred. Hourly admission still counts hits. HTTP attempt flags cannot establish charges or reserve spend. | Limit provider exposure pending atomic controls. |
| SEC-06 | Normal pins, approval override, downgrade guard and candidate checks remain. Build identity is separate from dependency provenance. | Audit resolved manifests, base image and OS packages. |
| SEC-07 | Sanitised error categories and allowlisted diagnostics pass marker tests. | Inspect host, proxy and rotated logs. |
| SEC-08 | Untrusted-data instructions, text rendering and link checks retained. | Review actual MCP clients and malicious content handling. |
| SEC-09 | Admission, fairness, rejection, cancellation and background capacity tests pass. Health now distinguishes active and waiting work. | Desktop saturation, overflow rejection and disconnect recovery passed. |
| SEC-10 | Read expiry and bounded idle cleanup pass without changing usage records. | Check persistence and idle cleanup on a disposable copy. |
| REV-01 | Mocked image identity, health and extractor failures restore the original. Dated independent recovery tags have a manual retention policy. | All four disposable Desktop cases passed, including exact restoration on both faults. |
| REV-02 | Preflight precedes stop. Absolute file path and safe effective settings are visible. | Disposable preflight rejection passed. Check actual paths on any future approved cutover. |
| REV-03 | Target-specific cookies and anonymous Deploy smoke pass harness tests. | Check staging without its jar. |
| REV-04 | RS_ checks retained. Invalid environment, smoke and nonpositive or nonfinite frame settings rejected. | Rehearse rejected configuration without downtime. |
| REV-05 | Kept 50 MiB default. Two 256 MiB fallbacks alone require up to 512 MiB for final files. | Desktop workload passed. PID peak unavailable. Retain current limits. |
| REV-06 | Update promotion and rollback tests remain green. Deploy smoke defaults on and never promotes a refresh. | Compare versions after a real rebuild. |
| REV-07 | Timeouts distinguished from storage and format failures. Deadlines remain cooperative. | Deadline and disconnect recovery passed. Hard subprocess termination remains unproven. |

Final local verification increased the suite from 155 to 165 passing tests. All 165 also passed in a disposable build context with Python audit hooks rejecting socket connections, DNS lookups and datagram sends. This exercises offline behaviour without proving container egress enforcement. The separate MCP contract run passed with all 14 schemas and prior fixture fields preserved. Windows PowerShell 5.1 passed the disposable launcher harness with mocked Docker and curl. No new live deployment or provider testing was performed.

See the [integrated acceptance record](release-1-integrated-lab.md#v2-acceptance). Production approval remains pending. See the [Release 2 backlog](release-2-backlog.md).

## SEC-01 network segmentation follow-up

The operator confirmed both Windows application containers shared the tunnel's bridge with unrelated services. The previous application and tunnel launchers hard-coded that bridge. Windows Run, Deploy and Update now share validated per-target network selection. Migration and shared rollback require an explicit target. Migration keeps the running image and named volume and verifies the Docker DNS health route from the tunnel namespace. The connector stays on its shared bridge. Separately invoked connector replacement snapshots memberships and checks registration. The independent Compose project retains its default network.

Offline tests cover staged migration, repeat operation, invalid names and targets, peer rejection, tunnel and origin failures, recovery, connector recreation and persistence across ordinary launches. The operator subsequently verified the staging migration. Production migration remains unapproved.

### Staging network acceptance

| Live check | Operator evidence |
| --- | --- |
| Segmentation | Staging isolation and gateway priorities verified. Production and unrelated containers unchanged. |
| Ingress and access | External health returned OK. Authenticated MCP worked. Unauthenticated MCP returned HTTP 401 with a Bearer challenge. |
| Application connectivity | Cached and fresh transcription worked, including Deepgram Nova-3. Outbound internet connectivity confirmed. |

### Staging persistence accepted on 05bada55ccbf424eb263afb6ba732df09c9f8d63

The operator completed steps A through D. Repeat migration was idempotent. Normal staging deployment passed 168 tests and extractor smoke. Network isolation, gateway priorities, the persistent volume, OAuth session continuity, authenticated MCP health, local health and external health passed. Production, tunnel and unrelated container identities stayed unchanged. Production migration and merge remain unapproved.

The earlier successful cached and fresh calls predate this deployment. A retained volume alone does not prove a transcript survived. The [read-only probe](release-1-verification.md) subsequently provided retention evidence, recorded below. No paid request is required.

### Concurrent workload evidence

The local Linux exercise used a temporary filesystem, synthetic byte loads and a separate two-second FFmpeg fixture. It used the real admission, progress guard, JPEG, clip and cleanup functions. Each of seven runs held ten waiters, rejected one overflow call, cancelled one waiter, drained the remainder and admitted a recovery call. No test job files or reservations remained. The one-worker runs used capacity one. The two-worker runs used capacity two.

| Synthetic source per worker | One worker, allocated MiB | Two workers, allocated MiB |
| --- | ---: | ---: |
| 64 MiB | 64.14 | 128.16 |
| 256 MiB | 256.14 | 512.16 |
| 512 MiB | 512.14 | 1024.16 |
| 512 MiB plus 200 MiB output padding | Unmeasured | 1424.16 |

The largest observed footprint would leave about 624 MiB on an otherwise empty 2 GiB scratch mount. This measures allocated test files at overlap. It excludes realistic download fragments, provider uploads, the live server and production contention. Local cgroup peak counters were unavailable. A separate injected ENOSPC regression passed. Actual constrained tmpfs exhaustion, Docker Desktop cgroup headroom, disconnects and live worker deadlines remain outstanding. Keep the current limits pending those checks.

After adding operator probes, 172 local Python tests passed in normal and socket-restricted runs, including four new probe regressions. MCP contracts passed separately. These results are independent of the 168 tests on the deployed revision.

SEC-01 remains partial. Successful public outbound connections do not establish denial of private destinations. Verify [outbound enforcement](release-1-egress.md) on disposable infrastructure before expanding access.

## Historical checkpoint — 18 December 2026

Resume on `release/1-security-hardening` at published and deployed staging revision `05bada55ccbf424eb263afb6ba732df09c9f8d63`. Staging deployment persistence passed. Cached transcript retention was pending at that checkpoint. See the [next-session handover](release-1-verification.md#next-session-handover) before running any commands. Earlier pending assessments below describe their respective revisions.

The local verification work is uncommitted. Preserve this file, `docs/release-1-verification.md`, `tests/retention_probe.py`, `tests/release_workload.py` and `tests/test_release_evidence.py`. The pre-existing untracked `docs/ReelSense-Agent-Plan.md` stays separate. No runtime or launcher change is pending from this verification stage.

## Staging MCP follow-up — 19 December 2026

Authenticated staging health confirmed 05bada5, private caching, concurrency two and zero active and waiting jobs. Two full requests for the 19-second public smoke fixture hit the cache with identical four segments and no provider attempts. Processing took 2,427 and 2,663 ms. One 0–10 second section bypassed cache, reported a transcription provider attempt and returned three segments for 10.1 seconds of audio in 14,758 ms processing time. Billing was not measured. The requests were submitted concurrently but the health sample missed active work, so simultaneous server execution remains unverified. The first cache hit established prior availability. Subsequent operator evidence follows.


### Full-video retention and idle baseline accepted — 19 December 2026

The operator confirmed a historical TTL of 604800 seconds. Both unexpired segment sets (2 of 2) had inferred write times before deployment. The inference uses expiry minus the historical TTL and assumes a consistent clock. Authenticated post-deployment testing of the public YouTube fixture jNQXAC9IVRw returned cache_hit=true and transcription_provider_called=false. Together these establish retention and reuse at the service level. Aggregate counts cannot tie an individual database row to that video or establish billing.

| Staging idle measurement | Operator result |
| --- | --- |
| Memory | 149 MiB of 6 GiB |
| CPU | 0.29% with a four-core limit |
| Tasks | 6 of 256 |
| Scratch | 0 of 2 GiB |
| OOMKilled / RestartCount | false / 0 |

### Partial transcription cost assessment

The operator's two identical 60–80 s requests for UF8uR6Z6KLc each reported a cache miss and Deepgram attempt. This matches the policy introduced in 4902857. See pipeline.transcribe_cached, media.resolve_section, transcript_cache.key and CachedTranscriptReuse.test_section_is_not_cached. A new local regression repeats the same range and a chapter with identical bounds. All four calls performed download and transcription with no cache read or write under the private policy, retaining the video-relative timestamps. The earlier test covered a partial call followed by a whole-video call.

The existing cache key has no section bounds. Removing the bypass alone risks serving a clip as a whole transcript or the wrong section. A full cache entry also cannot safely be sliced as an equivalent result without handling sentence boundaries, speaker labels and language detection. Even explicitly specifying start=0 creates a section. Chapters resolve to sections before cache selection.

Two requested 20 s clips represent 40 s of requested processing. Exact reuse could avoid one download, conversion and provider operation (20 requested seconds, 50% for this pair). Request attempts and nominal durations cannot establish billed units or a monetary saving. Each accepted request still consumes a slot. Repeated calls add queue occupancy and network time. The observed 10 s partial and cached full-video timings above are different workloads and cannot quantify the repeat's latency penalty.

Recommendation pending review: keep the current policy for this release. If approved separately, use a distinct bounded, expiring exact-section cache keyed by stable resolved time bounds plus existing caller/session, video, model and language scope. Probe access first, rebuild the requested chapter metadata and apply timestamp offsets only once. Exclude unstable live windows and unknown bounds. Limit fragment proliferation and test concurrent duplicate requests, isolation, expiry, revocation and disabled caching. No runtime, billing or quota policy changed.

### Isolated resource verification — 19 December 2026

[Reproducible procedure](release-1-verification.md#isolated-linux-results). Local network-isolated Linux cgroup tests passed for two active jobs, ten waiting, overflow, queued cancellation, scratch cleanup and recovery. Ten consecutive maximum-padding runs in one cgroup peaked at 1470.71 MiB and 139 tasks. A 96 MiB private tmpfs produced real ENOSPC, returned to zero usage and handled another two-worker exercise. All measured groups recorded zero OOM events, OOM kills and task-limit hits. A separate two-thread cancellation regression held slots through worker cleanup. Both normal and isolated network namespace runs passed 174 tests locally. No new paid tests were needed.

Current evidence supports retaining the existing limits for staging. Full Docker Desktop server load with real fragments, upload buffering, MCP disconnects, process deadlines and recovery remains outstanding on isolated infrastructure. Production, connector, rollback rehearsal and SEC-01 enforcement remain separate gates.

### Desktop application workload and rollback — prepared 19 December 2026

Partial transcription caching has been deferred to the [Release 2 backlog](release-2-backlog.md). No cache or quota behaviour changed.

The isolated local Linux run used the application HTTP server, MCP tools, admission and workers, synthetic identity and media inputs, real FFmpeg, a loopback provider stub and private SQLite. It observed two active and ten waiting requests, rejection of overflow, 12 completions, per-user cache isolation, a forced deadline, client disconnect and recovery, and retention after process restart. Synthetic HTTP 503 and smoke failure injection worked. Overlapping scratch allocations reached 1,424 MiB. The local cgroup peaked at 1,670,774,784 bytes and 154 tasks with zero OOM events or task-limit hits. The normal and network-isolated Python suites passed 176 tests each. The Windows PowerShell 5.1 harness with mocked Docker passed both scripts, including a low-memory refusal.

**Accepted on AI-Agent.** Both [diagnostics-v3 exercises](release-1-verification.md#diagnostics-v3-acceptance-on-ai-agent) passed under cgroup v1 with exit 0 and cleanup. Retain concurrency two. This supersedes the earlier workload and rollback action items. SEC-01 remains partial. The [outbound assessment](release-1-egress.md) and [isolated capability pilot](release-1-egress-pilot.md) are complete.

### SEC-01 integration development — 24 December 2026

Operator-reported AI-Agent Docker Desktop 29.10.2 cgroup v1 pilot accepted alongside local Desktop 29.6.1 cgroup v2. See [pilot evidence](release-1-egress-pilot.md). Integration development only is approved.

190/190 Python regressions passed normally and 190/190 in a network namespace. The separate MCP contract test passed. The real integrated rules denied 19 controlled TCP cases in an isolated Linux namespace and the UDP startup canary was denied. Windows PowerShell 5.1 launcher and image lifecycle mocks passed. Local Docker Desktop was unavailable for the integrated image and was left stopped. No new cgroup-specific code. [Disposable image checks and staging procedure](release-1-egress-staging.md) await review. No new deployment or live protection is claimed.


### Integrated acceptance — 27 December 2026

[AI-Agent v2](release-1-integrated-lab.md#v2-acceptance) passed under operator supervision. Run `rs-integrated-f80ba4d42b2642c89de99128a3113323` used source SHA-256 `f7fccbbc89a87e7da58172fc4497701a6357cbad1f83c26ff6d907b8e26e4308`. The result supersedes the open disposable checks above. No route exceptions or resource changes are indicated. [Staging cutover](release-1-egress-staging.md) requires separate approval, including explicit acceptance of legacy recovery. Production remains outside this change.
