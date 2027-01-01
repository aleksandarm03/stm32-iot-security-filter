#!/usr/bin/env python3
"""T-D2 / T-D3: provera STM32 filtera (192.168.60.50), ne ESP8266.

Pokreni sa laptopa 192.168.61.2 (gw 192.168.61.1) dok radi dashboard:

    python attacks/replay/replay_test_lock.py

Replay nije vise "isti unlock unutar 15 s". Otisak je X-Nonce:
  - dva unlock-a sa RAZLICITIM nonce-om smeju oba 200
  - isti X-Nonce drugi put -> 403 replay_detected_by_stm32
  - lock/unlock bez X-Nonce -> 403 rejected_by_stm32
GET /status nema nonce i nije u replay kesu.
"""

from __future__ import annotations

import os

import secrets
import time
from datetime import datetime, timezone

import requests

FILTER_HOST = "192.168.60.50"
TOKEN = os.environ["LOCK_TOKEN"]
TIMEOUT = 8
# W5500 ima jedan listen socket; zatvori vezu pa sacekaj da se vrati LISTEN.
GAP_SEC = 2.5


def _created() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def request(method: str, path: str, *, token: bool = False,
            nonce: str | None = None, send_nonce: bool = False) -> requests.Response | None:
    headers = {"Connection": "close"}
    if token:
        headers["X-API-Token"] = TOKEN
    if send_nonce:
        headers["X-Nonce"] = nonce if nonce is not None else secrets.token_hex(16)
        headers["X-Created"] = _created()
    url = f"http://{FILTER_HOST}{path}"
    try:
        response = requests.request(method, url, headers=headers, timeout=TIMEOUT)
    except requests.exceptions.ConnectTimeout:
        print(f"  {method} {url} -> connect timeout (filter jos nije LISTEN)")
        print("  Sacekaj 3 s izmedju zahteva.")
        return None
    except requests.exceptions.ConnectionError as exc:
        print(f"  {method} {url} -> veza prekinuta ({exc})")
        print("  Ako UART ima unauthorized_ip, laptop nije 192.168.61.2")
        return None
    except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError) as exc:
        print(f"  {method} {url} -> isecen HTTP ({exc})")
        return None
    except requests.exceptions.Timeout:
        print(f"  {method} {url} -> timeout {TIMEOUT}s")
        return None
    used = headers.get("X-Nonce", "-")
    print(f"  {method} {url} -> {response.status_code}  nonce={used}")
    text = (response.text or "").strip()
    if text:
        print(f"  {text[:300]}")
    return response


def main() -> int:
    print("=== T-D3  dva GET /status (nije replay, oba 200) ===")
    first = request("GET", "/status")
    time.sleep(GAP_SEC)
    second = request("GET", "/status")
    if first is None or second is None:
        return 1
    if first.status_code != 200 or second.status_code != 200:
        print("FAIL T-D3: oba statusa moraju biti 200")
        return 1
    print("PASS T-D3")

    print("\n=== T-D2a  POST /unlock bez X-Nonce -> 403 rejected ===")
    missing = request("POST", "/unlock", token=True, send_nonce=False)
    if missing is None:
        return 1
    if missing.status_code != 403 or "rejected_by_stm32" not in (missing.text or ""):
        print("FAIL T-D2a: bez nonce mora 403 rejected_by_stm32")
        return 1
    print("PASS T-D2a")
    time.sleep(GAP_SEC)

    print("\n=== T-D2  isti X-Nonce dvaput (drugi = 403 replay) ===")
    nonce = secrets.token_hex(16)
    original = request("POST", "/unlock", token=True, send_nonce=True, nonce=nonce)
    time.sleep(GAP_SEC)
    replay = request("POST", "/unlock", token=True, send_nonce=True, nonce=nonce)
    if original is None or replay is None:
        return 1
    if original.status_code != 200:
        print("FAIL T-D2: prvi unlock sa novim nonce mora 200")
        return 1
    if replay.status_code != 403 or "replay_detected_by_stm32" not in (replay.text or ""):
        print("FAIL T-D2: isti nonce drugi put mora 403 replay_detected_by_stm32")
        print("  UART: reason=replay, fwd=false")
        return 1
    print("PASS T-D2")
    time.sleep(GAP_SEC)

    print("\n=== T-D2b  novi nonce odmah sme 200 (nema 15 s lockout) ===")
    fresh = request("POST", "/unlock", token=True, send_nonce=True)
    if fresh is None:
        return 1
    if fresh.status_code != 200:
        print("FAIL T-D2b: drugi unlock sa NOVIM nonce mora 200 odmah")
        return 1
    print("PASS T-D2b")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
