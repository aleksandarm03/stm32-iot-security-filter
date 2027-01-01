# STM32 IoT security filter

A small TCP reverse proxy on an STM32 that sits in front of two IoT devices (an
ONVIF IP camera and an ESP8266 smart lock) and blocks unauthorized and replayed
commands. Practical part of my BSc thesis in Software Engineering, University of
Kragujevac.

**Hardware:** NUCLEO-F401RE, W5500 Ethernet, ESP8266 NodeMCU, Jetson Nano (router
and Wi-Fi access point), ONVIF IP camera.

```mermaid
flowchart LR
    L[Laptop<br/>192.168.61.2] -->|commands| J[Jetson Nano<br/>router and AP]
    J <--> F[STM32 + W5500<br/>192.168.60.50]
    J -->|only traffic from the filter| C[IP camera<br/>192.168.50.10]
    J -->|only traffic from the filter| S[Smart lock<br/>192.168.50.102]
```

The devices accept connections only from the filter, so the filter cannot be
skipped. It is an application-layer proxy, not an inline packet filter.

## What it checks

| Check | Camera (port 6688, SOAP) | Lock (port 80, HTTP) |
|---|---|---|
| Source address allowlist | yes | yes |
| Complete, unambiguous request, nothing pipelined | yes | yes |
| Replay | WS-Security nonce seen before | `X-Nonce` seen before |
| Freshness | `Created` at most 5 min older than the newest accepted | no |
| Idle client dropped after 2 s | yes | yes |

Protection can be switched off (blue button or dashboard) to compare behaviour.

> **Status:** the strict parser described below has not yet been verified on the board.

## A bypass I found in my own filter

The first version looked for the text `Nonce` in the SOAP body. A captured
request with an added XML comment made the filter read a different nonce than the
camera's XML parser, so the replay passed. Related problems: a re-encoded base64
nonce looked new, and the lock path check could be avoided with URL encoding.

The parser in [`request_check.c`](stm-network-filter/Core/Src/request_check.c) is
now strict: it rejects anything the filter and the device might read differently,
fingerprints the decoded nonce, and requires a nonce on every path except `/` and
`/status`. Each case has a test in [`tests/`](tests/test_filter.c).

## Limitations

- The source allowlist uses IP addresses, which can be spoofed.
- The lock nonce is not signed. Anyone who captures the static token can send a
  new request with a new nonce. Fixing this needs an HMAC over the request.
- The filter does not verify the ONVIF password digest; the camera does.
- The STM32 has no clock. The nonce cache holds 64 entries and is cleared on
  reboot or when protection is toggled.
- No TLS: traffic can be read on the path.
- One client at a time per device.

## Latency

Measured on the **first version** of the firmware with `GET /status` (40 requests
per mode); the current parser has not been measured yet.

| | Protection off | Protection on |
|---|---|---|
| Successful requests | 40 / 40 | 37 / 40 |
| Median | 56.3 ms | 58.3 ms |
| Mean | 53.3 ms | 88.5 ms |
| 95th percentile | 59.4 ms | 183.5 ms |

The typical cost is about 2 ms. The higher mean comes from a few large spikes,
and three requests timed out; I have not yet found the cause. `GET /status` does
not use the nonce cache, so replay checking is not part of this measurement.

## Build and run

1. **Firmware:** open `stm-network-filter` in STM32CubeIDE, build and flash.
2. **Lock:** copy `smart-lock-esp8266/smart_lock/config.example.h` to `config.h`,
   set the Wi-Fi password and token, flash with Arduino IDE.
3. **Network:** see [lab-network/JETSON-PODESAVANJE.md](lab-network/JETSON-PODESAVANJE.md).
4. **Clients:** `pip install -r requirements.txt`, set `LOCK_TOKEN`, `CAM_USER`
   and `CAM_PASSWORD`, then `python control/iot_control.py status`.
5. **Tests on a PC:** `make -C tests` (needs GCC or Clang; also runs in CI).

Detailed guides are in Serbian: [UPUTSTVO-TESTIRANJE.md](UPUTSTVO-TESTIRANJE.md).

## Responsible use

The scripts in `attacks/` exist to evaluate this filter in an isolated lab. Run
them only against devices you own or are allowed to test.

## License

MIT, see [LICENSE](LICENSE). Third-party drivers keep their own licenses.
