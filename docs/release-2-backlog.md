# Release 2 backlog

Planning only. These changes require separate design and approval.

## Visual search

- Run local OCR on candidate frames. Preserve timestamps and treat recognised text as untrusted content.
- Detect scene changes and improve frame selection for short-lived instructional slides. Extract neighbouring frames around a match.
- Rank results with hybrid transcript and OCR evidence. Evaluate visual embeddings separately against a labelled slide set, including the missed staging example.
- Cache a searchable visual index with caller isolation, expiry and versioned invalidation.
- Support partial media downloading where the source permits it. Bound both transferred bytes and temporary storage.

## Transcription and spending

- Return transcription confidence scores when supplied, with clear scope and missing-value handling.
- Separate cached-request quotas from fresh transcription quotas while preserving abuse limits.
- Account for provider usage separately from request attempts and cache reuse. Reconcile retries, failures and confirmed charges.
- Reserve API expenditure atomically before concurrent work. Reconcile actual use and release unused reservations safely on cancellation or failure.

## Product and administration

- Design an access-controlled administration dashboard and a persistent research library with explicit ownership, retention and deletion.
- Improve metadata date accuracy and distinguish publication dates from inferred dates.
- Review MCP operation descriptions and card rendering across clients, including long text, missing metadata, untrusted content and accessibility.
