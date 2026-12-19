// Send the same 64-byte frame through an AF_XDP socket on queue 0, in copy or zero-copy mode.
// usage: xsk_send IFACE DST_MAC SRC_IP DST_IP SECONDS copy|zerocopy
#include <errno.h>
#include <linux/if_link.h>
#include <net/if.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <xdp/xsk.h>

#include "frame.h"

#define NUM_FRAMES 4096
#define FRAME_SIZE XSK_UMEM__DEFAULT_FRAME_SIZE
#define BATCH 64

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    if (argc < 7) {
        fprintf(stderr, "usage: xsk_send IFACE DST_MAC SRC_IP DST_IP SECONDS copy|zerocopy\n");
        return 2;
    }
    int zerocopy = strcmp(argv[6], "zerocopy") == 0;
    size_t size = (size_t)NUM_FRAMES * FRAME_SIZE;
    void *buf = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    struct xsk_ring_prod fill, tx;
    struct xsk_ring_cons comp, rx;
    struct xsk_umem *umem;
    struct xsk_umem_config ucfg = {.fill_size = NUM_FRAMES / 2,
                                   .comp_size = NUM_FRAMES / 2,
                                   .frame_size = FRAME_SIZE,
                                   .frame_headroom = XDP_PACKET_HEADROOM};
    int err = xsk_umem__create(&umem, buf, size, &fill, &comp, &ucfg);
    if (err) {
        fprintf(stderr, "umem: %s\n", strerror(-err));
        return 1;
    }
    struct xsk_socket_config scfg = {.rx_size = XSK_RING_CONS__DEFAULT_NUM_DESCS,
                                     .tx_size = XSK_RING_PROD__DEFAULT_NUM_DESCS,
                                     .libxdp_flags = XSK_LIBXDP_FLAGS__INHIBIT_PROG_LOAD,
                                     .xdp_flags = XDP_FLAGS_DRV_MODE,
                                     .bind_flags = (zerocopy ? XDP_ZEROCOPY : XDP_COPY) | XDP_USE_NEED_WAKEUP};
    struct xsk_socket *xsk;
    err = xsk_socket__create(&xsk, argv[1], 0, umem, &rx, &tx, &scfg);
    if (err) {
        fprintf(stderr, "socket: %s\n", strerror(-err));
        return 1;
    }
    for (int i = 0; i < NUM_FRAMES; i++)
        build_frame((unsigned char *)buf + (size_t)i * FRAME_SIZE + XDP_PACKET_HEADROOM, argv[1], argv[2], argv[3],
                    argv[4]);
    unsigned long sent = 0, kicks = 0;
    unsigned int next = 0, outstanding = 0;
    double start = now(), end = start + atof(argv[5]);
    while (now() < end) {
        __u32 idx;
        unsigned int n = xsk_ring_prod__reserve(&tx, BATCH, &idx);
        if (n > NUM_FRAMES - outstanding)
            n = 0;
        for (unsigned int i = 0; i < n; i++) {
            struct xdp_desc *d = xsk_ring_prod__tx_desc(&tx, idx + i);
            d->addr = (__u64)((next++) % NUM_FRAMES) * FRAME_SIZE + XDP_PACKET_HEADROOM;
            d->len = FRAME_LEN;
        }
        if (n) {
            xsk_ring_prod__submit(&tx, n);
            outstanding += n;
        }
        if (xsk_ring_prod__needs_wakeup(&tx)) {
            sendto(xsk_socket__fd(xsk), NULL, 0, MSG_DONTWAIT, NULL, 0);
            kicks++;
        }
        __u32 cidx;
        unsigned int done = xsk_ring_cons__peek(&comp, NUM_FRAMES, &cidx);
        if (done) {
            xsk_ring_cons__release(&comp, done);
            outstanding -= done;
            sent += done;
        }
    }
    double el = now() - start;
    printf("sent=%lu kicks=%lu pps=%.0f\n", sent, kicks, sent / el);
    xsk_socket__delete(xsk);
    xsk_umem__delete(umem);
    return 0;
}
