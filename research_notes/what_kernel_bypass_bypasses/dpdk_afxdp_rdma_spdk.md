# What does bypassing the kernel actually bypass? (DPDK, AF_XDP, RDMA, SPDK)

Facts as of December 8, 2026. Quotes were taken from pages opened in this session. Two caveats on method: HTML pages
were read through a fetch tool, so treat each quote as near-verbatim and re-open the page before publishing it. The two
PDFs (XDP CoNEXT 2018 and FAST '24 I/O Passthru) were downloaded and their text extracted locally, so those quotes are
exact.

## DPDK: how a poll-mode driver takes over a NIC, and what is lost

### Takeaway

DPDK detaches most NICs from their kernel driver and rebinds them to a stub (vfio-pci recommended, or
uio_pci_generic/igb_uio). The kernel's role shrinks to VFIO/IOMMU setup, and the PMD polls descriptor rings from
userspace. Bifurcated PMDs like mlx5 are the exception: the kernel driver stays bound and keeps the control plane. The
thesis holds most clearly for mlx5. For vfio-pci-bound NICs the kernel netdev disappears entirely, so the kernel keeps
only device setup and DMA isolation (IOMMU), not network control.

### Cited Findings

- Recommended stub driver: "It is recommended that `vfio-pci` be used as the kernel module for DPDK-bound ports in all
  cases." — [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- Alternatives: "In many cases, the standard `uio_pci_generic` module included in the Linux kernel can be used as a
  substitute for VFIO." and "there is the `igb_uio` module which can be found in the repository" (dpdk-kmods, out of
  tree) — [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- Unbinding is required: "Most devices require that the hardware to be used by DPDK be unbound from the kernel driver it
  uses". Ports left on kernel drivers are unusable by DPDK: "any network ports or other hardware under Linux* control
  will be ignored and cannot be used by the application." —
  [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- IOMMU role and the safety of the stubs: "VFIO is a robust and secure driver that relies on IOMMU protection." / "Using
  UIO drivers is inherently unsafe due to this method lacking IOMMU protection" —
  [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- No-IOMMU mode: "If there is no IOMMU available on the system, VFIO can still be used" / "Since no-IOMMU mode forgoes
  IOMMU protection, it is inherently unsafe." —
  [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- Bifurcated driver: "PMDs which use the bifurcated driver co-exist with the device kernel driver." / "PMDs which use
  the bifurcated driver should not be unbound from their kernel drivers." / "the NIC is controlled by the kernel, while
  the data path is performed by the PMD". This is the thesis stated almost word for word. —
  [DPDK Linux drivers](https://doc.dpdk.org/guides/linux_gsg/linux_drivers.html)
- mlx5 specifics: "The Linux prerequisites are Linux kernel driver and rdma-core libraries." / "It allows routing some
  flows from the device to the kernel while other flows go directly to the userspace PMD." / "Linux control tools
  (ethtool, iproute and more) can operate on the same network interfaces" / "The same device is managed by both kernel
  and DPDK drivers." — [DPDK mlx5 guide](https://doc.dpdk.org/guides/nics/mlx5.html)
- VFIO (kernel doc): "an IOMMU/device agnostic framework for exposing direct device access to userspace, in a secure,
  IOMMU protected environment". It exists to enable "non-privileged, userspace drivers". DMA is the core risk: "allowing
  a device read-write access to system memory imposes the greatest risk to the overall system integrity." With an IOMMU,
  "devices can now be isolated from each other and from arbitrary memory access". The IOMMU group is the unit of
  ownership. — [kernel VFIO doc](https://docs.kernel.org/driver-api/vfio.html)
- VFIO no-IOMMU (kernel doc): VFIO "also supports a no-IOMMU mode, intended for usages where unsafe DMA can be performed
  by userspace drivers w/o physical IOMMU protection." It is toggled by
  `/sys/module/vfio/parameters/enable_unsafe_noiommu_mode`. In this mode the container interface is unsupported, but the
  device UAPI works. — [kernel VFIO doc](https://docs.kernel.org/driver-api/vfio.html)
- Polling: PMDs "access Rx and Tx descriptors directly in a polling mode without relying on interrupts", except for link
  status change. "In the _run-to-completion_ model, a specific port's Rx descriptor ring is polled for packets through
  an API." In the pipeline model, "one core polls the Rx descriptor ring(s) of one or more ports". —
  [DPDK ethdev guide](https://doc.dpdk.org/guides/prog_guide/ethdev/ethdev.html)
- Hugepages: "Hugepage support is required for the large memory pool allocation used for packet buffers." / "Without
  hugepages, high TLB miss rates would occur with the standard 4k page size, slowing performance." / "For 64-bit
  applications, it is recommended to use 1 GB hugepages if the platform supports them." —
  [DPDK system requirements](https://doc.dpdk.org/guides/linux_gsg/sys_reqs.html)
- What is lost (XDP paper authors, kernel-side view): "as the operating system is bypassed, so are its application
  isolation and security mechanisms; and well-tested configuration, deployment and management tools cease to function."
  Applications "have to re-implement functionality otherwise provided by the operating system network stack, such as
  routing tables and higher level protocols". Toolkits like DPDK work by "dedicating one, or several, CPU cores
  exclusively to packet processing." —
  [Høiland-Jørgensen et al., "The eXpress Data Path", CoNEXT 2018 (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- 100% CPU: in the paper's Figure 4 caption, "The DPDK line continues at 100% up to the maximum performance shown in
  Figure 3." Also "DPDK uses one core for control tasks, so only 5 are available for packet processing." —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- DPDK in a QEMU/KVM guest on virtio-net: the virtio PMD targets "fast guest VM to guest VM communication and guest VM
  to host communication". Its QEMU example uses `-device virtio-net-pci,...`. For Rx interrupts the guide says "In VM,
  insert vfio module in NOIOMMU mode:" `modprobe vfio enable_unsafe_noiommu_mode=1`, then "In VM, bind the virtio device
  with vfio-pci". It needs a guest with "CONFIG_VFIO_NOIOMMU=y". The guide also notes "Virtio supports using port IO to
  get PCI resource when UIO module is not available." —
  [DPDK virtio guide](https://doc.dpdk.org/guides/nics/virtio.html)

### Inferences

- Yes, DPDK runs on virtio-net inside a QEMU/KVM guest. Without a virtual IOMMU, the documented route is vfio-pci in
  unsafe no-IOMMU mode. The guest kernel then gets no DMA isolation from that process, which trades away the safety VFIO
  normally provides.
- tcpdump, iptables and `ip` stop working on a vfio-pci-bound port because the kernel netdev no longer exists. That
  follows from the unbind step and from the paper's "management tools cease to function". On mlx5 the netdev survives,
  and ethtool/iproute still work per the mlx5 guide. However, traffic steered to the PMD does not pass through the
  kernel stack, so iptables and tcpdump on that netdev would not see it. This is an inference: the mlx5 page was only
  partly read (first 100k of 175k chars).
- Taking stock of the thesis for DPDK: even with full unbind, the kernel still owns PCI enumeration, IOMMU mappings
  (VFIO), hugepage allocation and the process itself. "Control path" here means resource setup, not network
  configuration.

### Gaps

- No doc.dpdk.org page I opened names tcpdump or iptables explicitly. DPDK has its own capture tool (dpdk-dumpcap), but
  I did not open its page.
- I did not open DPDK's per-release NIC performance reports, so there are no current DPDK pps numbers from those.
- I did not confirm whether DPDK supports vfio-pci with a vIOMMU (e.g., QEMU intel-iommu) in the guest. The virtio page
  does not mention vIOMMU.

## AF_XDP: architecture, copy vs zero-copy, driver support, veth, need_wakeup and busy polling

### Takeaway

AF_XDP keeps the kernel driver bound and in charge of the NIC. An XDP program chooses per packet whether a frame goes to
the userspace socket or on to the normal stack. Userspace exchanges frame ownership with the driver through four shared
rings over a UMEM. Of the four mechanisms, this is the one where "data path out, control path in" fits best. The cost is
that zero-copy needs per-driver support.

### Cited Findings

- UMEM: "UMEM is a region of virtual contiguous memory, divided into equal-sized frames." —
  [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- Rings: "The FILL ring is used to transfer ownership of UMEM frames from user-space to kernel-space." / "The COMPLETION
  Ring is used to transfer ownership of UMEM frames from kernel-space to user-space." / "The RX ring is the receiving
  side of a socket." / "The TX ring is used to send frames." / "If no frames have been passed to kernel via the FILL
  ring, no descriptors will (or can) appear on the RX ring." / "A completion entry does not guarantee successful packet
  transmission." — [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- Redirect: "On XDP side there is a BPF map type BPF_MAP_TYPE_XSKMAP (XSKMAP)". "The XDP program can then redirect a
  packet to a specific index in this map". "If the map is empty at that index, the packet is also dropped." —
  [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- Copy vs zero-copy: "If you pass the XDP_COPY flag to the bind call, the kernel will force the socket into copy mode."
  / "the XDP_ZEROCOPY flag will force the socket into zero-copy mode or fail." —
  [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- Generic vs driver XDP: "XDP_SKB mode is employed that uses SKBs together with the generic XDP support and copies out
  the data to user space." Driver support "will be used by the AF_XDP code to provide better performance". —
  [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- need_wakeup: "This option adds support for a new flag called need_wakeup that is present in the FILL ring and the TX
  ring". "the need_wakeup flag will be set if the kernel needs to be explicitly woken up by a syscall". "If the flag is
  set for the TX ring, it means that the application needs to explicitly notify the kernel to send any packets". "We
  recommend that you always enable this mode as it usually leads to better performance". —
  [kernel AF_XDP doc](https://docs.kernel.org/networking/af_xdp.html)
- Busy polling (general kernel mechanism): enabled "by either setting `SO_BUSY_POLL` on selected sockets" or "using the
  global `net.core.busy_poll` and `net.core.busy_read` sysctls". "It is possible to trigger packet processing directly
  from calls to `epoll_wait`." "IRQ suspension is a mechanism wherein device IRQs are masked while epoll triggers NAPI
  packet processing." Busy polling "trades off CPU cycles for lower latency." —
  [kernel NAPI doc](https://docs.kernel.org/networking/napi.html)
- Design intent (paper): XDP "takes an approach that is the opposite of kernel bypass: Instead of moving control of the
  networking hardware out of the kernel, the performance-sensitive packet processing operations are moved into the
  kernel". This keeps "the kernel in control of the hardware, thus preserving the management interface and the security
  guarantees offered by the operating system." XDP programs can "redirect packets to a special user-space socket type,
  which bypasses the normal networking stack, and can even operate in a zero-copy mode", similar to netmap/PF_RING
  "without bypassing the kernel completely." —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- Early AF_XDP numbers (2018): zero-copy "requires explicit driver support. The first such support was merged into the
  kernel in the 4.19 release cycle". Initial numbers showed "transfers of upwards of 20 Mpps to userspace on a single
  core." —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- In-tree zero-copy drivers (from source, not prose). I grepped a shallow clone of torvalds/linux at tag v7.4-rc6
  (commit 292ac9b693fa, dated Dec 6, 2026; latest release tag v7.3) for drivers that set `NETDEV_XDP_ACT_XSK_ZEROCOPY`
  and/or implement `.ndo_xsk_wakeup`:
  - Intel: i40e, ice (incl. ice_sf_eth subfunctions), ixgbe, igb, igc, idpf (via libeth)
  - NVIDIA/Mellanox: mlx5
  - Others: Netronome nfp, Marvell octeontx2, Google gve, Freescale/NXP fec and dpaa2, STMicro stmmac, TI icssg
    (prueth), Engleder tsnep
  - Virtual: virtio_net (sets the zero-copy flag); netkit implements `.ndo_xsk_wakeup` but does not set the zero-copy
    flag itself; bonding references the flag (aggregates slave features). — source:
    [torvalds/linux drivers/net](https://github.com/torvalds/linux/tree/v7.4-rc6/drivers/net) (local grep)
- veth: native XDP yes, AF_XDP zero-copy no. `drivers/net/veth.c` wires `.ndo_bpf = veth_xdp` and
  `.ndo_xdp_xmit = veth_ndo_xdp_xmit`. `veth_set_xdp_features()` advertises
  `NETDEV_XDP_ACT_BASIC | NETDEV_XDP_ACT_REDIRECT | NETDEV_XDP_ACT_RX_SG` (plus NDO_XMIT when enabled), never
  `NETDEV_XDP_ACT_XSK_ZEROCOPY`, and has no `ndo_xsk_wakeup`. —
  [veth.c at v7.4-rc6](https://github.com/torvalds/linux/blob/v7.4-rc6/drivers/net/veth.c)

### Inferences

- On veth, an AF_XDP socket can use native-mode XDP for the redirect but must run in copy mode, so it is a fine test bed
  for the API but not for zero-copy performance.
- A virtio_net guest NIC supports AF_XDP zero-copy in-tree (per the feature flag). That makes AF_XDP a VM-friendly
  alternative to DPDK's no-IOMMU vfio route.
- The fill/completion rings and need_wakeup show the kernel still owns the hardware queues. Userspace only lends and
  reclaims buffers, and sometimes has to make a syscall to kick the driver.

### Gaps

- The kernel AF_XDP doc does not mention busy polling (`SO_PREFER_BUSY_POLL`, `SO_BUSY_POLL_BUDGET` with XSKs). I did
  not open an xdp-project page covering it.
- The driver list comes from v7.4-rc6 source. I did not diff it against v7.3, the latest release on Dec 8, 2026.
- I found no 2025–2026 primary-source pps comparison of AF_XDP vs DPDK on the same NIC.

## RDMA: verbs, kernel setup path, userspace doorbells, Soft-RoCE

### Takeaway

RDMA's kernel doc states the split directly: the slow path (resource management, memory pinning) goes through the kernel
via ib_uverbs, and the fast path writes to hardware registers mmap()ed into userspace.

### Cited Findings

- Fast path: "Fast path operations are typically performed by writing directly to hardware registers mmap()ed into
  userspace", with no system call or context switch. —
  [kernel user_verbs doc](https://docs.kernel.org/infiniband/user_verbs.html)
- Slow path: "Userspace communicates with the kernel for slow path, resource management operations". Memory: "The
  ib_uverbs module manages pinning and unpinning memory regions". —
  [kernel user_verbs doc](https://docs.kernel.org/infiniband/user_verbs.html)
- The kernel doc does not use the phrase "kernel bypass". —
  [kernel user_verbs doc](https://docs.kernel.org/infiniband/user_verbs.html)
- `ibv_post_send`: "ibv_post_send() posts the linked list of work requests (WRs) starting with wr to the send queue of
  the queue pair qp." The man page says nothing about whether this enters the kernel. —
  [ibv_post_send(3)](https://man7.org/linux/man-pages/man3/ibv_post_send.3.html)
- Soft-RoCE: the rdma-core doc's heading is "Configure Soft-RoCE (RXE):", followed by "Create RXE device over network
  interface (e.g. eth0):" `rdma link add rxe_eth0 type rxe netdev eth0`, and `rdma link` to view it. Caveat: "If you are
  using a Mellanox HCA, make sure that the mlx4_ib/mlx5_ib kernel module is not loaded". —
  [rdma-core rxe.md](https://github.com/linux-rdma/rdma-core/blob/master/Documentation/rxe.md)

### Inferences

- With rxe, the "hardware" is a kernel module, so the data path necessarily runs in the kernel. Soft-RoCE tests the
  verbs API and wire protocol, not the bypass. This follows from rxe being a software driver over a netdev, but none of
  the opened pages states it.

### Gaps

- I did not open the ibv_reg_mr / ibv_create_qp man pages. The kernel doc's "pinning and unpinning memory regions" and
  "resource management" cover them in general terms only.
- No opened page used the word "doorbell". The kernel doc's "writing directly to hardware registers mmap()ed" is the
  citable equivalent.
- I found no primary source on rxe performance.

## SPDK vs io_uring (passthrough, SQPOLL, IOPOLL)

### Takeaway

SPDK unbinds the NVMe device from the kernel (via vfio/uio) and polls completions, so /dev/nvme0n1 and any filesystems
on it disappear. io_uring with NVMe passthrough closes much of the gap while keeping the kernel and device sharing. A
FAST '24 paper measured 10M IOPS for both passthrough and SPDK on two drives with two cores. On one core, passthrough
reached 6M, while SPDK still saturated both drives.

### Cited Findings

- Takeover: "In order for SPDK to take control of a device, it must first instruct the operating system to relinquish
  control." / "SPDK then rebinds the driver to one of two special device drivers that come bundled with Linux". uio/vfio
  "don't actually initialize the hardware in any way, nor do they even understand what type of device it is." —
  [SPDK userspace doc](https://spdk.io/doc/userspace.html)
- Lost: "the devices corresponding to it such as /dev/nvme0n1 will disappear." / "filesystems mounted on the device will
  also be removed" / "the entire kernel block storage stack is no longer involved." —
  [SPDK userspace doc](https://spdk.io/doc/userspace.html)
- Polling: "SPDK polls devices for completions instead of waiting for interrupts." Reasons: "routing an interrupt to a
  handler in a user space process just isn't feasible for most hardware designs" and "interrupts introduce software
  jitter and have significant overhead due to forced context switches." —
  [SPDK userspace doc](https://spdk.io/doc/userspace.html)
- SQPOLL: "When this flag is specified, a kernel thread is created to perform submission queue polling." It "enables an
  application to issue I/O without ever context switching into the kernel." "If I/O is kept busy, the kernel thread will
  never sleep." When the thread idles, "the application must call io_uring_enter(2) to wake the kernel thread." —
  [io_uring_setup(2)](https://man7.org/linux/man-pages/man2/io_uring_setup.2.html)
- IOPOLL: "Perform busy-waiting for an I/O completion, as opposed to getting notifications via an asynchronous IRQ".
  "Currently, this feature is usable only on a file descriptor opened using the O_DIRECT flag". —
  [io_uring_setup(2)](https://man7.org/linux/man-pages/man2/io_uring_setup.2.html)
- Passthrough design: "a new char-interface /dev/ng0n1 as the backend, which interfaces with io_uring using newly
  introduced io_uring_command." —
  [Joshi et al., "I/O Passthru", FAST '24 (PDF)](https://www.usenix.org/system/files/fast24-joshi.pdf)
- Numbers: "block path shows 7.55M IOPS with two devices, whereas the passthrough and SPDK paths show 10M IOPS." With
  one core for both devices: "SPDK continues to saturate both the devices. Block path shows 4.4M, while passthrough
  reaches 6M IOPS." The paper also says it "reduces the per-core efficiency gap but is still far from kernel-bypass
  solutions like SPDK". — [I/O Passthru (PDF)](https://www.usenix.org/system/files/fast24-joshi.pdf)
- Why SPDK wins and what it gives up: SPDK "gets single-user luxury due to exclusive ownership of the NVMe device". The
  passthrough path "needs to use the block layer for its features ... such as hardware-queue abstraction, tag
  management, timeout/abort support". SPDK "maps the entire PCI bar to a single application. SPDK users face challenges
  when having to support multi-tenant deployment. The SPDK NVMe driver can operate only in polled mode." —
  [I/O Passthru (PDF)](https://www.usenix.org/system/files/fast24-joshi.pdf)

### Inferences

- SPDK matches DPDK's full-unbind model: the kernel's remaining role is VFIO/IOMMU and memory. io_uring SQPOLL reverses
  the polling direction, with a kernel thread spinning on the shared submission ring instead of a userspace core
  spinning on device queues. Both approaches remove syscalls from the steady state, and both burn a core.

### Gaps

- The FAST '24 numbers are for specific Samsung drives and a specific kernel (2024). I did not open a newer primary
  source.

## io_uring and busy polling as the kernel's answer; cross-mechanism pps numbers

### Takeaway

The only same-testbed packet comparison I opened is the 2018 XDP paper. For single-core packet drop it measured XDP at
24 Mpps, DPDK at 43.5 Mpps and the Linux stack at 4.8 Mpps (raw) or 1.8 Mpps (conntrack). The kernel's other answers
trade CPU for latency (busy polling, SQPOLL, IOPOLL) instead of handing over the device.

### Cited Findings

- Drop test: "The baseline performance of XDP for a single core is 24 Mpps, while for DPDK it is 43.5 Mpps. Both scale
  their performance linearly until they approach the global performance limit of the PCI bus, which is reached at 115
  Mpps". Linux: "from 1.8 Mpps of single-core performance with conntrack, up to 4.8 Mpps in raw mode". "XDP offers a
  five-fold improvement over the fastest processing mode of the regular networking stack." —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- Per-packet cost: "XDP achieves 24 Mpps on a single core, which corresponds to 41.6 nanoseconds per packet, while DPDK
  achieves 43.5 Mpps, or 22.9 nanoseconds per packet." The authors attribute the gap "primarily" to DPDK having
  "incorporated more performance optimisations at the lowest level of the code". —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- Test conditions: the authors "disable full preemption and the "retpoline" mitigation". "DPDK uses one core for control
  tasks". Hyperthreading was disabled. —
  [XDP paper (PDF)](https://raw.githubusercontent.com/xdp-project/xdp-paper/master/xdp-the-express-data-path.pdf)
- Busy polling "trades off CPU cycles for lower latency" —
  [kernel NAPI doc](https://docs.kernel.org/networking/napi.html)

### Inferences

- The XDP paper's XDP numbers are for in-kernel XDP_DROP, not AF_XDP delivery to userspace. Its AF_XDP figure ("upwards
  of 20 Mpps to userspace on a single core") is an early, informal number. A post should not present it as a
  head-to-head with DPDK.

### Gaps

- I did not open any Linux Plumbers / netdev conf talks or DPDK performance reports, so there are no newer
  AF_XDP-vs-DPDK pps numbers from primary sources.
