// Nanoseconds per call for work the kernel arranged so that the common case needs no system call:
//   clock_gettime through the vDSO against the same call forced through syscall(2),
//   an uncontended pthread mutex lock/unlock (a futex that never waits) against two threads contending for it.
// Run the contended case under `strace -f -c -e futex` to count the futex calls each case makes.
// usage: syscall_skip vdso|syscall|mutex|contended
#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define N 10000000L

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static volatile long counter;

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e9 + t.tv_nsec;
}

static void *worker(void *arg) {
    for (long i = 0; i < N; i++) {
        pthread_mutex_lock(&lock);
        counter++;
        pthread_mutex_unlock(&lock);
    }
    return arg;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: syscall_skip vdso|syscall|mutex|contended\n");
        return 2;
    }
    struct timespec ts;
    double start = now();
    if (strcmp(argv[1], "vdso") == 0) {
        for (long i = 0; i < N; i++)
            clock_gettime(CLOCK_MONOTONIC, &ts);
    } else if (strcmp(argv[1], "syscall") == 0) {
        for (long i = 0; i < N; i++)
            syscall(SYS_clock_gettime, CLOCK_MONOTONIC, &ts);
    } else if (strcmp(argv[1], "mutex") == 0) {
        worker(NULL);
    } else {
        pthread_t a, b;
        pthread_create(&a, NULL, worker, NULL);
        pthread_create(&b, NULL, worker, NULL);
        pthread_join(a, NULL);
        pthread_join(b, NULL);
    }
    long ops = strcmp(argv[1], "contended") == 0 ? 2 * N : N;
    printf("%s ns_per_op=%.1f\n", argv[1], (now() - start) / ops);
    return 0;
}
