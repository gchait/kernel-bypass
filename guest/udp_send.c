// Send 18-byte UDP payloads (64-byte frames on the wire) through a kernel UDP socket for a fixed time.
// usage: udp_send sendto|sendmmsg DST_IP SECONDS
#define _GNU_SOURCE
#include <arpa/inet.h>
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
        fprintf(stderr, "usage: udp_send sendto|sendmmsg DST_IP SECONDS\n");
        return 2;
    }
    int mmsg = strcmp(argv[1], "sendmmsg") == 0;
    double secs = atof(argv[3]);
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in dst = {.sin_family = AF_INET, .sin_port = htons(9)};
    inet_pton(AF_INET, argv[2], &dst.sin_addr);
    connect(fd, (struct sockaddr *)&dst, sizeof dst);
    char payload[18] __attribute__((nonstring)) = "kernel-bypass-test";
    struct iovec iov = {payload, sizeof payload};
    struct mmsghdr msgs[BATCH];
    memset(msgs, 0, sizeof msgs);
    for (int i = 0; i < BATCH; i++) {
        msgs[i].msg_hdr.msg_iov = &iov;
        msgs[i].msg_hdr.msg_iovlen = 1;
    }
    unsigned long sent = 0, failed = 0;
    double end = now() + secs, start = now();
    while (now() < end) {
        if (mmsg) {
            int n = sendmmsg(fd, msgs, BATCH, 0);
            if (n > 0)
                sent += n;
            else
                failed++;
        } else {
            if (send(fd, payload, sizeof payload, 0) > 0)
                sent++;
            else
                failed++;
        }
    }
    printf("sent=%lu failed=%lu pps=%.0f\n", sent, failed, sent / (now() - start));
    return 0;
}
