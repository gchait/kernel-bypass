// Send a prebuilt 64-byte Ethernet/IPv4/UDP frame through an AF_PACKET socket, the socket type Scapy uses on Linux.
// usage: packet_send IFACE DST_MAC SRC_IP DST_IP SECONDS [qdisc-bypass]
#include <arpa/inet.h>
#include <linux/if_packet.h>
#include <net/ethernet.h>
#include <net/if.h>
#include <netinet/ip.h>
#include <netinet/udp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>

#include "frame.h"

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    if (argc < 6) {
        fprintf(stderr, "usage: packet_send IFACE DST_MAC SRC_IP DST_IP SECONDS [qdisc-bypass]\n");
        return 2;
    }
    int fd = socket(AF_PACKET, SOCK_RAW, htons(ETH_P_ALL));
    if (fd < 0) {
        perror("socket");
        return 1;
    }
    if (argc > 6 && strcmp(argv[6], "qdisc-bypass") == 0) {
        int one = 1;
        if (setsockopt(fd, SOL_PACKET, PACKET_QDISC_BYPASS, &one, sizeof one)) {
            perror("bypass");
            return 1;
        }
    }
    struct sockaddr_ll ll = {.sll_family = AF_PACKET, .sll_ifindex = if_nametoindex(argv[1]), .sll_halen = 6};
    if (bind(fd, (struct sockaddr *)&ll, sizeof ll)) {
        perror("bind");
        return 1;
    }
    unsigned char frame[FRAME_LEN];
    build_frame(frame, argv[1], argv[2], argv[3], argv[4]);
    double secs = atof(argv[5]);
    unsigned long sent = 0, failed = 0;
    double start = now(), end = start + secs;
    while (now() < end) {
        if (send(fd, frame, FRAME_LEN, 0) > 0)
            sent++;
        else
            failed++;
    }
    printf("sent=%lu failed=%lu pps=%.0f\n", sent, failed, sent / (now() - start));
    return 0;
}
