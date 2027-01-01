/**
 * request_check.h
 *
 * Strict parsing of the requests the filter inspects. Pure C with no HAL or
 * W5500 dependency, so it can be unit-tested on a PC (see tests/).
 *
 * Rule: if the filter cannot be sure it reads a request the same way the
 * device behind it will, the request is rejected.
 */
#ifndef REQUEST_CHECK_H
#define REQUEST_CHECK_H

#include <stddef.h>
#include <stdint.h>

typedef enum {
    REQ_INCOMPLETE = 0,  /* need more bytes */
    REQ_BAD,             /* malformed or ambiguous: reject */
    REQ_OK
} req_status_t;

#define LOCK_NONCE_MAX   64
#define ONVIF_NONCE_MAX  64

typedef struct {
    char    method[8];
    char    path[128];
    uint8_t needs_nonce;            /* 0 only for "/" and "/status" */
    char    nonce[LOCK_NONCE_MAX];  /* empty when needs_nonce == 0 */
} lock_request_t;

typedef struct {
    uint8_t  nonce[ONVIF_NONCE_MAX];  /* decoded bytes, not base64 text */
    size_t   nonce_len;
    uint32_t created_s;               /* seconds since 2000-01-01 UTC */
} onvif_request_t;

/* buf must be NUL-terminated at buf[len]; cap is the largest length accepted. */
req_status_t Request_CheckFrame(const char *buf, size_t len, size_t cap);
req_status_t Request_ParseLock(const char *buf, size_t len, size_t cap, lock_request_t *out);
req_status_t Request_ParseOnvif(const char *buf, size_t len, size_t cap, onvif_request_t *out);

#endif /* REQUEST_CHECK_H */
