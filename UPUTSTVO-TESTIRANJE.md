# Uputstvo za testiranje — komanda po komanda

Cilj: laptop upravlja kamerom i bravom **samo kroz STM32**. Posle paljenja Nucleo/W5500 ploče **nijedan ping sa laptopa ne sme da stigne direktno** na `192.168.50.10` (kamera) ni na `192.168.50.102` (brava).

```
Laptop 192.168.61.2
    │  Wi-Fi IoT-LAB
    ▼
Jetson AP 192.168.50.1  ──ruter──  Jetson eth 192.168.60.1
    │                                    │
    │  Wi-Fi klijenti izolovani          ▼
    │  (ap_isolate=1)              STM32 192.168.60.50
    │                                    │  TCP 80 / 6688
    ▼                                    ▼
kamera .10  i  brava .102         (NAT: izvor postaje .50.1)
```

STM32 je **TCP reverse-proxy**, ne L2 switch. Ping **ne može** da ide „kroz“ STM. Zato je uspeh:


| Sa laptopa | Adresa                                | Očekivano                          |
| ---------- | ------------------------------------- | ---------------------------------- |
| ping       | `192.168.61.1`                        | **prolazi** (Jetson klijentski gw) |
| ping       | `192.168.60.50`                       | **prolazi** (STM živ)              |
| ping       | `192.168.50.10`                       | **pada**                           |
| ping       | `192.168.50.102`                      | **pada**                           |
| HTTP       | `http://192.168.60.50/status`         | **200** kroz filter                |
| ONVIF      | `http://192.168.60.50:6688/onvif/PTZ` | PTZ kroz filter                    |


Jetson (kao AP) sme da vidi uređaje — to je infrastruktura, nije tvoja kontrolna putanja.

---



## 0. Adrese (nemoj da ih menjaš)


| Uređaj         | Interfejs       | IPv4              | Gateway        |
| -------------- | --------------- | ----------------- | -------------- |
| Jetson AP      | wlan0 ili wlan1 | `192.168.50.1/24` | —              |
| Jetson → W5500 | eth0 ili eth1   | `192.168.60.1/24` | —              |
| STM32 + W5500  | Ethernet        | `192.168.60.50`   | `192.168.60.1` |
| Laptop         | Wi-Fi IoT-LAB   | `192.168.61.2/24` | `192.168.61.1` |
| Kamera         | Wi-Fi           | `192.168.50.10`   | `192.168.50.1` |
| ESP8266 brava  | Wi-Fi           | `192.168.50.102`  | `192.168.50.1` |


SSID: `IoT-LAB`  
Lozinka: `<WIFI_PASSWORD>`  
Whitelist na STM32: `192.168.61.2`. Ako laptop nije `.61.2`, filter tiho prekida TCP.

---



## 1. Jednokratno na Jetsonu

Otvori SSH na Jetson (USB gadget `192.168.55.1` ili tastatura/HDMI). **Ne** SSH-uj preko istog Etherneta na koji ćeš priključiti W5500.

```bash
sudo apt-get update
sudo apt-get install -y hostapd dnsmasq iw rfkill iptables iproute2
sudo systemctl unmask hostapd
sudo systemctl disable systemd-networkd-wait-online 2>/dev/null || true
```

Sa Windowsa prebaci **ceo** `lab-network/` na Jetson (USB SSH):

```powershell
scp -r C:\path\to\iot-stm32-network-filter\lab-network jetson@192.168.55.1:/tmp/lab-network-new
```

Na Jetsonu, **jednom**, očisti klonove i postavi kanon:

```bash
sudo mkdir -p /root/iot-lab
sudo rm -rf /root/iot-lab/lab-network
sudo cp -a /tmp/lab-network-new /root/iot-lab/lab-network
sudo sed -i 's/\r$//' /root/iot-lab/lab-network/*.sh
sudo chmod +x /root/iot-lab/lab-network/*.sh
sudo bash /root/iot-lab/lab-network/ocisti_i_pokreni.sh
```

Na ovom Jetsonu: AP = USB `wlan0`, W5500 = ugrađeni `eth0`, SSH ostaje `192.168.55.1`.

---



## 2. Svako sledeće podizanje — SAMO ova komanda

```bash
sudo iot-lab
```

Isto je: `sudo bash /root/iot-lab/lab-network/ocisti_i_pokreni.sh`

Ne pokreći ništa iz `/home/jetson/` (te kopije se sklanjaju). Ne koristi `sh ...`.

Očekivani ispis na kraju:

- `192.168.50.1/24` na wlan
- `192.168.60.1/24` na eth ka W5500
- poruka da sa laptopa smeš da pingaš samo `.50.1` i `.60.50`

