"""A Fedora 45 KVM guest with a second virtio-net NIC on a host tap device, kbtap0, backed by vhost-net.

Packets the guest sends on that NIC arrive on kbtap0, so the host's receive counter for kbtap0 measures every transmit
method the same way, including DPDK, which takes the NIC away from the guest kernel.

    lab.py up               boot the guest and create kbtap0 (192.168.77.1/24 on the host)
    lab.py run 'cmd'        run a command in the guest as root
    lab.py push SRC         copy a local file into /root/kb in the guest
    lab.py down             power off the guest and delete kbtap0
"""

import shlex
import subprocess
import sys
from pathlib import Path

from vm import KEY, ROOT, VM

IMAGE = ROOT / "images/Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2"
STATE = ROOT / "run/lab/ssh_port"
TAP = "kbtap0"
MAC = "52:54:00:77:00:02"


def sudo(*args, check=True):
    return subprocess.run(
        ["sudo", "-n", *args], check=check, capture_output=True, text=True
    )


def ssh(cmd):
    port = STATE.read_text().strip()
    return subprocess.run(
        [
            "ssh",
            "-q",
            "-i",
            str(KEY),
            "-p",
            port,
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-o",
            "BatchMode=yes",
            "op@127.0.0.1",
            "sudo bash -c " + shlex.quote(cmd),
        ],
        check=False,
    )


def up():
    sudo("ip", "tuntap", "add", "dev", TAP, "mode", "tap", "multi_queue", check=False)
    sudo("ip", "addr", "replace", "192.168.77.1/24", "dev", TAP)
    sudo("ip", "link", "set", TAP, "up")
    extra = [
        "-netdev",
        f"tap,id=n1,ifname={TAP},script=no,downscript=no,vhost=on,queues=2",
        "-device",
        f"virtio-net-pci,netdev=n1,mac={MAC},mq=on,vectors=6,disable-legacy=on,iommu_platform=on",
    ]
    vm = VM("lab", IMAGE, memory=8192, disk="40G", smp=4, extra=extra)
    STATE.write_text(str(vm.ssh_port))
    vm.httpd.shutdown()
    print("up, ssh port", vm.ssh_port)


def down():
    ssh("systemctl poweroff")
    sudo("ip", "link", "del", TAP, check=False)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "up":
        up()
    elif action == "run":
        sys.exit(ssh(sys.argv[2]).returncode)
    elif action == "push":
        port = STATE.read_text().strip()
        sys.exit(
            subprocess.run(
                [
                    "scp",
                    "-q",
                    "-i",
                    str(KEY),
                    "-P",
                    port,
                    "-o",
                    "StrictHostKeyChecking=no",
                    "-o",
                    "UserKnownHostsFile=/dev/null",
                    sys.argv[2],
                    "op@127.0.0.1:/tmp/",
                ],
                check=False,
            ).returncode
            or ssh(
                f"mkdir -p /root/kb && mv /tmp/{Path(sys.argv[2]).name} /root/kb/"
            ).returncode
        )
    elif action == "down":
        down()
