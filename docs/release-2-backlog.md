# Release 2 backlog

This is the planning record after 1.6.0, reviewed on 1 January 2027. The review sorted the earlier list into keep, defer and drop, assuming a private server for a small group of users. Revisit the defer and drop decisions if that assumption changes.

Release 2 has two themes: visual search that reads the screen, and cheaper repeat use. Nothing here is approved for implementation. Delivery order, acceptance criteria and release scope need explicit agreement before work starts.

## Keep

Suggested order. Local OCR comes first because it is the only item backed by a failing example.

### 1. Visual search that reads the screen

- Run local OCR on candidate frames. Preserve timestamps and treat recognised text as untrusted content.
- Detect scene changes and improve frame selection for short-lived instructional slides. Extract neighbouring frames around a match.
- Rank results with combined transcript and OCR evidence. Test against a labelled slide set that includes the missed staging example.

### 2. Cheaper repeat use

- Serve valid, authorised private transcript hits without a mandatory external metadata refresh. Respect caller scope, permissions, deletion and TTL. Offer explicit metadata refresh and indicate stale data.
- Separate cached-request quotas from fresh transcription quotas while preserving abuse limits.
- Cache repeated partial transcriptions by exact resolved start and end times, including chapters. Preserve caller, session, model, language and expiry boundaries. Check access before reuse, keep whole-video entries separate, bound fragment storage, avoid double timestamp offsets and test overlapping requests. Release 1 deliberately transcribes each section afresh.

### 3. A simple hard spending cap

- Reserve API expenditure atomically before concurrent work. Reconcile actual use and release unused reservations safely on cancellation or failure.
- Enforce one monthly cap per paid provider. Preserve disabled spending at zero credits.
- Test two callers racing for the last credit, idempotent retries, ambiguous provider outcomes, abandoned reservations, restart and month rollover.

### 4. Small fixes

- Improve metadata date accuracy and distinguish publication dates from inferred dates.
- Allow the owner to invalidate a cached transcript explicitly. Invalidate derived results and prevent in-flight writes restoring invalidated entries.
- Review MCP operation descriptions and card rendering across clients, including long text, missing metadata, untrusted content and accessibility.

## Defer

Build these only when the condition is met.

| Item | Condition |
|---|---|
| Visual embeddings, evaluated against the labelled slide set | OCR and better frame selection still miss slides. |
| Cached searchable visual index with caller isolation, expiry and versioned invalidation | OCR proves useful and repeat searches of the same video are common. |
| Partial media downloading with bounded bytes and temporary storage | Download size or time becomes a measured problem. Support varies by source. |
| Transcript export as UTF-8 text, Markdown, JSON, SRT and VTT | A user asks for it. |

## Drop

Not planned. Each needs a new case before it returns.

| Item | Reason |
|---|---|
| Administration dashboard | A new authenticated web surface to protect for very few users. Authenticated health already reports most of it. |
| Persistent research library and collections | New stored data with ownership, retention and deletion duties. The chat client already keeps the research. |
| Full usage ledger with projections and percentage alerts | The simple cap and the providers' own spending controls are enough at this scale. |
| Structural refactor as a separate project | No user benefit on its own and a risk to the accepted release. Move code only when a kept item touches it, preserving MCP contracts, SQLite compatibility, OAuth, smoke checks and rollback. |
| Local transcription with faster-whisper | Slow on the available CPU and memory. Doubles the cache keys and the test matrix. |
| Batch automation through n8n | No demonstrated demand. |
| Transcript corrections | The original and corrected text, and every derived result, would need separate handling for little gain. |
| Transcription confidence scores | Larger responses with little practical use. |
| Transcript research tools and evidence bundles | The model reading the transcript already searches, quotes and compares. |
| Contact sheets, ordered slides, product timelines and QR text | No demonstrated demand. |

## Ideas without a commitment

These stay listed for reference only.

- Nova-3 keyterms, diarization variants, model version keys, audio track selection independent of language detection, auto-dubs, caption comparison, chunked long recordings and compact responses.
- Newest comments, bounded replies, playlist and channel pagination or date filters, archived live chat, storyboard narrowing and optional SponsorBlock annotations with privacy review.
- Third-party slideshow fallback only with explicit approval. Alternative music identification, humming search, catalogue and lyrics features.
- Keep sponsorship, screenshot metadata review, notices, ignore rules and log redaction on the publishing checklist. Review stronger egress controls, hard worker deadlines and offline updater recovery separately as operational proposals.

Preserve the [released boundaries](../SECURITY.md#runtime-boundaries). No mandatory external integrations, credential export, access bypass or raw media download service is implied.
