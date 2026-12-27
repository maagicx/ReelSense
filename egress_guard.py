"""Docker namespace egress guard. Run by the entrypoint with python -I -S."""
import ipaddress
import os
from pathlib import Path
import socket
import subprocess
import sys

# IANA special-use networks, including conservative aggregate exclusions.
V4 = ("0.0.0.0/8,10.0.0.0/8,100.64.0.0/10,127.0.0.0/8,169.254.0.0/16,"
      "172.16.0.0/12,192.0.0.0/24,192.0.2.0/24,192.31.196.0/24,192.52.193.0/24,"
      "192.88.99.0/24,192.168.0.0/16,192.175.48.0/24,198.18.0.0/15,"
      "198.51.100.0/24,203.0.113.0/24,224.0.0.0/3")
V6 = "2001::/23,2001:db8::/32,2002::/16,2620:4f:8000::/48,3fff::/20"


def policy(extra=""):
    # Additional routes can only reduce access. Never interpolate raw env text.
    if len(extra) > 4096 or "%" in extra:
        raise ValueError("invalid deny list")
    exclusions = []
    for item in extra.split(",") if extra else ():
        net = ipaddress.ip_network(item.strip(), strict=True)
        family = "ip" if net.version == 4 else "ip6"
        exclusions.append(f"{family} daddr {net} counter name denied reject")
    routes = "\n  ".join(exclusions)
    # Run after conntrack and before Docker rewrites the embedded resolver port.
    return f"""create table inet reelsense
table inet reelsense {{
 counter denied {{ }}
 chain output {{
  type filter hook output priority -150; policy drop;
  ct direction reply ct state established accept
  ip daddr 127.0.0.11 udp dport 53 accept
  ip daddr 127.0.0.11 tcp dport 53 accept
  ip6 hoplimit 255 icmpv6 type {{ nd-neighbor-solicit, nd-neighbor-advert }} accept
  meta skuid 65534 ip daddr 127.0.0.1 tcp dport 8010 accept
  {routes}
  ip daddr {{ {V4} }} counter name denied reject
  ip6 daddr != 2000::/3 counter name denied reject
  ip6 daddr {{ {V6} }} counter name denied reject
  oifname "lo" counter name denied reject
  tcp dport {{ 80, 443 }} accept
  counter name denied reject
 }}
}}"""


def install():
    rules = policy(os.environ.get("REELSENSE_DENY_CIDRS", ""))
    subprocess.run(["/usr/sbin/nft", "-f", "-"], input=rules.encode(), check=True,
                   stderr=subprocess.DEVNULL, timeout=10)


def verify_process(status):
    fields = dict(row.split(":", 1) for row in status.splitlines() if ":" in row)
    if (fields["Uid"].split() != ["10001"] * 4 or fields["NoNewPrivs"].strip() != "1"
            or any(int(fields[k], 16) for k in ("CapBnd", "CapEff", "CapPrm", "CapInh", "CapAmb"))):
        raise RuntimeError("unsafe process")


def verify():
    verify_process(Path("/proc/1/status").read_text())
    # A closed UDP port alone accepts sendto. Require synchronous policy denial.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.sendto(b"", ("127.0.0.1", 65534))
        except PermissionError:
            return
    raise RuntimeError("missing denial")


def main():
    action = sys.argv[1]
    if action == "install":
        # Only the container's PID 1 entrypoint may request installation.
        if os.getppid() != 1 or not Path("/.dockerenv").is_file():
            raise RuntimeError("Docker entrypoint required")
        install()
    elif action == "start":
        verify_process(Path("/proc/self/status").read_text())
        verify()
        os.execvp(sys.argv[2], sys.argv[2:])
    elif action == "check":
        verify()
        print("reelsense-egress-v1")
    else:
        raise ValueError("unknown action")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("ReelSense egress startup or verification failed. Check namespace support, capabilities and REELSENSE_DENY_CIDRS.")
