/**
 * http_proxy.h
 *
 * Inline HTTP reverse-proxy sa anti-replay proverom, ispred simulirane
 * pametne brave (ESP8266). Odgovara ulozi "STM32 Modul - Filter/IDS"
 * sa Slike 2 u radu.
 *
 * Koristi WIZnet ioLibrary socket API (socket(), listen(), recv(),
 * send(), connect(), disconnect(), close()) - iz Ethernet/socket.h.
 */

#ifndef HTTP_PROXY_H
#define HTTP_PROXY_H

#include <stdint.h>

/* --- Mrezni parametri cilja (ESP8266 brava) i porta na kom filter slusa --- */
#define LOCK_TARGET_PORT   80
#define LISTEN_PORT        80

#define SOCK_SERVER   0   /* hardverski socket W5500-a za prijem klijenata */
#define SOCK_CLIENT   1   /* hardverski socket za forward ka bravi */

#define HTTP_BUF_SIZE 1024  /* dovoljno za HTTP zahteve u ovom radu (kratki JSON payload-i) */

/* Adresa brave - postavi u .c fajlu prema stvarnoj IP adresi iz IoT-LAB mreze */
extern uint8_t LOCK_TARGET_IP[4];

/* Poziva se jednom na startu, posle W5500_Init() */
void HttpProxy_Init(void);

/* Poziva se u beskonacnoj petlji (main loop) - jedan neblokirajuci ciklus
 * osluskivanja/prosledjivanja. Jedan klijent po proxy-ju (dva W5500 socketa). */
void HttpProxy_Poll(void);

#endif /* HTTP_PROXY_H */
