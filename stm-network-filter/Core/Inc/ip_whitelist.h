/**
 * ip_whitelist.h
 *
 * Zero Trust provera izvorišne IP adrese - primenjuje se ODMAH po
 * uspostavljanju TCP konekcije (SOCK_ESTABLISHED), pre bilo kakvog
 * parsiranja HTTP/SOAP payload-a. Odgovara "L3 whitelist" delu koji
 * proširuje Poglavlje 7.3 (default-deny umesto default-allow).
 *
 * Adrese odgovaraju tabeli mrežne topologije (Poglavlje 4.1.1):
 * jedini legitiman izvor komandi ka filteru je radna stanica na
 * kojoj se pokreću testovi/napadi.
 */
#ifndef IP_WHITELIST_H
#define IP_WHITELIST_H

#include <stdint.h>

/* ip - niz od 4 bajta (mrežni redosled), kakav vraća getSn_DIPR().
 * Vraća 1 ako je adresa dozvoljena, 0 ako nije. */
uint8_t IPWhitelist_IsAllowed(const uint8_t ip[4]);

#endif /* IP_WHITELIST_H */
