/* Host tests for the parts of the firmware that do not need the board.
 * Run: make -C tests */
#include <stdio.h>
#include <string.h>
#include "request_check.h"
#include "replay_filter.h"

static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)

static req_status_t lock(const char *raw, lock_request_t *r)
{
    return Request_ParseLock(raw, strlen(raw), 1023, r);
}

static req_status_t onvif_raw(const char *raw, onvif_request_t *r)
{
    return Request_ParseOnvif(raw, strlen(raw), 4095, r);
}

static req_status_t onvif(const char *body, onvif_request_t *r)
{
    static char buf[4096];
    snprintf(buf, sizeof(buf), "POST /onvif/PTZ HTTP/1.1\r\nContent-Length: %u\r\n\r\n%s",
             (unsigned)strlen(body), body);
    return onvif_raw(buf, r);
}

#define NONCE   "<Nonce>AAECAwQFBgcICQoLDA0ODw==</Nonce>"
#define CREATED "<Created>2026-09-21T19:08:57.123Z</Created>"
#define ENV(x)  "<s:Envelope xmlns:s=\"x\">" x "</s:Envelope>"

static void test_lock(void)
{
    lock_request_t r;

    CHECK(lock("GET /status HTTP/1.1\r\n\r\n", &r) == REQ_OK && !r.needs_nonce);
    CHECK(lock("GET /unlock HTTP/1.1\r\nX-Nonce: abcdef12\r\n\r\n", &r) == REQ_OK);
    CHECK(r.needs_nonce && strcmp(r.nonce, "abcdef12") == 0);
    CHECK(lock("GET /unlock HTTP/1.1\r\nx-nonce:abcdef12\r\n\r\n", &r) == REQ_OK);

    CHECK(lock("GET /unlock HTTP/1.1\r\n\r\n", &r) == REQ_BAD);
    CHECK(lock("GET /%75nlock HTTP/1.1\r\n\r\n", &r) == REQ_BAD);
    CHECK(lock("GET //unlock HTTP/1.1\r\n\r\n", &r) == REQ_BAD);
    /* nonce smuggled into the request line */
    CHECK(lock("GET /unlock?X-Nonce:zzzzzzzz HTTP/1.1\r\n\r\n", &r) == REQ_BAD);
    CHECK(lock("GET /unlock HTTP/1.1\r\nX-Nonce: abcdef12\r\nX-Nonce: abcdef13\r\n\r\n", &r) == REQ_BAD);
    CHECK(lock("GET /unlock HTTP/1.1\r\nX-Nonce: abcdef12\n\r\n\r\n", &r) == REQ_BAD);
    /* second request glued to the first */
    CHECK(lock("GET /status HTTP/1.1\r\n\r\nGET /unlock HTTP/1.1\r\n\r\n", &r) == REQ_BAD);
    CHECK(lock("GET /unlock HTTP/1.1\r\nX-Nonce: abc", &r) == REQ_INCOMPLETE);
    CHECK(lock("POST /lock HTTP/1.1\r\nContent-Length: 4\r\n\r\nab", &r) == REQ_INCOMPLETE);
    CHECK(lock("POST /lock HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n", &r) == REQ_BAD);
}

static void test_onvif(void)
{
    onvif_request_t a, b;

    CHECK(onvif(ENV(NONCE CREATED), &a) == REQ_OK && a.nonce_len == 16);
    CHECK(onvif("<?xml version=\"1.0\"?>" ENV("<wsse:Nonce Type=\"t\">AAECAwQFBgcICQoLDA0ODw==</wsse:Nonce>" CREATED), &b) == REQ_OK);
    CHECK(a.nonce_len == b.nonce_len && memcmp(a.nonce, b.nonce, a.nonce_len) == 0);

    /* different base64 text, same bytes */
    CHECK(onvif(ENV("<Nonce>AAECAwQFBgcICQoLDA0ODx==</Nonce>" CREATED), &b) == REQ_OK);
    CHECK(memcmp(a.nonce, b.nonce, 16) == 0);

    /* the bypass found in the first version */
    CHECK(onvif(ENV("<!-- Nonce>changed<x -->" NONCE CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV("<![CDATA[<Nonce>x</Nonce>]]>" NONCE CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV("<?p <Nonce>x</Nonce> ?>" NONCE CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV(NONCE NONCE CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV("<Nonce>AAECAwQF&#66;gcICQoLDA0ODw==</Nonce>" CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV("<Nonce a=\">AAAAAAAAAAAA\">AAECAwQFBgcICQoLDA0ODw==</Nonce>" CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV(NONCE), &b) == REQ_BAD);
    CHECK(onvif(ENV(CREATED), &b) == REQ_BAD);
    CHECK(onvif(ENV(NONCE "<Created>yesterday</Created>"), &b) == REQ_BAD);
    CHECK(onvif_raw("POST / HTTP/1.1\r\n\r\n", &b) == REQ_BAD);
}

static uint32_t created_at(const char *stamp)
{
    char body[256];
    onvif_request_t r;
    snprintf(body, sizeof(body), ENV(NONCE "<Created>%s</Created>"), stamp);
    CHECK(onvif(body, &r) == REQ_OK);
    return r.created_s;
}

static void test_replay(void)
{
    CHECK(created_at("2000-01-01T00:00:00Z") == 0);
    CHECK(created_at("2028-03-01T00:00:00Z") - created_at("2028-02-28T00:00:00Z") == 2 * 86400);
    CHECK(created_at("2027-01-01T00:00:00Z") - created_at("2026-12-31T23:59:59Z") == 1);

    ReplayFilter_Init();
    CHECK(ReplayFilter_CheckAndRegister(0) == 0);
    CHECK(ReplayFilter_CheckAndRegister(0) == 1);
    for (uint32_t i = 1; i < REPLAY_CACHE_SIZE; i++) CHECK(ReplayFilter_CheckAndRegister(i) == 0);
    CHECK(ReplayFilter_CheckAndRegister(0) == 1);
    CHECK(ReplayFilter_CheckAndRegister(1000) == 0);   /* evicts 0 */
    CHECK(ReplayFilter_CheckAndRegister(0) == 0);

    CHECK(!ReplayFilter_IsStale(5));
    ReplayFilter_Accept(1000);
    CHECK(ReplayFilter_IsStale(699));
    CHECK(!ReplayFilter_IsStale(700));
}

int main(void)
{
    test_lock();
    test_onvif();
    test_replay();
    printf(failures ? "%d failure(s)\n" : "all tests passed\n", failures);
    return failures != 0;
}
