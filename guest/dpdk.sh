#!/bin/bash
# Hand the test NIC to DPDK (vfio-pci in no-IOMMU mode), then:
#   1. show the kernel no longer has the interface,
#   2. transmit the same 60-byte frame with testpmd's txonly mode on one core for
#      SECONDS,
#   3. measure the polling core's CPU use with no traffic at all (rxonly mode),
# and give the NIC back to the kernel.
# usage: dpdk.sh SECONDS
set -u
secs=${1}
pci=0000:00:03.0
dpdk-hugepages.py --setup 1G
modprobe vfio enable_unsafe_noiommu_mode=1
modprobe vfio-pci
echo "before: $(ip -br link | awk '{print $1}' | tr '\n' ' ')"
# dpdk-devbind refuses an interface the routing table still uses
ip addr flush dev enp0s3
ip link set enp0s3 down
dpdk-devbind.py -b vfio-pci "${pci}"
echo "after:  $(ip -br link | awk '{print $1}' | tr '\n' ' ')"
dpdk-devbind.py -s | grep -A1 'DPDK-compatible driver' | tail -1

common=(-l "0,1" -a "${pci}" --log-level=lib.eal:error -- --nb-cores=1 --rxq=1 --txq=1)
# testpmd exits when stdin closes, so sleep holds it open for the run.
sleep "${secs}" | dpdk-testpmd "${common[@]}" --forward-mode=txonly --txpkts=60 \
  --eth-peer=0,02:00:00:00:00:99 --tx-ip=192.168.77.2,192.168.77.3 --tx-udp=40000,9 \
  --auto-start \
  > /tmp/txonly.log 2>&1
grep -E 'TX-packets' /tmp/txonly.log | tail -1

sleep 12 | dpdk-testpmd "${common[@]}" --forward-mode=rxonly \
  --auto-start > /tmp/rxonly.log 2>&1 &
sleep 4
echo "idle polling core (no traffic), CPU 1 busy %:"
mpstat -P 1 5 1 | awk '/Average/ && $2 == "1" {print 100 - $NF}'
wait

dpdk-devbind.py -b virtio-pci "${pci}"
sleep 2
bash /root/kb/net.sh
echo "returned: $(ip -br link | awk '{print $1}' | tr '\n' ' ')"
