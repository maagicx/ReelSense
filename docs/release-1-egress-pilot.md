# SEC-01 capability pilot

**Pilot accepted on both Desktop engines.** Integration development was subsequently approved. Deployment remains prohibited pending review. See the [integration and staging proposal](release-1-egress-staging.md). The pilot below is historical and uses the pre-integration image.

## AI-Agent acceptance — 24 December 2026

The operator reported Docker Desktop 29.10.2 with cgroup v1. Both independent offline runs produced `OFFLINE_OK controls=18 counter=82 hits=0`. The malformed policy returned `EXPECTED_REFUSAL`, privilege checks passed at UID 10001, and Docker DNS UDP/TCP, public media download and TLS endpoint access passed. No measurable degradation was reported. All six services were unchanged and cleanup succeeded.

The operator supplied summary results. Raw timings, sustained throughput, live OAuth exchanges and authenticated provider calls are not established by this evidence. Packet counts vary with retries. The 82 versus 86 counts do not change the result because each controlled denial was required and no forbidden sink was reached. These results cover the disposable pilot, not the new image entrypoint or Windows rollback integration.

## AI-Agent operator procedure

Transfer only C:\ReelSense-test\ReelSense-EgressPilot.ps1 to a writable folder on AI-Agent. Use the regular Windows account with local Docker Desktop access during a quiet window. No competing releases. This uses the local reelsense-server:auth image matching the running staging image and checks revision 05bada55ccbf424eb263afb6ba732df09c9f8d63. No access to mounted data or credentials is needed. Debian package installation in a separate build adds nftables and iproute2. Build traffic is outside the candidate policy. Docker build cache is retained. Shared CPU, disk and bandwidth can still cause contention.

Run in the transfer folder. Do not use -EmptyDesktop on AI-Agent.

```powershell
powershell.exe -NoProfile -NonInteractive -File .\ReelSense-EgressPilot.ps1
$LASTEXITCODE
Get-ChildItem .\rs-egress-*.txt | Sort-Object LastWriteTime -Descending | Select-Object -First 1
```

Return the new report after reviewing it for private information. Exit 0 requires every selected probe, automatic cleanup and matching snapshots. On failure stop and review the first failed phase. Do not relax policy to rescue a failed test. To inspect leftovers after interruption replace the value with the exact identifier on the report's first line.

```powershell
$run = 'rs-egress-<exact-run-id>'
docker.exe --context desktop-linux ps -a --filter "label=reelsense.pilot=$run"
docker.exe --context desktop-linux network ls --filter "label=reelsense.pilot=$run"
docker.exe --context desktop-linux image ls --filter "label=reelsense.pilot=$run"
```

No host firewall changes, service restart, proxy changes, published ports, named volumes, Docker socket mount or privileged containers. The script snapshots identity, image, state, start time, restart count and networks of the six existing services before and after. This cannot prove latency or uninterrupted availability. Compare ordinary monitoring for the same time window. Do not use real neighbours as negative test destinations.

## Interpretation

- Fault injection adds an invalid rule to the atomic transaction. Require refusal with exit 42, no partially installed table and no workload. Two newly created containers must each install from scratch. No filters survive deletion.
- In network-none containers the initializer brings up private loopback and assigns simulated target addresses. No packet can reach real metadata or private services. Positive controls verify reachable listeners before filtering. Require separate denial counter increases, zero sink connections, IPv4 and IPv6 DNS datagram denials, a simulated change of DNS answer from a fixture to a private target, HTTP redirect and FFmpeg HLS segment rejection. Aggregate packet counts can include retransmissions and rejection traffic. These tests do not verify real public IPv6 routing or all DNS rebinding cases.
- Only isolated fixtures allow 198.51.100.23 port 8080 on loopback. Each measurement uses two concurrent 8 MiB transfers with ten timed pairs after warmup. Compare median milliseconds, MiB/s, total benchmark CPU milliseconds and peak RSS in KiB. This is a short kernel-path comparison, not CDN or end-to-end application throughput. No scratch files for this benchmark.
- Offline test supervision retains setup privileges for counter reads in an empty namespace. Benchmark and downstream processes run after capability removal. The public case installs before executing any external client and permanently drops privileges in PID 1. Verify UID 10001, no-new-privileges and empty capability sets for process and child, including the bounding set. A fresh administrative Docker exec is still trusted and could regain privileges.
- Only the public case uses the disposable outbound bridge. Require Docker resolver UDP and TCP, Entra discovery, verified HTTPS responses from provider roots, a bounded anonymous public YouTube download and FFmpeg decode. HTTP 4xx can establish provider reachability only. No paid operations, live OAuth sessions, API keys or credentials. Traffic to public IPs on 80/443 remains possible, including public relays, custom VPN routes and DNS-over-HTTPS.
- This pilot cannot authorize integration. Review [the outstanding boundaries](release-1-egress.md), including local public address ranges, DNS bypass risk, real media compatibility, startup privileges and controlled rollback, before proposing any further work.

## Local results on 21 December 2026

Windows Docker Desktop Linux engine 29.6.1, cgroup v2, nftables 1.1.3. Standalone image built with the extractor versions from extractor.lock, FFmpeg and Deno. The empty local engine had no staging image. Final report rs-egress-67dd01b35c204f12b2c89517404726b6.txt in the Windows transfer folder. Exit 0, no running services before or after, cleanup completed.

| Check | Local evidence |
| --- | --- |
| Invalid install then recovery | Expected exit 42 followed by two successful fresh container starts. |
| Denials | Each run recorded 18 reachable TCP controls, 86 counted packets and zero TCP sink hits. Separate UDP DNS controls, simulated DNS change, redirect and FFmpeg HLS tests passed. |
| Privilege removal | UID 10001 and child checks passed, no capabilities retained. |
| Public access | Docker DNS UDP/TCP passed. Entra discovery 200. Deepgram and Voyage roots returned 404 over verified TLS. Anonymous YouTube video downloaded 195,770 bytes and decoded. |
| Transfer pair 1 | Median 8.600 to 7.484 ms, throughput 1,860 to 2,138 MiB/s, CPU 175.94 to 152.16 ms, RSS 23,680 to 23,552 KiB. |
| Transfer pair 2 | Median 8.214 to 7.515 ms, throughput 1,948 to 2,129 MiB/s, CPU 171.61 to 142.24 ms, RSS 23,680 to 24,704 KiB. |

No slowdown observed in the short paired samples. The unfiltered run always went first and the synthetic accept exception shortens the rule path. No causal speedup or production overhead bound follows. The first Desktop attempt passed the safety checks but lacked a combined YouTube format. The final pilot also accepts video-only input for the decode test. No firewall rule was relaxed to enable that download.

Separate local Linux namespaces passed fault injection and two isolated fixtures. An early attempt exposed missing nftables fib support. The tested policy uses loopback interface rejection and explicit address ranges instead. Address classes follow the [IPv4](https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry.xhtml) and [IPv6](https://www.iana.org/assignments/iana-ipv6-special-registry/iana-ipv6-special-registry.xhtml) special registries with conservative exclusions. DNS rules run before destination translation per [netfilter hook priorities](https://wiki.nftables.org/wiki-nftables/index.php/Netfilter_hooks).

The AI-Agent operator result above completes this pilot. Integrated runtime evidence is a separate gate.
