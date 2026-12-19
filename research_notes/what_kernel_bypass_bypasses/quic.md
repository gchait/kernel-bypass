# QUIC as a userspace transport (facts as of December 8, 2026)

## Why QUIC lives in userspace: ossification, header encryption, deployability

### Takeaway

Google built QUIC in userspace over UDP so it could ship with the application and change at app-update speed, and
encrypted most of the transport header so middleboxes could not freeze it the way they froze TCP. The IETF standards
(RFC 9000/9001) kept both properties, and IETF/IAB documents (RFC 8546, RFC 9170) cite QUIC as the reference example of
using encryption against ossification.

### Cited Findings

- Google SIGCOMM 2017 (Langley et al., "The QUIC Transport Protocol: Design and Internet-Scale Deployment", doi
  10.1145/3098822.3098842): "We developed QUIC as a user-space transport with UDP as a substrate. Building QUIC in
  user-space facilitated its deployment as part of various applications and enabled iterative changes to occur at
  application update timescales. The use of UDP allows QUIC packets to traverse middleboxes. QUIC is an encrypted
  transport: packets are authenticated and encrypted, preventing modification and limiting ossification of the protocol
  by middleboxes." —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Same paper on middlebox ossification of TCP: "Any packet content not protected by end-to-end security, such as the TCP
  packet header, has become fair game for middleboxes to inspect and modify. As a result, even modifying TCP remains
  challenging due to its ossification by middleboxes [...] simple protocol changes are now expected to take upwards of a
  decade to see significant deployment" —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Same paper, "Implementation Entrenchment": "TCP is commonly implemented in the Operating System (OS) kernel. As a
  result, even if TCP modifications were deployable, pushing changes to TCP stacks typically requires OS upgrades." And:
  "QUIC encrypts transport headers and builds transport functions atop UDP, avoiding dependence on vendors and network
  operators and moving control of transport deployment to the applications that directly benefit from them." —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Same paper, §7.4 "User-space Development": a user-space application "is not as memory-constrained as the kernel, is
  not limited by the kernel API, and can freely interact with other systems in the server infrastructure." Detailed
  per-packet logging uncovered "a decade-old Cubic quiescence bug"; fixing it "reduced QUIC's retransmission rates by
  about 30%, QUIC's CPU utilization by about 17%, and TCP's retransmission rates by about 20%". —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Same paper, §7.5 middlebox anecdote: in October 2016 a 1-bit change to the public flags field caused "pathological
  packet loss for users behind one brand of firewall"; the authors conclude "encryption is the only means available to
  ensure that bits that ought not be used by a middlebox are in fact not used by one", and name the "deployment
  impossibility cycle". —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Same paper also names a userspace cost on latency: "OS process scheduler costs due to being in user-space, which are a
  higher proportion of the total latency at low overall latencies." —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- RFC 9000 §1: "QUIC authenticates the entirety of each packet and encrypts as much of each packet as is practical. QUIC
  packets are carried in UDP datagrams [UDP] to better facilitate deployment in existing systems and networks." —
  [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.txt)
