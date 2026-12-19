# Kernel bypass keeps the kernel in charge

The thesis holds, but it needs two amendments before it can carry the post. In every mechanism researched, the kernel
keeps device setup, memory and DMA isolation, and failure recovery, while the per-operation fast path moves to
userspace. RDMA's kernel documentation and DPDK's bifurcated-driver documentation state that split almost word for word.
The first amendment: "control path" means resource setup and isolation (binding, IOMMU, page tables, pinning, reset),
not network or device configuration. Once DPDK or SPDK unbinds a device, the kernel has no netdev or block device left
to configure. The second amendment: Scapy/raw sockets and QUIC do not bypass the kernel's data path at all. Every packet
goes through a kernel socket. What they bypass is the kernel's protocol logic (Scapy) or the kernel's release cycle and
middleboxes (QUIC). GPU APIs sit between the two groups. Vulkan and D3D12 remove driver overhead, not the kernel, and
true kernel-free submission exists only as amdgpu user queues and a prerelease Windows feature. The second half of the
thesis, that the reason for bypassing decides what is given up, is the stronger and more original claim: QUIC traded CPU
for deployability, Scapy traded speed for hackability, and DPDK traded tooling, sharing and isolation for packets per
second. The unified frame looks uncrowded. The control/data split is a decade-old research idea, but no source found
puts GPU, raw sockets, QUIC and DPDK/SPDK/RDMA in one taxonomy for a general reader.

## RDMA and DPDK's bifurcated driver state the thesis outright

