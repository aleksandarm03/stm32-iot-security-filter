#include "ip_whitelist.h"
#include "onvif_proxy.h"
#include "replay_filter.h"
#include "request_check.h"
#include "filter_mode.h"
#include "usart_report.h"
#include "socket.h"
#include "stm32f4xx_hal.h"
#include <string.h>
#include <stdio.h>

uint8_t CAMERA_TARGET_IP[4] = {192, 168, 50, 10};
static uint8_t rx_buf[ONVIF_BUF_SIZE];
static uint8_t fwd_buf[ONVIF_BUF_SIZE];
static uint8_t conn_ip_verified_cam = 0;
static uint8_t client_ip_cam[4] = {0};

/* --- Mašina stanja za ne-blokirajući ONVIF proxy --- */
typedef enum {
    ONVIF_STATE_IDLE,
    ONVIF_STATE_TARGET_CONNECTING,
    ONVIF_STATE_WAIT_TARGET_RESP
} onvif_proxy_state_t;

static onvif_proxy_state_t proxy_state = ONVIF_STATE_IDLE;
static uint32_t target_conn_start = 0;
static int32_t saved_req_len = 0;
static uint32_t onvif_rx_start = 0;
static uint8_t onvif_got_resp = 0;
static uint32_t onvif_last_rx = 0;
static uint32_t pending_created = 0;   /* 0 = nothing to confirm */

#define CLIENT_TIMEOUT_MS 2000U

static const char *identify_soap_action(const char *body)
{
    if (strstr(body, "ContinuousMove"))     return "ContinuousMove(PTZ)";
    if (strstr(body, "SystemReboot"))       return "SystemReboot";
    if (strstr(body, "SetImagingSettings")) return "SetImagingSettings";
    if (strstr(body, "GetProfiles"))        return "GetProfiles";
    return "Nepoznata/druga operacija";
}

/* Čisto XML telo SOAP odgovora o grešci (zasebno, radi dinamičkog računanja dužine) */
static const char SOAP_FAULT_BODY[] =
    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
    "<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\">"
    "<s:Body><s:Fault>"
    "<s:Code><s:Value>s:Sender</s:Value>"
    "<s:Subcode><s:Value>ter:NotAuthorized</s:Value></s:Subcode></s:Code>"
    "<s:Reason><s:Text xml:lang=\"en\">"
    "Replay detected by STM32 filter: Nonce already used or Created too old"
    "</s:Text></s:Reason>"
    "</s:Fault></s:Body></s:Envelope>";

static const char SOAP_NO_WSSEC_BODY[] =
    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
    "<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\">"
    "<s:Body><s:Fault>"
    "<s:Code><s:Value>s:Sender</s:Value>"
    "<s:Subcode><s:Value>ter:NotAuthorized</s:Value></s:Subcode></s:Code>"
    "<s:Reason><s:Text xml:lang=\"en\">"
    "Rejected by STM32 filter: malformed request or missing WS-Security"
    "</s:Text></s:Reason>"
    "</s:Fault></s:Body></s:Envelope>";

static void onvif_reset_listen(void)
{
    disconnect(SOCK_CAM_SERVER);
    close(SOCK_CAM_SERVER);
    socket(SOCK_CAM_SERVER, Sn_MR_TCP, ONVIF_LISTEN_PORT, 0x00);
    listen(SOCK_CAM_SERVER);
    proxy_state = ONVIF_STATE_IDLE;
    conn_ip_verified_cam = 0;
    saved_req_len = 0;
    pending_created = 0;
}

static void onvif_send_soap_http(const char *body)
{
    char resp_buf[768];
    int resp_len = snprintf(resp_buf, sizeof(resp_buf),
        "HTTP/1.1 401 Unauthorized\r\n"
        "Content-Type: application/soap+xml\r\n"
        "Connection: close\r\n"
        "Content-Length: %u\r\n"
        "\r\n"
        "%s",
        (unsigned int)strlen(body),
        body
    );
    send(SOCK_CAM_SERVER, (uint8_t *)resp_buf, (uint16_t)resp_len);
}

