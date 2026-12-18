/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

/*
 * For LD_PRELOAD: clocks that a test moves forward while the program runs. OLEDCARE_MOVED_CLOCK names a file of two 64-bit
 * integers that the test rewrites: the seconds that the machine has been awake on top of the real ones, which every clock
 * adds, and those that it has been suspended, which only the clocks that count a suspension add: the wall and CLOCK_BOOTTIME.
 */
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static const volatile int64_t *offsets(void)
{
    static const volatile int64_t *mapped = NULL;
    if (!mapped) {
        const char *path = getenv("OLEDCARE_MOVED_CLOCK");
        const int fd = path ? open(path, O_RDONLY | O_CLOEXEC) : -1;
        void *memory = fd < 0 ? MAP_FAILED : mmap(NULL, 2 * sizeof(int64_t), PROT_READ, MAP_SHARED, fd, 0);
        if (fd >= 0) {
            close(fd);
        }
        if (memory == MAP_FAILED) {
            abort(); // A test that moves the clock and cannot is worse than one that stops.
        }
        mapped = memory;
    }
    return mapped;
}

__attribute__((visibility("default"))) int clock_gettime(clockid_t clock, struct timespec *now)
{
    const int status = (int)syscall(SYS_clock_gettime, clock, now);
    if (status == 0) {
        const volatile int64_t *moved = offsets();
        if (clock == CLOCK_MONOTONIC || clock == CLOCK_MONOTONIC_COARSE || clock == CLOCK_MONOTONIC_RAW) {
            now->tv_sec += moved[0];
        } else if (clock == CLOCK_REALTIME || clock == CLOCK_REALTIME_COARSE || clock == CLOCK_BOOTTIME) {
            now->tv_sec += moved[0] + moved[1];
        }
    }
    return status;
}
