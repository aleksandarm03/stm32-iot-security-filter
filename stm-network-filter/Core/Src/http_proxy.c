#include "ip_whitelist.h"
#include "http_proxy.h"
#include "replay_filter.h"
#include "request_check.h"
#include "filter_mode.h"
#include "usart_report.h"
#include "socket.h"
#include "stm32f4xx_hal.h"
#include <string.h>
#include <stdio.h>

uint8_t LOCK_TARGET_IP[4] = {192, 168, 50, 102};

static uint8_t rx_buf[HTTP_BUF_SIZE];
static uint8_t fwd_buf[HTTP_BUF_SIZE];
static uint8_t conn_ip_verified = 0;
static uint8_t client_ip[4] = {0};
static uint32_t rx_start = 0;

/* --- Mašina stanja za ne-blokirajući HTTP proxy --- */
typedef enum {
    HTTP_STATE_IDLE,
    HTTP_STATE_TARGET_CONNECTING,
    HTTP_STATE_WAIT_TARGET_RESP
} http_proxy_state_t;

#define CLIENT_TIMEOUT_MS 2000U

static http_proxy_state_t proxy_state = HTTP_STATE_IDLE;
static uint32_t target_conn_start = 0;
static int32_t saved_req_len = 0;
static uint8_t http_got_resp = 0;
static uint32_t http_last_rx = 0;

static const char RESP_403_REPLAY[] = "{\"ok\":false,\"error\":\"replay_detected_by_stm32\"}";
static const char RESP_403_BAD[]    = "{\"ok\":false,\"error\":\"rejected_by_stm32\"}";

static void http_send_json_403(const char *body)
{
    char resp_buf[256];
    int resp_len = snprintf(resp_buf, sizeof(resp_buf),
        "HTTP/1.1 403 Forbidden\r\n"
        "Content-Type: application/json\r\n"
        "Connection: close\r\n"
        "Content-Length: %u\r\n"
        "\r\n"
        "%s",
        (unsigned int)strlen(body),
        body
    );
    send(SOCK_SERVER, (uint8_t *)resp_buf, (uint16_t)resp_len);
}

static void http_reset_listen(void)
{
    disconnect(SOCK_SERVER);
    close(SOCK_SERVER);
    socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
    listen(SOCK_SERVER);
    proxy_state = HTTP_STATE_IDLE;
    conn_ip_verified = 0;
    saved_req_len = 0;
}

static void http_start_target(void)
{
    socket(SOCK_CLIENT, Sn_MR_TCP, 0, 0x00);
    connect(SOCK_CLIENT, LOCK_TARGET_IP, LOCK_TARGET_PORT);
    target_conn_start = HAL_GetTick();
    proxy_state = HTTP_STATE_TARGET_CONNECTING;
}

/* Protection ON: forward only a complete, unambiguous, fresh request. */
static void http_inspect(void)
{
    lock_request_t req;
    req_status_t status = Request_ParseLock((const char *)rx_buf, (size_t)saved_req_len,
                                            HTTP_BUF_SIZE - 1, &req);
    if (status == REQ_INCOMPLETE) {
        return;
    }
    if (status == REQ_BAD) {
        Report_Block("lock", "parse_error", client_ip, "request_rejected");
        http_send_json_403(RESP_403_BAD);
        http_reset_listen();
        return;
    }

    char op[136];
    snprintf(op, sizeof(op), "%s %s", req.method, req.path);
    op[strcspn(op, "\"\\")] = '\0';       /* the log line is JSON */

    /* Only the nonce is fingerprinted, so changing the path or a header of a
     * captured request does not turn it into a new one. */
    uint32_t fp = 0;
    uint8_t is_replay = 0;
    if (req.needs_nonce) {
        fp = ReplayFilter_Hash(req.nonce, strlen(req.nonce));
        is_replay = ReplayFilter_CheckAndRegister(fp);
    }
    Report_Event("lock", op, fp, is_replay, is_replay ? 0 : 1, client_ip);

    if (is_replay) {
        http_send_json_403(RESP_403_REPLAY);
        http_reset_listen();
        return;
    }
    http_start_target();
}

void HttpProxy_Init(void)
{
    socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
    listen(SOCK_SERVER);
    proxy_state = HTTP_STATE_IDLE;
    conn_ip_verified = 0;
    Report_Info("lock", "proxy_started_port_80_async");
}

