#!/usr/bin/env python3
"""Legitimno upravljanje bravom i kamerom ISKLJUČIVO preko STM32 filtera."""

from __future__ import annotations

import os

import argparse
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

FILTER_HOST = "192.168.60.50"
LOCK_TOKEN = os.environ["LOCK_TOKEN"]
CAMERA_PORT = 6688
CAMERA_USER = os.environ["CAM_USER"]
CAMERA_PASSWORD = os.environ["CAM_PASSWORD"]

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "camera-onvif" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


def lock_request(method: str, path: str, authed: bool = False) -> None:
    headers = {"Connection": "close"}
    if authed:
        headers["X-API-Token"] = LOCK_TOKEN
        headers["X-Nonce"] = secrets.token_hex(16)
        headers["X-Created"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    url = f"http://{FILTER_HOST}{path}"
    response = requests.request(method, url, headers=headers, timeout=8)
    print(f"{method} {url} -> {response.status_code}")
    print(response.text)


def camera_ptz(pan: float = 0.5, tilt: float = 0.0) -> None:
    from ws_security import get_ws_security_header

    url = f"http://{FILTER_HOST}:{CAMERA_PORT}/onvif/PTZ"
    ws_header = get_ws_security_header(CAMERA_USER, CAMERA_PASSWORD)
    payload = f"""<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
            xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl"
            xmlns:tt="http://www.onvif.org/ver10/schema">
{ws_header}
  <s:Body>
    <tptz:ContinuousMove>
      <tptz:ProfileToken>PROFILE_000</tptz:ProfileToken>
      <tptz:Velocity>
        <tt:PanTilt x="{pan}" y="{tilt}" space="http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace"/>
      </tptz:Velocity>
    </tptz:ContinuousMove>
  </s:Body>
</s:Envelope>"""
    headers = {
        "Content-Type": "application/soap+xml; charset=utf-8",
        "Connection": "close",
    }
    response = requests.post(url, headers=headers, data=payload, timeout=8)
    print(f"POST {url} -> {response.status_code}")
    print(response.text)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Komande idu na 192.168.60.50 (STM32), ne na uređaje."
    )
    parser.add_argument(
        "command",
        choices=("status", "lock", "unlock", "ptz"),
        help="status/lock/unlock = brava; ptz = kamera",
    )
    args = parser.parse_args()

    if args.command == "status":
        lock_request("GET", "/status")
    elif args.command == "lock":
        lock_request("POST", "/lock", authed=True)
    elif args.command == "unlock":
        lock_request("POST", "/unlock", authed=True)
    elif args.command == "ptz":
        camera_ptz()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
