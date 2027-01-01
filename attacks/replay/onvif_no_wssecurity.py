#!/usr/bin/env python3
"""T-D5: ONVIF SOAP without WS-Security Nonce/Created — filter must return 401.

    python attacks/replay/onvif_no_wssecurity.py

Laptop must be 192.168.61.2. UART: reason=no_wssecurity.
"""

from __future__ import annotations

import requests

URL = "http://192.168.60.50:6688/onvif/PTZ"
HEADERS = {
    "Content-Type": "application/soap+xml; charset=utf-8",
    "Connection": "close",
}
BODY = (
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">'
    "<s:Body>"
    '<tptz:ContinuousMove xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl"/>'
    "</s:Body>"
    "</s:Envelope>"
)


def main() -> int:
    try:
        response = requests.post(URL, headers=HEADERS, data=BODY, timeout=8)
    except requests.exceptions.ConnectionError as exc:
        print(f"connection dropped ({exc})")
        print("UART unauthorized_ip → laptop is not 192.168.61.2")
        return 1
    except requests.exceptions.Timeout:
        print("timeout")
        return 1
    print(f"POST {URL} -> {response.status_code}")
    text = response.text or ""
    print(text[:500])
    if response.status_code != 401:
        print("FAIL T-D5: expected 401")
        return 1
    if "malformed request or missing WS-Security" not in text:
        print("FAIL T-D5: expected STM32 WS-Security fault text")
        return 1
    print("PASS T-D5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
