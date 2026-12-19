# Existing writing on what kernel bypass actually bypasses

Facts as of December 8, 2026. Every quote below comes from a page that was opened and read. Hacker News comments were
read as full comment text through the HN Algolia API (`hn.algolia.com/api/v1/search`); the item URLs are given for
citation.

## 1. Well-known articles and talks: scope, domains and framing

### Takeaway

The best-known popular explainers (Cloudflare 2015/2016) are network-only and never use a control-path/data-path frame.
That frame does exist, explicitly, in academic work (Arrakis, OSDI 2014, "The Operating System is the Control Plane")
and in DPDK's own docs for the bifurcated driver. Nobody found states it as a general rule across network, storage and
GPU for a general reader.

### Cited Findings

**Cloudflare, "Kernel bypass"** (Marek Majkowski, September 7, 2015). Network only. It surveys PACKET_MMAP, PF_RING,
Snabbswitch, DPDK, netmap, Solarflare OpenOnload/EF_VI, the proposed bifurcated driver and SR-IOV VFs. No control/data
framing, no security discussion, no polling-cost discussion.

- Full takeover by some frameworks: "Snabbswitch, DPDK and netmap take over the whole network card, not allowing _any_
  traffic on that NIC to reach the kernel." — [Cloudflare](https://blog.cloudflare.com/kernel-bypass/)
