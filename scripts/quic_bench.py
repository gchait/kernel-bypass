"""CPU seconds per GB for plain TCP, TLS over TCP and quic-go (with and without UDP GSO) over the guest's loopback, at
loopback's default 65536-byte MTU and at 1500 bytes. Client and server share one process pinned to guest CPUs 1-2.
Each case runs RUNS times; the table reports medians. Needs guest/quicbench built in /root/kb/quicbench.
"""

import re
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results/quic_cpu.txt"
RUNS, BYTES = 3, 2_000_000_000
CASES = [
    ("TCP, no encryption", "tcp", ""),
    ("TLS 1.3 over TCP", "tls", ""),
    ("QUIC (quic-go), UDP GSO on", "quic", ""),
    ("QUIC (quic-go), UDP GSO off", "quic", "QUIC_GO_DISABLE_GSO=true"),
]


def guest(cmd):
    r = subprocess.run(
        [sys.executable, str(HERE / "lab.py"), "run", cmd],
        check=False,
        capture_output=True,
        text=True,
    )
    return r.stdout + r.stderr


def main():
    print(
        guest("sysctl -w net.core.rmem_max=7500000 net.core.wmem_max=7500000"), end=""
    )
    lines = [
        (
            f"quic-go {guest('grep -m1 quic-go /root/kb/quicbench/go.mod').split()[1]}, "
            f"kernel {guest('uname -r').strip()}, {BYTES / 1e9:.0f} GB per run, median of {RUNS}"
        ),
        f"{'case':32} {'lo MTU':>7} {'Gbit/s':>7} {'CPU s/GB':>9}",
    ]
    for mtu in (65536, 1500):
        guest(f"ip link set lo mtu {mtu}")
        for name, mode, env in CASES:
            gbps, cpu = [], []
            for _ in range(RUNS):
                out = guest(
                    f"cd /root/kb/quicbench && {env} taskset -c 1,2 ./quicbench {mode} {BYTES}"
                )
                m = re.search(r"gbps=([\d.]+) cpu_s_per_gb=([\d.]+)", out)
                if not m:
                    sys.exit(f"{name} at MTU {mtu} failed: {out}")
                gbps.append(float(m.group(1)))
                cpu.append(float(m.group(2)))
            line = f"{name:32} {mtu:>7} {statistics.median(gbps):>7.2f} {statistics.median(cpu):>9.2f}"
            print(line, flush=True)
            lines.append(line)
    guest("ip link set lo mtu 65536")
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