Odmah zatim:

```bash
sudo bash /home/jetson/iot-lab/lab-network/proveri_mrezu.sh
```

Na Jetsonu sme da piše `[OK] Jetson vidi kameru/bravu/STM32`. To **nije** tvoja kontrolna putanja.

Ako STM još nije upaljen, `Jetson vidi STM32` će biti FAIL — to je u redu, idi na korak 3.

```bash
sysctl net.ipv4.ip_forward
iptables -L IOTLAB_FWD -n -v
iptables -t nat -L IOTLAB_NAT -n -v
```

`ip_forward` mora biti `1`. U `IOTLAB_FWD` moraš videti ACCEPT samo:

- sa `192.168.60.50` ka `.10` i `.102`
- sa `192.168.50.0/24` ka `192.168.60.50`

---



## 3. STM32 ploča (Nucleo + W5500)

1. W5500: `3V3`, `GND`, SPI (`PA5/PA6/PA7`), CS `PB6`, RST `PB7`.
2. Nucleo USB u računar (ST-LINK). CN2 džemperi stavljena, JP5 (IDD) spojen.
3. STM32CubeIDE: flešuj `stm-network-filter`.
4. Posle fleša **ostavi ploču uključenu**. W5500 RJ45 u Jetson Ethernet (`eth1` ako SSH ide preko `eth0`).

UART na računaru, Device Manager → `STLink Virtual COM Port (COMx)`. Zameni `COM5` ako treba:

```powershell
py.exe -m pip install pyserial
py.exe -m serial.tools.miniterm COM5 115200
```

Moraš videti:

```text
{"ts":...,"dev":"system","info":"STM32 filter - startovanje..."}
{"ts":...,"dev":"system","info":"W5500 inicijalizovan"}
{"ts":...,"dev":"lock","info":"proxy_started_port_80_async"}
{"ts":...,"dev":"camera","info":"proxy_started_port_6688_async"}
{"ts":...,"dev":"system","info":"Oba proxy-ja aktivna - filter spreman"}
```

Ako nema ovih redova: pogrešan COM, fleš nije prošao, ili W5500 nema 3.3V. **Ne idi dalje.**

Na Jetsonu ponovo:

```bash
ping -c 3 192.168.60.50
```

Mora da prođe. Ako ne: kabl, `ip -4 addr show` na eth ka W5500 mora biti `192.168.60.1/24`.

---



## 4. Kamera i brava



### Kamera (web interfejs, jednokratno)

- Wi-Fi SSID `IoT-LAB`, WPA2, lozinka `<WIFI_PASSWORD>`
- IPv4 **statički** `192.168.50.10`, maska `255.255.255.0`, gateway `192.168.50.1`
- ONVIF port **6688**
- nalog koji koriste skripte: `admin` / `admin` (promeni u skriptama ako kamera ima drugi)

Na Jetsonu:

```bash
ping -c 2 192.168.50.10
sudo hostapd_cli all_sta
iw dev wlan1 station dump
```

(`wlan1` zameni svojim AP interfejsom.)

### ESP8266 brava

Arduino IDE: ploča **NodeMCU 1.0 (ESP-12E)**. Kopiraj `smart_lock/config.example.h` u `smart_lock/config.h` i upiši lozinku i token. Flešuj, Serial 115200:

```text
IP adresa brave: 192.168.50.102
Gateway (rutiranje ide preko): 192.168.50.1
HTTP server na portu 80
```

Na Jetsonu:

```bash
ping -c 2 192.168.50.102
```

---



## 5. Laptop — mreža (Windows)



### 5.1 Wi-Fi

1. Poveži se na SSID `IoT-LAB`, lozinka `<WIFI_PASSWORD>`.
2. Isključi drugi Wi-Fi / Ethernet ako imaš (da Windows ne koristi kućni gateway).



### 5.2 Statička IPv4 — mora biti tačno `192.168.61.2`

**Podešavanja → Mreža → Wi-Fi → IoT-LAB → Svojstva → IP dodele → Ručno:**

- IPv4: `192.168.61.2`
- Maska: `255.255.255.0` (prefiks 24)
- Gateway: `192.168.61.1`
- DNS: `192.168.61.1` (može i `127.0.0.1` — DNS ovde nije bitan)

Ili PowerShell **kao Administrator** (zameni `Wi-Fi` imenom adaptera iz `Get-NetAdapter`):

```powershell
Get-NetAdapter
Get-NetIPAddress -AddressFamily IPv4
```

