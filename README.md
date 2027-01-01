# ReelSense

**1.6.0 compatibility note.** Authenticated `health` reports the application version and build identity. Check the commit as well as the version when qualifying a build. All 14 tool names and inputs match v1.5.2. Clients upgrading from that tag should parse the JSON text returned by `list_videos` and `search_videos` even when `structuredContent` is absent. Card metadata is optional. This listing change was already on main before Release 1 hardening.

ReelSense is a self-hosted MCP server that lets Claude (or ChatGPT) read, watch and listen to online videos. Paste a link from YouTube, TikTok, Instagram, Facebook, X, Vimeo, a news site or anything else [yt-dlp](https://github.com/yt-dlp/yt-dlp) supports, and you get back a timestamped transcript with speaker labels.

**It makes its own transcripts.** Some video tools rely on the platform's captions, such as YouTube's automatic ones. Those often get names and technical terms wrong, don't say who is speaking, and are missing on most other sites. ReelSense ignores them: it downloads the audio and transcribes it with [Deepgram](https://deepgram.com), so you get:
- speaker labels (S1, S2, …) when more than one speaker is detected
- punctuated sentences with timestamps that match the video, even when you transcribe only a part or a chapter
- the same transcription pipeline on TikTok, Instagram, X or a news site as on YouTube, including videos that have no captions at all

It still uses what the platforms do provide, such as chapters, most-replayed moments, comments and channel details, and adds its own on top. It can also:
- look up video and channel details (subscribers or followers, how many videos), list a channel's videos (newest, most viewed or most liked, as a table with thumbnails) and search YouTube
- read YouTube comments
- take still frames Claude can look at (slides, on-screen text)
- identify the music in a video and find tracks on Spotify or Apple Music
- tell Claude what it did on each job, step by step with timings, so Claude can explain a failure or a slow call

ReelSense supplies cards for compatible MCP Apps clients. Presentation depends on the client. Structured results remain useful without card rendering.

> **Before you run it:** downloading from a platform may break its terms, and the videos belong to their creators. Read [Responsible use](#responsible-use): you are responsible for what your server fetches.

```
Claude / ChatGPT ──HTTPS + sign-in──▶ your tunnel or reverse proxy ──▶ container :8010
                     yt-dlp → ffmpeg → Deepgram → transcript
```

## Tools

| Tool | What it does |
|---|---|
| `transcribe_video` | Transcript of a video, or of one part or chapter of it. Long jobs return a `job_id`. |
| `get_transcript` | Gets the result of a long job by `job_id`. |
| `video_info` | Video details only; nothing is downloaded. |
| `channel_info` | Channel or profile details from a channel or video link, with how many videos it has posted (YouTube, TikTok) and TikTok's followers and total likes. |
| `list_videos` | A channel's, playlist's or profile's videos, newest, most viewed or most liked: a table with thumbnails, keywords, likes and views. YouTube's listing has no likes, so ranked YouTube lists read each video's likes, and "most liked" ranks the 30 most viewed (`LIKES_LOOKUP_TOP`). |
| `search_videos` | YouTube keyword search, optionally limited to recent uploads. |
| `get_comments` | Top comments on a YouTube video. |
| `get_frames` | Still images at chosen times, or the slides of a TikTok photo slideshow. |
| `find_on_screen` | What is on screen when a topic is mentioned: the matching transcript lines, each with a frame from that moment, in one call. Matches by keyword, or also by meaning with a `VOYAGE_API_KEY`. |
| `identify_music` | Names the songs in a video by audio fingerprint (AudD). |
| `find_on_spotify` / `find_on_apple_music` | Finds a track by name. |
| `help` | A user guide: what to ask, limits, and usage this hour. |
| `health` | Versions, settings and who you're signed in as. |

`transcribe_video`, `get_transcript`, `find_on_screen` and `identify_music` also return `steps`: what the server did for that job, with timings, e.g. `"downloaded audio: 0.3 MB (1.2s)"` or `"AudD lookup at 0:04: no match (0.6s)"`. Steps cover only the caller's job. The server discards raw yt-dlp error details. While a job runs, the server's progress messages name the current stage ("downloading the audio… 12s"), for clients that show MCP log messages.

## Screenshots

In claude.ai, each prompt was asked in a new chat:

<table>
<tr>
<td width="50%"><b>Transcript and video card</b><br><i>"Who made this video and what do they say?"</i><br><img src=".github/images/claude-video-card.png" alt="Video card and transcript summary in claude.ai"></td>
<td width="50%"><b>A TikTok, with frames</b><br><i>"Summarise this TikTok"</i><br><img src=".github/images/claude-tiktok-frames.png" alt="TikTok video card and frame gallery in claude.ai"></td>
</tr>
<tr>
<td><b>Frames from a talk with slides</b><br><i>"Show me what's on screen at 0:40, 3:20 and 5:45"</i><br><img src=".github/images/claude-frames-slides.png" alt="Frame gallery of slides in claude.ai"></td>
<td><b>Frames on request</b><br><i>"Show me the elephants in this video"</i><br><img src=".github/images/claude-frames-zoo.png" alt="Frame gallery from Me at the zoo in claude.ai"></td>
</tr>
<tr>
<td><b>Name the song</b><br><i>"What song is playing in this video?"</i><br><img src=".github/images/claude-identify-music.png" alt="Music card with Spotify and Apple Music links in claude.ai"></td>
<td><b>Every song in a mix</b><br><i>"List every song in this mix"</i><br><img src=".github/images/claude-music-full-scan.png" alt="Full-scan music card listing tracks with timestamps in claude.ai"></td>
</tr>
<tr>
<td><b>An Instagram reel</b><br><i>"What does this post say?"</i><br><img src=".github/images/claude-instagram.png" alt="Instagram reel card and summary in claude.ai"></td>
<td><b>A Spotify link by name</b><br><i>"Give me a Spotify link for Bohemian Rhapsody by Queen"</i><br><img src=".github/images/claude-find-on-spotify.png" alt="Spotify search card in claude.ai"></td>
</tr>
<tr>
<td><b>A channel's most popular videos</b><br><i>"What are the 5 most popular videos on NASA's YouTube channel?"</i><br><img src=".github/images/claude-list-videos.png" alt="List of NASA's most viewed videos in claude.ai"></td>
<td><b>Recent uploads on a topic</b><br><i>"Find YouTube videos uploaded this month about the Artemis programme"</i><br><img src=".github/images/claude-search-videos.png" alt="Table of recent Artemis videos in claude.ai"></td>
</tr>
</table>

<details>
<summary><b>The same cards in OpenAI's Codex app, and Claude Code in a terminal</b></summary>

<table>
<tr>
<td width="50%"><b>Video card</b> (Codex)<br><img src=".github/images/codex-video-card.png" alt="Video card in the Codex app"></td>
<td width="50%"><b>Music card</b> (Codex)<br><img src=".github/images/codex-identify-music.png" alt="Music card in the Codex app"></td>
</tr>
<tr>
<td><b>Frames from slides</b> (Codex)<br><img src=".github/images/codex-frames-slides.png" alt="Frame gallery of slides in the Codex app"></td>
<td><b>Frames on request</b> (Codex)<br><img src=".github/images/codex-frames-zoo.png" alt="A frame from Me at the zoo in the Codex app"></td>
</tr>
<tr>
<td><b><code>find_on_screen</code> with no match</b> (Codex): evenly spaced frames instead<br><img src=".github/images/codex-find-on-screen-fallback.png" alt="find_on_screen fallback frames in the Codex app"></td>
<td><b>Claude Code</b><br><i>"Transcribe … and list the key points"</i><br><img src=".github/images/claude-code-transcript.png" alt="Transcript and key points in Claude Code"></td>
</tr>
</table>
</details>

## What you need

- **A computer that stays on**, with [Docker](https://docs.docker.com/get-docker/) (Docker Desktop on Windows or Mac). A home or office connection works best: video platforms often block data-centre IP addresses.
- **A [Deepgram](https://console.deepgram.com) API key** for transcription. New accounts get free credit.
- **A Google account** for sign-in. GitHub, any OpenID Connect provider or Microsoft Entra ID work too.
- **A public https address**: your own domain on Cloudflare, or a free Tailscale address if you have no domain (step 2).
- Optional: an [AudD](https://dashboard.audd.io) token (music identification), a [Spotify app](https://developer.spotify.com/dashboard) (Spotify links) and a [Voyage AI](https://dashboard.voyageai.com) key (`find_on_screen` matching by meaning; the first 200M tokens are free).

## Deploy

These instructions describe a new, standalone installation. If an existing host uses a shared connector, custom scheduler or guarded deployment overlay, consult its operator runbook first. Do not mix Compose and Windows launcher volumes or start a second connector for an existing tunnel.

Do the steps in this order. The public address comes first because the sign-in app needs it.

### 1. Get the code

```
git clone https://github.com/<you>/<repo>.git reelsense
cd reelsense
cp .env.example .env          (Windows: copy .env.example .env)
```

Open `.env` in an editor; the next steps fill it in. Every setting is explained in the file.

### 2. Choose a public address

Claude connects to your server from the internet, so it needs an https address. Pick one of the three options below and write the address down: it's called `<your-host>` from here on, e.g. `mcp.example.com`.

<details open>
<summary><b>A. Your own domain, through Cloudflare Tunnel</b> (recommended, free)</summary>

There's no router setup, your home IP stays hidden, and HTTPS is automatic. Cloudflare's free plan and the free Zero Trust plan (up to 50 users) are enough. If you have no domain, Cloudflare Registrar sells them at cost (about $10 a year for a `.com`).

1. In the [Cloudflare dashboard](https://dash.cloudflare.com), **add your domain** on the Free plan, then change the nameservers at your registrar to the two Cloudflare shows. Wait until the domain shows as *Active*.
2. Open **Zero Trust → Networks → Tunnels → Create a tunnel**, choose **Cloudflared** and name it `reelsense`.
3. On the install page, choose **Docker** and copy the long token after `--token`. Put it in `.env` as `CLOUDFLARE_TUNNEL_TOKEN=`. You don't need to run the command shown: Docker Compose starts the connector in step 5.
4. Add a **public hostname** (newer dashboards call it *Published application route*): subdomain `mcp`, your domain, service type **HTTP**, URL **`reelsense:8010`**. With the Windows launcher `release.ps1`, use **`reelsense-server:8010`** instead.
5. In `.env`, set `PUBLIC_URL=https://mcp.example.com` and `ALLOWED_HOSTS=mcp.example.com`, using your hostname.

Optional: in the Cloudflare dashboard, add a rate-limit rule for the hostname (Security → WAF), e.g. 60 requests a minute per IP.
</details>

<details>
<summary><b>B. No domain: Tailscale Funnel</b> (free, permanent address)</summary>

1. Install [Tailscale](https://tailscale.com/download) on the machine and sign in. The free Personal plan is enough.
2. Optional: in the [admin console](https://login.tailscale.com/admin/machines), rename the machine to `reelsense`. The name becomes part of the address.
3. In the admin console under **DNS**, turn on **MagicDNS** and **HTTPS Certificates**.
4. Run `tailscale funnel --bg 8010`. The first time, it prints a link to allow Funnel: open it, approve, and run the command again. It then prints your address, e.g. `https://reelsense.tail1234.ts.net`. The setting survives restarts.
5. In `.env`, set `PUBLIC_URL=https://reelsense.tail1234.ts.net` and `ALLOWED_HOSTS=reelsense.tail1234.ts.net`.

Leave `CLOUDFLARE_TUNNEL_TOKEN` empty, and start without the tunnel profile in step 5.
</details>

<details>
<summary><b>C. Just testing: Cloudflare Quick Tunnel</b> (free, no account, address changes)</summary>

Install [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) and run `cloudflared tunnel --url http://localhost:8010`. It prints a random `https://….trycloudflare.com` address, valid until you stop it. Use it as above.

This is for a first try only. Every restart gives a new address, so you'd have to update `.env`, the sign-in app and the connector each time. Quick Tunnels also don't support streamed responses, so long transcriptions can fail. Move to A or B to keep the server.
</details>

### 3. Set up sign-in

Users sign in through `AUTH_PROVIDER` (Google by default). Google and GitHub require `ALLOWED_USERS`. OIDC and Entra can enforce membership upstream. For Entra, require enterprise application assignment and review guest access. Local user and group restrictions apply in addition to the provider when configured. Recreate the container after changing its environment.

Whichever provider you use, the redirect (callback) URL is `https://<your-host>/auth/callback`. Put the app's client ID and secret in `.env` as `AUTH_CLIENT_ID` and `AUTH_CLIENT_SECRET`. Entra also accepts the legacy `ENTRA_CLIENT_ID` and `ENTRA_CLIENT_SECRET` as fallbacks. Avoid conflicting values.

<details open>
<summary><b>Google</b> (default, <code>AUTH_PROVIDER=google</code>)</summary>

In the [Google Cloud console](https://console.cloud.google.com), create or pick a project, then open **Google Auth Platform**:
1. **Branding:** an app name and support email. **Audience:** *External*.
2. **Clients → Create client:** type *Web application*, with the redirect URL above under *Authorized redirect URIs*.
3. **Audience → Publish app.** While the app is in *Testing*, only listed test users can sign in and sign-ins expire after 7 days. The app only asks for basic profile and email, so publishing needs no review by Google.

`ALLOWED_USERS` is required: without it, anyone with a Google account could sign in.
</details>

<details>
<summary><b>GitHub</b> (<code>AUTH_PROVIDER=github</code>)</summary>

GitHub → **Settings → Developer settings → OAuth Apps → New OAuth App.** Set the homepage URL to `https://<your-host>` and the callback URL to the one above. Then **Generate a new client secret**. List GitHub usernames in `ALLOWED_USERS`; it's required for GitHub.
</details>

<details>
<summary><b>Any OpenID Connect provider</b> (<code>AUTH_PROVIDER=oidc</code>): Keycloak, Authentik, Zitadel, Pocket ID, Auth0...</summary>

Choose this if you want an admin console for users: invite, disable, groups, and login with passwords, passkeys or linked Google and Microsoft accounts.
1. Create a confidential (client-secret) OAuth/OIDC client with the redirect URL above and the scopes `openid email profile`.
2. Set `OIDC_CONFIG_URL` to the provider's discovery URL, e.g. `https://sso.example.com/realms/main/.well-known/openid-configuration` on Keycloak.
3. Control who may sign in from the provider itself (users, groups, app assignment). `ALLOWED_USERS` is optional here, as a second check.
</details>

<details>
<summary><b>Microsoft Entra ID</b> (<code>AUTH_PROVIDER=entra</code>)</summary>

In https://entra.microsoft.com, as an admin:
1. **App registrations → New registration.** Choose *Accounts in this organizational directory only*, with redirect URI platform **Web** and the URL above.
2. **Expose an API.** Set the Application ID URI to `api://<client id>`, and add a scope `access_as_user` with consent *Admins and users*.
3. **Manifest.** Set `"requestedAccessTokenVersion": 2` (older manifests: `"accessTokenAcceptedVersion": 2`). Without it, every token is rejected.
4. **API permissions.** Add **APIs my organization uses → your app → access_as_user**, then **Grant admin consent**.
5. **Certificates & secrets.** Create a new client secret and copy its **Value**.
6. **Enterprise apps → your app → Properties.** Set *Assignment required* to Yes, then add users under **Users and groups** (invite outsiders as guests first).

Set `ENTRA_TENANT_ID` to the Directory (tenant) ID. `ALLOWED_USERS` and `ENTRA_ALLOWED_GROUP_ID` are optional extra checks.
</details>

### 4. Finish `.env`

Set the rest of the required values:
- `DEEPGRAM_API_KEY`: in the Deepgram console, open **API Keys → Create a New API Key**.
- `ALLOWED_USERS`: your own email, plus anyone else who should get in.
- `MCP_JWT_SIGNING_KEY`: 32+ random characters, e.g. from `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep it: changing it signs everyone out.
- `SERVER_OWNER`: your name, shown on the sign-in page (optional).

If a required value is missing, the server refuses to start and its log names the value.

Optional platform sessions use one Netscape export for YouTube, Instagram, BBC, ITV and TikTok. Use dedicated non-personal accounts. Production reads `cookies.txt` beside `release.ps1`. Staging reads only `cookies.auth.txt`. Compose reads `cookies/cookies.txt`. A missing file leaves extraction anonymous. Recreate the container after a policy change or rotation.

| Mode | COOKIE_SHARED | COOKIE_OWNER_ID |
|---|---|---|
| Anonymous (default) | 0 | empty |
| Single owner | 0 | exact provider and subject, e.g. `google:123456789` |
| All authorised Entra users | 1 | empty |

Shared mode requires a tenant GUID and `CACHE_POLICY=private`. Confirm mandatory enterprise application assignments first. Every authorised user including assigned guests can exercise the dedicated sessions. Entra controls membership. No second user list is required. Transcript caches and job results stay private to each caller.

Only the matching platform's cookies enter each extractor. YouTube starts anonymously and shared video fallback requires public evidence. Shared Instagram, BBC and ITV requests try anonymously first. TikTok retains session-first extraction when available. Scheduled and deployment smoke checks stay anonymous.

**Upgrade notice.** Existing mounts default to anonymous until you select a policy. Enabling sharing changes authenticated cache keys. Existing records remain on disk until expiry. Expect cold misses and possible new provider charges. Back up state and drain requests before updating a running installation.

### 5. Start

```
docker compose --profile tunnel up -d --build     # option A (Cloudflare Tunnel)
docker compose up -d --build                      # options B and C
```

The first build takes a few minutes. Then check:
- Check `docker compose logs --tail 50 reelsense` privately for successful startup and the expected provider. The startup allowlist flag describes local rules. It cannot establish whether Entra assignment is required.
- `https://<your-host>/healthz` should return `ok`. If it fails, check local health first, then the proxy or tunnel. Confirm sign-in and the protected MCP endpoint separately.

Compose stores sign-in state and caches under the logical volume `reelsense-data`. Its Docker name normally includes the project prefix. Preserve the actual volume, signing material and provider configuration together.

On Windows you can also use the launcher `release.ps1` instead of Compose. Use a local Windows checkout with PowerShell 5.1, curl.exe and Docker Desktop in Linux container mode, and run it from the checkout:

```powershell
powershell.exe -NoProfile -File .\release.ps1 -Mode Deploy   # build this checkout and start or replace the service
powershell.exe -NoProfile -File .\release.ps1 -Mode Run      # recreate the container from the existing image
powershell.exe -NoProfile -File .\release.ps1 -Mode Update   # rebuild with the newest yt-dlp
powershell.exe -NoProfile -File .\release.ps1 -Mode Tunnel   # Cloudflare Tunnel in its own container
```

Deploy builds the revision that is checked out, so pull or select the revision first. Tunnel is option A above and reads `CLOUDFLARE_TUNNEL_TOKEN` from `.env`. The launcher's container is called `reelsense-server`, and its data lives in the volume `transcribe-mcp-data` (named before the rename; keep it).

Windows installations can migrate staging first to `reelsense-staging` and later move production to `reelsense-prod`. The existing tunnel keeps `reelsense` and its other memberships. Keep both Cloudflare service URLs unchanged. Migration uses the running application image and requires no tunnel restart. Existing shared installations keep their bridge during normal upgrades unless an explicit network selection needs migration. Fresh applications default to dedicated bridges. Use `-Mode Tunnel` only for a separately authorised connector replacement. Keep the standalone Compose project separate.

The launcher validates the environment and resource limits, checks the candidate offline and creates its container before stopping the old one. It captures the actual image ID, keeps a unique recovery tag and restarts the original container on failed cutover. Deploy checks a public YouTube fixture after health by default. Set `DEPLOY_SMOKE=0` to skip that check if anonymous extraction is unavailable. Update always checks extraction. A failed check triggers rollback. The first installation has no previous service to restore. For staging add `-Auth`, which uses `.env.auth` on port 8011. Keep staging credentials and volume separate. Do not run competing deployments.

The launcher refuses a service that a site-managed updater has marked as its own. Use that updater's procedure there.

Use `DEPLOYMENT_ENV=production` in .env and `DEPLOYMENT_ENV=staging` in .env.auth. Windows infers these values when omitted and rejects mismatches. Edit the file beside the launcher. For configuration-only staging changes, run `-Mode Run -Auth` there to recreate the staging container using its existing tagged image and volume. Check the absolute path, checkout and image commits in the output.

### 6. Connect

- **claude.ai:** Settings → Connectors → **Add custom connector**, URL `https://<your-host>/mcp`. Leave the OAuth fields empty. Click **Connect**, then **Allow**, then sign in.
- **Claude Code:** `claude mcp add --transport http reelsense https://<your-host>/mcp`, then run `/mcp` → reelsense → **Authenticate**.
- **ChatGPT:** add a custom MCP server with URL `https://<your-host>/mcp` and authentication set to OAuth.

Then try: *"Transcribe https://www.youtube.com/watch?v=… and summarise it."* If every tool says "Not authorised", the account you signed in with isn't in `ALLOWED_USERS`.

## Testing

- **Unit tests**, no network or keys: `python -m unittest discover tests`.
- **End-to-end**, against your running server: `pip install -r requirements.txt`, then `python test_mcp.py https://mcp.example.com`. It opens a browser to sign in the first time, then calls every tool on short public videos and prints `OK` or the number of failures. It uses real Deepgram minutes and frame grabs. `--quick` skips transcription, `--measure` prints how much text each tool returns, and `--music` runs the `identify_music` checks (about 60 AudD requests the first time, then cached).

## Keep it running

- **Update ReelSense.** Back up state, drain requests and select an approved revision. Replacing a managed image with a stock build can remove operator extensions. To replace the container without interrupting anyone, ask the server first: `docker exec -u app <container> python -I -S /app/idle_gate.py reserve` answers `idle` and refuses new work for 90 seconds, or answers `defer` while anything is running or queued.
- **Review yt-dlp regularly.** A repeated extraction failure can indicate a platform change or expired session. The Windows `-Mode Update` performs a live production replacement. It does not wait for running work and may change companion packages. Do not schedule it as a substitute for a site-managed updater.
- **Read the log** with `docker compose logs -f reelsense` or `docker logs -f reelsense-server`. Transcription and music log job IDs, caller pseudonyms, platform categories and elapsed time. Check the cookies warnings if extraction needs a fresh session.
- **Extractor versions.** Normal builds prefer local `extractor.approved.lock` over `extractor.lock`. Keep the override and its prior version across branch changes. For the 1.6.0 qualified extractor set see the [reference manifest](https://github.com/maagicx/ReelSense/blob/v1.6.0/docs/extractor-review/2026-12-22.qualified.txt). Later approved installations may have advanced. Do not replace a newer lock with the release reference.
- **Users.** Apply the access policy for your selected provider. For Compose, recreate the service after changing environment settings. Review access to any shared credentials at the same time.
- **Python dependencies** are locked to exact versions in `requirements.txt`, so a rebuild installs what was tested. To update them, edit `requirements.in` if needed, run `./lock.sh`, then rebuild and test. Deno and cloudflared are pinned too: change the tag in the `Dockerfile`, `release.ps1` or `docker-compose.yml`.
- **The host port** (8010) is published to this machine only, for Tailscale Funnel, a local proxy or a health check. The Cloudflare Tunnel doesn't need it. If a reverse proxy on another machine has to reach the server, set `HOST_BIND=0.0.0.0` in `.env` (Compose).

## TikTok

TikTok's video servers refuse some download links at random (HTTP 403), with or without cookies; in November 2026 it was about half of them. Its music servers don't. So ReelSense:

- **Downloads the post's sound file when it is the creator's own** (the sound's artist is the post's channel or handle). That file is the video's audio, fetched in one small request with no pause, usually in about a second. The steps say "used the post's own sound file". It must match the video's length within 2 seconds, or ReelSense downloads the video instead.
- **Downloads the video for anything else.** A licensed song or someone else's sound is often not what the video plays: a 50-second voice-over can carry a 3-minute song as its sound.
- **Photo slideshows: slides and music.** `get_frames` returns a slideshow's slides (all of them, or the numbers in `slides`), read from the post's TikTok page because yt-dlp exposes only the first one. `identify_music` fingerprints the sound attached to it. There is no speech, so transcription refuses slideshows.
- **Short links** (`vm.tiktok.com`, `vt.tiktok.com`, `tiktok.com/t/…`) are resolved to the post first, staying on TikTok.
- **Retries a refused video link with a fresh one**, up to 3 tries in total (`TIKTOK_LINK_ATTEMPTS`), 2 seconds apart. Each retry shows in the steps. Only when all of them are refused is the user told "TikTok refused the download (HTTP 403)".

## Limits and costs

Authenticated `health` reports application version, image commit, UTC build date, deployment environment, process uptime, active and waiting work, concurrency, cache policy and size limits. Windows builds pass the checkout SHA. For Compose set `GIT_SHA` from `git rev-parse HEAD` before building. Use a clean checkout. Missing Git metadata yields null and an unset environment outside the Windows launcher reports unknown. The build timestamp identifies the image layer and can be reused from Docker cache. Public `/healthz` still returns only `ok`.

Transcription and visual search report `cache_hit` for transcript reuse, `transcription_provider_called` and `embedding_provider_called` for HTTP attempts, `matching_method` for actual matching, `processing_duration_ms` for worker time or the visual search through frame retrieval, and `speaker_count` for reliable labels. Null means unknown or inapplicable. Polling returns the original job observations. Legacy `match_method` describes configuration. Individual match scores are ranking values. Provider flags cannot establish billing. Each new transcription or visual search takes an hourly processing slot even on a transcript cache hit. Polling an existing job takes no new slot.

`FRAME_DOWNLOAD_MAX_MB` limits the whole-video fallback when direct frame reads fail. The effective ceiling is the smaller of this setting and `DOWNLOAD_MAX_MB` (512 MiB by default). The default stays at 50 MiB to preserve existing resource budgets. A 256 MiB override can accommodate longer videos when the host has sufficient headroom. Two such downloads can occupy 512 MiB of the 2 GiB scratch volume before fragments, audio, conversion and other workloads. Prefer a smaller known-fit format. Unknown sizes remain subject to transfer and completed-file checks. A missing file alone cannot establish oversize.

Compose and Windows scripts read the resource defaults from [.env.example](.env.example). Two active tool calls and ten waiting calls are allowed by default, with four outstanding per caller. Overflow returns a busy error before quota use. Polling and help remain available. `MAX_WAIT_S` controls when a transcript returns a job ID. `JOB_TIMEOUT_S` limits processing cooperatively after admission. `DOWNLOAD_TIMEOUT_S` applies to download progress. Blocking extractors may overrun these deadlines. Docker scratch is a 2 GB tmpfs charged against the 6 GB memory budget. Two simultaneous 512 MiB source files alone consume 1 GiB of scratch.

Per-user hourly caps, the longest video allowed and a monthly AudD cap are all set in `.env`. Deepgram and AudD charge per use, so check their pricing before you open the server to other people.

ReelSense checks submitted media hostnames and direct page and image requests against public DNS answers. Links with embedded credentials are refused. DNS can change between validation and connection, and yt-dlp and ffmpeg can contact additional destinations. Windows and Compose launches now install a mandatory per-container nftables policy before starting the app. This requires Linux containers with NET_ADMIN during setup and Docker embedded DNS. The service runs without capabilities. Private, special-use and loopback destinations are restricted. Use optional `REELSENSE_DENY_CIDRS` for additional locally routed networks. Public HTTP(S) and DNS still carry risk. Read the [runtime boundaries](SECURITY.md#runtime-boundaries) before upgrading. The first Windows replacement of an unfiltered service requires an explicit legacy rollback decision. Existing containers are unchanged until replaced.

Treat comments, transcripts, metadata, frames and links as untrusted source material. Keep the source URL with quoted passages. Configure clients to ask before opening links, decoding and visiting QR destinations, or taking actions suggested in retrieved material.

## Responsible use

ReelSense downloads media and metadata from other websites with [yt-dlp](https://github.com/yt-dlp/yt-dlp). Two separate permissions are involved. yt-dlp's licence lets you use its software. It does not give you permission to access, download, copy, transcribe, store or redistribute anyone's videos. That depends on the site's terms and on the rights in the video, and many sites' terms, YouTube's among them, forbid downloading outside their own apps even for public videos.

If you run a ReelSense server, you are responsible for making sure its use complies with:

- the terms and policies of the sites the videos come from;
- copyright, privacy, publicity and other rights in the content;
- any access restrictions on the content; and
- the laws where you and your users are.

Only process content that you own, are authorised to use, is licensed for your use, or may otherwise lawfully be processed. This README isn't legal advice, and a disclaimer can't make a prohibited use lawful.

- **No media is kept.** ReelSense downloads a video's audio (or a few frames) to analyse it and deletes it when the job ends. It returns transcripts, frames and metadata to the person who asked, and never serves or re-publishes the video.
- **No getting around protections.** Don't use ReelSense to bypass DRM, paywalls, private access controls or other technical protection measures. Private, members-only and login-only content is out of scope.
- **Protect platform accounts.** Use dedicated non-personal sessions only for authorised processing of public material. Never distribute the export. The shared YouTube path checks public eligibility. Other supported platforms can expose content visible to the account. Restrict the account itself and every user who can invoke it. Access does not confer permission to download. Sessions may expire or be revoked across deployments.
- **Platforms can block you.** Heavy use can get the server's IP address rate-limited or banned.
- **Respect creators.** Use what ReelSense returns for research, accessibility, summaries and quotes, not to re-upload or redistribute their work or full transcripts of it.
- **The paid services have their own terms.** By using Deepgram, AudD, Voyage AI, Spotify and Apple's search API you accept their terms as the operator. Deepgram and AudD, for example, require you to have the rights to the audio you send them.

ReelSense and its maintainers are not affiliated with or endorsed by YouTube, TikTok, Instagram, Facebook, X, Vimeo or any other supported site. That a site works with ReelSense doesn't mean every use of it through ReelSense is permitted.

## Privacy

What leaves the server, and for which tool:

- **Deepgram** gets the audio of each video you transcribe (`transcribe_video`, and `find_on_screen` when the video isn't transcribed yet). ReelSense asks Deepgram not to use it for model training (`DEEPGRAM_MIP_OPT_OUT=1`, the default).
- **AudD** gets short audio clips from the video (`identify_music`).
- **Voyage AI**, only if `VOYAGE_API_KEY` is set, gets the transcript's lines and your `find_on_screen` query.
- **Spotify** and **Apple Music** get the track and artist names to look up.
- The video platforms see the server's requests, not yours, plus cookies for authorised operations.

What the server keeps:

- **Downloaded media and frames** only while a job runs; they are deleted when it ends. Finished job results are kept in memory for an hour (`JOB_RESULT_TTL_S`).
- **Transcripts** for 7 days (`TRANSCRIPT_CACHE_TTL_S`), with their Voyage vectors, in `transcript_cache.sqlite` in the data volume. **Music results** for 90 days (7 days for no match), in `music_cache.sqlite`. Private keys incorporate the caller and credential context as a digest. Contents remain readable to database administrators.
- **Logs** can correlate repeated actions by pseudonym. Docker keeps up to three 10 MB files for the server by default. Windows update.log rolls over on the next update after 10 MB and keeps one previous file. Restrict access to logs, backups and proxy logs separately.

Only eligible whole-video transcripts are cached. A hit still requires metadata lookup and consumes an hourly processing slot. Repeating a section or chapter can call Deepgram again.

`CACHE_POLICY=private` isolates reuse by caller. `public` permits cross-user transcript reuse only when a fresh anonymous YouTube probe reports public availability. Unknown availability, authenticated sessions, vectors and music remain private. `disabled` skips result cache reads and writes. It still keeps short-lived in-memory jobs, OAuth state and AudD usage. A repeat call can cost money. None of these modes deletes existing data on selection.

Expiry makes a record unreadable immediately. The standard server also removes up to 500 expired rows per cache table at startup and every hour. Writes still prune expired records. Backlogs, downtime and database locks can delay removal. SQLite can retain freed pages, and backups keep their own copies. Apply a separate retention policy to backups. Stop new requests and let active jobs finish before manual clearing.

For approved cache maintenance, drain and stop all writers, back up state and use an offline copy first. Clear transcript entries and associated vectors consistently. Preserve the usage ledger if clearing music results. Do not unlink an open SQLite database or remove its sidecars independently.

Don't delete the whole volume unless you also want everyone signed out.

## Licence

[MIT](LICENSE), for ReelSense's own code. The tools and libraries it installs keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
