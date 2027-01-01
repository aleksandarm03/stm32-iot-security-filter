/**
 * usart_report.h
 *
 * NDJSON preko USART2 (115200 8N1) za dashboard / aplikaciju.
 * Jedan dogadjaj = jedan red, zavrsava sa \r\n.
 *
 * Polja koja ostaju ista (stari parser i dalje radi):
 *   ts, dev, op, fp, replay, fwd, info
 *
 * Novo za statistiku zastite:
 *   v       - verzija seme (1)
 *   type    - "event" | "info" | "block" | "stats"
 *   src     - IPv4 izvora (klijent ka filteru), ako je poznat
 *   reason  - ok | bypass | replay | unauthorized_ip | parse_error |
 *             connect_fail | no_wssecurity | incomplete_soap
 *   flt     - 1 ako je zastita ukljucena, 0 ako je bypass
 *   rx,fwd_n,blk,rep,unauth - tekući brojači (na event/block)
 *
 * Primer event:
 *   {"v":1,"type":"event","ts":147559,"dev":"lock","op":"GET /status",
 *    "fp":"4bd740fc","src":"192.168.61.2","reason":"ok",
 *    "replay":false,"fwd":true,"rx":3,"fwd_n":3,"blk":0,"rep":0}
 *
 * Primer block:
 *   {"v":1,"type":"block","ts":2000,"dev":"lock","reason":"unauthorized_ip",
 *    "src":"192.168.50.150","info":"BLOCKED_UNAUTHORIZED_IP 192.168.50.150",
 *    "rx":4,"blk":1,"unauth":1}
 *
 * Primer stats (svakih 5 s):
 *   {"v":1,"type":"stats","ts":5000,"up":5000,
 *    "lock":{"rx":10,"fwd":8,"rep":1,"unauth":1,"parse":0,"cnf":0},
 *    "cam":{"rx":4,"fwd":3,"rep":0,"unauth":0,"nows":1,"inc":0,"cnf":0},
 *    "blk":3}
 */

#ifndef USART_REPORT_H
#define USART_REPORT_H

#include <stdint.h>

void Report_Event(const char *device, const char *op,
                   uint32_t fingerprint, uint8_t is_replay, uint8_t forwarded,
                   const uint8_t src_ip[4]);

void Report_Info(const char *device, const char *message);

void Report_Block(const char *device, const char *reason,
                  const uint8_t src_ip[4], const char *detail);

void Report_Stats(void);
void Report_Stats_Poll(void);

#endif /* USART_REPORT_H */
