# Security

To report a vulnerability, use GitHub's private reporting: the **Security** tab of this repository, then **Report a vulnerability**. Please don't open a public issue for it.

Say what you found, how to reproduce it, and which version or commit you tested. Fixes go into the latest release only.

## Runtime boundaries

Keep credentials, private URLs, caller identifiers and raw logs out of reports. Use synthetic examples. See the [architecture](docs/architecture.md) for data flow.

- Enforce access at the identity provider. Shared sessions can expose account-visible material to eligible callers. Use dedicated accounts and review [platform boundaries](docs/release-1-b5.md#extraction-boundaries). Keep private caches and the signing key protected.
- Separate application bridges limit direct contact. The container firewall runs before readiness and restricts IPv4 and IPv6 destinations. Review additional routed ranges after network changes. Allowed web services, public relays and DNS remain possible data paths.
- Treat extracted text, images and links as untrusted. Deadlines are cooperative. Bound workers, memory and temporary storage. Keep provider spending limits in place because request quotas cannot guarantee a hard expenditure ceiling.
- Protect backups like live data. Cache expiry cannot erase prior snapshots. Image rollback retains volume writes.