- RFC 9001 §5.4: "Parts of QUIC packet headers, in particular the Packet Number field, are protected using a key that is
  derived separately from the packet protection key and IV. The key derived using the "quic hp" label is used to provide
  confidentiality protection for those fields that are not exposed to on-path elements." —
  [RFC 9001](https://www.rfc-editor.org/rfc/rfc9001.txt)
- RFC 8546 (The Wire Image of a Network Protocol, IAB): "QUIC is, in effect, the first IETF-defined transport protocol
  to take care of the minimization of its own wire image to prevent ossification and improve end-to-end privacy by
  reducing information radiation." It defines "accidental invariance" as on-path devices making "simplifying assumptions
  about the behavior of those parts of the wire image, making new behaviors not meeting those assumptions difficult to
  deploy." — [RFC 8546](https://www.rfc-editor.org/rfc/rfc8546.txt)
- RFC 9170 (Long-Term Viability of Protocol Extension Mechanisms, IAB): "encryption is used by the QUIC protocol [QUIC]
  to limit the information that is available to middleboxes and integrity protection prevents modification." It also
  notes grease "was originally defined for TLS [GREASE] but has been adopted by other protocols such as QUIC". —
  [RFC 9170](https://www.rfc-editor.org/rfc/rfc9170.txt)

### Inferences

- The "bypass" here is organizational more than computational: QUIC bypasses the kernel's release cycle and the
  middlebox vendors' parsers, not the kernel's packet path (it still uses the kernel UDP stack and its syscalls).
- Encryption and userspace are separable motivations: the in-kernel QUIC work below keeps the encrypted wire image while
  giving up the "ships with the app" property.

### Gaps

- RFC 9000 itself does not contain the word "ossification" in its text; the ossification argument is made in the Google
  paper and RFC 8546/9170, not in the core spec. (RFC 9000 does reference version-unaware middlebox tampering in its
  Initial-packet protection rationale, §5.2-adjacent text at "In order to prevent tampering by version-unaware
  middleboxes, Initial packets...", which I did not quote in full.)

## CPU cost of userspace QUIC vs kernel TCP+TLS

### Takeaway

Early Google QUIC cost about 3.5x the server CPU of TLS/TCP, brought down to about 2x with optimization. Independent
2024 measurements show receive-side processing (no UDP GRO, many small packets, userspace ACKs) makes QUIC up to 45.2%
slower than HTTP/2 at 1 Gbps in Chrome. Fastly showed a tuned stack (GSO, fewer ACKs, bigger packets) can reach parity
with TLS-over-TCP in a single-core microbenchmark.

### Cited Findings

- Google §6.7 "Server CPU Utilization": "When we started measuring the cost of serving YouTube traffic over QUIC, we
  found that QUIC's server CPU-utilization was about 3.5 times higher than TLS/TCP. The three major sources of QUIC's
  CPU cost were: cryptography, sending and receiving of UDP packets, and maintaining internal QUIC state." —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- Google optimizations and result: hand-optimized ChaCha20; "asynchronous packet reception from the kernel via a
  memory-mapped application ring buffer (Linux's PACKET_RX_RING)"; cache-efficient rewrites. "With these optimizations,
  we decreased the CPU cost of serving web traffic over QUIC to approximately twice that of TLS/TCP". Then: "general
  kernel bypass [57] seems like a promising match for a user-space transport." —
  [Google paper PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46403.pdf)
- "QUIC is not Quick Enough over Fast Internet" (Zhang, Jin, He, Hassan, Mao, Qian, Zhang; WWW '24, pp. 2713-2722; arXiv
  2310.09423v2): UDP+QUIC+HTTP/3 "suffers a data rate reduction of up to 45.2% compared to the TCP+TLS+HTTP/2
  counterpart"; "on Chrome, QUIC begins to fall behind when the bandwidth exceeds ∼500 Mbps. When the bandwidth reaches
  1 Gbps, QUIC becomes 45.2% slower than HTTP/2." With cURL/quic_client, "QUIC consistently lags behind HTTP/2 by up to
  15.7% in terms of throughput." Video bitrate reduction up to 9.8%; page load time 3.0% longer on average across 100
  sites. — [arXiv 2310.09423](https://arxiv.org/abs/2310.09423) ([PDF](https://arxiv.org/pdf/2310.09423))
- Same paper, Table 1 (preliminary 1 GB-class download): Desktop/Ethernet download time 9.32 s HTTP/2 vs 18.60 s HTTP/3
  (+99%), CPU 77.5% vs 96.9%; Pixel 5 low-band 5G 37.11 s vs 78.65 s (+112%), CPU 121.55% vs 161.77%; Pixel 5 mmWave 5G
  30.10 s vs 63.20 s (+110%), CPU 128.43% vs 165.20%. — [arXiv PDF](https://arxiv.org/pdf/2310.09423)
- Same paper, root cause Issue 1: "the in-kernel UDP stack issues much more packet reads (netif_receive_skb) than TCP,
  leading to a significantly higher CPU usage. This is because none of the QUIC implementations we examine uses UDP
  generic receive offload (GRO)". Issue 2: userspace overhead from "excessive packets passed from the kernel (Issue 1),
  user-space nature of QUIC ACKs, and lack of certain optimizations such as delayed ACK in QUIC." —
  [arXiv PDF](https://arxiv.org/pdf/2310.09423)
- Same paper, recommendations: "deploying UDP GRO on the receiver side, making generic offloading solutions (GSO and
  GRO) more QUIC-friendly, improving relevant QUIC logic on the receiver side, and using multiple CPU cores to receive
  data for QUIC." — [arXiv PDF](https://arxiv.org/pdf/2310.09423)
- Fastly (Kazuho Oku and Jana Iyengar, April 30, 2020), single core Intel Core m3-6Y30 throttled to 400 MHz, quicly:
  unencrypted TCP "708Mbps"; TLS 1.3 over TCP "466Mbps, roughly 66% of what we saw with unencrypted TCP"; off-the-shelf
  quicly "196Mbps"; ACK every 10 packets instead of 2 -> "240Mbps"; GSO coalescing ten packets "increased from 240Mbps
  to 348Mbps"; twenty packets -> "431Mbps"; packet size 1280 -> 1460 bytes -> "466Mbps". Conclusion: "quicly now
  achieves 464 Mbps (1% faster than TLS 1.3 over TCP) when the first QUIC packets sent by the client are 1460 bytes, and
  425Mbps (only 8% slower than TLS 1.3 over TCP) when the first QUIC packets sent by the client are 1350 bytes". —
  [Fastly blog](https://www.fastly.com/blog/measuring-quic-vs-tcp-computational-efficiency). Note: the article's own
  numbers are internally inconsistent (464 vs the 466 TLS baseline is not "1% faster"); cite the raw Mbps, not the
  percentage.
- Cloudflare (January 8, 2020; originally Perf Planet 2019 calendar), quiche on Linux 5.3, client and server on one
  laptop: plain sendmsg "tops out at around 80-90 MB/s" with 904,539 sendmsg calls for 10x100 MB; with sendmmsg, 2,437
  sendmsg + 15,676 sendmmsg calls; with GSO, 18,824 sendmsg calls. "Up to 64 segments can be batched with the
  UDP_SEGMENT option." "UDP hasn't received quite as much attention as TCP, which puts QUIC at a disadvantage."
  Throughput after optimization is only in a chart. —
  [Cloudflare blog](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/)
- In-kernel QUIC vs kTLS (Xin Long's v19 cover letter, iperf over a 100G NIC, Gbit/s): MTU 1500, 64 KB messages QUIC
  3.48 vs kTLS 10.8; MTU 9000, 64 KB QUIC 8.04 vs kTLS 11.4; MTU 1500, 1 KB 2.27 vs 3.26. With 1-RTT encryption disabled
  vs plain TCP: MTU 1500, 64 KB 5.18 vs 23.9; MTU 9000, 64 KB 13.5 vs 39.2. Attributed causes: "The absence of Generic
  Segmentation Offload (GSO) for QUIC", "An additional data copy on the transmission (TX) path", "Extra encryption
  required for header protection in QUIC", "A longer header length for the stream data in QUIC." —
  [v19 cover letter, lore archive mirror](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)
- LWN (Jonathan Corbet, July 22, 2025, "QUIC for the kernel") reported the same pattern on an earlier revision: kTLS
  reached "nearly three times the throughput in some tests" and TCP was "winning by more than a factor of four in some
  cases" against unencrypted in-kernel QUIC. — [LWN](https://lwn.net/Articles/1029851/)

### Inferences

- Moving QUIC into the kernel does not by itself close the gap with TCP: the in-kernel implementation is still 3x slower
  than kTLS at 1500 MTU, and the listed causes (no GSO, header protection, longer headers) are protocol and offload
  issues, not the user/kernel boundary. This is the strongest datum for the post's thesis: the cost is mostly in missing
  offloads and per-packet work, not in "being in userspace".
- The Google 3.5x/2x and the WWW '24 numbers measure different things (server CPU at YouTube scale in 2016-17 vs client
  throughput/CPU in 2023-24); do not compare them directly.

### Gaps

- No primary source found giving a clean CPU-per-byte comparison of a modern userspace QUIC stack with GSO+GRO vs kernel
  TCP+kTLS on the same hardware.
- Microsoft's msquic performance dashboard (aka.ms/msquicperformance) was not opened; no msquic numbers recorded.

## UDP GSO and GRO on Linux

### Takeaway

UDP GSO (UDP_SEGMENT, Linux 4.18) lets an application hand the kernel one large buffer that is cut into MSS-sized UDP
datagrams as late as possible, possibly by the NIC; UDP GRO (UDP_GRO socket option, late 2018) is the receive-side
complement. Together they amortize per-packet stack traversal that TCP has long enjoyed via TSO/GRO.

### Cited Findings

- Kernel docs: "UDP segmentation offload allows a device to segment a large UDP packet into multiple UDP datagrams.
  Unlike UFO, these are not IP fragments. The payload size of each datagram is specified in skb_shinfo()->gso_size and
  the GSO type is SKB_GSO_UDP_L4. Devices advertise support for this using NETIF_F_GSO_UDP_L4." —
  [docs.kernel.org segmentation-offloads](https://docs.kernel.org/networking/segmentation-offloads.html)
- Kernel docs: "Generic segmentation offload is a pure software offload that is meant to deal with cases where device
  drivers cannot perform the offloads described above." And GRO "is the complement to GSO. Ideally any frame assembled
  by GRO should be segmented to create an identical sequence of frames using GSO". —
  [docs.kernel.org segmentation-offloads](https://docs.kernel.org/networking/segmentation-offloads.html)
- UDP GSO patch cover letter (Willem de Bruijn, Google, April 17, 2018): "Segmentation offload reduces cycles/byte for
  large packets by amortizing the cost of protocol stack traversal. This patchset implements GSO for UDP. A process can
  concatenate and submit multiple datagrams to the same destination in one send call by setting socket option
  SOL_UDP/UDP_SEGMENT with the segment size, or passing an analogous cmsg at send time." Benchmark: UDP 876 MB/s,
  624,666 calls/s; UDP GSO 2,139 MB/s, 36,282 calls/s, at essentially the same total cycles (~11.2 billion). —
  [LWN mirror of patch](https://lwn.net/Articles/752184/)
- UDP GRO patch cover letter (Paolo Abeni, Red Hat, October 19, 2018) adds the UDP_GRO socket option; "UDP GRO performs
  a socket lookup for each ingress packets and aggregate datagram" for sockets with a constant L4 tuple. —
  [LWN mirror of patch](https://lwn.net/Articles/768995/)
- Cloudflare: GSO "allows the application to pass a single [large buffer to the kernel], which will then take care of
  segmenting it into smaller packets"; "The kernel will try to postpone the segmentation as much as possible to reduce
  the overhead of traversing outgoing buffers"; "support for UDP GSO was recently added as well, in Linux 4.18." —
  [Cloudflare blog](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/)
- quic-go: "GSO is currently only available on Linux, for kernel versions 5.0 and newer." It recommends
  `sysctl -w net.core.rmem_max=7340032` and `net.core.wmem_max=7340032` because the default UDP buffer "on Linux this
  value is rather small, too small for high-bandwidth QUIC transfers." —
  [quic-go optimizations docs](https://quic-go.net/docs/quic/optimizations/)
- msquic lists "UDP send and receive coalescing support" and "Kernel stack bypass via XDP" (XDP for Windows) as library
  features. — [msquic README](https://github.com/microsoft/msquic/blob/main/README.md)

### Inferences

- Kernel version facts conflict slightly: Cloudflare says UDP GSO arrived in 4.18; quic-go gates its GSO use on 5.0+.
  Both can be true (quic-go may require later fixes); cite each as the source states it.
- GSO/GRO are the kernel's answer to "bypass": they keep QUIC on the normal socket path but cut syscalls and stack
  traversals per byte, the same amortization DPDK-style bypass seeks.

### Gaps

- The kernel docs page has no section specific to UDP GRO / fraglist GRO for UDP; LWN's UDP GRO page has no benchmark
  numbers.
- de Bruijn's cover letter TCP comparison numbers (if any) were not in the fetched view.

## In-kernel QUIC: status as of December 8, 2026

### Takeaway

Linux: Xin Long's series "net: introduce QUIC infrastructure and core subcomponents" v19 (parts 1-2 of 5: infrastructure
and subcomponents, 15 patches) was applied to netdev/net-next by Paolo Abeni on November 30, 2026. It is not in mainline
(mainline is at v7.4-rc6, December 6, 2026), so the earliest mainline release would be the next merge window (7.5). The
data path and socket APIs (parts 3-5) are a separate, later patchset, and the module is labeled EXPERIMENTAL. Windows:
msquic already ships in the Windows kernel as msquic.sys for HTTP.sys and SMB over QUIC.

### Cited Findings

- patchwork-bot reply, November 30, 2026: "This series was applied to netdev/net-next.git (main) by Paolo Abeni
  <pabeni@redhat.com>" for "[net-next,v19,01/15] net: define IPPROTO_QUIC and SOL_QUIC constants" through
  "[net-next,v19,15/15] quic: add packet parser base", first commit
  <https://git.kernel.org/netdev/net-next/c/9c70f91796fe>. —
  [lore archive mirror (netdev)](https://github.com/lore-kernel-org-archives/netdev.4/commit/4f773e26d6cdb7e040c304ee3f615f9fd94d1f25)
- Commit 9c70f91796fe in net-next: author Xin Long, authored 2026-11-23; committer Paolo Abeni, committed 2026-11-30
  11:22:47 UTC; message: "QUIC does not possess a protocol number allocated from IANA, and like IPPROTO_MPTCP,
  IPPROTO_QUIC is merely a value used when opening a QUIC socket with: socket(AF_INET, SOCK_STREAM, IPPROTO_QUIC);" and
  "Note we did not opt for UDP ULP for QUIC implementation" because connection migration "requires at least 2 UDP
  sockets for one QUIC connection" and in-kernel QUIC "wants to provide users with the TCP or SCTP like Socket APIs". —
  [net-next GitHub mirror](https://github.com/kernelorg-mirror/linux_kernel_git_netdev_net-next/commit/9c70f91796fe175ff597a1811aec934a4be8ccf1)
- Not in mainline: GitHub compare of 9c70f91796fe against torvalds/linux tag v7.4-rc6 reports "diverged" (the net-next
  commit has 912 ancestors not in v7.4-rc6), and v7.4-rc6 is the newest mainline tag, committed 2026-12-06. —
  [compare view](https://github.com/torvalds/linux/compare/9c70f91796fe175ff597a1811aec934a4be8ccf1...v7.4-rc6)
- v19 cover letter (posted November 22, 2026 19:27 -0500): "This patchset includes Parts 1–2, while Parts 3–5 will be
  submitted in a subsequent patchset." Part 3 is "Data Processing" (outqueue/inqueue, flow control, retransmission),
  Part 4 "Socket APIs" (bind/listen/connect/accept, sendmsg/recvmsg, sockopts), Part 5 docs and selftests. "Notice: The
  QUIC module is currently labeled as "EXPERIMENTAL"." —
  [v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)
- v19 design: "The central design is to implement QUIC within the kernel while delegating the handshake to userspace.
  Only the processing and creation of raw TLS Handshake Messages are handled in userspace, facilitated by a TLS library
  like GnuTLS." Kernel consumers "initiate a handshake request from the kernel to userspace using the existing
  net/handshake netlink", served by tlshd. —
  [v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)
- v19 motivation: "Enables kernel subsystems such as SMB and NFS to operate over QUIC with minimal changes"; "Handles
  all control messages in-kernel to reduce syscall overhead, incorporates zero-copy mechanisms such as sendfile() to
  minimize data movement, and is also structured to support future crypto hardware offloads." Use cases: "Stefan
  Metzmacher has integrated Linux QUIC into Samba for both client and server roles" (Samba MR 4019); curl HTTP/3
  integration; an HTTP/3 server by Moritz Buhl. —
  [v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)
- Earlier history: LWN's July 22, 2025 article covered the series; the out-of-tree module and libquic live at
  github.com/lxin/quic, whose README lists "Submit QUIC module to upstream kernel" and "Implement HW crypto offloading
  infrastructure" as next steps and requires kernel_version >= 6.1 to build out of tree. —
  [LWN](https://lwn.net/Articles/1029851/); [lxin/quic README](https://github.com/lxin/quic/blob/main/README.md)
- v11 of the series was posted March 24, 2026 (LWN patch digest). — [LWN](https://lwn.net/Articles/1064665/)
- Secondary report (Hardware Busters, December 1, 2026) matches the primary record: "applied to the netdev net-next tree
  on November 30 by networking maintainer Paolo Abeni", "v19 of the series, posted on November 23", first RFC to netdev
  in March 2024, "The module is also still marked EXPERIMENTAL". —
  [Hardware Busters](https://hwbusters.com/news/linux-7-5-is-getting-a-native-in-kernel-quic-stack-after-19-revisions/)
- Windows: "MsQuic is shipped in-box in the Windows kernel in the form of the `msquic.sys` driver, to support built-in
  HTTP and SMB features. User mode applications use `msquic.dll` (built from here) and package it with their app." —
  [msquic Platforms.md](https://github.com/microsoft/msquic/blob/main/docs/Platforms.md)
- SMB over QUIC (Microsoft Learn, updated September 15, 2025): "The server certificate creates a TLS 1.3-encrypted
  tunnel over the internet-friendly UDP port 443 instead of the legacy TCP port 445." Server: "Windows Server 2022
  Datacenter: Azure Edition ... or later" or "Any edition of Windows Server 2025 or later"; client: Windows 11. "Windows
  SMB clients still use TCP by default and will only attempt SMB over QUIC if the TCP attempt first fails or if
  intentionally requiring QUIC". —
  [Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-over-quic)

### Inferences

- "Linux 7.5 will have QUIC" is a projection, not a fact as of December 8, 2026: the code is in net-next, which feeds
  the next merge window, and mainline 7.4 is not yet released. Also, the applied half lacks the data path and socket API
  patches, so a 7.5 kernel with only parts 1-2 could not carry application data over IPPROTO_QUIC unless parts 3-5 also
  land in time. Secondary headlines ("apps can open QUIC connections with the same socket calls") overstate what is
  merged.
- Both OS kernels keep the TLS handshake in userspace (Linux via tlshd/net/handshake; on Windows, msquic uses Schannel),
  mirroring kTLS: the kernel takes the per-packet record crypto, userspace keeps the complex, rarely-run handshake.

### Gaps

- git.kernel.org, lore.kernel.org and patchwork.kernel.org returned bot challenges (Anubis) to automated fetches; the
  net-next state was verified through the GitHub mirrors of net-next and of the lore archive (same commit hashes as the
  patchwork-bot links), not git.kernel.org directly.
- No primary source checked for the date parts 3-5 will be posted or whether they target 7.5.
- Phoronix's article on the merge returned 403; kernelnewbies has no 7.5 page to check yet.
- No primary Microsoft source opened stating HTTP.sys's QUIC/HTTP/3 support version; only msquic's "built-in HTTP and
  SMB features" line.

## Tools to measure QUIC locally on Linux

### Takeaway

msquic's secnetperf is the most complete cross-platform QUIC throughput/latency tool; Xin Long's iperf fork compares
in-kernel QUIC with kTLS; quiche and ngtcp2 ship example client/server binaries suitable for ad-hoc transfers.

### Cited Findings

- secnetperf: "SecNetPerf is the standard (cross-platform) tool used for performance testing of MsQuic. It implements
  the protocol defined [in draft-banks-quic-performance]." Server: `secnetperf` or `secnetperf -exec:maxtput`; options
  include `-cc:<cubic,bbr>`, `-cpu:`, `-exec:<lowlat,maxtput,scavenger,realtime>`, `-stats:<0,1>`. —
  [msquic src/perf/readme.md](https://github.com/microsoft/msquic/blob/main/src/perf/readme.md)
- msquic on Linux "relies on OpenSSL for TLS 1.3 functionality". Performance data: "see the Performance dashboard"
  (aka.ms/msquicperformance). — [msquic Platforms.md](https://github.com/microsoft/msquic/blob/main/docs/Platforms.md);
  [msquic README](https://github.com/microsoft/msquic/blob/main/README.md)
- In-kernel QUIC vs kTLS: `git clone https://github.com/lxin/iperf.git`, then `iperf3 -s --pkey ... --cert ...` and
  `iperf3 -c $SERVER_IP --quic -l $PACKET_LEN`; requires the out-of-tree module from github.com/lxin/quic (kernel >=
  6.1) or a net-next kernel with `CONFIG_IP_QUIC=m`. —
  [lxin/quic README](https://github.com/lxin/quic/blob/main/README.md)
- The v19 cover letter also names NetPerfMeter: "The latest NetPerfMeter release supports Linux QUIC and can be used to
  run performance evaluations" (<https://www.nntb.no/~dreibh/netperfmeter/>). —
  [v19 cover letter](https://github.com/lore-kernel-org-archives/netdev.4/commit/26b45122d2291415cf69eb679b58ca9b704f98c8)
- quiche: command-line `quiche-client` and `quiche-server` from the quiche-apps crate, e.g.
  `cargo run --bin quiche-client -- https://cloudflare-quic.com/`. —
  [quiche README](https://github.com/cloudflare/quiche/blob/master/README.md)
- ngtcp2: example client and server under `examples/` (e.g. `examples/wsslclient [OPTIONS] <HOST> <PORT> [<URI>...]`). —
  [ngtcp2 README](https://github.com/ngtcp2/ngtcp2/blob/main/README.rst)
- quic-go: Linux buffer sysctls and GSO (kernel 5.0+) guidance as above. —
  [quic-go optimizations](https://quic-go.net/docs/quic/optimizations/)
- Methods used by the studies: Cloudflare counted syscalls with bpftrace and measured with h2load; WWW '24 used Linux tc
  to shape bandwidth and kernel/user profiling; Fastly measured single-core sustained throughput. —
  [Cloudflare](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/);
  [arXiv PDF](https://arxiv.org/pdf/2310.09423);
  [Fastly](https://www.fastly.com/blog/measuring-quic-vs-tcp-computational-efficiency)

### Inferences

- For a post-style local experiment: run secnetperf (or quiche-server/client) and iperf3 TCP over loopback or a real
  NIC, record CPU with `perf stat`/bpftrace syscall counts, then toggle GSO (msquic and quic-go use it automatically
  where available) to show the per-packet cost.

### Gaps

- No dedicated "quic-perf" tool page was opened; quic-go's perf tooling and h2load's HTTP/3 mode were not verified.
