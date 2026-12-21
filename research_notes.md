# Research notes

Findings from the research for [the post](https://guyc.at/blog/kernel-bypass/) that it
doesn't use, checked on December 8, 2026.

## Earlier writing

- Arrakis (OSDI 2014) put the split in its title, "The Operating System is the Control
  Plane": the kernel configures SR-IOV and the IOMMU and stays off the data path. It
  reports "2-5× in latency and 9× in throughput for a popular persistent NoSQL store
  relative to a well-tuned Linux implementation."
  ([paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf))
- Irene Zhang's 2019 post, the precursor to Demikernel, lists what bypass makes
  applications rebuild: "DPDK provides no flow or congestion control."
  ([blog](https://irenezhang.net/blog/2019/05/21/demikernel.html))
- Cloudflare's partial bypass takes one receive queue, and "the kernel retains the
  ownership of the network card." It also names PMTU probing, "critical when a user is
  behind an ICMP black hole," among the kernel TCP features it would lose.
  ([Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/))
- A 2026 Ceph prototype has an AMD iGPU build NVMe commands and ring the drive's
  doorbells, while a kernel module "handles the privileged glue: pinning queue memory."
  ([Ceph blog](https://ceph.io/en/news/blog/2026/for-whom-the-door-bell-tolls/))
- LWN called XDP "an attempt to win those users back" from userspace stacks.
  ([LWN](https://lwn.net/Articles/750845/))
- Hacker News has the misconception in so many words: "DPDK completely bypasses the
  kernel and userspace directly talks with the network adapter"
  ([HN 18693676](https://news.ycombinator.com/item?id=18693676)), and another comment
  notes "DPDK unbinds the driver so the PTP subsystem does not work"
  ([HN 49026476](https://news.ycombinator.com/item?id=49026476)). The 88 HN stories for
  "kernel bypass" are all about networking
  ([search](https://hn.algolia.com/api/v1/search?query=kernel%20bypass&tags=story&hitsPerPage=30)).

## DPDK, AF_XDP, RDMA and SPDK

- Not every DPDK driver takes the card. With the bifurcated mlx5 driver, "the NIC is
  controlled by the kernel, while the data path is performed by the PMD," and "Linux
  control tools (ethtool, iproute and more) can operate on the same network interfaces."
  ([DPDK drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html),
  [mlx5](https://doc.dpdk.org/guides/nics/mlx5.html))
- DPDK needs hugepages: "Without hugepages, high TLB miss rates would occur with the
  standard 4k page size."
  ([requirements](https://doc.dpdk.org/guides/linux_gsg/sys_reqs.html))
- On a 2018 testbed, one core dropped 43.5 Mpps with DPDK, 24 Mpps with XDP, and 4.8
  Mpps through the Linux stack (1.8 with conntrack). DPDK also took a core for control
  tasks. These are in-kernel XDP drops, not AF_XDP.
  ([XDP paper](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf))
- In Linux v7.4-rc6, the drivers that set the AF_XDP zero-copy flag or implement its
  wakeup call are i40e, ice, ixgbe, igb, igc, idpf, mlx5, nfp, octeontx2, gve, fec,
  dpaa2, stmmac, icssg, tsnep and virtio_net, plus netkit with the wakeup only. veth
  supports native XDP but not zero-copy.
  ([drivers/net](https://github.com/torvalds/linux/tree/v7.4-rc6/drivers/net),
  [veth.c](https://github.com/torvalds/linux/blob/v7.4-rc6/drivers/net/veth.c))
- With `need_wakeup`, an AF_XDP sender still has to make a system call when "the kernel
  needs to be explicitly woken up."
  ([AF_XDP](https://docs.kernel.org/networking/af_xdp.html))
- RDMA's kernel module "manages pinning and unpinning memory regions." Soft-RoCE (rxe)
  is itself a kernel driver, so it demonstrates the verbs API but not the bypass.
  ([verbs](https://docs.kernel.org/infiniband/user_verbs.html),
  [rxe](https://github.com/linux-rdma/rdma-core/blob/master/Documentation/rxe.md))
- io_uring NVMe passthrough matched SPDK at 10M IOPS on two drives with two cores. On
  one core, SPDK still saturated both drives, passthrough reached 6M and the block layer
  4.4M. SPDK "maps the entire PCI bar to a single application" and "can operate only in
  polled mode." ([FAST '24](https://www.usenix.org/system/files/fast24-joshi.pdf))
- io_uring's `SQPOLL` moves the polling into a kernel thread that lets an application
  "issue I/O without ever context switching into the kernel."
  ([io_uring_setup(2)](https://man7.org/linux/man-pages/man2/io_uring_setup.2.html))
- io_uring zero-copy receive is the opposite trade: "the packet headers are processed by
  the kernel TCP stack as normal," and only the payload lands in userspace memory.
  ([docs](https://docs.kernel.org/networking/iou-zcrx.html))

## Scapy and raw sockets

- On loopback, Scapy switches to an `AF_INET` raw socket
  ([interfaces.py](https://github.com/secdev/scapy/blob/v2.8.0/scapy/interfaces.py#L63-L73)),
  where the kernel still routes the packet and fills in the checksum and total length
  ([raw(7)](https://man7.org/linux/man-pages/man7/raw.7.html)).
- `PACKET_QDISC_BYPASS` skips the qdisc, but `packet_xmit()` still runs the netfilter
  egress hook when one is active.
  ([af_packet.c](https://github.com/torvalds/linux/blob/master/net/packet/af_packet.c))
- Scapy 2.8.0 defines `PACKET_RX_RING` but never uses a ring buffer, so each packet is
  one `send()` system call
  ([source](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L91-L115)).
  For speed it hands off to tcpreplay through `sendpfast()`
  ([sendrecv.py](https://github.com/secdev/scapy/blob/v2.8.0/scapy/sendrecv.py#L528-L560)).
- A SANS measurement over Wi-Fi got 237 packets per second from a `send()` loop and
  1,021 from one `sendp(count=42000)` call.
  ([SANS ISC](https://isc.sans.edu/diary/31216))
- Packet and raw sockets both need `CAP_NET_RAW`
  ([packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)). Scapy's docs only
  say to run it as root.

## QUIC

- Google found that per-packet logging in userspace exposed "a decade-old Cubic
  quiescence bug," whose fix cut QUIC's retransmissions by about 30% and its CPU use by
  about 17%. A one-bit change to a header flag in 2016 caused "pathological packet loss
  for users behind one brand of firewall."
  ([Google](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf))
- RFC 8546 calls QUIC "the first IETF-defined transport protocol to take care of the
  minimization of its own wire image to prevent ossification."
  ([RFC 8546](https://www.rfc-editor.org/rfc/rfc8546.txt))
- In Chrome, QUIC fell behind HTTP/2 above about 500 Mbps and was 45.2% slower at 1
  Gbps. ([WWW '24](https://arxiv.org/abs/2310.09423))
- Fastly took quicly from 196 to 464 Mbit/s on one throttled core, against 466 for TLS
  1.3 over TCP, by acknowledging every tenth packet instead of every second, using GSO
  and sending larger packets.
  ([Fastly](https://www.fastly.com/blog/measuring-quic-vs-tcp-computational-efficiency))
- The UDP GSO patch went from 876 to 2,139 MB/s at the same total CPU cycles, with 17
  times fewer calls. ([patch](https://lwn.net/Articles/752184/))
- quic-go uses GSO only on kernel 5.0 and newer, and recommends raising
  `net.core.rmem_max` and `wmem_max` to 7340032.
  ([quic-go](https://quic-go.net/docs/quic/optimizations/))
- Running QUIC stacks over DPDK sped some up to three times and one no further, and the
  authors concluded "offloading techniques can reach similar performance if offered by
  the system."
  ([NOMS 2026](https://www.net.in.tum.de/fileadmin/bibtex/publications/papers/spaethj-noms2026.pdf))
- Linux's in-kernel QUIC keeps the TLS handshake in userspace through tlshd. Its cover
  letter lists letting kernel subsystems such as SMB and NFS run over QUIC first among
  its goals.
  ([v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8))
- Windows already runs QUIC in its kernel as `msquic.sys`, for HTTP.sys and SMB
  ([msquic](https://github.com/microsoft/msquic/blob/main/docs/Platforms.md)). SMB
  clients still try TCP first
  ([Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-over-quic)).

## Graphics

- The kernel's sync objects exist mainly "to implement Vulkan fences and semaphores,"
  and the DRM scheduler holds back a job that would exceed its credit limit.
  ([DRM memory management](https://docs.kernel.org/gpu/drm-mm.html))
- Intel's xe driver leaves dependency tracking to userspace but still revalidates
  buffers the kernel evicted on every submission.
  ([xe](https://docs.kernel.org/gpu/xe/xe_cs.html))
- Any process that can open a render node gets GPU access; access control is plain file
  permissions. ([DRM uAPI](https://docs.kernel.org/gpu/drm-uapi.html))
- Windows freezes a Direct3D 12 process that goes over its memory budget.
  ([residency](https://learn.microsoft.com/en-us/windows/win32/direct3d12/residency))
- Hardware-accelerated GPU scheduling moved scheduling to a processor on the GPU, while
  "Windows continues to control prioritization." It shipped off by default in 2020.
  ([DirectX blog](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/))
- With amdgpu user queues, the kernel still validates each queue's descriptor and GPU
  addresses, owns a protected fence that user queues can only read, and enables the
  feature per chip (`user_queue=-1`, "ASIC specific default").
  ([user queues](https://docs.kernel.org/gpu/amdgpu/userq.html),
  [parameters](https://docs.kernel.org/gpu/amdgpu/module-parameters.html))
- Windows user-mode submission covers rendering and compute only; presentation still
  goes through the kernel.
  ([Microsoft Learn](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission))
- Under WSL2 there is no DRM driver for the GPU. `/dev/dxg` takes ioctls that "closely
  mimic" Windows' kernel calls and forwards them over VMBus to the host, and Vulkan runs
  through Mesa's Dozen on top of Direct3D 12.
  ([DirectX blog](https://devblogs.microsoft.com/directx/directx-heart-linux/),
  [Mesa](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/14766))
