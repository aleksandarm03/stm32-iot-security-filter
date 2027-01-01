#include "request_check.h"
#include <string.h>

static char lower(char c)
{
    return (c >= 'A' && c <= 'Z') ? (char)(c - 'A' + 'a') : c;
}

static int is_digit(char c)
{
    return c >= '0' && c <= '9';
}

/* Pointer to the "\r\n\r\n" that ends the headers, or NULL. */
static const char *header_end(const char *buf)
{
    return strstr(buf, "\r\n\r\n");
}

/* Looks for header lines called `name` (case-insensitive, at the start of a
 * line, never in the request line). Returns how many there are and copies the
 * first trimmed value. Returns -1 if that value does not fit. */
static int find_header(const char *buf, const char *name, char *out, size_t out_sz)
{
    const char *end = header_end(buf);
    const char *line = strstr(buf, "\r\n");
    size_t name_len = strlen(name);
    int count = 0;

    out[0] = '\0';
    if (!end || !line) return 0;

    while (line < end) {
        line += 2;
        const char *eol = strstr(line, "\r\n");
        size_t i = 0;
        while (i < name_len && lower(line[i]) == lower(name[i])) i++;
        if (i == name_len && line[i] == ':') {
            if (count == 0) {
                const char *v = line + name_len + 1;
                const char *stop = eol;
                while (v < stop && (*v == ' ' || *v == '\t')) v++;
                while (stop > v && (stop[-1] == ' ' || stop[-1] == '\t')) stop--;
                size_t n = (size_t)(stop - v);
                if (n >= out_sz) return -1;
                memcpy(out, v, n);
                out[n] = '\0';
            }
            count++;
        }
        line = eol;
    }
    return count;
}

req_status_t Request_CheckFrame(const char *buf, size_t len, size_t cap)
{
    char value[16];

    if (len > cap || strlen(buf) != len) return REQ_BAD;   /* embedded NUL */

    const char *end = header_end(buf);
    if (!end) return (len >= cap) ? REQ_BAD : REQ_INCOMPLETE;

    /* A bare CR or LF could be a line break for the device but not for us. */
    size_t header_len = (size_t)(end - buf) + 4;
    for (size_t i = 0; i < header_len; i++) {
        if (buf[i] == '\r' && buf[i + 1] != '\n') return REQ_BAD;
        if (buf[i] == '\n' && (i == 0 || buf[i - 1] != '\r')) return REQ_BAD;
    }

    if (find_header(buf, "Transfer-Encoding", value, sizeof(value)) != 0) return REQ_BAD;

    size_t body_len = 0;
    int n = find_header(buf, "Content-Length", value, sizeof(value));
    if (n < 0 || n > 1) return REQ_BAD;
    if (n == 1) {
        if (value[0] == '\0') return REQ_BAD;
        for (const char *p = value; *p; p++) {
            if (!is_digit(*p)) return REQ_BAD;
            body_len = body_len * 10 + (size_t)(*p - '0');
            if (body_len > cap) return REQ_BAD;
        }
    }

    if (header_len + body_len > cap) return REQ_BAD;
    if (len < header_len + body_len) return REQ_INCOMPLETE;
    if (len > header_len + body_len) return REQ_BAD;       /* pipelined data */
    return REQ_OK;
}

/* ---------------------------------------------------------------- lock --- */

static int is_open_path(const char *path)
{
    return strcmp(path, "/") == 0
        || strcmp(path, "/status") == 0
        || strncmp(path, "/status?", 8) == 0;
}

static int nonce_chars_ok(const char *s)
{
    size_t n = 0;
    for (; s[n]; n++) {
        char c = lower(s[n]);
        if (!((c >= 'a' && c <= 'z') || is_digit(c) || c == '-' || c == '_')) return 0;
    }
    return n >= 8;
}

req_status_t Request_ParseLock(const char *buf, size_t len, size_t cap, lock_request_t *out)
{
    memset(out, 0, sizeof(*out));

    req_status_t frame = Request_CheckFrame(buf, len, cap);
    if (frame != REQ_OK) return frame;

    const char *eol = strstr(buf, "\r\n");
    const char *sp1 = strchr(buf, ' ');
    if (!sp1 || sp1 >= eol) return REQ_BAD;
    const char *sp2 = strchr(sp1 + 1, ' ');
    if (!sp2 || sp2 >= eol) return REQ_BAD;

    size_t mlen = (size_t)(sp1 - buf);
    size_t plen = (size_t)(sp2 - sp1 - 1);
    if (mlen == 0 || mlen >= sizeof(out->method)) return REQ_BAD;
    if (plen == 0 || plen >= sizeof(out->path)) return REQ_BAD;
    memcpy(out->method, buf, mlen);
    memcpy(out->path, sp1 + 1, plen);

    /* Everything that is not a known read-only path needs a nonce. A list of
     * protected paths could be avoided with URL encoding (/%75nlock). */
    out->needs_nonce = !is_open_path(out->path);
    if (!out->needs_nonce) return REQ_OK;

    char nonce[LOCK_NONCE_MAX];
    if (find_header(buf, "X-Nonce", nonce, sizeof(nonce)) != 1 || !nonce_chars_ok(nonce)) {
        return REQ_BAD;
    }
    memcpy(out->nonce, nonce, sizeof(nonce));
    return REQ_OK;
}

