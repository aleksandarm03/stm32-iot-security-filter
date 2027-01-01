/**
 * replay_filter.h
 *
 * Nonce cache and freshness check.
 *
 * A fingerprint stays in the cache until 64 newer ones push it out; it does
 * not expire with time. The STM32 has no real-time clock, so freshness of an
 * ONVIF request is judged against the newest Created timestamp the camera has
 * accepted: anything more than REPLAY_WINDOW_S older is rejected.
 *
 * FNV-1a is used for speed. It is not a cryptographic hash.
 */
#ifndef REPLAY_FILTER_H
#define REPLAY_FILTER_H

#include <stddef.h>
#include <stdint.h>

#define REPLAY_CACHE_SIZE   64
#define REPLAY_WINDOW_S     300U

void ReplayFilter_Init(void);

uint32_t ReplayFilter_Hash(const void *data, size_t len);

/* Returns 1 if the fingerprint is already cached, otherwise stores it. */
uint8_t ReplayFilter_CheckAndRegister(uint32_t fingerprint);

uint8_t ReplayFilter_IsStale(uint32_t created_s);

/* Call only after the camera accepted the request, so that an unauthenticated
 * request with a far-future timestamp cannot lock out everyone else. */
void ReplayFilter_Accept(uint32_t created_s);

#endif /* REPLAY_FILTER_H */
