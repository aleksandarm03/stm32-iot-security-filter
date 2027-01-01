# Jetson Nano — zašto mreža puca i kako je namestiti

Kamera u ovom projektu **ostaje** `192.168.50.10`. Ne tera se na `.101`. STM32 proxy, dnsmasq i dokumentacija su usklađeni sa `.10`.

## Šta Jetson mora da radi

```
wlanX  192.168.50.1/24   Wi-Fi AP  SSID IoT-LAB
                         kamera .10, brava .102
       192.168.61.1/24   isti wlan: laptop gateway

ethY   192.168.60.1/24   žica ka W5500
                         STM32 .50, gw .1

DHCP:  192.168.61.100–200 samo za laptop
       dhcp-host kamera MAC → 192.168.50.10
       dhcp-host brava MAC  → 192.168.50.102

ip_forward=1
NAT:  192.168.60.0/24  →  wlanX  (kamera vidi izvor 192.168.50.1)
FORWARD: samo STM .60.50 → kamera .10 i brava .102
         samo Wi-Fi klijenti → STM .60.50
         laptop NE sme do .10/.102
bez interneta
```

Ugrađeni Wi-Fi na Jetson Nano **često nema AP režim**. Ako `hostapd` padne, treba USB Wi-Fi dongle (`wlan1`). W5500 **ne sme** da preuzme isti Ethernet preko kog SSH-uješ — zato skripta podrazumeva `eth1` ako postoji, a `eth0` odbija ako je to default ruta.

## Jednokratno na Jetsonu

```bash
sudo apt-get update
sudo apt-get install -y hostapd dnsmasq iw rfkill iptables
sudo systemctl unmask hostapd
sudo systemctl disable systemd-networkd-wait-online 2>/dev/null || true
```

Kopiraj folder `lab-network/` na Jetson (npr. `~/iot-lab/lab-network`).

## Jedina komanda (posle čišćenja)

Na ovom Jetsonu SSH ide preko USB (`l4tbr0` / `192.168.55.1`). W5500 ide u **ugrađeni eth0**. Wi-Fi AP je USB dongle na `wlan0`.

```bash
sudo IOTLAB_PSK=<WIFI_PASSWORD> bash /root/iot-lab/lab-network/ocisti_i_pokreni.sh
```

Isto: `sudo iot-lab` (wrapper u `/usr/local/bin`).

`pokreni_iot_mrezu.sh` i `postavi_ap.sh` samo pozivaju tu skriptu. Ne koristi `sh ...`.

Ne pokreći stare kopije iz `/home/jetson/` — skripta ih sklanja.

## Kamera

U web interfejsu kamere:

- Wi-Fi: SSID `IoT-LAB`, WPA2, lozinka `<WIFI_PASSWORD>`
- IPv4 **statički** `192.168.50.10`, maska `255.255.255.0`, gateway **`192.168.50.1`**
- ONVIF port **6688** (ako kamera drži drugi port, to je poseban problem — vidi UART `connect_to_device_failed`)

Ne diraj DHCP opseg laptopa (192.168.61.100–200) da bi kamera „upalila“.
Kamera mora statički `192.168.50.10` / gw `192.168.50.1`, plus `dhcp-host`
za MAC `<CAMERA_MAC>`. Ako uđe u `.61.x`, STM32 je ne vidi.

Posle toga na **Jetsonu** `ping 192.168.50.10` mora da prođe (AP vidi svoju stanicu). Sa **laptopa** isti ping mora da padne — komanda ide na `192.168.60.50`. Ako Jetson ne vidi kameru:

1. `sudo ./proveri_mrezu.sh` — da li je hostapd uopšte AP
2. `sudo hostapd_cli all_sta` — da li se kamera asociirala
3. Kamera nije na `IoT-LAB` nego na kućnom Wi-Fi / svom AP
4. Gateway na kameri je još uvek `192.168.1.1` ili `192.168.50.1` na pogrešnom SSID

## STM32

W5500 u `ethY` (`192.168.60.1`). Firmware: `FILTER_IP 192.168.60.50`, `CAMERA_TARGET_IP 192.168.50.10`. Sa Jetsona: `ping 192.168.60.50`.

## Česti padovi hostapd na Nano

| Log | Šta |
|---|---|
| `nl80211: Could not configure driver mode` | wlan0 nije AP chip; USB dongle |
| `bind: Address already in use` (dnsmasq) | systemd-resolved drži :53 — skripta gasi stub |
| Posle reboot-a nema AP | NetworkManager opet preuzeo wlan; ponovo `pokreni_iot_mrezu.sh` |
| Ping kamere FAIL, AP radi | kamera nije `.10` / nije na SSID / pogrešan gateway |
| SSH pukao čim kreneš skriptu | W5500 je na istom eth kao SSH; koristi `eth1` |