```powershell
$if = "Wi-Fi"
Get-NetIPAddress -InterfaceAlias $if -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false
Get-NetRoute -InterfaceAlias $if -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue | Remove-NetRoute -Confirm:$false
New-NetIPAddress -InterfaceAlias $if -IPAddress 192.168.61.2 -PrefixLength 24 -DefaultGateway 192.168.61.1
Set-DnsClientServerAddress -InterfaceAlias $if -ServerAddresses 192.168.61.1
```

Provera:

```powershell
ipconfig
```

Moraš videti `192.168.61.2` i gateway `192.168.61.1`. Ako vidiš `192.168.50.2`, još si na starom subnetu — ping ka uređajima će proći.

Laptop ostaje **statički** `192.168.61.2` (bela lista na STM32). DHCP
`61.100–200` je samo za slučajne klijente, ne za ovaj test.

### 5.3 Python

Iz korena repoa na računaru:

```powershell
cd C:\path\to\iot-stm32-network-filter
py.exe -m pip install -r requirements.txt
```

---



## 6. Laptop — prva provera posle paljenja STM-a

Otvori **novi** PowerShell. UART miniterm ostavi u drugom prozoru.

```powershell
cd C:\path\to\iot-stm32-network-filter
powershell -ExecutionPolicy Bypass -File .\lab-network\proveri_laptop.ps1
```

Ili ručno, **tačno ovim redom**:

```powershell
ping -n 3 192.168.61.1
ping -n 3 192.168.60.50
ping -n 3 192.168.50.10
ping -n 3 192.168.50.102
```

**Prolaz:**

1. `.61.1` — odgovara
2. `.60.50` — odgovara
3. `.10` — timeout / Destination host unreachable
4. `.102` — timeout / Destination host unreachable

Ako `.10` ili `.102` odgovore, **stani**. Direktna putanja je otvorena. Na Jetsonu:

```bash
grep ap_isolate /etc/hostapd/hostapd.conf
sudo systemctl restart hostapd
sudo IOTLAB_PSK=<WIFI_PASSWORD> bash /home/jetson/iot-lab/lab-network/pokreni_iot_mrezu.sh
```

pa ponovi pingove sa laptopa.

**Ne** radi `ping 192.168.50.10` kao „proveru da kamera živi“ sa laptopa. To radi samo Jetson.

---



## 7. Funkcija — sve ide na `192.168.60.50`

UART mora biti otvoren.

```powershell
cd C:\path\to\iot-stm32-network-filter
py.exe control\iot_control.py status
```

**Prolaz:** HTTP 200, JSON `"device":"esp8266-smart-lock"`, `"state":"locked"` ili `"unlocked"`.  
UART: `"dev":"lock"`, `"fwd":true`. Nema `BLOCKED_UNAUTHORIZED_IP` ni `connect_to_device_failed`.

```powershell
py.exe control\iot_control.py unlock
```

LED na NodeMCU: otključano. UART `"op":"POST /unlock"`, `"replay":false`, `"fwd":true`.

```powershell
py.exe control\iot_control.py status
```

JSON `"state":"unlocked"`.

`iot_control.py` svaki put šalje novi `X-Nonce`, pa `lock` sme odmah posle `unlock`:

```powershell
py.exe control\iot_control.py lock
py.exe control\iot_control.py status
```

```powershell
py.exe control\iot_control.py ptz
```

Kamera se pomera. UART `"dev":"camera"`, `"op":"ContinuousMove(PTZ)"`, `"replay":false`, `"fwd":true`.

Isto: `py.exe camera-onvif\scripts\request1_ptz.py`.  
`request3_imaging.py` — IR.  
`request2_reboot.py` **gasi kameru** — samo ako namerno meriš reboot.

---



## 8. Odbrana (zahtevi i dalje idu na filter, ne na uređaje)



### T-D1 — whitelist

1. `status` sa `.61.2` radi.
2. Promeni laptop na `192route print -4.168.61.150` (ista maska i gateway).
3. `python control\iot_control.py status` — timeout / prekinuta veza, **bez** JSON tela. UART: `BLOCKED_UNAUTHORIZED_IP 192.168.61.150`.
4. Vrati `192.168.61.2`, `status` opet 200.



### T-D2 — replay brave

```powershell
py.exe control\iot_control.py unlock
py.exe control\iot_control.py unlock
```

Dva `unlock` preko `iot_control.py` **oba smeju 200** (novi Nonce svaki put). Replay: isti HTTP (isti `X-Nonce`) drugi put → **403** `replay_detected_by_stm32`. Bez `X-Nonce` na `/lock` ili `/unlock` → 403 `nonce_required_by_stm32`.