static void onvif_start_target(void)
{
    socket(SOCK_CAM_CLIENT, Sn_MR_TCP, 0, 0x00);
    connect(SOCK_CAM_CLIENT, CAMERA_TARGET_IP, CAMERA_TARGET_PORT);
    target_conn_start = HAL_GetTick();
    proxy_state = ONVIF_STATE_TARGET_CONNECTING;
}

/* Protection ON: forward only a complete, unambiguous, fresh request. */
static void onvif_inspect(void)
{
    onvif_request_t req;
    req_status_t status = Request_ParseOnvif((const char *)rx_buf, (size_t)saved_req_len,
                                             ONVIF_BUF_SIZE - 1, &req);
    if (status == REQ_INCOMPLETE) {
        return;
    }
    if (status == REQ_BAD) {
        Report_Block("camera", "no_wssecurity", client_ip_cam, "request_rejected");
        onvif_send_soap_http(SOAP_NO_WSSEC_BODY);
        onvif_reset_listen();
        return;
    }

    /* Fingerprint the decoded nonce only: nothing else in the body is covered
     * by the UsernameToken digest, so it must not make a replay look new. */
    uint32_t fp = ReplayFilter_Hash(req.nonce, req.nonce_len);
    uint8_t is_replay = ReplayFilter_IsStale(req.created_s)
                        || ReplayFilter_CheckAndRegister(fp);

    Report_Event("camera", identify_soap_action((const char *)rx_buf),
                 fp, is_replay, is_replay ? 0 : 1, client_ip_cam);

    if (is_replay) {
        onvif_send_soap_http(SOAP_FAULT_BODY);
        onvif_reset_listen();
        return;
    }
    pending_created = req.created_s;
    onvif_start_target();
}

void OnvifProxy_Init(void)
{
    socket(SOCK_CAM_SERVER, Sn_MR_TCP, ONVIF_LISTEN_PORT, 0x00);
    listen(SOCK_CAM_SERVER);
    proxy_state = ONVIF_STATE_IDLE;
    conn_ip_verified_cam = 0;
    Report_Info("camera", "proxy_started_port_6688_async");
}

