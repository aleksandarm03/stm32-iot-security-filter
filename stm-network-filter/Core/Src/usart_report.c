#include "usart_report.h"
#include "filter_mode.h"
#include "stm32f4xx_hal.h"
#include <string.h>
#include <stdio.h>

extern UART_HandleTypeDef huart2;

#define STATS_PERIOD_MS  5000U

typedef struct {
    uint32_t rx;
    uint32_t fwd;
    uint32_t replay;
    uint32_t unauth;
    uint32_t parse;
    uint32_t connect_fail;
    uint32_t nowssec;
    uint32_t incomplete;
} dev_stats_t;

static dev_stats_t s_lock;
static dev_stats_t s_cam;
static uint32_t s_last_stats_ms;
static uint32_t s_stats_dirty;

static void uart_send(const char *s)
{
    HAL_UART_Transmit(&huart2, (uint8_t *)s, (uint16_t)strlen(s), HAL_MAX_DELAY);
}

static dev_stats_t *stats_for(const char *device)
{
    if (device && device[0] == 'c') {
        return &s_cam;
    }
    if (device && device[0] == 'l') {
        return &s_lock;
    }
    return NULL;
}

static uint32_t total_block(void)
{
    return s_lock.replay + s_lock.unauth + s_lock.parse + s_lock.connect_fail
         + s_cam.replay + s_cam.unauth + s_cam.nowssec + s_cam.incomplete
         + s_cam.connect_fail;
}

static void ip_to_str(const uint8_t ip[4], char out[16])
{
    if (!ip) {
        out[0] = '\0';
        return;
    }
    snprintf(out, 16, "%u.%u.%u.%u",
             (unsigned)ip[0], (unsigned)ip[1],
             (unsigned)ip[2], (unsigned)ip[3]);
}

static void apply_reason(dev_stats_t *st, const char *reason, uint8_t forwarded)
{
    if (!st) {
        return;
    }
    st->rx++;
    if (forwarded) {
        st->fwd++;
    }
    if (!reason) {
        s_stats_dirty = 1;
        return;
    }
    if (strcmp(reason, "replay") == 0) {
        st->replay++;
    } else if (strcmp(reason, "unauthorized_ip") == 0) {
        st->unauth++;
    } else if (strcmp(reason, "parse_error") == 0 || strcmp(reason, "no_nonce") == 0) {
        st->parse++;
    } else if (strcmp(reason, "connect_fail") == 0) {
        st->connect_fail++;
    } else if (strcmp(reason, "no_wssecurity") == 0) {
        st->nowssec++;
    } else if (strcmp(reason, "incomplete_soap") == 0) {
        st->incomplete++;
    }
    s_stats_dirty = 1;
}

void Report_Event(const char *device, const char *op,
                   uint32_t fingerprint, uint8_t is_replay, uint8_t forwarded,
                   const uint8_t src_ip[4])
{
    const char *reason;
    if (!FilterMode_IsEnabled()) {
        reason = "bypass";
        forwarded = 1;
        is_replay = 0;
    } else {
        reason = is_replay ? "replay" : "ok";
    }
    apply_reason(stats_for(device), reason, forwarded);

    char src[16];
    ip_to_str(src_ip, src);

    const dev_stats_t *st = stats_for(device);
    uint32_t rx = st ? st->rx : 0;
    uint32_t fwd = st ? st->fwd : 0;
    uint32_t blk = total_block();
    uint32_t rep = st ? st->replay : 0;

    char line[384];
    snprintf(line, sizeof(line),
             "{\"v\":1,\"type\":\"event\",\"ts\":%lu,\"dev\":\"%s\",\"op\":\"%s\","
             "\"fp\":\"%08lx\",\"src\":\"%s\",\"reason\":\"%s\","
             "\"replay\":%s,\"fwd\":%s,\"flt\":%u,\"rx\":%lu,\"fwd_n\":%lu,\"blk\":%lu,\"rep\":%lu}\r\n",
             (unsigned long)HAL_GetTick(),
             device ? device : "?",
             op ? op : "",
             (unsigned long)fingerprint,
             src,
             reason,
             is_replay ? "true" : "false",
             forwarded ? "true" : "false",
             (unsigned)FilterMode_IsEnabled(),
             (unsigned long)rx,
             (unsigned long)fwd,
             (unsigned long)blk,
             (unsigned long)rep);
    uart_send(line);
}

