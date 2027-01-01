# Wireshark filteri za analizu saobraćaja (Sniffing)

Pregled filtera u izolovanom `IoT-LAB`. Cilj je kontrolni saobraćaj, bez RTSP videa.

Sa filterom uključenim, snimaj ka STM32 (`192.168.60.50`), ne ka uređajima.

```text
ip.addr == 192.168.60.50 && tcp.port == 80
ip.addr == 192.168.60.50 && tcp.port == 6688
```

Na Jetsonu, zbog NAT-a, kamera/brava vide izvor `192.168.50.1`.


## 1. IP Kamera (ONVIF/SOAP)
IP adresa kamere: `192.168.50.10`

Da bi se ignorisao masivni video saobraćaj i izolovao samo ONVIF kontrolni interfejs na portu 6688:
`ip.addr == 192.168.50.10 && tcp.port == 6688`

Za hvatanje isključivo HTTP/SOAP zahteva, gde se u otvorenom tekstu prenose WS-Security parametri (kombinacija korisničkog imena, Nonce, Created i PasswordDigest vrednosti):
`ip.addr == 192.168.50.10 && http`

## 2. Pametna brava (NodeMCU ESP8266)
IP adresa brave: `192.168.50.102`

Osnovni filter za praćenje kompletnog nešifrovanog HTTP saobraćaja ka simuliranoj bravi:
`ip.addr == 192.168.50.102 && http`

Za izolaciju isključivo komandi koje menjaju stanje brave, ignorišući periodične `GET /status` zahteve:
`ip.addr == 192.168.50.102 && http.request.method == "POST"`
Za precizno hvatanje specifične komande za otključavanje, što omogućava izvlačenje statičkog pristupnog tokena iz presretnutog paketa:
`ip.addr == 192.168.50.102 && http.request.uri contains "unlock"`
