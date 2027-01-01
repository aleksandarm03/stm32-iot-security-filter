# Analiza IP kamere (ONVIF)

Alati za ONVIF/SOAP kontrolu kamere u `IoT-LAB` mreži. U odbrambenom režimu klijent **ne zove kameru direktno** (`192.168.50.10`), nego STM32 filter (`192.168.60.50:6688`).

## Struktura foldera

### 1. `postman/`
* **`onvif-ws-security.postman_collection.json`**: PTZ, imaging, reboot. Pre-request skripta generiše WS-Security (Nonce, Created, PasswordDigest). URL-ovi idu na `http://192.168.60.50:6688`. Za oflajn lab koristi Bruno ili Thunder Client.

### 2. `scripts/`
* **`ws_security.py`**: SHA-1 PasswordDigest + Nonce + timestamp.
* **`request1_ptz.py`**, **`request2_reboot.py`**, **`request3_imaging.py`**: SOAP klijenti. `CAMERA_IP` je filter.

Isti tok je i u `control/iot_control.py ptz`.

## Kako koristiti

1. Laptop mora biti `192.168.61.2` (STM32 whitelist).
2. Bruno/Postman: importuj JSON, URL ostaje `http://192.168.60.50:6688/onvif/PTZ`.
3. Python:

```bash
python request1_ptz.py
```

Direktna adresa kamere (`192.168.50.10`) se sa laptopa **ne pinga** dok je STM uključen. Isolate + iptables DROP to blokiraju.

## Bezbednosna napomena
Kamera u labu koristi fabrički nalog (`admin/admin`). Skripte pokazuju da WS-Security ne pomaže ako se podrazumevani kredencijali ne promene.
