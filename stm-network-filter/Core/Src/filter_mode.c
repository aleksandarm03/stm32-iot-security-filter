#include "filter_mode.h"
#include "replay_filter.h"
#include "usart_report.h"
#include "main.h"
#include <string.h>
#include <ctype.h>

extern UART_HandleTypeDef huart2;

#define USER_BTN_PORT GPIOC
#define USER_BTN_PIN  GPIO_PIN_13
#define BTN_DEBOUNCE_MS 80U
#define CMD_MAX 48

static uint8_t s_enabled = 1;
static uint8_t s_btn_prev = 1;
static uint32_t s_btn_edge_ms;
static char s_cmd[CMD_MAX];
static uint8_t s_cmd_len;

uint8_t FilterMode_IsEnabled(void)
{
    return s_enabled;
}

void FilterMode_Set(uint8_t enabled)
{
    uint8_t on = enabled ? 1 : 0;
    if (on == s_enabled) {
        Report_Info("system", on ? "filter_on" : "filter_off");
        Report_Stats();
        return;
    }
    s_enabled = on;
    ReplayFilter_Init();
    Report_Info("system", on ? "filter_on" : "filter_off");
    Report_Stats();
}

static void apply_line(char *line)
{
    char *p = line;
    while (*p && isspace((unsigned char)*p)) {
        p++;
    }
    if (*p == '\0') {
        return;
    }
    for (char *q = p; *q; q++) {
        if (*q >= 'a' && *q <= 'z') {
            *q = (char)(*q - 'a' + 'A');
        }
    }
    size_t n = strlen(p);
    while (n > 0 && isspace((unsigned char)p[n - 1])) {
        p[--n] = '\0';
    }

    if (strcmp(p, "FILTER ON") == 0 || strcmp(p, "FILTER 1") == 0) {
        FilterMode_Set(1);
    } else if (strcmp(p, "FILTER OFF") == 0 || strcmp(p, "FILTER 0") == 0) {
        FilterMode_Set(0);
    } else if (strcmp(p, "FILTER?") == 0 || strcmp(p, "FILTER") == 0) {
        Report_Info("system", s_enabled ? "filter_on" : "filter_off");
        Report_Stats();
    }
}

static void uart_rx_poll(void)
{
    if (__HAL_UART_GET_FLAG(&huart2, UART_FLAG_ORE)) {
        __HAL_UART_CLEAR_OREFLAG(&huart2);
    }
    while (__HAL_UART_GET_FLAG(&huart2, UART_FLAG_RXNE)) {
        uint8_t b = (uint8_t)(huart2.Instance->DR & 0xFF);
        if (b == '\r') {
            continue;
        }
        if (b == '\n') {
            s_cmd[s_cmd_len] = '\0';
            if (s_cmd_len > 0) {
                apply_line(s_cmd);
            }
            s_cmd_len = 0;
            continue;
        }
        if (s_cmd_len + 1 < CMD_MAX) {
            s_cmd[s_cmd_len++] = (char)b;
        } else {
            s_cmd_len = 0;
        }
    }
}

static void user_btn_poll(void)
{
    uint8_t now = (uint8_t)HAL_GPIO_ReadPin(USER_BTN_PORT, USER_BTN_PIN);
    uint32_t t = HAL_GetTick();
    if (now == GPIO_PIN_RESET && s_btn_prev == GPIO_PIN_SET
        && (t - s_btn_edge_ms) > BTN_DEBOUNCE_MS) {
        FilterMode_Set(s_enabled ? 0 : 1);
        s_btn_edge_ms = t;
    }
    s_btn_prev = now;
}

void FilterMode_Init(void)
{
    s_enabled = 1;
    s_cmd_len = 0;
    s_btn_prev = GPIO_PIN_SET;
    s_btn_edge_ms = HAL_GetTick();
}

void FilterMode_Poll(void)
{
    uart_rx_poll();
    user_btn_poll();
}
