# ESP8266 Smart Lock Simulacija



Ovaj projekat predstavlja laboratorijsku simulaciju pametne brave baziranu na NodeMCU ESP8266 mikrokontroleru. Kreiran je specifično za potrebe rada iz oblasti ofanzivne bezbednosti IoT uređaja.



Sistem namerno oponaša ranjivosti jeftinih komercijalnih aktuatora kako bi poslužio kao meta za demonstraciju presretanja mrežnog saobraćaja (packet sniffing), napada ponavljanjem paketa (replay attack) i MitM napada u izolovanoj laboratorijskoj mreži.



## Namenske bezbednosne ranjivosti

* **Odsustvo enkripcije:** Komunikacija se odvija preko standardnog HTTP protokola (nema TLS/HTTPS zaštićeni kanal).

* **Slaba autentifikacija:** Koristi se statički API token koji se prenosi u otvorenom tekstu.

* **Podložnost Replay napadima:** Arhitektura ne koristi `nonce` (jednokratne vrednosti) niti `timestamp` validaciju komandi.



## Hardverski zahtevi i ponašanje

* **Ploča:** NodeMCU 1.0 (ESP-12E Module).

* **Dodatne biblioteke:** Nisu potrebne (koristi se ugrađeni `ESP8266WebServer`).

* **Indikacija:** Umesto fizičkog solenoida, mehanizam brave se vizuelno simulira pomoću LED dioda na ploči i opcionog zujalice (buzzer).



## API Rute (Port 80)

Autentifikacija se vrši prosleđivanjem tokena kroz HTTP zaglavlje `X-API-Token` ili kroz URL parametar `?token=`.



* `GET /` - Prikazuje jednostavan web interfejs (HTML) za ručno upravljanje bravom preko pregledača.

* `GET /status` - Vraća JSON objekat sa trenutnim stanjem brave i brojačem izvršenih komandi.

* `POST /lock` (ili `GET`) - Komanda za zaključavanje (zahteva token).

* `POST /unlock` (ili `GET`) - Komanda za otključavanje (zahteva token).



## Pokretanje

1. Otvori projekat u **Arduino IDE**.

2. Podesi ploču na **NodeMCU 1.0 (ESP-12E Module)**.

3. Kopiraj `smart_lock/config.example.h` u `smart_lock/config.h` i upiši lozinku i token. Promeni pinove ako ti LED/buzzer nisu na D5/D6/D7.

4. Flešuj kod i u Serial Monitoru (115200) proveri IP `192.168.50.102` i gateway `192.168.50.1`.
5. Upravljanje kroz filter: `python control/iot_control.py status` (sa laptopa `192.168.61.2`).