The cleanest primary evidence comes from the kernel and DPDK docs. The kernel's verbs doc says "Fast path operations are
typically performed by writing directly to hardware registers mmap()ed into userspace", while "Userspace communicates
with the kernel for slow path, resource management operations" and ib_uverbs "manages pinning and unpinning memory
regions" ([kernel user_verbs](https://docs.kernel.org/infiniband/user_verbs.html)). DPDK's bifurcated model, used by
mlx5, says "the NIC is controlled by the kernel, while the data path is performed by the PMD", and ethtool and iproute
keep working on the same interface ([DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html);
[DPDK mlx5](https://doc.dpdk.org/guides/nics/mlx5.html)). The research version of the claim is **Arrakis (OSDI 2014),
subtitled "The Operating System is the Control Plane"**, which removes "the kernel from the I/O data path without
compromising process isolation" by having the kernel configure SR-IOV and the IOMMU
([Arrakis](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)).

Most DPDK deployments do something different, and this is where the premise needs care. Most NICs must be "unbound from
the kernel driver" and rebound to vfio-pci, which DPDK recommends "in all cases"
([DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)). After that the kernel netdev is gone,
so tcpdump, iptables and `ip` have nothing to attach to. The kernel's remaining role is PCI enumeration, VFIO/IOMMU DMA
mappings, hugepages and the process itself. VFIO exists precisely because device DMA "imposes the greatest risk to the
overall system integrity" ([kernel VFIO](https://docs.kernel.org/driver-api/vfio.html)). DPDK calls UIO "inherently
unsafe due to this method lacking IOMMU protection", and no-IOMMU VFIO is equally unsafe
([DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)). So the accurate sentence is that the
kernel keeps the _isolation_ control path, and on a fully unbound device nothing else.

SPDK is DPDK's storage twin. Once SPDK rebinds the device, "/dev/nvme0n1 will disappear", mounted filesystems "will also
be removed" and "the entire kernel block storage stack is no longer involved"
([SPDK](https://spdk.io/doc/userspace.html)). The FAST '24 I/O Passthru paper is the best evidence on cost versus gain.
**io_uring NVMe passthrough matched SPDK at 10M IOPS on two drives with two cores. On a single core SPDK still saturated
both drives while passthrough reached 6M and the block path 4.4M.** SPDK pays for that efficiency with exclusive
ownership: it "maps the entire PCI bar to a single application", struggles with multi-tenancy and "can operate only in
polled mode" ([Joshi et al., FAST '24](https://www.usenix.org/system/files/fast24-joshi.pdf)).

AF_XDP fits the thesis better than DPDK does, but its designers frame it as the opposite of bypass. The XDP paper says
the approach "is the opposite of kernel bypass": the kernel stays "in control of the hardware, thus preserving the
management interface and the security guarantees"
([XDP, CoNEXT 2018](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)). The
driver stays bound and a BPF program chooses per packet between the socket and the normal stack. Userspace only lends
buffers through the FILL and COMPLETION rings, and when `need_wakeup` is set it still has to make a syscall to kick the
driver ([kernel AF_XDP](https://docs.kernel.org/networking/af_xdp.html)). HN shows both labels ("XDP does not bypass the
kernel" and "bypass the kernel entirely with DPDK, a 'smart' NIC, or XDP")
([HN 38376770](https://news.ycombinator.com/item?id=38376770);
[HN 23195006](https://news.ycombinator.com/item?id=23195006)). The post should place AF_XDP on a spectrum rather than in
a yes/no bucket.

The one same-testbed packet comparison opened is old. In 2018, single-core drop rates were **DPDK 43.5 Mpps, XDP 24
Mpps, and the Linux stack 4.8 Mpps raw or 1.8 Mpps with conntrack**. DPDK burned 100% CPU across the whole range and
reserved one core for control tasks
([XDP paper](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)). The XDP
figures are in-kernel XDP_DROP, not AF_XDP delivery, so they should not be framed as AF_XDP versus DPDK. No 2025-2026
primary comparison was found.

## Scapy and QUIC bypass logic and politics, not the data path

Scapy is the clearest case of the premise overreaching. On native Linux, Scapy v2.8.0 uses **AF_PACKET/SOCK_RAW for
everything, L3 `send()` included**. It does its own route lookup from a table it reads out of the kernel over rtnetlink,
builds the Ethernet header itself, and calls `fd.send()` once per packet
([scapy/arch/linux@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L316-L380)). That
skips the kernel's TCP/UDP and IP output path (routing, neighbor resolution, `ip`/`inet` netfilter hooks). It does not
skip the device layer. `packet_xmit()` calls `dev_queue_xmit()`, which runs the netfilter egress hook, tc egress, the
qdisc and the taps tcpdump uses before the NIC driver
([af_packet.c](https://github.com/torvalds/linux/blob/master/net/packet/af_packet.c);
[dev.c](https://github.com/torvalds/linux/blob/master/net/core/dev.c)). Even `PACKET_QDISC_BYPASS` still runs the egress
netfilter hook when it is active. That the IP-level OUTPUT chain misses AF_PACKET frames is inferred from this call
chain; no doc says it in one sentence. On loopback Scapy switches to AF_INET raw sockets, where the kernel still fills
checksum and length and routes the packet ([raw(7)](https://man7.org/linux/man-pages/man7/raw.7.html);
[Scapy troubleshooting](https://scapy.readthedocs.io/en/latest/troubleshooting.html)).

Receive is where "bypass" breaks down visibly. Packet sockets get a copy "before they are passed to the protocols
implemented in the kernel", and the kernel stack still processes the original
([packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)). That is why Scapy's FAQ says the kernel answers a
Scapy-crafted SYN-ACK with RST: "The kernel is not aware of what Scapy is doing behind his back"
([Scapy troubleshooting](https://scapy.readthedocs.io/en/latest/troubleshooting.html)). Scapy also gives up speed for
its reason (hackability): it is "not designed to be blazing fast"
([Scapy usage](https://scapy.readthedocs.io/en/latest/usage.html)), has no PACKET_MMAP ring, and reopens a socket on
each `send()` call. One informal measurement on Wi-Fi gave **about 237 pps for a `send()` loop and 1,020 pps for
`sendp(count=...)`** ([SANS ISC](https://isc.sans.edu/diary/31216)). Scapy is slow because of Python and one syscall per
packet, not because of the kernel layers it skips. AF_PACKET and AF_INET raw sockets both still need `CAP_NET_RAW`
([packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)).

QUIC is the best illustration of "the reason decides the cost". Google built it "as a user-space transport with UDP as a
substrate" so changes could ship "at application update timescales", and encrypted its headers to limit "ossification of
the protocol by middleboxes"
([Langley et al., SIGCOMM 2017](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)).
The IAB calls it the first IETF transport to minimize its wire image against ossification
([RFC 8546](https://www.rfc-editor.org/rfc/rfc8546.txt)). What QUIC bypasses is the kernel's release cycle and middlebox
parsers; it still uses the kernel's full UDP path. The price was CPU. Google first measured **3.5x the server CPU of
TLS/TCP, cut to about 2x** with optimizations that included the kernel's own PACKET_RX_RING
([Google paper](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)). A WWW '24
study found QUIC up to **45.2% slower than HTTP/2 at 1 Gbps in Chrome** and traced it to receivers not using UDP GRO and
to userspace ACK handling ([arXiv 2310.09423](https://arxiv.org/abs/2310.09423)).

The data points against "userspace is the cost" are strong enough to change the post's framing. Fastly brought quicly
from 196 Mbps to 464 Mbps against 466 Mbps for TLS 1.3 over TCP on a throttled single core, using fewer ACKs, GSO and
larger packets ([Fastly](https://www.fastly.com/blog/measuring-quic-vs-tcp-computational-efficiency)). Fastly's own "1%
faster" label conflicts with those raw numbers, so cite the Mbps. The opposite experiment is just as telling.
**In-kernel QUIC v19 reached 3.48 Gbit/s against 10.8 for kTLS** at 1500 MTU on a 100G NIC, and its author blames
missing GSO, an extra TX copy, header-protection crypto and longer headers, none of which is the user/kernel boundary
([v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)).
A NOMS 2026 paper that ran QUIC stacks over DPDK found up to 3x speedup in some stacks, none in one case, and concluded
"offloading techniques can reach similar performance if offered by the system"
([Späth et al.](https://www.net.in.tum.de/fileadmin/bibtex/publications/papers/spaethj-noms2026.pdf)). QUIC's cost is
per-packet work and missing offloads, not the user/kernel boundary.

### In-kernel QUIC as of December 8, 2026

**Linux does not have in-kernel QUIC in a released kernel.** On November 30, 2026, Paolo Abeni applied Xin Long's v19
series (parts 1-2 of 5, 15 patches: infrastructure and subcomponents) to netdev/net-next
([patchwork-bot reply](https://github.com/lore-kernel-org-archives/netdev.4/commit/4f773e26d6cdb7e040c304ee3f615f9fd94d1f25);
[commit 9c70f91796fe](https://github.com/kernelorg-mirror/linux_kernel_git_netdev_net-next/commit/9c70f91796fe175ff597a1811aec934a4be8ccf1)).
That commit is not in mainline, whose newest tag is v7.4-rc6 from December 6
([compare](https://github.com/torvalds/linux/compare/9c70f91796fe175ff597a1811aec934a4be8ccf1...v7.4-rc6)). Data
processing, socket APIs, docs and selftests (parts 3-5) come "in a subsequent patchset", and the module is labeled
EXPERIMENTAL
([v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)).
Headlines such as "Linux 7.5 is getting a native in-kernel QUIC stack"
([Hardware Busters](https://hwbusters.com/news/linux-7-5-is-getting-a-native-in-kernel-quic-stack-after-19-revisions/))
are projections. A 7.5 kernel with parts 1-2 alone could not carry application data over `IPPROTO_QUIC`. The design
follows the thesis exactly: the kernel takes the per-packet path and the TLS handshake stays in userspace via tlshd. Its
stated motivation is kernel consumers (SMB, NFS), not speed. **Windows already ships QUIC in its kernel** as
`msquic.sys` for HTTP.sys and SMB
([msquic Platforms.md](https://github.com/microsoft/msquic/blob/main/docs/Platforms.md)), and SMB over QUIC runs on
Windows Server 2025 and Windows 11, though clients still default to TCP
([Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-over-quic)).

## GPU APIs cut driver overhead, and real submission bypass is new

"Vulkan talks directly to the GPU" is the premise's weakest claim. Khronos and Microsoft describe low-level APIs as
moving work from the driver to the application: synchronization "is primarily the responsibility of the application",
core-layer validation "is minimal", and D3D12 offers "vastly reduced CPU overhead" because "your title is responsible
for its own memory management" ([Vulkan sync](https://docs.vulkan.org/spec/latest/chapters/synchronization.html);
[Vulkan fundamentals](https://docs.vulkan.org/spec/latest/chapters/fundamentals.html);
[What is Direct3D 12](https://learn.microsoft.com/en-us/windows/win32/direct3d12/what-is-directx-12-)). None of them
claims the kernel is gone. On Linux, the userspace Vulkan driver builds command buffers in GEM buffer objects and
submits each batch through a driver-specific ioctl. The kernel owns GPU virtual address spaces (drm_gpuvm), the DRM
scheduler with its credit-based flow control, syncobjs that "implement Vulkan fences and semaphores", eviction, hang
detection and reset, and render-node access control ([DRM memory management](https://docs.kernel.org/gpu/drm-mm.html);
[DRM uAPI](https://docs.kernel.org/gpu/drm-uapi.html)). Intel's xe still revalidates evicted buffers on every exec
([xe command submission](https://docs.kernel.org/gpu/xe/xe_cs.html)). On Windows, Dxgkrnl's VidMm and VidSch sit between
the user-mode and kernel-mode drivers
([WDDM architecture](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/windows-vista-and-later-display-driver-model-architecture)).
The kernel can freeze an over-budget D3D12 process
([D3D12 residency](https://learn.microsoft.com/en-us/windows/win32/direct3d12/residency)).

The post should say why the kernel transition rarely matters for graphics. Applications buffer a frame's commands so
they "submit just a few times per frame", and per-submission cost is amortized
([DirectX blog, HAGS](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/)). HAGS moved
high-frequency scheduling to a GPU-side processor while "Windows continues to control prioritization", which is a
control/data split inside the kernel's own scheduling. The 2020 post called HAGS off by default; its default as of
December 2026 was not established.

Real submission bypass exists and fits the thesis precisely. With **amdgpu user mode queues**, the application writes
packets into a ring and rings an MMIO doorbell, "bypassing IOCTL calls to the driver to submit work". The kernel still
validates the queue descriptor and GPU addresses at creation, preempts queues to migrate memory and update page tables,
and owns protected fences. Hang detection is weaker because "there are no kernel fences for most user queues"
([amdgpu userq](https://docs.kernel.org/gpu/amdgpu/userq.html)). Enablement is per-ASIC through `user_queue=-1` "auto
(ASIC specific default)" ([amdgpu module parameters](https://docs.kernel.org/gpu/amdgpu/module-parameters.html)). Which
ASICs default to user queues, and whether Mesa uses them by default, was not established. Windows documents the same
design (WDDM 3.2 user-mode work submission), but the page still says "under development" and keeps presentation on
kernel-mode submission
([Microsoft Learn](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission)). So
"GPU submission always goes through the kernel" is false as an absolute. "Setup, memory and recovery always go through
the kernel" holds.

**Resizable BAR belongs to a different axis and should not be called bypass.** GPUs normally expose a 256 MB VRAM window
for 32-bit compatibility. ReBAR lets the OS renegotiate the BAR so all of VRAM is CPU-addressable, and VidMm then "maps
CPU virtual addresses directly to this range"
([Resizable BAR support](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/resizable-bar-support)). It
changes how much VRAM the CPU can write directly, not who submits work. The kernel performs the renegotiation and the
mapping. In Vulkan terms it enlarges `DEVICE_LOCAL | HOST_VISIBLE` memory
([Vulkan memory](https://docs.vulkan.org/spec/latest/chapters/memory.html)); that link is an inference, not a vendor
statement. The real link to the thesis is that a doorbell is itself a slice of a mapped PCIe BAR. Mapped device memory
is what makes user queues possible, just as `mmap()`ed registers make RDMA's fast path possible.

## Premise corrections and how crowded the angle is

| Claim in the premise                                     | Verdict                 | Correct version                                                                                                                                                                                                             |
| -------------------------------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bypass keeps the kernel on the control path              | Holds with nuance       | It keeps _isolation and resource setup_ (IOMMU, page tables, pinning, reset). With vfio-pci/SPDK the netdev or block device disappears entirely                                                                             |
| DPDK has no kernel involvement                           | Wrong                   | VFIO, IOMMU, hugepages and link-status interrupts remain ([DPDK ethdev](https://doc.dpdk.org/guides/prog_guide/ethdev/ethdev.html)); misconception quotable on [HN 18693676](https://news.ycombinator.com/item?id=18693676) |
| AF_XDP is kernel bypass                                  | Needs nuance            | Its authors call XDP "the opposite of kernel bypass"; it bypasses the stack, not the driver                                                                                                                                 |
| Scapy bypasses the kernel                                | Wrong for the data path | It bypasses the IP/TCP layers only; device layer, qdisc, egress hooks and kernel RX all remain                                                                                                                              |
| QUIC is in userspace for speed / userspace makes it slow | Wrong both ways         | Userspace was for deployability; the cost is missing offloads, as in-kernel QUIC's 3x deficit to kTLS shows                                                                                                                 |
| Linux has in-kernel QUIC                                 | Not as of Dec 8, 2026   | Parts 1-2 in net-next, not mainline; data path and socket API still unposted; Windows ships `msquic.sys`                                                                                                                    |
| Vulkan/D3D12 talk directly to the GPU                    | Wrong as stated         | They remove driver validation and state tracking; submission is a kernel ioctl unless user queues are on                                                                                                                    |
| Resizable BAR is a kernel bypass                         | Wrong axis              | It enlarges a kernel-mapped CPU window into VRAM; it does not change submission                                                                                                                                             |

The angle is not crowded. The best-known popular explainer, Cloudflare's 2015 "Kernel bypass", is network-only and
organized by framework, not by which kernel role survives
([Cloudflare 2015](https://blog.cloudflare.com/kernel-bypass/)). Cloudflare's 2016 follow-up comes closest to "the
reason decides the cost": it lists lost tcpdump/netstat, hashlimits, ipsets and PMTU probing, and describes a partial
bypass where "the kernel retains the ownership of the network card"
([Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)). It does not state that as a
general rule. Irene Zhang's Demikernel precursor covers what RDMA and DPDK make applications rebuild
([Zhang 2019](https://irenezhang.net/blog/2019/05/21/demikernel.html)). The June 2026 Ceph post has a GPU ringing NVMe
doorbells with a kernel module for "privileged glue", but uses the terms informally
([Ceph blog](https://ceph.io/en/news/blog/2026/for-whom-the-door-bell-tolls/)). The 88 HN stories for "kernel bypass"
are all network-focused
([HN Algolia](https://hn.algolia.com/api/v1/search?query=kernel%20bypass&tags=story&hitsPerPage=30)). The post's
competition is Arrakis on the idea and Cloudflare on reach. Its contribution is the cross-domain table and the
reason-to-cost link. For Scapy and QUIC no quotable instance of the misconception was found, so the post should describe
it generically rather than attribute it.

## What the author's machine can measure, and what it must cite

The test box changes what a measurement means. Inside WSL2 every kernel step is paravirtualized. `/dev/dxg` is
Microsoft's dxgkrnl, whose ioctls "closely mimic" Windows D3DKMT calls and travel "over the VM Bus" to the host
([DirectX on WSL](https://devblogs.microsoft.com/directx/directx-heart-linux/)). Vulkan there is Mesa's Dozen, layered
over D3D12 ([mesa!14766](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/14766)). The NIC is a Hyper-V
synthetic device. The KVM guests are the better lab for the networking half because virtio-net is a real in-tree driver
target.

| Experiment                                                                             | Where                                                                                     | Feasible?                      | What it shows                                                                                                            |
| -------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| Scapy `send()` vs `sendp(count=)` pps, plus `perf`/`strace` syscall counts             | WSL2 or KVM guest                                                                         | Yes                            | Python and syscall-per-packet dominate; one socket per `send()` call                                                     |
| Scapy SYN gets kernel RST; tcpdump sees AF_PACKET TX; `ip` OUTPUT rule doesn't drop it | KVM guest (cleaner netfilter)                                                             | Yes                            | The kernel still runs alongside; device layer kept, IP layer skipped                                                     |
| AF_XDP copy vs zero-copy                                                               | KVM guest on virtio-net (sets `XSK_ZEROCOPY` in v7.4-rc6 source); veth for copy mode only | Yes, in the guest              | Kernel owns rings; `need_wakeup` syscalls ([veth.c](https://github.com/torvalds/linux/blob/v7.4-rc6/drivers/net/veth.c)) |
| AF_XDP on hv_netvsc                                                                    | WSL2                                                                                      | Not established                | hv_netvsc is not among the in-tree zero-copy drivers found                                                               |
| DPDK virtio PMD, unbinding the netdev, 100% core in `top`                              | KVM guest, vfio no-IOMMU ([DPDK virtio](https://doc.dpdk.org/guides/nics/virtio.html))    | Yes                            | netdev disappears; cost is a spinning core and unsafe DMA. Absolute pps meaningless in a VM                              |
| QUIC vs TCP+TLS CPU, GSO on/off (secnetperf, quiche, quic-go)                          | WSL2 loopback or KVM                                                                      | Yes                            | Per-packet and offload cost; loopback bypasses the NIC, so state it                                                      |
| In-kernel QUIC vs kTLS (lxin/quic + iperf fork)                                        | KVM guest with own kernel                                                                 | Yes, with an out-of-tree build | Kernel placement does not close the gap                                                                                  |
| Soft-RoCE verbs                                                                        | KVM guest                                                                                 | Yes for the API                | rxe is a kernel driver, so it demonstrates the verbs split, not bypass                                                   |
| GPU submit ioctl count vs frame batching (`strace` on `vkQueueSubmit`)                 | WSL2 via Dozen/`/dev/dxg`                                                                 | Partly                         | Batching amortizes the kernel; paravirtual path, don't generalize to native DRM. Check `vulkaninfo` driver first         |
| amdgpu user queues, Windows UM submission                                              | Neither                                                                                   | No                             | Needs native amdgpu hardware or a prerelease WDDM; cite docs                                                             |
| Resizable BAR                                                                          | Neither                                                                                   | No                             | Host firmware feature behind GPU-PV; cite Microsoft Learn                                                                |
| SPDK vs io_uring passthrough IOPS                                                      | Neither meaningfully                                                                      | No                             | Needs real NVMe drives; cite FAST '24                                                                                    |
| DPDK vs XDP line-rate Mpps                                                             | Neither                                                                                   | No                             | Needs a 100G NIC on bare metal; cite the XDP paper                                                                       |

These are judgments from the research, not tested runs. The ratios and mechanisms are reproducible on this box: syscall
counts, CPU per byte with GSO toggled, a netdev vanishing under DPDK, a spinning core, a kernel RST. Absolute throughput
is not, and the post should cite every absolute number from a source.

## Conclusion

The sharper thesis is: **every bypass keeps the kernel as the owner of memory, isolation and recovery, and moves out
whatever was the bottleneck for its reason.** DPDK and SPDK move out the per-packet and per-I/O path. RDMA and user
queues move out submission. Scapy moves out protocol logic, and QUIC moves out protocol evolution. That reading explains
why the kernel's counter-moves look the way they do. AF_XDP, io_uring passthrough, io_uring zero-copy Rx (where "packet
headers are processed by the kernel TCP stack as normal"
([kernel.org](https://docs.kernel.org/networking/iou-zcrx.html))), UDP GSO/GRO and in-kernel QUIC each try to remove the
bottleneck while keeping the isolation guarantee, with the kernel taking back as much of the data path as it can afford.

The strongest single datum for the post is in-kernel QUIC losing to kTLS by about 3x. It shows the cost was never where
the process ran. That makes "what does bypassing the kernel bypass?" more useful when answered as "which kernel job did
it stop needing?", and the post's table can be built from that question.
