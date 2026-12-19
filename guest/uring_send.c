// Send the same 18-byte UDP payload (64-byte frames) through io_uring for a fixed time: 64 sends per submission, either
// with io_uring_enter per batch or with a kernel SQPOLL thread that picks up submissions with no system call.
// usage: uring_send batch|sqpoll DST_IP SECONDS
#include <arpa/inet.h>
#include <liburing.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>

#define BATCH 64

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: uring_send batch|sqpoll DST_IP SECONDS\n");
        return 2;
    }
    int sqpoll = strcmp(argv[1], "sqpoll") == 0;
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in dst = {.sin_family = AF_INET, .sin_port = htons(9)};
    inet_pton(AF_INET, argv[2], &dst.sin_addr);
    connect(fd, (struct sockaddr *)&dst, sizeof dst);
    static char payload[18] __attribute__((nonstring)) = "kernel-bypass-test";
    struct io_uring ring;
    struct io_uring_params p = {0};
    if (sqpoll) {
        p.flags = IORING_SETUP_SQPOLL | IORING_SETUP_SQ_AFF;
        p.sq_thread_cpu = 2;
        p.sq_thread_idle = 1000;
    }
    int err = io_uring_queue_init_params(4 * BATCH, &ring, &p);
    if (err) {
        fprintf(stderr, "init: %s\n", strerror(-err));
        return 1;
    }
    unsigned long sent = 0, failed = 0, inflight = 0;
    double start = now(), end = start + atof(argv[3]);
    while (now() < end) {
        while (inflight < 2 * BATCH) {
            struct io_uring_sqe *sqe = io_uring_get_sqe(&ring);
            if (!sqe)
                break;
            io_uring_prep_send(sqe, fd, payload, sizeof payload, 0);
            inflight++;
        }
        io_uring_submit(&ring);
        struct io_uring_cqe *cqe;
        unsigned head, n = 0;
        if (!sqpoll)
            io_uring_wait_cqe(&ring, &cqe);
        io_uring_for_each_cqe(&ring, head, cqe) {
            if (cqe->res > 0)
                sent++;
            else
                failed++;
            n++;
        }
        io_uring_cq_advance(&ring, n);
        inflight -= n;
    }
    printf("sent=%lu failed=%lu pps=%.0f\n", sent, failed, sent / (now() - start));
    return 0;
}