void HttpProxy_Poll(void)
{
    uint8_t status_srv = getSn_SR(SOCK_SERVER);

    if (status_srv == SOCK_LISTEN) return;

    if (status_srv == SOCK_CLOSE_WAIT || status_srv == SOCK_CLOSED) {
        disconnect(SOCK_SERVER);
        close(SOCK_SERVER);
        socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
        listen(SOCK_SERVER);
        proxy_state = HTTP_STATE_IDLE;
        conn_ip_verified = 0;
        return;
    }

    if (status_srv != SOCK_ESTABLISHED) return;

    /* --- Zero Trust L3 provera - PRE bilo kakvog parsiranja --- */
    if (!conn_ip_verified) {
        uint8_t peer_ip[4];
        getSn_DIPR(SOCK_SERVER, peer_ip);

        if (FilterMode_IsEnabled() && !IPWhitelist_IsAllowed(peer_ip)) {
            char msg[48];
            snprintf(msg, sizeof(msg), "BLOCKED_UNAUTHORIZED_IP %d.%d.%d.%d",
                      peer_ip[0], peer_ip[1], peer_ip[2], peer_ip[3]);
            Report_Block("lock", "unauthorized_ip", peer_ip, msg);

            /* Tiho odbacivanje - BEZ HTTP odgovora. Razlikuje se namerno
               od 403 koji se šalje kod replay-a (tamo je izvor već
               autorizovan); ovde ne želimo da otkrijemo napadaču da
               filter uopšte postoji. */
            disconnect(SOCK_SERVER);
            close(SOCK_SERVER);
            socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
            listen(SOCK_SERVER);
            proxy_state = HTTP_STATE_IDLE;
            conn_ip_verified = 0;
            return;
        }
        memcpy(client_ip, peer_ip, 4);
        conn_ip_verified = 1;
        saved_req_len = 0;
        rx_start = HAL_GetTick();
    }

    switch (proxy_state) {
        case HTTP_STATE_IDLE: {
            int32_t avail = getSn_RX_RSR(SOCK_SERVER);
            int32_t space = HTTP_BUF_SIZE - 1 - saved_req_len;

            if (avail > 0 && space > 0) {
                int32_t n = recv(SOCK_SERVER, rx_buf + saved_req_len,
                                 (avail > space) ? space : avail);
                if (n > 0) {
                    saved_req_len += n;
                    rx_buf[saved_req_len] = '\0';

                    if (FilterMode_IsEnabled()) {
                        http_inspect();
                    } else {
                        /* Log the request line only. */
                        char op[136];
                        snprintf(op, sizeof(op), "%.*s", (int)strcspn((char *)rx_buf, "\r\n"), (char *)rx_buf);
                        char *version = strstr(op, " HTTP/");
                        if (version) *version = '\0';
                        op[strcspn(op, "\"\\")] = '\0';   /* the log line is JSON */
                        Report_Event("lock", op, 0, 0, 1, client_ip);
                        http_start_target();
                    }
                }
            }

            /* A silent or slow client must not hold the only server socket. */
            if (proxy_state == HTTP_STATE_IDLE && conn_ip_verified
                && (HAL_GetTick() - rx_start) > CLIENT_TIMEOUT_MS) {
                Report_Block("lock", "parse_error", client_ip, "client_timeout");
                http_reset_listen();
            }
            break;
        }

        case HTTP_STATE_TARGET_CONNECTING: {
            uint8_t status_cli = getSn_SR(SOCK_CLIENT);

            if (status_cli == SOCK_ESTABLISHED) {
                send(SOCK_CLIENT, rx_buf, (uint16_t)saved_req_len);
                target_conn_start = HAL_GetTick();
                http_got_resp = 0;
                http_last_rx = HAL_GetTick();
                proxy_state = HTTP_STATE_WAIT_TARGET_RESP;
            }
            else if (status_cli == SOCK_CLOSED || (HAL_GetTick() - target_conn_start) > 2000) {
                Report_Block("lock", "connect_fail", client_ip, "connect_to_device_failed");
                close(SOCK_CLIENT);
                disconnect(SOCK_SERVER);
                close(SOCK_SERVER);
                socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
                listen(SOCK_SERVER);
                proxy_state = HTTP_STATE_IDLE;
                conn_ip_verified = 0;
            }
            break;
        }

        case HTTP_STATE_WAIT_TARGET_RESP: {
            uint8_t status_cli = getSn_SR(SOCK_CLIENT);
            int32_t favail = getSn_RX_RSR(SOCK_CLIENT);

            if (favail > 0) {
                int32_t flen = recv(SOCK_CLIENT, fwd_buf, (favail > HTTP_BUF_SIZE) ? HTTP_BUF_SIZE : favail);
                if (flen > 0) {
                    send(SOCK_SERVER, fwd_buf, (uint16_t)flen);
                    http_got_resp = 1;
                    http_last_rx = HAL_GetTick();
                }
            }

            /* ESP šalje header pa JSON; ne zatvaraj dok 80 ms nema novih bajtova. */
            if (http_got_resp && (HAL_GetTick() - http_last_rx) > 80) {
                disconnect(SOCK_CLIENT);
                close(SOCK_CLIENT);
                disconnect(SOCK_SERVER);
                close(SOCK_SERVER);
                socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
                listen(SOCK_SERVER);
                proxy_state = HTTP_STATE_IDLE;
                conn_ip_verified = 0;
                http_got_resp = 0;
                return;
            }

            if (status_cli == SOCK_CLOSE_WAIT || status_cli == SOCK_CLOSED || (HAL_GetTick() - target_conn_start) > 2000) {
                disconnect(SOCK_CLIENT);
                close(SOCK_CLIENT);
                disconnect(SOCK_SERVER);
                close(SOCK_SERVER);

                socket(SOCK_SERVER, Sn_MR_TCP, LISTEN_PORT, 0x00);
                listen(SOCK_SERVER);

                proxy_state = HTTP_STATE_IDLE;
                conn_ip_verified = 0;
            }
            break;
        }
    }
}
