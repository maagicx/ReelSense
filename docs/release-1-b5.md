# Gate B5 — shared platform sessions (SEC-02A)

The session policy below shipped in 1.6.0. The final qualification section is historical evidence, not an active rollout instruction.

## One export and one switch

Keep mandatory enterprise application assignment enabled. In shared mode, every authorised ReelSense caller with verified resource identity, including assigned guests, may use the dedicated accounts when sharing is enabled. Review assignments before enabling sharing and after membership changes. The application does not enforce a three-person cap or maintain another membership list. No individual object IDs need to be configured.

For a separately approved window, use the actual checkout's private environment file. Keep AUTH_PROVIDER=entra and the existing tenant GUID, client, secret, signing key and OAuth configuration. The relevant settings are:

```dotenv
COOKIE_SHARED=1
COOKIE_OWNER_ID=
CACHE_POLICY=private
```

The default is COOKIE_SHARED=0. A blank owner then means anonymous extraction. An exact COOKIE_OWNER_ID retains single-owner mode. Sharing and an owner together, invalid switch values, a non-Entra provider or a non-private cache in shared mode are refused. Missing session files leave extraction anonymous. An eligibility flag in health does not prove successful login, cookie use or even that a particular platform has a session.

Use one Netscape export containing only the intended dedicated accounts. Production reads cookies.txt and staging reads only cookies.auth.txt. Compose uses cookies/cookies.txt. Never copy the production export to staging. Exclude all exports from Git, build contexts, support messages and logs. Rotate by draining jobs, replacing the protected file and recreating the intended container. Revoke compromised sessions at the platform. Restarting an existing bind mount may not pick up an atomically replaced file.

## Extraction boundaries

| Platform | Cookie domain roots | Shared behaviour |
|---|---|---|
| YouTube | youtube.com | Anonymous first. youtu.be is a link alias only. Public video checks below |
| Instagram | instagram.com | Anonymous first, matching session on failure |
| BBC | bbc.co.uk and bbc.com | Anonymous first, matching session on failure |
| ITV | itv.com | Anonymous first, matching session on failure |
| TikTok | tiktok.com | Matching session first when present, retaining existing refused-link retries |

Only HTTPS platform targets and their genuine subdomains qualify. Host, domain and path scoping remain with the cookie jar. Unsupported domains and unrelated records are excluded. The YouTube filter also limits retained session names. Single-owner extraction retains the earlier cookie-first behaviour on supported non-YouTube sites. Smoke tests always use anonymous public extraction, including weekly Update.

The shared YouTube path accepts canonical single videos. Search, lists and comments stay anonymous. Before sharing a YouTube session it requires anonymous evidence of public availability, matching video identity, zero age limit, non-live status and eligible direct formats. It repeats these checks before processing the authenticated result. Only matching direct formats qualify. Renewed URLs are used on matching native HTTP requests. Metadata, FFmpeg and range processing retain anonymous URLs. Bot blocks, ambiguous responses or unsupported formats can cause safe refusals. Extractor metadata is not independent proof of visibility and can change. The legacy single owner does not use this two-pass gate.

Other platforms do not have this public-only check. Users may receive content available to the dedicated account. Do not use personal accounts, expose private libraries, or delegate privileges you cannot share. Review platform terms and content permissions. The server does not bypass DRM or guarantee that any specific service, login challenge or media format will work.

## Storage and isolation

The Docker entrypoint passes the read-only export to a capability-free process as UID 10001. Only filtered records are written into one mode 0600 file under the existing UID 10001 mode 0700 /scratch tmpfs. Unsupported-only exports leave the service anonymous. A malformed supported record or an unsuitable mount can prevent startup. Custom launchers must provide the same private tmpfs. There is no writable-layer copy or separate per-platform credential file.

Each extraction attempt gets its own writable in-memory text stream containing only records for the requested platform. Modifications are discarded when the stream closes, including on interruption. The pinned yt-dlp integration suppresses cookie export to format metadata and FFmpeg arguments while preserving native HTTP cookie handling. On extractor upgrades rerun tests/test_cookie_transport.py with loopback available. Its synthetic HTTPS proxy checks same-host and cross-host redirects through Urllib, Requests and CurlCFFI. A probe replaces FFmpeg to inspect the child arguments and environment. These checks do not cover every third-party extractor or live platform. External downloads that need direct cookie forwarding may fail. Host administrators and a compromised application process can still read the mount. Protect the host, backups and Docker access. Host swapping is possible. Avoid verbose network traces.

Entra assignments govern access, while job ownership and private cache keys continue to use individual identities. FastMCP provider claims and nested identity snapshots remain distinct. Shared credentials require an authenticated Entra token with a valid object GUID and the configured resource tenant GUID together in the provider claims. When a nested snapshot exists it must supply both values. Any outer tenant or object evidence must independently supply the same pair, and any outer subject must agree with the snapshot. The resolved caller must match that resource object exactly. Missing, foreign or conflicting evidence never grants a session. A usable fallback identity gets anonymous extraction with a separate private job and cache scope. Requests without a usable identity are rejected. Assignment is enforced by Entra. Changing the export or policy can cause cold misses and additional provider usage. No cache migration is required.

## Targeted requalification after approval

> Historical B5 test sequence. The one-time exception and candidate-specific checks are not standing approvals.

1. Verify the newly approved B5 revision, clean staging checkout, existing guarded B4 identity, independent recovery image and suitable encrypted staging recovery point. Preserve configuration, signing material, previous export, volume and lock state. Capture neighbouring identities passively. Do not touch production, the scheduler or the shared tunnel.
2. Require the staging override to match the [qualified B4 reference](extractor-review/2026-12-22.qualified.txt) SHA256 `60360496a7ed851bb020ba1fdf74e884d17dbe2868752acc4b1c2d8175104333`. Do not refresh or downgrade. Run the Python suite and tests/release-offline.ps1. Rehearse missing file, invalid settings, failed smoke and guarded rollback only in disposable fixtures.
3. Use dedicated staging sessions only after explicit approval. Pause intake, confirm active, waiting and running jobs all zero. Use the reviewed Deploy procedure with -Auth and DEPLOY_SMOKE=1. No legacy or downgrade exceptions. Verify anonymous smoke, image provenance, 14 qualified dependency payloads, pip check, browser targets, firewall proof, dropped privileges, correct staging network, port and volume, and unchanged neighbours.
4. Confirm all assigned test users including a guest retain OAuth and 14 tools. Verify anonymous MCP returns 401 Bearer and unassigned access remains blocked. Confirm per-user cache reuse, cross-user cache misses and denial of foreign jobs. Use mocked providers for isolation checks. Do not infer a session was used from a cache hit or health flag.
5. Test authorised fixtures for each platform. Verify anonymous-first and fallback paths with synthetic fixtures. Record any unavailable real site or session as unverified. Inspect only scratch metadata and permissions, absence of the old /tmp copy, cleanup, queue recovery, memory, OOM and restart counters. Never print credentials, signed URLs or raw inspections.
6. On failure stop without retry. Check automatic recovery of the exact guarded predecessor, volume, lock and health where rollback applies. The launcher cannot undo edits to host configuration or exports. Reconcile those files under recovery approval before another recreation. A promoted candidate requires separate incident review.
