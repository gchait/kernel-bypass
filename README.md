# What does bypassing the kernel actually bypass?

The programs, measurements and research notes behind
[the post](https://guyc.at/blog/kernel-bypass/), which has the findings.

## Results

| Measurement                                                       | File in `results/`    |
| ----------------------------------------------------------------- | --------------------- |
| Packets per second for each sender, Scapy to DPDK                 | `tx_pps.txt`          |
| io_uring batch and SQPOLL senders                                 | `tx_pps_io_uring.txt` |
| masscan as an AF_PACKET sender                                    | `tx_pps_masscan.txt`  |
| Which nftables hooks and tcpdump still see each sender            | `visibility.txt`      |
| DPDK unbinding the NIC from the kernel, and its idle polling core | `dpdk.txt`            |
| vDSO clock reads and futex locks against real system calls        | `syscall_skip.txt`    |
| Where Scapy's time goes (system calls and a Python profile)       | `scapy_profile.txt`   |
| CPU per gigabyte for TCP, TLS 1.3 over TCP and QUIC (quic-go)     | `quic_cpu.txt`        |

## Layout

`guest/` has the programs that run in the test VM, and `scripts/` runs them from the
host: `lab.py` boots the VM, and the other scripts write the tables in `results/`.
`research_notes.md` has findings from the research that the post doesn't use.

## Lab

The guest is Fedora 45 under KVM, on kernel 7.3.8 after `dnf upgrade`. Its second
virtio-net NIC sits on the host tap `kbtap0`, backed by vhost-net, with
`disable-legacy=on,iommu_platform=on`, because virtio_net allows AF_XDP zero-copy only
when the device uses the DMA API. The UMEM also needs headroom for the virtio header.
Frames go to 192.168.77.3, whose neighbor entry points at a MAC nobody owns, so the host
counts each one on `kbtap0` and drops it. The guest has these packages:

```text
ethtool python3-scapy xdp-tools libxdp-devel libbpf-devel gcc clang llvm bpftool dpdk dpdk-tools dpdk-devel tcpdump
nftables strace perf golang sysstat pciutils kernel-modules-extra liburing-devel masscan bc
```

`vm/` is gitignored. Create the key with
`ssh-keygen -q -t ed25519 -N '' -f vm/keys/id_ed25519`, and put
`Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2` (from
[Fedora's cloud images](https://download.fedoraproject.org/pub/fedora/linux/releases/45/Cloud/x86_64/images/),
checked against its CHECKSUM file) in `vm/images/`.

## Caveats

- Senders are pinned to guest CPU 1. The `tx_pps*.txt` tables count all busy guest
  cores, so io_uring SQPOLL's second core shows up.
- The Scapy figures come from Fedora's python3-scapy 2.7.0, but the source links in the
  notes and the post point at v2.8.0.
- The futex counts in `syscall_skip.txt` were taken under strace, which changes thread
  scheduling.