void Report_Info(const char *device, const char *message)
{
    char line[256];
    snprintf(line, sizeof(line),
             "{\"v\":1,\"type\":\"info\",\"ts\":%lu,\"dev\":\"%s\",\"info\":\"%s\",\"flt\":%u}\r\n",
             (unsigned long)HAL_GetTick(),
             device ? device : "system",
             message ? message : "",
             (unsigned)FilterMode_IsEnabled());
    uart_send(line);
}

void Report_Block(const char *device, const char *reason,
                  const uint8_t src_ip[4], const char *detail)
{
    apply_reason(stats_for(device), reason, 0);

    char src[16];
    ip_to_str(src_ip, src);

    const char *info = detail;
    char auto_info[48];
    if (!info) {
        snprintf(auto_info, sizeof(auto_info), "%s", reason ? reason : "blocked");
        info = auto_info;
    }

    const dev_stats_t *st = stats_for(device);
    char line[384];
    snprintf(line, sizeof(line),
             "{\"v\":1,\"type\":\"block\",\"ts\":%lu,\"dev\":\"%s\",\"reason\":\"%s\","
             "\"src\":\"%s\",\"info\":\"%s\",\"replay\":false,\"fwd\":false,\"flt\":%u,"
             "\"rx\":%lu,\"fwd_n\":%lu,\"blk\":%lu,\"unauth\":%lu,\"rep\":%lu}\r\n",
             (unsigned long)HAL_GetTick(),
             device ? device : "?",
             reason ? reason : "blocked",
             src,
             info,
             (unsigned)FilterMode_IsEnabled(),
             (unsigned long)(st ? st->rx : 0),
             (unsigned long)(st ? st->fwd : 0),
             (unsigned long)total_block(),
             (unsigned long)(st ? st->unauth : 0),
             (unsigned long)(st ? st->replay : 0));
    uart_send(line);
}

void Report_Stats(void)
{
    char line[384];
    snprintf(line, sizeof(line),
             "{\"v\":1,\"type\":\"stats\",\"ts\":%lu,\"up\":%lu,\"flt\":%u,"
             "\"lock\":{\"rx\":%lu,\"fwd\":%lu,\"rep\":%lu,\"unauth\":%lu,\"parse\":%lu,\"cnf\":%lu},"
             "\"cam\":{\"rx\":%lu,\"fwd\":%lu,\"rep\":%lu,\"unauth\":%lu,\"nows\":%lu,\"inc\":%lu,\"cnf\":%lu},"
             "\"blk\":%lu}\r\n",
             (unsigned long)HAL_GetTick(),
             (unsigned long)HAL_GetTick(),
             (unsigned)FilterMode_IsEnabled(),
             (unsigned long)s_lock.rx, (unsigned long)s_lock.fwd,
             (unsigned long)s_lock.replay, (unsigned long)s_lock.unauth,
             (unsigned long)s_lock.parse, (unsigned long)s_lock.connect_fail,
             (unsigned long)s_cam.rx, (unsigned long)s_cam.fwd,
             (unsigned long)s_cam.replay, (unsigned long)s_cam.unauth,
             (unsigned long)s_cam.nowssec, (unsigned long)s_cam.incomplete,
             (unsigned long)s_cam.connect_fail,
             (unsigned long)total_block());
    uart_send(line);
    s_last_stats_ms = HAL_GetTick();
    s_stats_dirty = 0;
}

void Report_Stats_Poll(void)
{
    uint32_t now = HAL_GetTick();
    if ((now - s_last_stats_ms) >= STATS_PERIOD_MS) {
        Report_Stats();
    }
}
