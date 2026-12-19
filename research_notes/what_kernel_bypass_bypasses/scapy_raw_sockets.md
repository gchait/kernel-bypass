# How Scapy (and raw/packet sockets) send and receive on Linux

Version baseline: the latest Scapy release as of December 8, 2026 is **v2.8.0**, published 2026-10-02
([GitHub releases API](https://api.github.com/repos/secdev/scapy/releases/latest): `"tag_name": "v2.8.0"`,
`"published_at": "2026-10-02T16:19:58Z"`). All source quotes below are from the `v2.8.0` tag. Kernel source quotes are
from torvalds/linux `master` (Makefile reads `VERSION = 7`, `PATCHLEVEL = 4`, `EXTRAVERSION = -rc6`). Man pages are from
man7.org, built from man-pages-6.19.

## Q1. Which socket types does Scapy use on Linux for L2 and L3?

### Takeaway

On native Linux (libpcap off, the default) Scapy uses **AF_PACKET / SOCK_RAW for everything**, L3 `send()`/`sr()`
included. For L3 it does its own route lookup (from a routing table it reads out of the kernel over rtnetlink), prepends
a link-layer header it builds itself, and writes the whole frame to an AF_PACKET socket. The AF_INET/SOCK_RAW +
IP_HDRINCL socket (`L3RawSocket`) is used only for L3 traffic on the loopback interface, on non-Linux Unixes without
BPF/pcap, or when the user sets `conf.L3socket = L3RawSocket`. Even `L3RawSocket` receives through an AF_PACKET socket.

### Cited Findings

- Socket class selection, `scapy/config.py` lines 862-873 (v2.8.0): `elif LINUX:` /
  `from scapy.arch.linux import L3PacketSocket, L2Socket, L2ListenSocket` / `conf.L3socket = L3PacketSocket` /
  `conf.L3socket6 = ... functools.partial(L3PacketSocket, filter="ip6")` / `conf.L2socket = L2Socket` /
  `conf.L2listen = L2ListenSocket`. This branch is taken only when `conf.use_pcap` and `conf.use_bpf` are false
  (preceding `if conf.use_pcap:` / `elif conf.use_bpf:` branches select `L2pcapSocket`/`L3pcapSocket` or BPF sockets
  instead). The final `else:` (non-Linux, non-Windows) uses `conf.L3socket = L3RawSocket`. —
  [scapy/config.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/config.py#L841-L884)
- `L2Socket`, `scapy/arch/linux/__init__.py` lines 204-220: `class L2Socket(SuperSocket):` /
  `desc = "read/write packets at layer 2 using Linux PF_PACKET sockets"` / `type=ETH_P_ALL` default /
  `self.ins = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(type))`; line 235 binds to the interface:
  `self.ins.bind((self.iface, type))`; the same socket is used for output: `self.outs = self.ins`. —
  [`scapy/arch/linux/__init__.py@v2.8.0`](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L204-L260)
- `L2ListenSocket` (used by `sniff()`), line 308-313:
  `desc = "read packets at layer 2 using Linux PF_PACKET sockets. Also receives the packets going OUT"`; its `send`
  raises `"Can't send anything with L2ListenSocket"`. —
  [same file](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L308-L313)
- `L3PacketSocket` (used by `send()`/`sr()`), line 316-317: `class L3PacketSocket(L2Socket):` /
  `desc = "read/write packets at layer 3 using Linux PF_PACKET sockets"`. Its `send()` picks the interface from Scapy's
  own routing: line 350 `iff = x.route()[0]`; builds the link layer itself: line 369 `sx = bytes(sock.LL() / x)`; and
  writes the frame: line 378 `return fd.send(sx)`. —
  [same file](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L316-L380)
- Scapy's Linux route table comes from the kernel via rtnetlink:
  `from scapy.arch.linux.rtnetlink import ( read_routes, read_routes6, in6_getifaddr, _get_if_list, )` (lines 47-52). —
  [same file](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L47-L52)
- `send()` docstring, `scapy/sendrecv.py` line 463ff: "Send packets at layer 3 / This determines the interface (or L2
  source to use) based on the routing table: conf.route / conf.route6". —
  [scapy/sendrecv.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/sendrecv.py#L463-L491)
- `L3RawSocket`, `scapy/supersocket.py` lines 331-344: `desc = "Layer 3 using Raw sockets (PF_INET/SOCK_RAW)"` /
  `self.outs = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)` /
  `self.outs.setsockopt(socket.SOL_IP, socket.IP_HDRINCL, 1)` /
  `self.ins = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(type))`. —
  [scapy/supersocket.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/supersocket.py#L331-L344)
- Loopback exception, `scapy/interfaces.py` lines 63-73:
  `if LINUX and not self.libpcap and dev.name == conf.loopback_name:` /
  `# handle the loopback case. see troubleshooting.rst` / returns `L3RawSocket6` or `L3RawSocket`. —
  [scapy/interfaces.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/interfaces.py#L63-L73)
- Scapy docs on the loopback case: "**On Linux**, in order to speak to local IPv4 applications, you need to build your
  packets one layer upper, using a PF_INET/SOCK_RAW socket instead of a PF_PACKET/SOCK_RAW" and "Starting from Scapy >
  **2.5.0**, Scapy will automatically use `L3RawSocket` when necessary when using L3-functions (sr-like) on the loopback
  interface, when libpcap is not in use." Also: "The loopback interface is a very special interface. Packets going
  through it are not really assembled and disassembled. The kernel routes the packet to its destination while it is
  still stored an internal structure. What you see with `tcpdump -i lo` is only a fake". —
  [Scapy troubleshooting](https://scapy.readthedocs.io/en/latest/troubleshooting.html) (text read from
  [doc/scapy/troubleshooting.rst@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/doc/scapy/troubleshooting.rst))

### Inferences

- Because `send()` on Linux goes out an AF_PACKET socket with a Scapy-built Ethernet header, an L3 `send()` skips the
  kernel's IP output path entirely (no kernel routing decision, no kernel neighbor/ARP resolution, no IP-layer
  netfilter); Scapy reimplements those steps in Python using kernel-provided route data.
- Only the loopback/L3RawSocket path enters the kernel IP stack (AF_INET raw socket), and there the kernel still fills
  checksum/length and does the route lookup (see Q2).

### Gaps

- Did not verify how Scapy resolves the destination MAC for `L3PacketSocket` (its own ARP via `getmacbyip`/neighbor
  cache) from source; not quoted.

## Q2. What does an AF_PACKET socket bypass vs keep?

### Takeaway

AF_PACKET skips the protocol stack (TCP/UDP/IP, kernel routing, IP-family netfilter hooks) but **not** the device layer:
by default an outgoing frame goes through `dev_queue_xmit()`, which runs the netdev egress hooks (nftables `netdev`
egress, tc egress), the qdisc, the taps that tcpdump uses, and then the NIC driver. `PACKET_QDISC_BYPASS` skips the
qdisc (and visibility to other packet sockets), yet the kernel still runs the netfilter egress hook on that path. On
receive, packet sockets get a copy _before_ the kernel protocols, and the kernel stack still processes the original.

### Cited Findings

- packet(7): "Packet sockets are used to receive or send raw packets at the device driver (OSI Layer 2) level. They
  allow the user to implement protocol modules in user space on top of the physical layer." —
  [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)
- packet(7): "SOCK_RAW packets are passed to and from the device driver without any changes in the packet data." —
  [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)
- packet(7), receive side: "When protocol is set to htons(ETH_P_ALL), then all protocols are received. All incoming
  packets of that protocol type will be passed to the packet socket before they are passed to the protocols implemented
  in the kernel." — [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)
- packet(7), outgoing visibility: `sll_pkttype` includes "PACKET_OUTGOING for a packet originating from the local host
  that is looped back to a packet socket." — [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html). Scapy's
  `L2Socket.recv_raw` drops these on sending sockets:
  `if self.outs and sa_ll[2] == socket.PACKET_OUTGOING: return None, None, None` —
  [`scapy/arch/linux/__init__.py@v2.8.0`](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L286-L292)
- packet(7) on qdisc: "PACKET_QDISC_BYPASS (since Linux 3.14) By default, packets sent through packet sockets pass
  through the kernel's qdisc (traffic control) layer, which is fine for the vast majority of use cases. For traffic
  generator appliances using packet sockets that intend to brute-force flood the network—for example, to test devices
  under load in a similar fashion to pktgen—this layer can be bypassed by setting this integer option to 1. A side
  effect is that packet buffering in the qdisc layer is avoided, which will lead to increased drops when network device
  transmit queues are busy" — [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)
- Kernel docs on the same option: "packets sent through PF_PACKET will bypass the kernel's qdisc layer and are forcedly
  pushed to the driver directly. Meaning, packet are not buffered, tc disciplines are ignored, increased loss can occur
  and such packets are also not visible to other PF_PACKET sockets anymore." ... "On default, PACKET_QDISC_BYPASS is
  disabled" — [docs.kernel.org packet_mmap](https://docs.kernel.org/networking/packet_mmap.html)
- Kernel source, `net/packet/af_packet.c` `packet_xmit()`:
  `if (!packet_sock_flag(po, PACKET_SOCK_QDISC_BYPASS)) return dev_queue_xmit(skb);` otherwise, under
  `CONFIG_NETFILTER_EGRESS`,
  `if (nf_hook_egress_active()) { skb = nf_hook_direct_egress(skb); if (!skb) return NET_XMIT_DROP; }` then
  `return dev_direct_xmit(skb, packet_pick_tx_queue(skb));` —
  [af_packet.c (master)](https://github.com/torvalds/linux/blob/master/net/packet/af_packet.c)
- Kernel source, `net/core/dev.c` `__dev_queue_xmit()` calls `skb = nf_hook_egress(skb, &rc, dev);` then
  `skb = sch_handle_egress(skb, &rc, dev);` then `rc = __dev_xmit_skb(skb, q, dev, txq);` (qdisc enqueue); the tap
  delivery for sniffers is `dev_queue_xmit_nit(skb, dev);`. —
  [dev.c (master)](https://github.com/torvalds/linux/blob/master/net/core/dev.c)
- nftables `netdev` family egress hook needs nftables 1.0.1 / Linux 5.16 (table cell "1.0.1 / 5.16"); locally generated
  IP traffic: "the traffic that is generated by local processes follows the output and postrouting path." —
  [nftables wiki: Netfilter hooks](https://wiki.nftables.org/wiki-nftables/index.php/Netfilter_hooks)
- raw(7), for comparison (AF_INET SOCK_RAW): "Raw sockets allow new IPv4 protocols to be implemented in user space. A
  raw socket receives or sends the raw datagram not including link level headers." With IP_HDRINCL the kernel still
  modifies the header: "IP Checksum — Always filled in; Source Address — Filled in when zero; Packet ID — Filled in when
  zero; Total Length — Always filled in". "A protocol of IPPROTO_RAW implies enabled IP_HDRINCL". "If IP_HDRINCL is
  specified and the IP header has a nonzero destination address, then the destination address of the socket is used to
  route the packet." BUGS: "When the IP_HDRINCL option is set, datagrams will not be fragmented and are limited to the
  interface MTU." Receive: "When a packet is received, it is passed to any raw sockets which have been bound to its
  protocol before it is passed to other protocol handlers (e.g., kernel protocol modules)." —
  [raw(7)](https://man7.org/linux/man-pages/man7/raw.7.html)
- tcpdump uses packet sockets: packet_mmap doc says this socket type "is used for capture network traffic with utilities
  like tcpdump, transmit network traffic, or any other that needs raw access to network interface." —
  [docs.kernel.org packet_mmap](https://docs.kernel.org/networking/packet_mmap.html)

### Inferences

- Bypassed by AF_PACKET TX (default): socket-layer TCP/UDP, IP output (kernel routing, fragmentation, neighbor
  resolution), and IP-family netfilter hooks (iptables/nftables `ip`/`inet` OUTPUT and POSTROUTING), since those sit on
  the IP output path the frame never enters. Kept: netdev egress hook (nftables `netdev` egress, Linux 5.16+), tc
  egress, the qdisc, `dev_queue_xmit_nit` taps (so tcpdump on the same interface sees the frame), the driver and NIC
  offloads. This is inferred from the kernel call chain above; no single doc sentence states "iptables does not see
  AF_PACKET TX."
- With PACKET_QDISC_BYPASS: qdisc/tc disciplines skipped and other packet sockets (tcpdump) no longer see it, per the
  kernel doc; the netfilter egress hook still runs when active (af_packet.c).
- AF_INET raw + IP_HDRINCL (Scapy's loopback path) is still in the IP stack: kernel routes it, fills checksum/length,
  and it traverses the IP output path including netfilter OUTPUT/POSTROUTING (the latter from the nftables "generated by
  local processes" sentence).
- RX: AF_PACKET gets a clone; nothing is stolen from the kernel, so the kernel TCP stack still reacts to replies (see
  Q3). Likewise, an iptables INPUT drop does not hide a frame from an ETH_P_ALL socket, since the packet socket gets it
  "before" the kernel protocols.

### Gaps

- Did not open a primary doc that explicitly states iptables/nftables `ip` OUTPUT does not see AF_PACKET-sent frames; it
  is a call-chain inference.
- Exact kernel version where `nf_hook_direct_egress` in af_packet landed, and the netdev discussion behind it (a 2021
  Netfilter egress hook series by Lukas Wunner and Pablo Neira Ayuso surfaced in search), were not opened or confirmed;
  only current master was read.

## Q3. Why the kernel RSTs a Scapy-crafted handshake

### Takeaway

Scapy's own FAQ: the kernel doesn't know Scapy sent the SYN, so the incoming SYN-ACK hits a port with no socket and the
kernel answers RST; the fix is a local firewall rule.

### Cited Findings

- "My TCP connections are reset by Scapy or by my kernel. The kernel is not aware of what Scapy is doing behind his
  back. If Scapy sends a SYN, the target replies with a SYN-ACK and your kernel sees it, it will reply with a RST. To
  prevent this, use local firewall rules (e.g. NetFilter for Linux). Scapy does not mind about local firewalls." —
  [Scapy troubleshooting FAQ](https://scapy.readthedocs.io/en/latest/troubleshooting.html)
  ([source rst@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/doc/scapy/troubleshooting.rst))
- Mechanism of why the kernel still sees the SYN-ACK: packet sockets receive incoming packets "before they are passed to
  the protocols implemented in the kernel" — [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)

### Inferences

- "Scapy does not mind about local firewalls" follows from Q1/Q2: Scapy's sniffing AF_PACKET socket sees the SYN-ACK
  before netfilter INPUT, and its sends skip IP-level OUTPUT, so a rule dropping outbound RSTs (or inbound SYN-ACKs)
  silences the kernel without blocking Scapy.

### Gaps

- None for this question.

## Q4. Realistic throughput, PACKET_MMAP, and faster alternatives

### Takeaway

Scapy officially says it is "not designed to be blazing fast". It sends one packet per `send()` syscall on a plain
AF_PACKET socket with no PACKET_MMAP/TX ring, and `send()`/`sendp()` open and close a fresh socket per call unless one
is passed. One published measurement: about 237-1,020 packets/s. For speed it delegates to tcpreplay via `sendpfast()`.

### Cited Findings

- Scapy docs, "Performance of Scapy": "Scapy dissects slowly and/or misses packets under heavy loads." and "Please bear
  in mind that Scapy is not designed to be blazing fast, but rather easily hackable & extensible. The packet model makes
  it VERY easy to create new layers, compared to pretty much all other alternatives, but comes with a performance cost."
  Recommended mitigations: BPF `filter=` ("The OS is faster than Scapy") and `conf.layers.filter([...])`. —
  [Scapy usage docs](https://scapy.readthedocs.io/en/latest/usage.html)
  ([source rst@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/doc/scapy/usage.rst))
- No ring buffer in Scapy's Linux backend: `scapy/arch/linux/__init__.py` defines `PACKET_RX_RING = 5` (line 94) but a
  grep of that file, `supersocket.py`, `sendrecv.py` and `config.py` at v2.8.0 finds no other use of it and no
  `mmap`/`TPACKET`/`PACKET_TX_RING`; the send path is `fd.send(sx)` (line 378) per packet. —
  [`scapy/arch/linux/__init__.py@v2.8.0`](https://github.com/secdev/scapy/blob/v2.8.0/scapy/arch/linux/__init__.py#L91-L115)
- Per-call socket lifetime, `scapy/sendrecv.py` `_send()` lines 451-458: `need_closing = socket is None` /
  `socket = socket or _func(iface)(iface=iface, **kargs)` / ... / `if need_closing: socket.close()`; `__gen_send`
  (line 373) loops `for p in x:` ... `s.send(p)` (line 416). —
  [scapy/sendrecv.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/sendrecv.py#L440-L460)
- Kernel doc on why plain AF_PACKET is slow: "Non PACKET_MMAP capture process (plain AF_PACKET) is very inefficient. It
  uses very limited buffers and requires one system call to capture each packet, it requires two if you want to get
  packet's timestamp (like libpcap always does). On the other hand PACKET_MMAP is very efficient. ... Concerning
  transmission, multiple packets can be sent through one system call to get the highest bandwidth. By using a shared
  buffer between the kernel and the user also has the benefit of minimizing packet copies." —
  [docs.kernel.org packet_mmap](https://docs.kernel.org/networking/packet_mmap.html)
- Measurement (SANS ISC diary by Jesse La Grew, August 30, 2024, Intel AX210 Wi-Fi interface): `send()` basic loop
  "236.74 queries/second"; `send()` with count=42000 "312.35 queries/second"; `send()` threaded "247.76 queries/second";
  `sendp()` with count=42000 "1020.73 queries/second". —
  [SANS ISC: Simulating Traffic With Scapy](https://isc.sans.edu/diary/31216)
- `sendpfast` docstring: "Send packets at layer 2 using tcpreplay for performance", with `pps`, `mbps`, `loop`,
  `file_cache` ("cache packets in RAM instead of reading from disk at each iteration") parameters; it shells out:
  `argv = [conf.prog.tcpreplay, "--intf1=%s" % network_name(iface)]`. —
  [scapy/sendrecv.py@v2.8.0](https://github.com/secdev/scapy/blob/v2.8.0/scapy/sendrecv.py#L528-L560)

### Inferences

- The ~4x gap between the SANS `send()` loop and `sendp(count=...)` fits the source: `send()` reopens a socket per call
  and does a Python route lookup per packet, while one `sendp()` call reuses one socket. Note the SANS rates are on
  Wi-Fi and of unknown CPU, so they are an order-of-magnitude indication (hundreds to low thousands pps), not a
  benchmark.
- Scapy's speed ceiling is Python packet building/dissection plus one syscall per packet, not the kernel layers it
  skips; the "bypass" here buys flexibility, not speed.

### Gaps

- No official Scapy pps figure exists in docs; no GitHub issue with a controlled benchmark was opened/read. The
  byt3bl33d3r "Mad Max Scapy" post and the 2008 Dailydave post appeared in search but were not opened, so not cited.
- No tcpreplay throughput figure was gathered.

## Q5. Privileges

### Takeaway

Both AF_PACKET and AF_INET raw sockets require CAP_NET_RAW in the user namespace owning the network namespace; Scapy
docs simply say to run as root.

### Cited Findings

- packet(7): "In order to create a packet socket, a process must have the CAP_NET_RAW capability in the user namespace
  that governs its network namespace." — [packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html)
- raw(7): "In order to create a raw socket, a process must have the CAP_NET_RAW capability in the user namespace that
  governs its network namespace." — [raw(7)](https://man7.org/linux/man-pages/man7/raw.7.html)
- Scapy installation overview: "4. Run Scapy with root privileges." Usage docs: "Root privileges are needed to send the
  packets, so we're using `sudo` here". —
  [Scapy installation](https://scapy.readthedocs.io/en/latest/installation.html);
  [Scapy usage](https://scapy.readthedocs.io/en/latest/usage.html)

### Inferences

- Granting CAP_NET_RAW (e.g. `setcap cap_net_raw+ep` on the interpreter) should be sufficient for sending/sniffing, but
  Scapy docs don't document it; promiscuous mode (`PACKET_ADD_MEMBERSHIP` with `PACKET_MR_PROMISC`, used by Scapy's
  `set_promisc`) was not checked for extra capability needs.

### Gaps

- No Scapy doc mentions CAP_NET_RAW specifically.
