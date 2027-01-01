#include "ip_whitelist.h"
#include <string.h>
#include <stddef.h>

/* The operator laptop, on its own client subnet. An IP allowlist can be
 * spoofed by a host on the same path; see "Limitations" in the README. */
static const uint8_t s_whitelist[][4] = {
    {192, 168, 61, 2},   /* Laptop na klijentskom subnetu */
    /* {192, 168, 60, 1}, */ /* Jetson LAN gateway - otkomentarisati
                                 samo ako Jetson sam (npr. budući
                                 dashboard) treba da šalje zahteve */
};

#define WHITELIST_COUNT (sizeof(s_whitelist) / sizeof(s_whitelist[0]))

uint8_t IPWhitelist_IsAllowed(const uint8_t ip[4])
{
    for (size_t i = 0; i < WHITELIST_COUNT; i++) {
        if (memcmp(ip, s_whitelist[i], 4) == 0) {
            return 1;
        }
    }
    return 0;
}
