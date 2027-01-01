#ifndef SMART_LOCK_CONFIG_H
#define SMART_LOCK_CONFIG_H

/* Mora se poklopiti sa lab-network/hostapd.conf */
#define WIFI_SSID        "IoT-LAB"
#define WIFI_PASSWORD    "CHANGE_ME_WIFI_PASSWORD"

/* Isti token koji koriste control/ i attacks/replay/replay_test_lock.py */
#define API_TOKEN        "CHANGE_ME_LOCK_TOKEN"

/* NodeMCU 1.0 (ESP-12E): D0=GPIO16 ugrađena LED, D5/D6/D7 slobodni GPIO */
#define PIN_STATUS_LED   LED_BUILTIN
#define PIN_LOCK_LED     14  /* D5 */
#define PIN_UNLOCK_LED   12  /* D6 */
#define PIN_BUZZER       13  /* D7 */

#endif /* SMART_LOCK_CONFIG_H */