void OnvifProxy_Poll(void)
{
    uint8_t status_srv = getSn_SR(SOCK_CAM_SERVER);

    if (status_srv == SOCK_LISTEN) return;

    if (status_srv == SOCK_CLOSE_WAIT || status_srv == SOCK_CLOSED) {
        close(SOCK_CAM_CLIENT);
        onvif_reset_listen();
        return;
    }

    if (status_srv != SOCK_ESTABLISHED) return;

    /* --- Zero Trust L3 provera - PRE bilo kakvog parsiranja --- */
    if (!conn_ip_verified_cam) {
        uint8_t peer_ip[4];
        getSn_DIPR(SOCK_CAM_SERVER, peer_ip);

        if (FilterMode_IsEnabled() && !IPWhitelist_IsAllowed(peer_ip)) {
            char msg[48];
            snprintf(msg, sizeof(msg), "BLOCKED_UNAUTHORIZED_IP %d.%d.%d.%d",
                      peer_ip[0], peer_ip[1], peer_ip[2], peer_ip[3]);
            Report_Block("camera", "unauthorized_ip", peer_ip, msg);

            /* Tiho odbacivanje - BEZ odgovora, sprečava curenje informacija o filteru */
            disconnect(SOCK_CAM_SERVER);
            close(SOCK_CAM_SERVER);
            socket(SOCK_CAM_SERVER, Sn_MR_TCP, ONVIF_LISTEN_PORT, 0x00);
            listen(SOCK_CAM_SERVER);
            proxy_state = ONVIF_STATE_IDLE;
            conn_ip_verified_cam = 0;
            return;
        }
        memcpy(client_ip_cam, peer_ip, 4);
        conn_ip_verified_cam = 1;
        saved_req_len = 0;
        pending_created = 0;
        onvif_rx_start = HAL_GetTick();
    }

    switch (proxy_state) {
        case ONVIF_STATE_IDLE: {
            int32_t avail = getSn_RX_RSR(SOCK_CAM_SERVER);
            int32_t space = (int32_t)ONVIF_BUF_SIZE - 1 - saved_req_len;

            if (avail > 0 && space > 0) {
                int32_t n = recv(SOCK_CAM_SERVER, rx_buf + saved_req_len,
                                 (avail > space) ? space : avail);
                if (n > 0) {
                    saved_req_len += n;
                    rx_buf[saved_req_len] = '\0';

                    if (FilterMode_IsEnabled()) {
                        onvif_inspect();
                    } else if (Request_CheckFrame((const char *)rx_buf, (size_t)saved_req_len,
                                                  ONVIF_BUF_SIZE - 1) != REQ_INCOMPLETE) {
                        Report_Event("camera", identify_soap_action((const char *)rx_buf),
                                     0, 0, 1, client_ip_cam);
                        onvif_start_target();
                    }
                }
            }

            /* A silent or slow client must not hold the only server socket. */
            if (proxy_state == ONVIF_STATE_IDLE && conn_ip_verified_cam
                && (HAL_GetTick() - onvif_rx_start) > CLIENT_TIMEOUT_MS) {
                if (!FilterMode_IsEnabled() && saved_req_len > 0) {
                    Report_Event("camera", "partial", 0, 0, 1, client_ip_cam);
                    onvif_start_target();
                } else {
                    Report_Block("camera", "incomplete_soap", client_ip_cam, "client_timeout");
                    onvif_reset_listen();
                }
            }
            break;
        }

        case ONVIF_STATE_TARGET_CONNECTING: {
            uint8_t status_cli = getSn_SR(SOCK_CAM_CLIENT);

            if (status_cli == SOCK_ESTABLISHED) {
                send(SOCK_CAM_CLIENT, rx_buf, (uint16_t)saved_req_len);
                target_conn_start = HAL_GetTick();
                onvif_got_resp = 0;
                onvif_last_rx = HAL_GetTick();
                proxy_state = ONVIF_STATE_WAIT_TARGET_RESP;
            }
            else if (status_cli == SOCK_CLOSED || (HAL_GetTick() - target_conn_start) > 2000) {
                Report_Block("camera", "connect_fail", client_ip_cam, "connect_to_device_failed");
                close(SOCK_CAM_CLIENT);
                disconnect(SOCK_CAM_SERVER);
                close(SOCK_CAM_SERVER);
                socket(SOCK_CAM_SERVER, Sn_MR_TCP, ONVIF_LISTEN_PORT, 0x00);
                listen(SOCK_CAM_SERVER);
                proxy_state = ONVIF_STATE_IDLE;
                conn_ip_verified_cam = 0;
            }
            break;
        }

        case ONVIF_STATE_WAIT_TARGET_RESP: {
            uint8_t status_cli = getSn_SR(SOCK_CAM_CLIENT);
            int32_t favail = getSn_RX_RSR(SOCK_CAM_CLIENT);

            if (favail > 0) {
                int32_t flen = recv(SOCK_CAM_CLIENT, fwd_buf, (favail > ONVIF_BUF_SIZE) ? ONVIF_BUF_SIZE : favail);
                if (flen > 0) {
                    /* Status line of the first chunk: 200 means the camera
                     * verified the digest, so its timestamp can be trusted. */
                    if (!onvif_got_resp && pending_created != 0 && flen >= 12
                        && memcmp(fwd_buf + 8, " 200", 4) == 0) {
                        ReplayFilter_Accept(pending_created);
                    }
                    send(SOCK_CAM_SERVER, fwd_buf, (uint16_t)flen);
                    onvif_got_resp = 1;
                    onvif_last_rx = HAL_GetTick();
                }
            }

            if (onvif_got_resp && (HAL_GetTick() - onvif_last_rx) > 80) {
                close(SOCK_CAM_CLIENT);
                onvif_reset_listen();
                onvif_got_resp = 0;
                return;
            }

            if (status_cli == SOCK_CLOSE_WAIT || status_cli == SOCK_CLOSED || (HAL_GetTick() - target_conn_start) > 2000) {
                disconnect(SOCK_CAM_CLIENT);
                close(SOCK_CAM_CLIENT);
                disconnect(SOCK_CAM_SERVER);
                close(SOCK_CAM_SERVER);

                socket(SOCK_CAM_SERVER, Sn_MR_TCP, ONVIF_LISTEN_PORT, 0x00);
                listen(SOCK_CAM_SERVER);

                proxy_state = ONVIF_STATE_IDLE;
                conn_ip_verified_cam = 0;
            }
            break;
        }
    }
}