### T-D3 — status nije replay

```powershell
py.exe control\iot_control.py status
py.exe control\iot_control.py status
```

Oba 200.

### T-D4 — isti ONVIF Nonce dvaput

`ptz` svaki put pravi novi Nonce — dva PTZ-a zaredom smeju da prođu. Replay: `python attacks\replay\replay_test_camera.py` (isto SOAP telo / isti Nonce, prozor 5 min). Drugi odgovor **401**, UART `reason=replay`.

### T-D5 — ONVIF bez WS-Security

```powershell
py.exe -c "import requests; r=requests.post('http://192.168.60.50:6688/onvif/PTZ', data='<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\"><s:Body><tptz:ContinuousMove xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\"/></s:Body></s:Envelope>', headers={'Content-Type':'application/soap+xml'}, timeout=8); print(r.status_code); print(r.text[:500])"
```

401, UART `no_wssecurity_rejected`. Kamera se ne pomera.

### T-D6 — nema interneta

Na Jetsonu:

```bash
ping -c 2 -I wlan0 8.8.8.8
```

(ako je AP na `wlan1`, stavi `-I wlan1`.) Ne sme da prođe. Isto sa laptopa: `ping 8.8.8.8` ne sme da izađe.

### T-D7 — oba uređaja

`unlock` → `ptz` → `lock` → `status`. UART naizmenično `lock` i `camera`.

---



## 9. Tabela za rad

Datum: ________   Firmware STM32: ________   ESP8266: ________


| ID   | Test                           | Očekivano        | Dobijeno | UART |
| ---- | ------------------------------ | ---------------- | -------- | ---- |
| T-F1 | `status` → `.60.50`            | 200, JSON        |          |      |
| T-F2 | unlock / lock (novi nonce)     | LED + JSON       |          |      |
| T-F3 | PTZ → `.60.50:6688`            | kamera se pomera |          |      |
| T-F4 | ping `.10` / `.102` sa laptopa | **pada**         |          |      |
| T-D1 | laptop `.150`                  | tihi drop        |          |      |
| T-D2 | isti `X-Nonce` dvaput          | 200 pa 403       |          |      |
| T-D3 | dva `status`                   | oba 200          |          |      |
| T-D4 | isti SOAP Nonce                | 401 drugi put    |          |      |
| T-D5 | SOAP bez Nonce                 | 401              |          |      |
| T-D6 | ping 8.8.8.8 sa AP             | pada             |          |      |
| T-D7 | brava + kamera                 | oba rade         |          |      |


---



## 10. Ako nešto padne


| Šta vidiš                              | Šta uradi                                                               |
| -------------------------------------- | ----------------------------------------------------------------------- |
| Laptop ping `.50.1` FAIL               | Nisi na `IoT-LAB` ili hostapd nije živ                                  |
| `.50.1` OK, `.60.50` FAIL              | STM ugašen, W5500 na pogrešnom eth, ili nema `192.168.60.1` na Jetsonu  |
| Ping `.10` ili `.102` sa laptopa PROĐE | `ap_isolate` nije primenjen — ponovo `pokreni_iot_mrezu.sh`             |
| `BLOCKED_UNAUTHORIZED_IP`              | Laptop mora `192.168.61.2`                                              |
| `connect_to_device_failed`             | Jetson ne vidi `.10`/`.102` (ping **sa Jetsona**), ili NAT lanac prazan |
| `status` timeout, UART prazan          | Pogrešan COM ili proxy nije startovao                                   |
| Prvi unlock OK, drugi odmah 403        | Isti `X-Nonce` — to je T-D2. Novi nonce sme odmah 200                   |
| PTZ 401 odmah                          | Nema WS-Security (T-D5) ili loš nalog kamere                            |
| GDB / ST-LINK `(0) Unknown`            | Skini W5500 sa 3.3V, CN2, CubeProgrammer, pa vrati W5500                |
| SSH pukao čim kreneš skriptu           | W5500 je na istom eth kao SSH — `IOTLAB_ETH_IF=eth1`                    |


Ofanzivna evaluacija (`attacks/`) ostaje u izolovanoj `IoT-LAB` mreži i radi se **tek** kad T-F1–F3 i T-F4 prođu. Postupak napada nije deo ovog uputstva.
## Promenljive okruženja

Pre pokretanja skripti postavi `LOCK_TOKEN`, `CAM_USER` i `CAM_PASSWORD` (za MitM skriptu i `ATTACKER_MAC`). Na Jetsonu postavi `IOTLAB_PSK`, `CAM_MAC` i `LOCK_MAC`.