/* --------------------------------------------------------------- ONVIF --- */

static int b64_value(char c)
{
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (is_digit(c)) return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

/* Strict base64: no whitespace, padding only at the end. Returns 0 on error.
 * Hashing the decoded bytes means a re-encoded nonce is still the same nonce. */
static size_t b64_decode(const char *s, size_t n, uint8_t *out, size_t cap)
{
    if (n == 0 || n % 4 != 0) return 0;
    size_t pad = (s[n - 1] == '=') + (s[n - 2] == '=');
    uint32_t acc = 0;
    int bits = 0;
    size_t len = 0;

    for (size_t i = 0; i < n - pad; i++) {
        int v = b64_value(s[i]);
        if (v < 0) return 0;
        acc = (acc << 6) | (uint32_t)v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            if (len >= cap) return 0;
            out[len++] = (uint8_t)(acc >> bits);
        }
    }
    return len;
}

static int two_digits(const char *s)
{
    if (!is_digit(s[0]) || !is_digit(s[1])) return -1;
    return (s[0] - '0') * 10 + (s[1] - '0');
}

/* "2026-09-21T19:08:57Z" or with 1-6 fraction digits. */
static int parse_created(const char *s, size_t n, uint32_t *out)
{
    if (n < 20 || n > 27 || s[n - 1] != 'Z') return 0;
    if (s[4] != '-' || s[7] != '-' || s[10] != 'T' || s[13] != ':' || s[16] != ':') return 0;
    if (n > 20) {
        if (s[19] != '.' || n == 21) return 0;
        for (size_t i = 20; i < n - 1; i++) {
            if (!is_digit(s[i])) return 0;
        }
    }

    int century = two_digits(s), yy = two_digits(s + 2);
    int mon = two_digits(s + 5), day = two_digits(s + 8);
    int hh = two_digits(s + 11), mm = two_digits(s + 14), ss = two_digits(s + 17);
    if (century != 20 || yy < 0 || mon < 1 || mon > 12 || day < 1 || day > 31) return 0;
    if (hh < 0 || hh > 23 || mm < 0 || mm > 59 || ss < 0 || ss > 60) return 0;

    static const uint16_t before[12] = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
    uint32_t days = (uint32_t)yy * 365u + (uint32_t)(yy + 3) / 4u
                  + before[mon - 1] + (uint32_t)(day - 1);
    if (mon > 2 && yy % 4 == 0) days++;

    *out = days * 86400u + (uint32_t)hh * 3600u + (uint32_t)mm * 60u + (uint32_t)ss;
    return 1;
}

/* Finds elements by local name. Returns how many start tags match and gives
 * the text of the first one (NULL if it is not a plain text element). */
static int find_element(const char *xml, const char *name, const char **text, size_t *text_len)
{
    size_t name_len = strlen(name);
    int count = 0;

    *text = NULL;
    *text_len = 0;
    for (const char *lt = strchr(xml, '<'); lt; lt = strchr(lt + 1, '<')) {
        if (lt[1] == '/') continue;
        const char *tag = lt + 1;
        const char *end = tag + strcspn(tag, " \t\r\n/><");
        for (const char *p = tag; p < end; p++) {
            if (*p == ':') tag = p + 1;
        }
        if ((size_t)(end - tag) != name_len || memcmp(tag, name, name_len) != 0) continue;

        if (++count > 1) continue;
        const char *gt = strchr(end, '>');
        if (!gt || gt[-1] == '/') continue;
        const char *stop = strchr(gt + 1, '<');
        if (!stop || stop[1] != '/') continue;
        *text = gt + 1;
        *text_len = (size_t)(stop - gt - 1);
    }
    return count;
}

req_status_t Request_ParseOnvif(const char *buf, size_t len, size_t cap, onvif_request_t *out)
{
    memset(out, 0, sizeof(*out));

    req_status_t frame = Request_CheckFrame(buf, len, cap);
    if (frame != REQ_OK) return frame;

    const char *body = header_end(buf) + 4;

    /* Comments, CDATA, DOCTYPE and processing instructions can hide text that
     * looks like an element. ONVIF control requests need none of them. */
    if (strstr(body, "<!")) return REQ_BAD;
    const char *pi = strstr(body, "<?");
    if (pi && (pi != body || strncmp(pi, "<?xml ", 6) != 0 || strstr(pi + 2, "<?"))) return REQ_BAD;

    const char *nonce, *created;
    size_t nonce_len, created_len;
    if (find_element(body, "Nonce", &nonce, &nonce_len) != 1 || !nonce) return REQ_BAD;
    if (find_element(body, "Created", &created, &created_len) != 1 || !created) return REQ_BAD;

    out->nonce_len = b64_decode(nonce, nonce_len, out->nonce, sizeof(out->nonce));
    if (out->nonce_len < 8) return REQ_BAD;
    if (!parse_created(created, created_len, &out->created_s)) return REQ_BAD;
    return REQ_OK;
}
