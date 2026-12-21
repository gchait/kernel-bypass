#!/bin/bash
# Which kernel layers still see each sender: an nftables rule at the IP output hook, one
# at the device egress hook, and tcpdump on the interface (stopping at 1000 frames).
# Each sender runs for 1 s; after it, the rule's cumulative drop counter shows whether
# that sender's frames passed the hook.
# Then the TCP handshake test: Scapy sends a SYN to a host listener, and the guest
# kernel answers the SYN-ACK with RST.
# usage: demo.sh   (host listener on 192.168.77.1:8080 must be running)
cd /root/kb || exit 1
A="enp0s3 02:00:00:00:00:99 192.168.77.2 192.168.77.3 1"
declare -A SENDERS=(
  ["udp-socket"]="./udp_send sendto 192.168.77.3 1"
  ["af-packet"]="./packet_send ${A}"
  ["af-packet-qdisc-bypass"]="./packet_send ${A} qdisc-bypass"
  ["af-xdp-copy"]="./xsk_send ${A} copy"
  ["af-xdp-zerocopy"]="./xsk_send ${A} zerocopy"
)
ORDER="udp-socket af-packet af-packet-qdisc-bypass af-xdp-copy af-xdp-zerocopy"

run_all() { # $1: nft chain to read the counter from, e.g. "inet kb out"
  for s in ${ORDER}; do
    out=$(${SENDERS[${s}]} 2>&1 | grep -oE 'sent=[0-9]+|failed=[0-9]+|socket: .*' |
      tr '\n' ' ')
    printf '  %-24s %-36s rule drops so far: %s\n' "${s}" "${out}" \
      "$(nft list chain "${1}" | grep -oE 'packets [0-9]+')"
    sleep 1 # an AF_XDP socket releases its queue asynchronously
  done
}

echo "== nftables: drop udp dport 9 at the IP output hook (inet table, hook output)"
nft add table inet kb
nft add chain inet kb out '{ type filter hook output priority 0; }'
nft add rule inet kb out udp dport 9 counter drop
run_all "inet kb out"
nft delete table inet kb

echo "== nftables: drop udp dport 9 at the device egress hook" \
  "(netdev table, hook egress)"
nft add table netdev kb
nft add chain netdev kb eg '{ type filter hook egress device enp0s3 priority 0; }'
nft add rule netdev kb eg udp dport 9 counter drop
run_all "netdev kb eg"
nft delete table netdev kb

echo "== tcpdump on enp0s3: frames captured while each sender runs"
for s in ${ORDER}; do
  timeout 3 tcpdump -nni enp0s3 -c 1000 'udp dst port 9' 2> /dev/null > /tmp/cap.txt &
  sleep 1
  ${SENDERS[${s}]} > /dev/null 2>&1
  wait
  printf '  %-24s captured=%s\n' "${s}" "$(grep -c UDP /tmp/cap.txt)"
  sleep 1
done

echo "== Scapy SYN to 192.168.77.1:8080; what the guest kernel does with the SYN-ACK"
timeout 6 tcpdump -nni enp0s3 -c 3 'tcp port 8080' 2> /dev/null &
sleep 1
python3 -c '
from scapy.all import IP, TCP, sr1, conf
conf.verb = 0
r = sr1(
    IP(dst="192.168.77.1") / TCP(sport=40001, dport=8080, flags="S", seq=1000),
    timeout=2,
)
print("  scapy got:", r[TCP].flags if r else None)
'
wait
