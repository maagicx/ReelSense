# Release 2 backlog

This is the planning record after 1.6.0. Agreed backlog requirements below describe requested outcomes. Delivery order, release scope and implementation need explicit approval. The original plan spread this work over several releases.

## Agreed backlog requirements

### Visual search

- Run local OCR on candidate frames. Preserve timestamps and treat recognised text as untrusted content.
- Detect scene changes and improve frame selection for short-lived instructional slides. Extract neighbouring frames around a match.
- Rank results with hybrid transcript and OCR evidence. Evaluate visual embeddings separately against a labelled slide set, including the missed staging example.
- Cache a searchable visual index with caller isolation, expiry and versioned invalidation.
- Support partial media downloading where the source permits it. Bound both transferred bytes and temporary storage.

### Transcription and spending

- Serve valid, authorised private transcript hits without a mandatory external metadata refresh. Respect caller scope, permissions, deletion and TTL. Offer explicit metadata refresh and indicate stale data.
- Allow optional transcript corrections and explicit cache invalidation by the owner. Keep the original distinct, invalidate derived results and prevent in-flight writes restoring invalidated entries.

- Cache repeated partial transcriptions by exact resolved start and end times, including chapters. Preserve caller, session, model, language and expiry boundaries. Check access before reuse, keep whole-video entries separate, bound fragment storage, avoid double timestamp offsets and test overlapping requests. Release 1 deliberately transcribes each section afresh.
- Return transcription confidence scores when supplied, with clear scope and missing-value handling.
- Separate cached-request quotas from fresh transcription quotas while preserving abuse limits.
- Account for provider usage separately from request attempts and cache reuse. Reconcile retries, failures and confirmed charges.
- Reserve API expenditure atomically before concurrent work. Reconcile actual use and release unused reservations safely on cancellation or failure.

### Product and administration

- Design an access-controlled administration dashboard and a persistent research library with explicit ownership, retention and deletion.
- Improve metadata date accuracy and distinguish publication dates from inferred dates.
- Review MCP operation descriptions and card rendering across clients, including long text, missing metadata, untrusted content and accessibility.

## Proposed enhancements and design choices

The original plan proposed incremental refactoring and SEC-05 first. Decide priority when work resumes.

- **Structure.** Move one responsibility at a time out of server registration into configuration, authentication, tool adapters, services, providers, storage, security, workers and admin views. Preserve MCP contracts, SQLite compatibility, Docker copy lists, OAuth, smoke checks and rollback. Require evidence of scale needs before introducing external queues or databases.
- **SEC-05.** Keep a durable usage ledger independent of cache eviction. Track AudD credits, Deepgram minutes and Voyage usage. Preserve disabled spending at zero credits. Consider monthly server and user caps, projections and 75/90/100 percent alerts. Test two callers racing for the last credit, idempotent retries, ambiguous provider outcomes, abandoned reservations, restart and rollover.
- **Transcript research.** Exact and semantic search with context, ranges, timelines, speaker overlap, verbatim quotes and comparison. Export UTF-8 text, Markdown, JSON, SRT and VTT. Evidence bundles could include creator, source date, claim, speaker, absolute times, surrounding or conflicting passages, frame, OCR and source link. Leave independent fact checking to the caller.
- **Visual analysis.** Bounded deduplicated contact sheets, ordered slides, labels, OCR confidence, product timelines and QR text without automatic navigation.
- **Administration.** Check administrator rights on every route, protect against CSRF and audit sensitive actions. Show queue, performance, failures, resources, cache hits, daily and monthly usage, limits, versions and connectivity. Consider scoped cancellation, cache clearing, tool permissions and redacted logs.
- **Library.** Explicit save, history, collections, listing, search and semantic retrieval. Delete associated vectors and indexes with the item. Raw media storage needs separate approval.
- **Batch automation.** Optional n8n workflows with bounded submission, private job listing, status, retry, cancellation, idempotency and quota enforcement. Exercise a 15-item mock batch.
- **Local transcription.** Evaluate CPU faster-whisper alongside default Deepgram. Separate cache keys by provider and document speaker differences. Local-only mode must prevent cloud fallback.

## Future ideas without a release commitment

- Evaluate Nova-3 keyterms, diarization variants, model version keys, audio track selection independent of language detection, auto-dubs, caption comparison, chunked long recordings and compact responses.
- Consider newest comments, bounded replies, playlist and channel pagination or date filters, archived live chat, storyboard narrowing and optional SponsorBlock annotations with privacy review.
- Assess third-party slideshow fallback only with explicit approval. Alternative music identification, humming search, catalogue and lyrics features remain low priority.
- Keep sponsorship, screenshot metadata review, notices, ignore rules and log redaction on the publishing checklist. Review stronger egress controls, hard worker deadlines and offline updater recovery separately as operational proposals.

Preserve the [released boundaries](../SECURITY.md#runtime-boundaries). No mandatory external integrations, credential export, access bypass or raw media download service is implied.
