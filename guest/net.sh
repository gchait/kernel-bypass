#!/bin/bash
# Configure the test NIC: unmanaged by NetworkManager, 192.168.77.2/24, and a static
# neighbor for the sink address 192.168.77.3, whose MAC no host owns, so the host's
# kbtap0 counts each frame and then discards it.
set -e
nmcli device set enp0s3 managed no 2> /dev/null || true
ip link set enp0s3 up
ip addr replace 192.168.77.2/24 dev enp0s3
ip neigh replace 192.168.77.3 lladdr 02:00:00:00:00:99 dev enp0s3 nud permanent
