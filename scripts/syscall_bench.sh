#!/bin/bash
# Median of three runs of guest/syscall_skip for each case, plus the futex and
# clock_gettime system calls each case makes (strace -c), written to
# results/syscall_skip.txt. Needs a guest from `lab.py up` with syscall_skip.c and now.h
# in /root/kb.
cd "$(dirname "${0}")/.." || exit 1
# shellcheck disable=SC2016 # the guest shell expands this script
python3 scripts/lab.py run 'cd /root/kb &&
gcc -O2 -Wall -pthread -o syscall_skip syscall_skip.c &&
echo "clocksource:" \
    "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)," \
    "kernel $(uname -r)"
for m in vdso syscall mutex contended; do
    printf "%-10s ns/op, median of 3: " $m
    for i in 1 2 3; do taskset -c 1,2 ./syscall_skip $m | grep -oE "[0-9.]+$"; done |
        sort -n | sed -n 2p
done
for m in vdso syscall mutex contended; do
    printf "%-10s system calls under strace: " $m
    strace -f -c -e trace=futex,clock_gettime taskset -c 1,2 ./syscall_skip $m 2>&1 \
        >/dev/null |
        awk "/futex|clock_gettime/ && !/total/ {printf \"%s=%s \", \$NF, \$4}"
    echo
done' > results/syscall_skip.txt 2>&1
cat results/syscall_skip.txt
