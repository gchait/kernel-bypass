// Build the same 64-byte Ethernet/IPv4/UDP frame (18-byte payload to port 9) that
// udp_send's socket produces.
#pragma once
#include <arpa/inet.h>
#include <net/ethernet.h>
#include <net/if.h>
#include <netinet/ip.h>
#include <netinet/udp.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#define FRAME_LEN 60 // 64 on the wire with the FCS

static unsigned short csum(const void *data, int len) {
    const unsigned short *p = data;
    unsigned long sum = 0;
    for (; len > 1; len -= 2)
        sum += *p++;
    if (len)
        sum += *(const unsigned char *)p;
    while (sum >> 16)
        sum = (sum & 0xffff) + (sum >> 16);
    return ~sum;
}

static void build_frame(unsigned char *f, const char *iface, const char *dst_mac,
                        const char *src_ip, const char *dst_ip) {
    memset(f, 0, FRAME_LEN);
    struct ether_header *eth = (void *)f;
    sscanf(dst_mac, "%hhx:%hhx:%hhx:%hhx:%hhx:%hhx", &eth->ether_dhost[0],
           &eth->ether_dhost[1], &eth->ether_dhost[2], &eth->ether_dhost[3],
           &eth->ether_dhost[4], &eth->ether_dhost[5]);
    struct ifreq ifr = {0};
    strncpy(ifr.ifr_name, iface, IFNAMSIZ - 1);
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    ioctl(s, SIOCGIFHWADDR, &ifr);
    close(s);
    memcpy(eth->ether_shost, ifr.ifr_hwaddr.sa_data, 6);
    eth->ether_type = htons(ETHERTYPE_IP);
    struct iphdr *ip = (void *)(f + sizeof *eth);
    ip->version = 4;
    ip->ihl = 5;
    ip->ttl = 64;
    ip->protocol = IPPROTO_UDP;
    ip->tot_len = htons(20 + 8 + 18);
    inet_pton(AF_INET, src_ip, &ip->saddr);
    inet_pton(AF_INET, dst_ip, &ip->daddr);
    ip->check = csum(ip, 20);
    struct udphdr *udp = (void *)(ip + 1);
    udp->source = htons(40000);
    udp->dest = htons(9);
    udp->len = htons(8 + 18);
    memcpy(udp + 1, "kernel-bypass-test", 18);
}
