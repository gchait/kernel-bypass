"""Send the same 64-byte UDP frame from Python for a fixed time, four ways.

usage: py_send.py MODE SECONDS
  scapy-send     Scapy send() per packet (layer 3: Scapy routes and builds the Ethernet header itself)
  scapy-sendp    Scapy sendp(count=N): one call, one socket, many packets
  scapy-socket   one Scapy layer-2 socket reused for every packet
  socket         Python's own UDP socket, send() per packet
"""

import socket
import sys
import time

MODE, SECONDS = sys.argv[1], float(sys.argv[2])
IFACE, DST, DST_MAC = "enp0s3", "192.168.77.3", "02:00:00:00:00:99"
PAYLOAD = b"kernel-bypass-test"

sent = 0
start = time.monotonic()
end = start + SECONDS
if MODE == "socket":
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect((DST, 9))
    while time.monotonic() < end:
        s.send(PAYLOAD)
        sent += 1
else:
    from scapy.all import IP, UDP, Ether, conf, send, sendp

    conf.verb = 0
    conf.netcache.arp_cache[DST] = DST_MAC
    l3 = IP(dst=DST) / UDP(sport=40000, dport=9) / PAYLOAD
    frame = Ether(dst=DST_MAC) / l3
    if MODE == "scapy-send":
        while time.monotonic() < end:
            send(l3)
            sent += 1
    elif MODE == "scapy-sendp":
        n = 50000
        sendp(frame, iface=IFACE, count=n)
        sent = n
        end = time.monotonic()
    elif MODE == "scapy-socket":
        s = conf.L2socket(iface=IFACE)
        while time.monotonic() < end:
            s.send(frame)
            sent += 1
elapsed = max(time.monotonic(), end) - start if MODE != "scapy-sendp" else end - start
print(f"sent={sent} pps={sent / elapsed:.0f}")
