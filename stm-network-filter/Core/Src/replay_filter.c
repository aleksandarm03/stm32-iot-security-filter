#include "replay_filter.h"
#include <string.h>

static uint32_t s_cache[REPLAY_CACHE_SIZE];
static uint8_t  s_used;
static uint8_t  s_next;
static uint32_t s_newest_created;

void ReplayFilter_Init(void)
{
    memset(s_cache, 0, sizeof(s_cache));
    s_used = 0;
    s_next = 0;
    s_newest_created = 0;
}

uint32_t ReplayFilter_Hash(const void *data, size_t len)
{
    const uint8_t *p = data;
    uint32_t hash = 2166136261u;
    while (len--) {
        hash ^= *p++;
        hash *= 16777619u;
    }
    return hash;
}

uint8_t ReplayFilter_CheckAndRegister(uint32_t fingerprint)
{
    for (uint8_t i = 0; i < s_used; i++) {
        if (s_cache[i] == fingerprint) return 1;
    }
    s_cache[s_next] = fingerprint;
    s_next = (uint8_t)((s_next + 1) % REPLAY_CACHE_SIZE);
    if (s_used < REPLAY_CACHE_SIZE) s_used++;
    return 0;
}

uint8_t ReplayFilter_IsStale(uint32_t created_s)
{
    return created_s + REPLAY_WINDOW_S < s_newest_created;
}

void ReplayFilter_Accept(uint32_t created_s)
{
    if (created_s > s_newest_created) s_newest_created = created_s;
}
