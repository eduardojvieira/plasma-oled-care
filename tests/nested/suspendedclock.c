/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

/*
 * For LD_PRELOAD: the monotonic clock of a machine that is suspended nine seconds out of every ten. The kernel stops that clock
 * while the machine sleeps, and the timers of Qt with it, but not the clock on the wall.
 */
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

__attribute__((visibility("default"))) int clock_gettime(clockid_t clock, struct timespec *now)
{
    const int status = (int)syscall(SYS_clock_gettime, clock, now);
    if (status == 0 && clock == CLOCK_MONOTONIC) {
        const long long awake = (now->tv_sec * 1000000000LL + now->tv_nsec) / 10;
        now->tv_sec = awake / 1000000000LL;
        now->tv_nsec = awake % 1000000000LL;
    }
    return status;
}
