/**
 * onvif_proxy.h
 *
 * Inline zastita za ONVIF/SOAP kontrolni kanal IP kamere (poglavlja
 * 5.1-5.3 i 6.1-6.2 rada). Za razliku od http_proxy.c (brava, staticki
 * token -> otisak = ceo zahtev), ovde je fingerprint izgradjen nad
 * WS-Security Nonce + Created vrednostima iz SOAP zaglavlja, jer
 * upravo ponovna upotreba VEC VIDJENOG Nonce-a predstavlja replay
 * napad opisan u poglavljima 2.4 i 6.2.
 *
 * Radi na zasebnim hardverskim socketima W5500-a (2 i 3) tako da moze
 * da radi paralelno sa http_proxy.c (0 i 1) - obe petlje se pozivaju
 * naizmenicno iz main() while(1).
 *
 * Napomena (poglavlje 5.3): kamera koristi JEDNU kontrolnu rutu za sve
 * ONVIF operacije nezavisno od URL putanje (npr. telo sa
 * tds:SystemReboot moze stici na /onvif/PTZ) - zato se filter NE
 * oslanja na putanju vec iskljucivo na sadrzaj SOAP tela.
 */

#ifndef ONVIF_PROXY_H
#define ONVIF_PROXY_H

#include <stdint.h>

#define CAMERA_TARGET_PORT   6688
#define ONVIF_LISTEN_PORT    6688

#define SOCK_CAM_SERVER   2
#define SOCK_CAM_CLIENT   3

#define ONVIF_BUF_SIZE    4096   /* SOAP koverte; W5500 soketi 2/3 imaju 4 KB */

extern uint8_t CAMERA_TARGET_IP[4];

void OnvifProxy_Init(void);
void OnvifProxy_Poll(void);

#endif /* ONVIF_PROXY_H */
