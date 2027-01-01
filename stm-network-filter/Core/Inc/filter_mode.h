/**
 * filter_mode.h
 *
 * Prekidac zastite za demonstraciju na odbrani:
 *   ukljucen  — bela lista + nonce + anti-replay (podrazumevano)
 *   iskljucen — STM32 i dalje radi kao TCP reverse-proxy, ali
 *               prosljedjuje sav saobracaj bez bezbednosnih provera
 *
 * Komanda sa laptopa (USART2):  FILTER ON / FILTER OFF / FILTER?
 * Opciono: plavo USER dugme na Nucleo (PC13) menja isto stanje.
 */
#ifndef FILTER_MODE_H
#define FILTER_MODE_H

#include <stdint.h>

void FilterMode_Init(void);
void FilterMode_Poll(void);
void FilterMode_Set(uint8_t enabled);
uint8_t FilterMode_IsEnabled(void);

#endif /* FILTER_MODE_H */
