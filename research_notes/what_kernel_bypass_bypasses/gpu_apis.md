# Low-level graphics APIs (Vulkan, Direct3D 12) and the kernel

All quotes below were read in full from the live page on December 8, 2026 (raw HTML fetched and converted to text
locally, then grepped; not search snippets). docs.kernel.org pages showed version "7.4.0-rc6" in their header at fetch
time.

## 1. What "low-level"/"explicit" means for Vulkan and D3D12 versus OpenGL/D3D11

### Takeaway

"Low-level" means the application takes over work the driver used to do for it: synchronization, cache management,
memory and residency management, and error checking. Command buffers are built cheaply in userspace. None of the vendor
docs describe it as removing the kernel; they describe it as removing driver overhead and validation.

### Cited Findings

- Vulkan Guide: "Vulkan is not a direct replacement for OpenGL, but rather an explicit API that allows for more explicit
  control of the GPU." Also: "Vulkan puts more work and responsibility into the application." —
  [Vulkan Guide: What is Vulkan?](https://docs.vulkan.org/guide/latest/what_is_vulkan.html) (read via WebFetch
  summarizer; the quotes are as returned)
- Vulkan spec, synchronization: "Synchronization of access to resources is primarily the responsibility of the
  application in Vulkan. The order of execution of commands with respect to the host and other commands on the device
  has few implicit guarantees, and needs to be explicitly specified. Memory caches and other optimizations are also
  explicitly managed" —
  [Vulkan spec: Synchronization and Cache Control](https://docs.vulkan.org/spec/latest/chapters/synchronization.html)
- Vulkan spec, validation: "One of the core principles of Vulkan is that building and submitting command buffers should
  be highly efficient. Thus error checking and validation of state in the core layer is minimal, although more rigorous
  validation can be enabled through the use of layers. Validation of correct API usage is left to validation layers."
  and "Once validated, released applications should not enable validation layers by default." —
  [Vulkan spec: Fundamentals](https://docs.vulkan.org/spec/latest/chapters/fundamentals.html)
- Vulkan Guide: "Since Vulkan doesn't do any error checking, it is very important, when developing, to enable the
  Validation Layers right away to help catch invalid behavior. Applications should also never ship the Validation Layers
  with their application as they noticeably reduce performance" —
  [Vulkan Guide: Validation overview](https://docs.vulkan.org/guide/latest/validation_overview.html)
- D3D12: "Direct3D 12 is unique in that it provides a lower level of hardware abstraction than previous versions do,
  which allows you to significantly improve the multi-core CPU scaling of your title" and "with Direct3D 12, your title
  is responsible for its own memory management." Benefits listed versus D3D11: "Vastly reduced CPU overhead." "Direct3D
  12 is designed to make full use of multi-threading, careful CPU/GPU synchronization, and the transition and re-use of
  resources from one purpose to another." Conclusion: "Ease of development, high level constructs, and compiler support
  have been scaled back to enable this." —
  [Microsoft Learn: What is Direct3D 12](https://learn.microsoft.com/en-us/windows/win32/direct3d12/what-is-directx-12-)
- D3D12 memory: "Moving to D3D12 involves doing proper synchronization and management of memory residency. Managing
  memory residency means even more synchronization must be done." —
  [Microsoft Learn: Memory Management in Direct3D 12](https://learn.microsoft.com/en-us/windows/win32/direct3d12/memory-management)
- D3D12 residency, with the OS kernel still in charge of the budget: "GPUs do not yet support page-faulting, so
  applications must commit data into physical memory while the GPU could access it. This process is known as 'making
  something resident'" ... "If an application doesn't stay within its budget, the process will be intermittently frozen
  to allow other applic[ations to run]" ... "the reservation information helps the OS kernel quickly minimize the impact
  of large memory pressure situations." and "While it is true that kernel can shift some heaps on discrete adapters from
  video memory to system memory, it does so only as an extreme last resort." —
  [Microsoft Learn: Residency](https://learn.microsoft.com/en-us/windows/win32/direct3d12/residency) (one sentence was
  truncated in my extraction at "applic"; the bracketed completion is mine)
- Vulkan memory model: "VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT bit specifies that memory allocated with this type is the
  most efficient for device access." "VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT bit specifies that memory allocated with this
  type can be mapped for host access using vkMapMemory." —
  [Vulkan spec: Memory Allocation](https://docs.vulkan.org/spec/latest/chapters/memory.html)

### Inferences

- The "overhead" removed is the driver's per-call state tracking, validation, implicit hazard tracking and memory
  management. The Microsoft residency page shows the kernel (VidMm) still enforces the budget and can freeze or demote
  an over-budget process.
- The DEVICE_LOCAL plus HOST_VISIBLE combination is the Vulkan-side view of a CPU-mappable VRAM window, which is what
  Resizable BAR enlarges (section 5).

### Gaps

- No Khronos or Microsoft page I read explicitly contrasts OpenGL/D3D11 implicit sync or driver memory management in one
  sentence; the D3D12 page compares to D3D11 only by benefits.

## 2. Linux: how a Vulkan driver submits work and what the kernel still does

### Takeaway

On Linux the Vulkan driver (RADV, ANV, NVK, etc.) runs in userspace. It allocates buffer objects through DRM/GEM, maps
them, writes command buffers into them, and submits through a driver-specific ioctl. The kernel handles GPU virtual
address spaces (page tables), scheduling and flow control (DRM GPU scheduler), fences and syncobjs, eviction and
migration, hang detection and reset, and access control through render nodes.

### Cited Findings

- GEM, submission is a driver ioctl: per the DRM memory-management doc, "Device-specific operations, such as command
  execution," are left to driver-specific ioctls; command execution, "providing a command execution interface to
  clients," is called "perhaps the most important GEM function for GPU devices." Mapping: "The mmap system call can't be
  used directly to map GEM objects, as they don't have their own file handle." "DRM identifies the GEM object to be
  mapped by a fake offset passed through the mmap offset argument." —
  [docs.kernel.org: DRM Memory Management](https://docs.kernel.org/gpu/drm-mm.html) (these four quotes came via the
  WebFetch summarizer on the first 100k characters of that page)
- GPU VA manager: "The DRM GPU VA Manager, represented by struct drm_gpuvm keeps track of a GPU's virtual address (VA)
  space and manages the corresponding virtual mappings represented by drm_gpuva objects." Also: "The drm_gpuvm structure
  contains a special drm_gpuva representing the portion of VA space reserved by the kernel." —
  [docs.kernel.org: DRM Memory Management, DRM GPUVM](https://docs.kernel.org/gpu/drm-mm.html)
- GPU scheduler: "The GPU scheduler provides entities which allow userspace to push jobs into software queues which are
  then scheduled on a hardware run queue. The software queues have a priority among them." Priorities include "(e.g.,
  HIGH_HW,HIGH_SW, KERNEL, NORMAL)". Flow control: "If by executing one more job the scheduler's credit count would
  exceed the scheduler's credit limit, the job won't be executed." —
  [docs.kernel.org: GPU Scheduler](https://docs.kernel.org/gpu/drm-mm.html)
- Sync objects: "DRM synchronisation objects (syncobj, see struct drm_syncobj) provide a container for a synchronization
  primitive which can be used by userspace to explicitly synchronize GPU commands, can be shared between userspace
  processes, and can be shared between different DRM drivers. Their primary use-case is to implement Vulkan fences and
  semaphores." And: "When GPU work which waits on a syncobj is enqueued in a DRM driver, at the time the work is
  enqueued, it waits on the syncobj's fence before submitting the work to hardware." —
  [docs.kernel.org: DRM Sync Objects](https://docs.kernel.org/gpu/drm-mm.html)
- Reset: "The KMD is responsible for checking if the device needs a reset, and to perform it as needed. Usually a hang
  is detected when a job gets stuck executing." "Device resets can not be disabled without tainting the kernel" —
  [docs.kernel.org: DRM userspace API, Device reset](https://docs.kernel.org/gpu/drm-uapi.html)
- Access control, render nodes: "Render nodes solely serve render clients, that is, no modesetting or privileged ioctls
  can be issued on render nodes." "With render nodes, user-space can now control access to the render node via basic
  file-system access-modes." "a client can open the render node and is immediately granted GPU access." —
  [docs.kernel.org: DRM userspace API, Render nodes](https://docs.kernel.org/gpu/drm-uapi.html)
- Intel xe exec path (concrete example of what one submission ioctl does): xe forces "the user to use in / out fences on
  every exec rather than the kernel tracking dependencies of BO" and has "a VM bind IOCTL which uses the same in / out
  fence interface as exec." The kernel still has "to rebind userptrs in the VM that have been invalidated since the last
  exec, likewise we also have to rebind BOs that have been evicted by the kernel." Flow control is via the DRM
  scheduler: "The DRM scheduler will then hold all jobs until space in the ring is available." Exec flow includes
  "Validate BOs that have been evicted", "Create job", "Install in / out fences for job", "Submit job". —
  [docs.kernel.org: xe Command submission](https://docs.kernel.org/gpu/xe/xe_cs.html)
- xe execution queues: "An execution queue is tied to an address space (VM)." "The execution queue sits on top of the
  submission backend. It opaquely handles the GuC and Execlist backends whichever the platform uses" —
  [docs.kernel.org: xe Execution Queue](https://docs.kernel.org/gpu/xe/xe_exec_queue.html)

### Inferences

- The Vulkan "explicit sync" model maps onto kernel syncobjs; the kernel still waits on fences before submitting to
  hardware (syncobj doc) and the xe design pushes dependency tracking onto userspace but keeps eviction and rebinds in
  the kernel.
- Per-process GPU address spaces (drm_gpuvm, the "VM" an xe exec queue is tied to) are the GPU-side equivalent of CPU
  page tables: the isolation mechanism the kernel keeps even when it does not inspect command contents.

### Gaps

- I did not open the amdgpu CS ioctl or i915 execbuffer docs specifically; the amdgpu userq page (section 4) confirms
  "the CS IOCTL" exists and goes through the DRM scheduler for kernel queues.
- I did not read a kernel doc stating whether the kernel parses/validates command buffer contents on modern AMD/Intel
  GPUs (it relies on GPU VM isolation instead); not claimed.

## 3. Windows: WDDM user-mode driver vs kernel (Dxgkrnl), GPU scheduling

### Takeaway

WDDM splits every GPU driver into a vendor user-mode driver (UMD, a DLL loaded by the D3D runtime) and a vendor
kernel-mode driver (KMD), with Microsoft's Dxgkrnl in between owning the video memory manager (VidMm) and GPU scheduler
(VidSch). Hardware-accelerated GPU scheduling (HAGS) moves high-frequency scheduling from a CPU thread to a GPU-side
processor but keeps Windows in charge of priority.

### Cited Findings

- "The Windows Display Driver Model (WDDM) has user-mode and kernel-mode components." "The Direct3D runtime is a
  user-mode component" ... "gdi32 'thunk' that routes the call to the appropriate kernel-mode function in the DirectX
  kernel subsystem (Dxgkrnl)." "Dxgkrnl includes subcomponents such as the display port driver, the memory manager
  (VidMm), and the scheduler (VidSch)." "dxgmms2.sys, which implements the GPU/NPU scheduler and video memory manager
  for WDDM versions 2.0 and later." "The UMD is a dynamic-link library (DLL) that the Direct3D runtime loads." "A
  graphics hardware vendor must supply both a UMD and KMD." —
  [Microsoft Learn: WDDM architecture](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/windows-vista-and-later-display-driver-model-architecture)
  (page updated 2025-11-07)
- HAGS background: "We have always had a high-priority thread running on the CPU that coordinates, prioritizes, and
  schedules the work submitted by various applications." "This approach to scheduling the GPU has some fundamental
  limitations in terms of submission overhead, as well as latency for the work to reach the GPU." "With the right
  hardware and drivers, Windows can now offload most of GPU scheduling to a dedicated GPU-based scheduling processor."
  "Windows continues to control prioritization and decide which applications have priority among contexts. We offload
  high frequency tasks to the GPU scheduling processor, handling quanta management and context switching of various GPU
  engines." Requires "a WDDMv2.7 driver". Introduced in the "Windows 10 May 2020 update" as "a user opt-in, but off by
  default option". —
  [DirectX Developer Blog: Hardware Accelerated GPU Scheduling (2020)](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/)
- Same post on the batching tradeoff: "an application would typically do GPU work on frame N, and have the CPU run ahead
  and work on preparing GPU commands for frame N+1. This buffering of GPU commands into batches allows an application to
  submit just a few times per frame, minimizing the cost of scheduling" and "most applications have been designed to
  hide scheduling costs through buffering." —
  [same](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/)
- UMD role (from the WSL post): "The UMD is responsible for things like compiling shaders to hardware specific byte code
  and translating API rendering requests into actual GPU instructions in command buffers to be executed by the GPU." —
  [DirectX Developer Blog: DirectX is coming to WSL](https://devblogs.microsoft.com/directx/directx-heart-linux/)

### Inferences

- The HAGS blog's batching point supports the article's thesis: per-submission kernel cost is amortized because a frame
  is submitted in a few large batches, so the kernel transition is not where the time goes.

### Gaps

- The 2020 HAGS post states "off by default"; I did not find/open a primary page stating current default status (the
  Learn URL I tried for a HAGS page returned "We couldn't find this page"). Do not claim the 2026 default.

## 4. True userspace submission (user queues / doorbells) as of December 2026

### Takeaway

Real kernel-bypassing submission exists. amdgpu has documented user mode queues: after an ioctl-based setup, the app
writes packets to a ring and rings an MMIO doorbell with no per-submission ioctl. Windows documents user-mode work
submission via doorbells (WDDM 3.2, labeled prerelease/under development). In both, the kernel still creates and
validates queues, owns GPU page tables and eviction (preempting queues to migrate memory), protected fences, hang
detection/reset, and power. So "submission always goes through the kernel" is false as an absolute; "setup, memory and
recovery still go through the kernel" holds.

### Cited Findings

- amdgpu userq: "Similar to the KFD, GPU engine queues move into userspace. The idea is to let user processes manage
  their submissions to the GPU engines directly, bypassing IOCTL calls to the driver to submit work. This reduces
  overhead and also allows the GPU to submit work to itself." —
  [docs.kernel.org: amdgpu User Mode Queues](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Doorbell mechanism: "A doorbell is a piece of one of the device's MMIO BARs which can be mapped to specific user
  queues." "Writing to the doorbell wakes the firmware and causes it to fetch the wptr and start processing the packets
  in the queue." "Once the queue has been created, the application can write packets directly into the queue, update the
  wptr, and write to the doorbell offset to kick off work in the user queue." —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Kernel still validates setup: "The kernel driver then validates the MQD provided by the application and translates the
  MQD into the engine specific MQD format" and "GPU virtual addresses used for queues and related data ... should be
  validated by the kernel mode driver to prevent the user from specifying invalid GPU virtual addresses." —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Kernel still owns memory: "The kernel driver will only allow user queues to run when all buffers are mapped. If there
  is a memory event that requires buffer migration, the kernel driver will preempt the user queues, migrate buffers to
  where they need to be, update the GPUVM page tables and invaldidate the TLB, and then resume the user queues." —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Protected fences: "we've added a protected fence packet. This packet works by writing a monotonically increasing value
  to a memory location that only privileged clients have write access to. User queues only have read access." —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Reset caveat: "Since there are no kernel fences for most user queues, they will usually only be detected when some
  other event happens; e.g., a memory event which requires migration of buffers." QUERY_STATUS is marked "(WIP)". —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Partial coverage: "a GPU may support user queues for GFX, compute, and SDMA, but not for VCN, JPEG, and VPE. UMDs need
  to support both." "Kernel queues only mirrors the behavior on all existing GPUs." —
  [same](https://docs.kernel.org/gpu/amdgpu/userq.html)
- Module parameter: "user_queue (int) Enable user queues on systems that support user queues. Possible values: -1 = auto
  (ASIC specific default) 0 = user queues disabled 1 = user queues enabled and kernel queues enabled (if supported) 2 =
  user queues enabled and kernel queues disabled" —
  [docs.kernel.org: amdgpu Module Parameters](https://docs.kernel.org/gpu/amdgpu/module-parameters.html)
- Mesa userspace knobs exist: Mesa's env var docs list "userqnoshadowregs Disable register shadowing in userqueue" and
  "userqjoblog Print submitted, completed… job info for userqueues." (under the AMD_DEBUG section) —
  [Mesa: Environment Variables](https://docs.mesa3d.org/envvars.html)
- Windows UM work submission: "This article describes the user-mode (UM) work submission feature that is still under
  development as of Windows 11, version 24H2 (WDDM 3.2). UM work submission enables applications to submit work to the
  GPU directly from user mode with very low latency." Page carries a prerelease notice. "IHV drivers and hardware that
  support UM work submission must continue to support the traditional kernel-mode work submission model simultaneously."
  "UM submission described in this article is limited to render only/compute class of scenarios. The presentation
  pipeline continues to be based on kernel-mode submission for now" —
  [Microsoft Learn: User-Mode Work Submission](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission)
- Windows doorbells: "A doorbell is a mechanism to indicate to a GPU engine that new work is queued in its work queue.
  Doorbells are typically registered in the PCIe BAR (base address bar) or system memory." On
  D3DKMTNotifyWorkSubmission: "The point of this feature is a low latency work submission path, where KMD isn't involved
  or aware when work is submitted." Kernel still: "In the event of any device-lost scenarios (TDR/GPU Stop/Page, etc.),
  Dxgkrnl disconnects the doorbell" and "In user-mode work submission, Dxgkrnl monitors whether a GPU engine is making
  progress using TDR timeout cadence". —
  [same](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission)
- Windows UM submission in VMs: "user-mode submission is expected to significantly benefit such applications if they're
  running inside a container or virtual machine (VM). This benefit is because the user-mode driver (UMD) running in the
  VM can directly submit work to the GPU without having to send a message to the host." —
  [same](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission)

### Inferences

- The amdgpu doc's own words ("Kernel queues only mirrors the behavior on all existing GPUs", "-1 = auto (ASIC specific
  default)") indicate user queues are per-ASIC and not universal; whether any shipping ASIC defaults to user queues for
  graphics is not stated in what I read.
- The doorbell is itself a slice of a PCIe BAR mapped into the process, so the CPU-to-GPU MMIO mapping that BARs provide
  is what makes kernel-free submission possible. That links sections 4 and 5.

### Gaps

- Which ASICs default to user queues, and whether RADV (not only radeonsi/AMD_DEBUG) uses them by default in Mesa as of
  December 2026: not established from a primary page.
- Intel xe user queues: the xe docs index I read (Command submission, Execution Queue) shows only ioctl-based exec plus
  GuC firmware scheduling; I found no xe user-queue doc. Absence in these pages is not proof it doesn't exist.
- NVIDIA doorbell-based submission (proprietary/open kernel modules): not researched; no primary source opened.
- Whether Windows UM work submission has shipped beyond "under development as of ... 24H2" by December 2026: the page as
  read still carries the prerelease wording.

## 5. Resizable BAR

### Takeaway

By default a discrete GPU exposes only a 256 MB window of VRAM to the CPU over PCIe. Resizable BAR (a PCI-SIG
capability) lets the OS renegotiate the BAR so the whole VRAM is CPU-addressable, and the OS maps CPU virtual addresses
straight onto it. It changes how much VRAM the CPU can write directly; it does not change who submits work.

### Cited Findings

- "A discrete graphics processing unit (GPU) usually has only a small portion of its frame buffer exposed over the PCI
  bus. For compatibility with 32-bit operating systems, discrete GPUs usually claim a 256 MB I/O region for their frame
  buffers." "On GPUs that support a resizable base address register (BAR), Windows renegotiates the size of a GPU's BAR
  after firmware initialization in Windows Display Driver Model (WDDM) v2 and later. For more information about
  resizable BAR, see the Resizable BAR Capability specification in the PCI SIG Specifications Library." "When the
  renegotiation is successful, the kernel-mode driver observes that the GPU BAR is resized to its maximum size to expose
  the entire VRAM of the discrete GPU." "The video memory manager maps CPU virtual addresses directly to this range when
  the CPU needs to access the content of the memory segment." —
  [Microsoft Learn: Resizable BAR support](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/resizable-bar-support)
- NVIDIA: "Resizable BAR is an optional PCI Express interface technology." "Using Resizable BAR, assets can instead be
  requested as-needed and sent in full, so the CPU can efficiently access the entire frame buffer. And if multiple
  requests are made, transfers can occur concurrently, rather than queuing." Requirements: "a GeForce RTX 30 Series
  graphics card with a supported VBIOS, a compatible CPU, compatible motherboard, motherboard SBIOS update, and our
  newest GeForce Game Ready driver." (dated March 30, 2021) —
  [NVIDIA: GeForce RTX 30 Series Performance Accelerates With Resizable BAR Support](https://www.nvidia.com/en-gb/geforce/news/geforce-rtx-30-series-resizable-bar-support/)
  (read via the page's .md rendition)

### Inferences

- In Vulkan terms, ReBAR is what lets a driver expose a large DEVICE_LOCAL | HOST_VISIBLE memory type (section 1), so
  the app can memcpy straight into VRAM instead of staging through system memory and a GPU copy.
- NVIDIA's marketing phrasing ("sent in full", "concurrently, rather than queuing") is vendor copy; the Microsoft page
  is the cleaner technical source.

### Gaps

- AMD Smart Access Memory page (amd.com) did not render content to my fetchers (WebFetch timed out; raw HTML had no
  matching text). Not cited.
- PCI-SIG Resizable BAR ECN is member-gated; not opened. Linux kernel doc for amdgpu BAR resizing not found in the pages
  I read (driver-core.html had no match).
- Intel Arc ReBAR docs not opened.

## 6. WSL2 GPU paravirtualization (/dev/dxg, dxgkrnl, D3D12, Mesa Dozen)

### Takeaway

In WSL2 there is no Linux DRM driver for the real GPU. A Microsoft Linux kernel driver (dxgkrnl) exposes /dev/dxg, whose
ioctls mirror Windows D3DKMT calls and are forwarded over VMBus to the Windows host's Dxgkrnl. The vendor's D3D12 UMD,
recompiled for Linux, builds the command buffers in the guest. Vulkan in WSL2 is provided by Mesa's Dozen (dzn), Vulkan
layered over D3D12. So on the author's test machine every kernel-side step crosses a VM boundary to the Windows kernel.

### Cited Findings

- "This technology is referred to as WDDM GPU Paravirtualization, or GPU-PV for short." "To bring support for GPU
  acceleration to WSL 2, WDDMv2.9 will expand the reach of GPU-PV to Linux guests." —
  [DirectX Developer Blog: DirectX is coming to WSL (2020)](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- "Dxgkrnl is a brand-new kernel driver for Linux that exposes the /dev/dxg device to user mode Linux. /dev/dxg exposes
  a set of IOCTL that closely mimic the native WDDM D3DKMT kernel service layer on Windows. Dxgkrnl inside of the Linux
  kernel connects over the VM Bus to its big brother on the Windows host and uses this VM bus connection to communicate
  with the physical GPU." — [same](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- "the version of dxgkrnl inside of the Linux kernel is a clean room implementation of a Linux GPU driver based on our
  GPU-PV protocol and doesn't share anything else in common with its similarly named Windows counterpart." —
  [same](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- "libd3d12.so is compiled from the same source code as d3d12.dll on Windows but for a Linux target. It offers the same
  level of functionality and performance (minus virtualization overhead)." DxCore "abstracts the differences in how the
  various WDDM services make their way to the kernel (service table on Windows versus IOCTL on Linux)." The vendor UMD
  is recompiled for Linux and "The host driver package is mounted inside of WSL at /usr/lib/wsl/drivers". —
  [same](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- "There is no partitioning of resources between Linux and Windows or limit imposed on Linux applications." —
  [same](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- In 2020 Vulkan was not yet covered: "What about Vulkan? We are still exploring how best to support Vulkan in WSL" —
  [same](https://devblogs.microsoft.com/directx/directx-heart-linux/)
- Dozen merged into Mesa: MR "dozen: Vulkan on D3D12", state merged, merged_at 2022-03-25; description: "That's not to
  say this driver is production ready (at least not yet)" —
  [freedesktop GitLab: mesa!14766](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/14766) (read via the GitLab
  API)
- Mesa's d3d12 Gallium driver docs reference WSL detection directly: the readback-thread option's default is "up to 8
  threads (capped by CPU count) for hardware adapters on WSL (/dev/dxg), and serial on Windows, WARP, or native Linux
  without /dev/dxg." — [Mesa docs: D3D12](https://docs.mesa3d.org/drivers/d3d12.html)
- Windows UM work submission lists VMs as a motivating case (UMD in a VM submitting "without having to send a message to
  the host") —
  [Microsoft Learn: User-Mode Work Submission](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/user-mode-work-submission)

### Inferences

- In WSL2 a Vulkan call goes Vulkan (dzn) → D3D12 (libd3d12.so) → vendor UMD → D3DKMT-style ioctl on /dev/dxg → VMBus →
  host Dxgkrnl → vendor KMD. Benchmarks on WSL2 therefore measure a paravirtualized kernel path, not native DRM; results
  there shouldn't be generalized to native Linux.
- Whether dzn is conformant or used by default by the author's distro is not established; check `vulkaninfo` driver name
  on the machine rather than assuming.

### Gaps

- No Mesa docs page for dzn exists at docs.mesa3d.org/drivers/dzn.html (404). Dozen's December 2026 conformance level
  and default enablement in distro Mesa packages: not established from a primary source (only Phoronix/forum search
  hits, not used).
- The 2020 WSL blog predates later changes (WSLg, upstreaming status of dxgkrnl); current upstream status of the dxgkrnl
  driver not checked.
