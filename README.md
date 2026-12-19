# What does bypassing the kernel actually bypass?

Usually one layer, not the kernel. Reading the clock and taking an uncontended lock skip the system call. Scapy and
masscan skip the TCP/IP stack and keep everything below it. AF_XDP skips the device layer too, but the kernel's driver
still runs the card. DPDK takes the card away and leaves the kernel little more than memory protection. QUIC skips
nothing on the data path. The write-up is the post
[What does bypassing the kernel actually bypass?](https://guyc.at/blog/kernel-bypass/); this repository holds the
programs, measurements and sourced research behind it.

## Results

All runs used the lab below, one guest core per sender and 64-byte frames counted on the host. Rates and timings are
medians of three runs.

| Measurement                                                       | File in `results/`    |
| ----------------------------------------------------------------- | --------------------- |
| Packets per second from Scapy to DPDK, 70 to 5.5 million          | `tx_pps.txt`          |
| io_uring batch and SQPOLL senders                                 | `tx_pps_io_uring.txt` |
| masscan as an AF_PACKET sender                                    | `tx_pps_masscan.txt`  |
| Which nftables hooks and tcpdump still see each sender            | `visibility.txt`      |
| DPDK unbinding the NIC from the kernel, and its idle polling core | `dpdk.txt`            |
| vDSO clock reads and futex locks against real system calls        | `syscall_skip.txt`    |
| Where Scapy's time goes (system calls and a Python profile)       | `scapy_profile.txt`   |
| CPU per gigabyte for TCP, TLS 1.3 over TCP and QUIC (quic-go)     | `quic_cpu.txt`        |

## Layout

- `guest/` holds the programs that run inside the test VM: transmit senders (`udp_send.c`, `packet_send.c`,
  `xsk_send.c`, `uring_send.c`, `py_send.py`, `masscan.sh`, `dpdk.sh`), the vDSO and futex timer (`syscall_skip.c`), the
  kernel-visibility demo (`demo.sh`), the test NIC setup (`net.sh`) and the QUIC/TLS/TCP CPU benchmark (`quicbench/`).
- `scripts/` drives them from the host: `lab.py` boots the VM, and `tx_bench.py`, `quic_bench.py` and `syscall_bench.sh`
  write the tables in `results/`.
- `research_notes/` holds the sourced findings, one file per topic, and `reports/` the synthesis written before the
  measurements. Every fact there carries the URL it came from and a quote.

## Lab

A Fedora 45 KVM guest (kernel 7.3.8 after `dnf upgrade`) with a second virtio-net NIC on the host tap `kbtap0`, backed
by vhost-net, with `disable-legacy=on,iommu_platform=on`: virtio_net only allows AF_XDP zero-copy when the device uses
the DMA API, and the UMEM needs headroom for the virtio header. Frames go to 192.168.77.3, a neighbor entry pointing at
a MAC nobody owns, so the host counts each one on `kbtap0` and drops it. Guest packages:

```text
ethtool python3-scapy xdp-tools libxdp-devel libbpf-devel gcc clang llvm bpftool dpdk dpdk-tools dpdk-devel tcpdump
nftables strace perf golang sysstat pciutils kernel-modules-extra liburing-devel masscan bc
```

`vm/` is gitignored. Recreate the key with `ssh-keygen -q -t ed25519 -N '' -f vm/keys/id_ed25519`, and put
`Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2` (from the Fedora 45 Cloud download page, checked against its CHECKSUM
file) in `vm/images/`.

## Caveats

- Absolute packet rates come from a virtual NIC; the ratios carry over, the totals don't. DPDK's rate is the host's
  vhost-net limit: 95% of its transmit attempts found the ring full.
- Senders are pinned to guest CPU 1; the `tx_pps*.txt` tables report total guest cores busy, which shows io_uring
  SQPOLL's second core.
- Scapy figures are from Fedora's python3-scapy 2.7.0; the source links in the notes and the post point at v2.8.0.
- The futex counts in `syscall_skip.txt` are under strace, which changes thread scheduling; the contended count varied
  from about 3,800 to 19,400 per 20 million operations between runs.
- quic-go uses UDP GSO but not GRO; loopback MTU (65536 or 1500) made no difference to any case.
