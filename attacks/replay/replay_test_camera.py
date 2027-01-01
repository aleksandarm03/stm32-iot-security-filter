#!/usr/bin/env python3
"""T-D4: same ONVIF SOAP (same Nonce) twice to STM32 filter :6688.

    python attacks/replay/replay_test_camera.py

Laptop must be 192.168.61.2. Two `iot_control.py ptz` calls are NOT this
test — each builds a new Nonce and both may pass.
Replay window is 5 minutes (REPLAY_WINDOW_MS = 300000).
"""

from __future__ import annotations

import base64
import hashlib
import os
import time
from datetime import datetime, timezone

import requests

CAMERA_URL = "http://192.168.60.50:6688/onvif/PTZ"
USERNAME = os.environ["CAM_USER"]
PASSWORD = os.environ["CAM_PASSWORD"]
TIMEOUT = 10
GAP_SEC = 2.5
HEADERS = {
    "Content-Type": "application/soap+xml; charset=utf-8",
    "Connection": "close",
}

BODY_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
            xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl"
            xmlns:tt="http://www.onvif.org/ver10/schema">
  {ws_security_header}
  <s:Body>
    <tptz:ContinuousMove>
      <tptz:ProfileToken>PROFILE_000</tptz:ProfileToken>
      <tptz:Velocity>
        <tt:PanTilt x="0" y="0.1" space="http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace"/>
      </tptz:Velocity>
    </tptz:ContinuousMove>
  </s:Body>
</s:Envelope>"""


def build_ws_security_header(username: str, password: str) -> tuple[str, dict[str, str]]:
    nonce_bytes = os.urandom(16)
    nonce_b64 = base64.b64encode(nonce_bytes).decode()
    now = datetime.now(timezone.utc)
    created = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    digest_input = nonce_bytes + created.encode("utf-8") + password.encode("utf-8")
    password_digest_b64 = base64.b64encode(hashlib.sha1(digest_input).digest()).decode()

    header_xml = f"""<s:Header>
  <Security s:mustUnderstand="1" xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
    <UsernameToken>
      <Username>{username}</Username>
      <Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{password_digest_b64}</Password>
      <Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">{nonce_b64}</Nonce>
      <Created xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd">{created}</Created>
    </UsernameToken>
  </Security>
</s:Header>"""
    return header_xml, {"nonce": nonce_b64, "created": created}


def send_request(payload: str, label: str) -> requests.Response | None:
    print(f"\n--- {label} ---")
    try:
        response = requests.post(CAMERA_URL, headers=HEADERS, data=payload, timeout=TIMEOUT)
    except requests.exceptions.ConnectionError as exc:
        print(f"connection dropped ({exc})")
        print("UART unauthorized_ip → laptop is not 192.168.61.2")
        return None
    except requests.exceptions.Timeout:
        print(f"timeout {TIMEOUT}s")
        return None
    print(f"status {response.status_code}")
    print((response.text or "")[:800])
    return response


def main() -> int:
    ws_header, meta = build_ws_security_header(USERNAME, PASSWORD)
    payload = BODY_TEMPLATE.format(ws_security_header=ws_header)
    print("Same Nonce in both requests:")
    print(f"  Nonce:   {meta['nonce']}")
    print(f"  Created: {meta['created']}")

    first = send_request(payload, "REQUEST #1 (new Nonce, filter should forward)")
    time.sleep(GAP_SEC)
    second = send_request(payload, "REQUEST #2 (same SOAP, expect 401)")
    if first is None or second is None:
        return 1
    first_txt = first.text or ""
    second_txt = second.text or ""
    if "malformed request or missing WS-Security" in first_txt:
        print("\nFAIL T-D4: first request rejected as missing WS-Security.")
        print("UART no_wssecurity or incomplete_soap — SOAP did not arrive whole.")
        return 1
    if second.status_code != 401 or "already used" not in second_txt:
        print("\nFAIL T-D4: second response must be 401 with 'Nonce already used'")
        print("UART: reason=replay, fwd=false")
        return 1
    print("\nPASS T-D4")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