- Partial bypass with EF_VI: "each EF_VI program is granted access to a dedicated RX queue, hidden from the kernel." The
  VF approach keeps "the PF device around to handle normal kernel work". —
  [Cloudflare](https://blog.cloudflare.com/kernel-bypass/)
- Its stated motivation is throughput: "the only way to squeeze more packets from our hardware is by working around the
  Linux kernel networking stack". — [Cloudflare](https://blog.cloudflare.com/kernel-bypass/)

**Cloudflare, "How to receive a million packets per second"** (Majkowski, June 16, 2015). Not about bypass. It stays
entirely in-kernel (UDP sockets, `recvmmsg`, `SO_REUSEPORT`, RSS/NUMA tuning) and does not mention kernel bypass. Useful
only as the "kernel tuned to its limit" baseline. —
[Cloudflare](https://blog.cloudflare.com/how-to-receive-a-million-packets/)

**Cloudflare, "Why we use the Linux kernel's TCP stack"** (Majkowski, July 7, 2016). This is the clearest popular
statement of what bypass gives up (see section 4). It describes Cloudflare's own "partial kernel bypass", where "the
kernel retains the ownership of the network card" and only one RX queue is bypassed. —
[Cloudflare](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)

**Arrakis: The Operating System is the Control Plane** (Peter, Li, Zhang, Ports, Woos, Krishnamurthy, Anderson, Roscoe;
OSDI 2014). Covers network and storage. It states the thesis's control/data split outright and adds protection:

- "Applications have direct access to virtualized I/O devices, allowing most I/O operations to skip the kernel entirely,
  while the kernel is re-engineered to provide network and disk protection without kernel mediation of every operation."
  — [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)
- "By leveraging hardware support to remove kernel mediation from the data plane, Arrakis can eliminate certain
  categories of overhead entirely". —
  [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)
- Conclusion: "remove the kernel from the I/O data path without compromising process isolation … The Arrakis kernel
  operates in the control plane, configuring the hardware to limit application misbehavior." The paper uses SR-IOV and
  the IOMMU for this. —
  [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)
- It reports "2-5× in latency and 9× in throughput for a popular persistent NoSQL store relative to a well-tuned Linux
  implementation." — [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)

**Irene Zhang, "The Case for a High-level Kernel-Bypass I/O Abstraction"** (May 21, 2019; precursor to Demikernel, SOSP
2021). Covers RDMA and DPDK only. It does not use control/data-plane terms. Its angle is what bypass makes applications
rebuild: "DPDK provides no flow or congestion control"; RDMA implements congestion control but not flow control; RDMA
apps "cannot run on" Intel NICs that lack RDMA. —
[Irene Zhang's blog](https://irenezhang.net/blog/2019/05/21/demikernel.html). HN threads on it:
[19981690](https://news.ycombinator.com/item?id=19981690) (2019),
[42214113](https://news.ycombinator.com/item?id=42214113) (2024, 36 comments).

**LWN, "Accelerating networking with AF_XDP"** (Jonathan Corbet, April 9, 2018). Frames XDP as the kernel's response to
user-space stacks: "The express data path (XDP) development effort is an attempt to win those users back." The interface
is "clearly intended for applications that prioritize packet-processing performance above convenience." Without the BPF
program and map, "an AF_XDP socket is unable to receive packets", so the kernel stays in the path. —
[LWN](https://lwn.net/Articles/750845/)

**DPDK documentation, "Linux Drivers"** (current). This is the most direct primary statement of the split: in the
bifurcated model, "the NIC is controlled by the kernel, while the data path is performed by the PMD directly on top of
the device." — [DPDK docs](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)

**Kyle Bader, "For whom the door-bell tolls"** (Ceph blog, June 11, 2026). Covers storage and GPU: an AMD iGPU builds
NVMe submission entries, rings doorbells and polls completions, while a companion kernel module "handles the privileged
glue: pinning queue memory" and "exporting GPU VRAM buffers for peer-to-peer DMA." It uses "control path" and "datapath"
informally ("No guest CPU in the datapath") but does not generalize. It describes itself as a prototype. —
[Ceph blog](https://ceph.io/en/news/blog/2026/for-whom-the-door-bell-tolls/)

**Hacker News landscape.** The HN Algolia story search for "kernel bypass" returns 88 hits. The top bypass stories are
BBC R&D "High Speed Networking: Open Sourcing our Kernel Bypass Work" (2018, 376 points,
[16986100](https://news.ycombinator.com/item?id=16986100)), GoDaddy "Kernel-Bypass Networking" (2019, 81 points,
[21757446](https://news.ycombinator.com/item?id=21757446)) and repeated Demikernel submissions. The Cloudflare "Kernel
Bypass (2015)" resubmission got 2 points. All are network-focused. —
[HN Algolia](https://hn.algolia.com/api/v1/search?query=kernel%20bypass&tags=story&hitsPerPage=30)

### Inferences

- The angle is not crowded for a general audience. The control/data split is a decade-old research idea (Arrakis 2014)
  and is in DPDK's docs, but the popular canon (Cloudflare) organizes bypass by technique (which framework takes the
  NIC), not by which kernel role is kept.
- Cloudflare's 2015 and 2016 posts already show the post's second claim, that the reason determines the cost, in
  practice without stating it: Cloudflare wanted to offload DDoS dropping, so it kept the kernel TCP stack and bypassed
  one queue.

### Gaps

- Brendan Gregg and Julia Evans: no article of theirs dedicated to kernel bypass was found. One Gregg page checked
  (DTrace for Linux 2016) does not mention it. A site search was not exhaustive.
- GoDaddy's 2019 "Kernel-Bypass Networking" post returned HTTP 403 and was not read. The Demikernel SOSP 2021 ACM page
  returned 403, and the IX paper (OSDI 2014) was not opened. Only a search result pointed to UIUC lecture slides stating
  IX separates control and data planes, so that is not citable here.
- A CACM article (cacm.acm.org/?p=100985) that a search result said moves "both device control and data planes into user
  space" returned 403. Unverified.

## 2. Does any existing article unify GPU APIs, raw-packet tools, DPDK/AF_XDP/RDMA/SPDK and QUIC under one frame?

### Takeaway

None was found. The closest are Arrakis (network plus storage, explicit control-plane kernel) and the 2026 Ceph post
(GPU plus NVMe, informal). No source was found that puts Vulkan/GPU submission, Scapy-style raw sockets and QUIC next to
DPDK/SPDK/RDMA, or that sorts them by what each keeps the kernel for.

### Cited Findings

- Arrakis spans network and storage data planes ("3.6 Network Data Plane Interface", "3.7 Storage Data Plane Interface")
  with one control plane. —
  [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)
- The Ceph post combines GPU and storage, with the kernel module kept for pinning and P2P export. —
  [Ceph blog](https://ceph.io/en/news/blog/2026/for-whom-the-door-bell-tolls/)
- Demikernel's precursor post spans RDMA and DPDK but not GPUs or SPDK. —
  [Irene Zhang's blog](https://irenezhang.net/blog/2019/05/21/demikernel.html)
- The Linux DRM docs split work between a kernel-mode driver (KMD) and a user-mode driver (UMD): "After a reset, KMD
  should reject new command submissions for affected contexts" and "After command submission, UMD should check if the
  submission was accepted or rejected." Render nodes allow access control "via basic file-system access-modes". This
  matches the GPU side of the thesis (the kernel arbitrates submission and memory; userspace builds the work), but the
  docs do not call it bypass. — [kernel.org DRM uAPI](https://docs.kernel.org/gpu/drm-uapi.html)

### Inferences

- The unified frame (GPU APIs, raw sockets, QUIC, DPDK/AF_XDP/RDMA/SPDK, each sorted by what it keeps) looks original.
  Raw sockets and QUIC are unlike the others: they don't bypass the kernel's data path at all. Each sends every packet
  through a kernel socket. They move protocol logic into userspace, which a "bypass" taxonomy could treat as a
  degenerate case.

### Gaps

- A search result mentioned NVIDIA DOCA GPUNetIO docs that describe a "CPU control path" and GPU "data-path functions".
  They were not opened, so this is unverified.
- The uGDS paper (arXiv 2610.30868, GPU direct storage from user space) was not opened.

## 3. Common misconceptions, with concrete examples

### Takeaway

"DPDK completely bypasses the kernel" is stated outright on HN and is easy to cite. "Scapy bypasses the kernel" and
"QUIC is faster because it's in userspace" did not turn up as quotable claims in searches. Primary sources that
contradict both are strong. For Vulkan, the "talks directly to the GPU" wording comes from Khronos's own marketing,
while the Vulkan docs say a driver remains.

### Cited Findings

#### "DPDK has no kernel involvement"

- "DPDK completely bypasses the kernel and userspace directly talks with the network adapter." — gpderetta, December 16,
  2018, [HN 18693676](https://news.ycombinator.com/item?id=18693676)
- "Kernel bypass in DPDK grants the application direct access to DMA buffers so that the kernel is no longer involved."
  — arghwhat, April 13, 2023, [HN 35563528](https://news.ycombinator.com/item?id=35563528)
- Counter-examples on the same site: "the low level kernel bypass code (eg dpdk, libfabric) depend on Linux to talk to
  the hw" — scrubs, October 10, 2026, [HN 50037793](https://news.ycombinator.com/item?id=50037793). "DPDK unbinds the
  driver so the PTP subsystem does not work." — CoreCppEngineer, July 23, 2026,
  [HN 49026476](https://news.ycombinator.com/item?id=49026476)
- Primary rebuttal: DPDK's recommended driver is a kernel driver. "VFIO is a robust and secure driver that relies on
  IOMMU protection," and "For DMA mapping of either external memory or hugepages, VFIO interface is used." —
  [DPDK docs](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html). Even the PMD guide keeps one interrupt: PMDs
  poll "without relying on interrupts (except for Link Status Change notifications)". —
  [DPDK ethdev guide](https://doc.dpdk.org/guides/prog_guide/ethdev/ethdev.html)

**"XDP/AF_XDP is kernel bypass"** (the reverse confusion)

- "XDP does not bypass the kernel hence eBPF is needed." — teleforce, November 22, 2023,
  [HN 38376770](https://news.ycombinator.com/item?id=38376770). "just bypass the kernel entirely with DPDK, a \"smart\"
  NIC, or XDP." — ra1n85, May 15, 2020, [HN 23195006](https://news.ycombinator.com/item?id=23195006). Both labels appear
  on the same site, and LWN shows the kernel's BPF program is required ([LWN](https://lwn.net/Articles/750845/)).

#### "Scapy bypasses the kernel"

- No quotable instance found. Scapy's own FAQ shows the opposite: Scapy sends through kernel sockets ("you need to build
  your packets one layer upper, using a PF_INET/SOCK_RAW socket instead of a PF_PACKET/SOCK_RAW"). Its TCP experiments
  break because the kernel's stack still runs alongside: "The kernel is not aware of what Scapy is doing behind its
  back. If Scapy sends a SYN, the target replies with a SYN-ACK and your kernel sees it, it will reply with a RST." —
  [Scapy troubleshooting](https://scapy.readthedocs.io/en/latest/troubleshooting.html). (Scapy specifics are covered in
  depth in the sibling note `scapy_raw_sockets.md`.)

#### "Vulkan talks directly to the GPU"

- The source is Khronos's own framing: game developers "want the responsibility and control to talk directly to the GPU"
  (Neil Trevett, via Architosh, 2015). This was seen only in a search summary; the page was not opened, so verify before
  citing.
- Primary correction: Vulkan is "designed to expose the GPU to application developers with a minimal level of
  abstraction provided by the device driver," and "does not require the driver to implement runtime error checking";
  "layer drivers" can sit "between the application and the native Vulkan driver." —
  [Vulkan docs, Vulkan essentials](https://docs.vulkan.org/samples/latest/samples/vulkan_basics.html). The kernel-mode
  driver still accepts or rejects every submission ([kernel.org DRM uAPI](https://docs.kernel.org/gpu/drm-uapi.html)).

#### "QUIC is faster because it's in userspace"

- No quotable instance found. In an LWN comment thread on QUIC offload, the claim made was a different one: "For
  servers, I think the best solution is kernel bypass" (DemiMarie). wtarreau rebutted it: "Not always. One of the
  difficulties you face in userland (unless you're running with realtime scheduling) is latency." —
  [LWN comment](https://lwn.net/Articles/1020813/) (May 12, 2025)
- Primary sources say userspace QUIC was chosen for deployability and costs performance:
  - QUIC was built "to enable rapid deployment and continued evolution of transport mechanisms." —
    [Google Research, QUIC SIGCOMM 2017](https://research.google/pubs/the-quic-transport-protocol-design-and-internet-scale-deployment/)
  - QUIC over UDP "allows QUIC implementations to live in user-space", so "browsers will be able to implement new
    protocol features and ship them to their users". Yet "Each of those system calls causes an expensive context switch
    between the application and the kernel". Cloudflare's fix was the kernel's own GSO and `sendmmsg()`. —
    [Cloudflare, January 8, 2020](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/)
  - QUIC "is usually implemented in user space, building on the existing UDP functionality offered by the kernel network
    stack. While this design decision enables fast development cycles, it comes at the cost of a high number of context
    switches". DPDK gave "a speedup reaching up to a factor of 3×", but "in one case performance did also not further
    increase", and "offloading techniques can reach similar performance if offered by the system". —
    [Späth et al., "Kernel Bypass Surgery", NOMS 2026](https://www.net.in.tum.de/fileadmin/bibtex/publications/papers/spaethj-noms2026.pdf)
  - LWN, "QUIC for the kernel" (Corbet, July 22, 2025): userspace was chosen because the developers "did not want to
    have to wait until operating-system kernels with QUIC support were widely distributed"; kernel implementations "hold
    the potential for better performance". In early tests in-kernel TLS reached nearly three times the in-kernel QUIC
    throughput. — [LWN](https://lwn.net/Articles/1029851/)

### Inferences

- The post can use the HN DPDK quotes as real examples of misconception 3. For Scapy and QUIC it is safer to describe
  the misconception generically ("a common assumption") and correct it with the primary sources above. Searches found no
  citable statement of either.
- QUIC is the cleanest example of "the reason decides the cost": it moved protocol logic out of the kernel for
  deployability, kept the kernel's full UDP data path and paid for that in syscalls.

### Gaps

- No Reddit or Stack Overflow thread stating "Scapy bypasses the kernel" or "QUIC is faster because userspace" was found
  (several search phrasings).
- The Architosh Trevett quote was not opened.
- A search summary claimed the NOMS 2026 paper found "only one of the four implementations" benefited. The abstract says
  the opposite emphasis: one case did _not_ further improve. Use the abstract.

## 4. Cross-cutting trade-offs documented in existing writing

### Takeaway

Loss of tooling and kernel features (tcpdump, netstat, iptables hashlimits/ipsets, PMTU probing) is stated clearly by
Cloudflare 2016. DPDK's docs give security/isolation as VFIO-versus-UIO. The kernel's counter-responses are documented
by LWN (AF_XDP) and kernel.org (io_uring ZC Rx), and both keep the kernel on headers or control. Polling's CPU cost was
not found stated in a primary source.

### Cited Findings

#### Tooling and visibility

- "using kernel bypass for NGINX would interfere with our usual debugging tools … Linux netstat statistics will stop
  recording critical events and tcpdump won't work anymore." —
  [Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)
- The bifurcated model keeps them: it "enables the user to use legacy linux tools such as `ethtool` or `ifconfig`". —
  [DPDK docs](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)

#### Kernel features lost

- "Custom TCP stacks just don't have things like 'hashlimits' and 'ipsets'." The Linux TCP stack supports things like
  RFC 4821 PMTU probing, which is "critical when a user is behind an ICMP black hole." —
  [Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)
- Sharing is lost: "By claiming the network card from one process you lose the ability to run" other applications such
  as SSH alongside it. — [Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)
- The kernel provides "hardware independence and easy to use APIs" and "a time sharing layer". —
  [Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)
- Bypass makes applications rebuild flow and congestion control. —
  [Irene Zhang](https://irenezhang.net/blog/2019/05/21/demikernel.html)
- Hardware-timing subsystems break: "DPDK unbinds the driver so the PTP subsystem does not work." —
  [HN 49026476](https://news.ycombinator.com/item?id=49026476)

#### Security and isolation (IOMMU)

- "Using UIO drivers is inherently unsafe due to this method lacking IOMMU protection, and can only be done by root
  user." With secure boot, "the Linux kernel may disallow the use of UIO". The bifurcated driver "is secure and robust,
  as the memory management and isolation is done by the kernel." —
  [DPDK docs](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- Arrakis's claim is that "protection and high performance are not contradictory," with the kernel configuring SR-IOV
  and the IOMMU. — [Arrakis paper](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf)

#### Polling and scheduling

- PMDs poll descriptors "without relying on interrupts", and the guide advises that "the execution environment should
  avoid asynchronous notification mechanisms." It does not quantify the CPU cost. —
  [DPDK ethdev guide](https://doc.dpdk.org/guides/prog_guide/ethdev/ethdev.html)
- Latency cost of userspace without polling or RT scheduling: "If your process/thread is scheduled out for one
  millisecond, it's generally sufficient to make a NIC queue overflow at high speeds." — wtarreau,
  [LWN comment](https://lwn.net/Articles/1020813/)

#### Kernel counter-responses

- AF_XDP: "an attempt to win those users back". — [LWN 2018](https://lwn.net/Articles/750845/)
- io_uring zero-copy Rx: "Compared to kernel bypass solutions such as e.g. DPDK, the packet headers are processed by the
  kernel TCP stack as normal," and "Payloads are received into userspace memory directly." —
  [kernel.org](https://docs.kernel.org/networking/iou-zcrx.html). This is the thesis inverted: the kernel keeps protocol
  processing and gives up only the payload copy.
- UDP GSO (Linux 4.18) and `sendmmsg()` as in-kernel answers for QUIC. —
  [Cloudflare 2020](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/)
- Cloudflare expected the kernel to catch up: "There are some serious initiatives underway to improve the performance of
  the good old Linux TCP stack." —
  [Cloudflare 2016](https://blog.cloudflare.com/why-we-use-the-linux-kernels-tcp-stack/)

### Inferences

- Combined, the sources support a two-axis table the post could own: what is moved out of the kernel (descriptor rings,
  protocol logic, payload copy, command-buffer building) against what the kernel keeps (device binding/IOMMU, submission
  arbitration, headers, filtering). No existing source draws that table.

### Gaps

- No primary or well-respected quote found stating that busy-polling burns a full core. Search the DPDK power-management
  docs or an LWN busy-poll article (`SO_BUSY_POLL`, `napi_defer_hard_irqs`) if the post needs it.
- Linux busy polling (`SO_BUSY_POLL`) as a counter-response was not researched.
