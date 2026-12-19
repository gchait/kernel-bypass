"""Transmit the same 64-byte UDP frame from the guest by every method, pinned to one guest CPU, and count what reaches
the host's kbtap0. Each method runs RUNS times for SECONDS; the table reports the median of the host-side rate.

Needs a guest from `lab.py up` with the programs in guest/ built in /root/kb (see build in setup()).
"""

import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results/tx_pps.txt"
RUNS, SECONDS = 3, 10
# masscan.sh reports enp0s3's transmit counter over a window inside its run, so its own rate is used: the host count
# would also cover startup and exit.
GUEST_RATE = {"masscan (AF_PACKET)"}
ARGS = "enp0s3 02:00:00:00:00:99 192.168.77.2 192.168.77.3"
PIN = "taskset -c 1"

METHODS = [
    (
        "Scapy send(), one call per packet",
        f"{PIN} python3 py_send.py scapy-send {SECONDS}",
    ),
    ("Scapy sendp(count=50000)", f"{PIN} python3 py_send.py scapy-sendp {SECONDS}"),
    (
        "Scapy, one layer-2 socket reused",
        f"{PIN} python3 py_send.py scapy-socket {SECONDS}",
    ),
    ("Python UDP socket, send()", f"{PIN} python3 py_send.py socket {SECONDS}"),
    ("C UDP socket, send()", f"{PIN} ./udp_send sendto 192.168.77.3 {SECONDS}"),
    (
        "C UDP socket, sendmmsg() x64",
        f"{PIN} ./udp_send sendmmsg 192.168.77.3 {SECONDS}",
    ),
    (
        "C UDP socket, io_uring x64 per submit",
        f"{PIN} ./uring_send batch 192.168.77.3 {SECONDS}",
    ),
    (
        "C UDP socket, io_uring SQPOLL on CPU 2",
        f"{PIN} ./uring_send sqpoll 192.168.77.3 {SECONDS}",
    ),
    ("C AF_PACKET, send()", f"{PIN} ./packet_send {ARGS} {SECONDS}"),
    ("masscan (AF_PACKET)", f"bash masscan.sh {SECONDS}"),
    (
        "C AF_PACKET, PACKET_QDISC_BYPASS",
        f"{PIN} ./packet_send {ARGS} {SECONDS} qdisc-bypass",
    ),
    ("AF_XDP, copy mode", f"{PIN} ./xsk_send {ARGS} {SECONDS} copy"),
    ("AF_XDP, zero-copy mode", f"{PIN} ./xsk_send {ARGS} {SECONDS} zerocopy"),
    ("DPDK testpmd txonly (virtio PMD)", f"bash dpdk.sh {SECONDS}"),
]


def guest(cmd):
    r = subprocess.run(
        [sys.executable, str(HERE / "lab.py"), "run", f"cd /root/kb && {{ {cmd}; }}"],
        check=False,
        capture_output=True,
        text=True,
    )
    return r.stdout + r.stderr


def rx():
    return int(Path("/sys/class/net/kbtap0/statistics/rx_packets").read_text())


def setup():
    print(
        guest(
            "gcc -O2 -Wall -o udp_send udp_send.c && gcc -O2 -Wall -o packet_send packet_send.c && "
            "gcc -O2 -Wall -o xsk_send xsk_send.c -lxdp -lbpf && gcc -O2 -Wall -o uring_send uring_send.c -luring && "
            "bash net.sh && uname -r"
        ),
        end="",
    )


def cores_busy(mpstat):
    """Sum of busy share across all guest CPUs from `mpstat -P ALL` averages, in cores."""
    rows = [
        l.split()
        for l in mpstat.splitlines()
        if l.startswith("Average:") and l.split()[1].isdigit()
    ]
    return sum(100 - float(r[-1]) for r in rows) / 100


def route_ok():
    return "dev enp0s3" in guest("ip route get 192.168.77.3")


def main():
    """Run every method, or only those whose name contains the first argument (results go to a suffixed file)."""
    only = sys.argv[1] if len(sys.argv) > 1 else None
    dest = OUT if not only else OUT.with_name(f"tx_pps_{only.lower().split()[0]}.txt")
    setup()
    lines = [
        f"{'method':40} {'host pps (median)':>18} {'guest cores':>11} {'runs':>40}  guest-reported"
    ]
    for name, cmd in METHODS:
        if only and only not in name:
            continue
        rates, reports, cores = [], [], []
        for _ in range(RUNS):
            if not route_ok():
                sys.exit(f"192.168.77.3 is not routed through enp0s3 before {name}")
            before = rx()
            out = guest(
                f"(sleep 3; mpstat -P ALL 5 1 > /tmp/mp.txt) & {cmd}; wait; echo MPSTAT; cat /tmp/mp.txt"
            )
            out, _, mp = out.partition("MPSTAT")
            cores.append(cores_busy(mp))
            delta = rx() - before
            m = re.search(r"pps=(\d+)", out)
            sent = re.search(r"sent=(\d+)", out) or re.search(r"TX-packets: (\d+)", out)
            # sendp(count=) is count-based: rate is packets over its own elapsed time, verified against the host
            if m and sent:
                guest_pps = int(m.group(1))
                secs = int(sent.group(1)) / guest_pps if guest_pps else 0
            else:
                guest_pps, secs = None, SECONDS
            if name in GUEST_RATE:
                rates.append(guest_pps or 0)
            else:
                rates.append(round(delta / secs) if secs else 0)
            reports.append(f"sent={sent.group(1) if sent else '?'} host={delta}")
            time.sleep(2)
        line = (
            f"{name:40} {statistics.median(rates):>18,} {statistics.median(cores):>11.2f} {rates!s:>40}  "
            f"{'; '.join(reports)}"
        )
        print(line, flush=True)
        lines.append(line)
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
