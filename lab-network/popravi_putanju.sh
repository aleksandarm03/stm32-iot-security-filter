#!/bin/bash
# Hitni popravak: laptop 61.2 sme do STM-a, ne sme do .10/.102.
# Ne dira hostapd. Pokreni: sudo bash popravi_putanju.sh
set -u
if [ "$(id -u)" -ne 0 ]; then
    echo "sudo bash $0" >&2
    exit 1
fi

WLAN=wlan0
ETH=eth0

# 60.1 pripada SAMO eth0, nikad wlan0
ip addr del 192.168.60.1/24 dev "$WLAN" 2>/dev/null || true
ip addr add 192.168.50.1/24 dev "$WLAN" 2>/dev/null || true
ip addr add 192.168.61.1/24 dev "$WLAN" 2>/dev/null || true

if ! ip -4 addr show dev "$WLAN" | grep -q '192.168.61.1/24'; then
    echo "FAIL: nema 192.168.61.1 na $WLAN" >&2
    ip -4 addr show dev "$WLAN"
    exit 1
fi

# Laptop 61.x -> STM, pa drop ka uređajima (na vrhu lanca)
iptables -C IOTLAB_FWD -i "$WLAN" -o "$ETH" -s 192.168.61.0/24 -d 192.168.60.50 -j ACCEPT 2>/dev/null \
    || iptables -I IOTLAB_FWD 1 -i "$WLAN" -o "$ETH" -s 192.168.61.0/24 -d 192.168.60.50 -j ACCEPT
iptables -C IOTLAB_FWD -i "$WLAN" -s 192.168.61.0/24 -d 192.168.50.0/24 -j DROP 2>/dev/null \
    || iptables -I IOTLAB_FWD 2 -i "$WLAN" -s 192.168.61.0/24 -d 192.168.50.0/24 -j DROP

echo "wlan0:"
ip -4 addr show dev "$WLAN"
echo
echo "IOTLAB_FWD:"
iptables -L IOTLAB_FWD -n -v
echo
echo "Sada sa laptopa: ping 192.168.61.1 i 192.168.60.50"
echo "python control\\iot_control.py status"
