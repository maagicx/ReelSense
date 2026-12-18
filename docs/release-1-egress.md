# SEC-01 outbound isolation recommendations

**Review proposal only.** No firewall, proxy, DNS or host changes are included in Release 1.

## What the bridge change covers

The dedicated [Docker bridges](https://docs.docker.com/engine/network/drivers/bridge/) remove direct shared-bridge adjacency and service discovery between the two application containers and unrelated services. A Docker administrator can change membership. The shared tunnel remains trusted on all three bridges. Published ports, host gateways, private networks reached through forwarding, public aliases of internal services, DNS rebinding, redirects, secondary extractor requests and media playlists remain relevant. Application URL validation only covers some of those connections.

Docker can change the default gateway when attaching networks. The migration uses [gateway priority](https://docs.docker.com/reference/cli/docker/network/connect/) -1 on each additional tunnel attachment to keep the normal priority-0 shared path preferred. The application retains ordinary outbound connectivity. The gateway choice supplies no destination filtering.

## Options for review

| Option | Fit on AI-Agent | Costs and limitations |
| --- | --- | --- |
| Dedicated Linux VM for ReelSense with per-workload forwarding and host-input rules | Preferred when broad media compatibility and strong enforcement are required. Scope rules to the VM, with controlled ingress from the existing connector. | Requires VM capacity, backup and routing design. Preserve the existing origin names with a separately reviewed ingress design. Test both IP families and the VM host boundary. |
| Internal-only Docker networks plus a mandatory filtering gateway per environment | Candidate for a Docker Desktop staging pilot. Keep the existing tunnel on the shared bridge for Cloudflare and on the isolated bridges for inbound requests. Allow no direct route around the gateway. | Requires a supported gateway and controlled DNS. Verify host gateway bypasses, Docker DNS, private aliases, forwarding and all subprocess traffic. An HTTP proxy environment variable alone cannot enforce this. Internal networks would need a separately reviewed launcher change. |
| Host-wide Windows firewall or Desktop-wide proxy | Poor fit for this shared machine. | [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/) presents outbound traffic through the backend process. Broad rules risk affecting unrelated services and Cloudflare. Avoid applying them as per-container policy. |

## Pilot acceptance

1. Use disposable staging credentials and synthetic sinks. Deny new outbound connections to the host including host.docker.internal, metadata, loopback services, bridge peers, LAN, VPN, private, link-local, multicast, reserved and locally routed public ranges across IPv4 and IPv6. Keep established replies, local health and an approved DNS resolver. Protect against mixed DNS answers and validate actual destinations at connection time.
2. Permit required public HTTP(S) for yt-dlp, Deno, ffmpeg, media CDNs, subtitles, thumbnails, redirects and playlist segments. Static allowlists of video landing-page domains alone break legitimate extraction. Exercise both direct stream reads and bounded downloads. Test unsupported protocols, proxy bypass and DNS changes. Preserve TLS verification.
3. Inventory OAuth discovery, token and keys endpoints, Deepgram, Voyage and enabled music services. Prefer tightly scoped access for these APIs. Use mocked providers for the initial pilot. Keep OAuth callbacks reachable through the existing tunnel.
4. Keep cloudflared on its own outbound policy with DNS and [Cloudflare Tunnel connectivity](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-with-firewall/) including TCP and UDP 7844 as required. Retest unrelated published routes. Do not grant the application the connector's network memberships.
5. Require zero private sink hits from each client and subprocess, successful public extraction, independent failure when the gateway stops, no direct fallback, preserved authentication and verified persistence after recreation. Record effective routes and policy counters. No pilot is authorised by this document.
