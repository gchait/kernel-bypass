#!/bin/bash
# Run masscan as fast as it will go (SYNs to port 80 across 10.0.0.0/8, every frame to
# the sink MAC), pinned like the other senders, and report enp0s3's own transmit counter
# over the middle SECONDS-4 seconds, skipping startup and exit.
# usage: masscan.sh SECONDS
secs=${1}
c=/sys/class/net/enp0s3/statistics/tx_packets
taskset -c 1 masscan 10.0.0.0/8 -p80 --rate 100000000 --adapter enp0s3 \
  --adapter-ip 192.168.77.2 \
  --router-mac 02-00-00-00-00-99 --wait 0 > /dev/null 2>&1 &
pid=${!}
sleep 2
before=$(cat "${c}")
sleep $((secs - 4))
sent=$(($(cat "${c}") - before))
kill -9 "${pid}"
wait "${pid}" 2> /dev/null
echo "sent=${sent} pps=$((sent / (secs - 4)))"
