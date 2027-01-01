#!/bin/bash
# Dijagnostika IoT-LAB mreže na Jetsonu. Pokreni posle pokreni_iot_mrezu.sh:
#   sudo bash ./proveri_mrezu.sh
#
# Jetson (AP) SME da pinga kameru/bravu — to je infrastruktura.
# Laptop posle paljenja STM32 NE SME da pinga .10/.102.

set -u

CAM_IP="192.168.50.10"
LOCK_IP="192.168.50.102"
FILTER_IP="192.168.60.50"
AP_IP="192.168.50.1"
GW60="192.168.60.1"

ok() { echo "  [OK]  $*"; }
bad() { echo "  [FAIL] $*"; }
info() { echo "  --   $*"; }

echo "=== interfejsi ==="
ip -br addr
echo

echo "=== da li je AP živ ==="
if systemctl is-active --quiet hostapd; then
    ok "hostapd aktivan"
else
    bad "hostapd nije aktivan"
    journalctl -u hostapd -n 20 --no-pager
fi
if systemctl is-active --quiet dnsmasq; then
    ok "dnsmasq aktivan"
else
    bad "dnsmasq nije aktivan"
fi

WLAN_IF="$(iw dev 2>/dev/null | awk '/Interface/{print $2; exit}')"
if [ -z "$WLAN_IF" ]; then
    WLAN_IF="wlan0"
fi
info "wlan kandidat: $WLAN_IF"
iw dev "$WLAN_IF" info 2>/dev/null || bad "iw dev $WLAN_IF info"

if grep -q '^ap_isolate=1' /etc/hostapd/hostapd.conf 2>/dev/null; then
    ok "hostapd ap_isolate=1 (Wi-Fi klijenti ne pričaju međusobno)"
else
    bad "nema ap_isolate=1 u /etc/hostapd/hostapd.conf"
fi

echo
echo "=== IP forward / NAT / lockdown ==="
FWD="$(sysctl -n net.ipv4.ip_forward 2>/dev/null || echo 0)"
if [ "$FWD" = "1" ]; then
    ok "ip_forward=1"
else
    bad "ip_forward=$FWD (STM32 ne može do kamere/brave)"
fi

if iptables -L IOTLAB_FWD -n -v >/tmp/iotlab-fwd.txt 2>/dev/null; then
    ok "lanac IOTLAB_FWD postoji"
    cat /tmp/iotlab-fwd.txt
    if grep -q "$CAM_IP" /tmp/iotlab-fwd.txt && grep -q "$LOCK_IP" /tmp/iotlab-fwd.txt; then
        ok "FORWARD ima pravila za kameru i bravu"
    else
        bad "IOTLAB_FWD nema eksplicitna pravila za $CAM_IP / $LOCK_IP — ponovo pokreni setup skriptu"
    fi
else
    bad "nema IOTLAB_FWD lanca"
fi
iptables -t nat -L IOTLAB_NAT -n -v 2>/dev/null || bad "nema IOTLAB_NAT lanca"

echo
echo "=== ping SA JETSONA (infrastruktura, nije putanja sa laptopa) ==="
ping_one() {
    local ip="$1"
    local name="$2"
    if ping -c 2 -W 2 "$ip" >/dev/null 2>&1; then
        ok "Jetson vidi $name $ip"
    else
        bad "Jetson ne vidi $name $ip"
    fi
}

ping_one "$CAM_IP" "kameru"
ping_one "$LOCK_IP" "bravu"
ping_one "$FILTER_IP" "STM32"

echo
echo "=== DHCP lease (ako je kamera uzela pogrešnu adresu) ==="
for f in /var/lib/misc/dnsmasq.leases /var/lib/dnsmasq/dnsmasq.leases; do
    if [ -f "$f" ]; then
        info "$f"
        cat "$f"
    fi
done
echo
echo "=== Wi-Fi stanice (MAC na AP) ==="
if command -v hostapd_cli >/dev/null 2>&1; then
    hostapd_cli all_sta 2>/dev/null || info "hostapd_cli nije dostupan"
else
    info "hostapd_cli nije instaliran"
fi
iw dev "$WLAN_IF" station dump 2>/dev/null | awk '/Station/{print}'

echo
echo "=== ping-sweep 192.168.50.0/24 i 192.168.61.0/24 (ko odgovara) ==="
for net in 192.168.50 192.168.61; do
    for i in $(seq 2 254); do
        ping -c 1 -W 1 -I "$WLAN_IF" "${net}.$i" >/dev/null 2>&1 &
    done
done
wait
echo "--- 192.168.50 (uređaji; kamera mora 192.168.50.10) ---"
ip neigh show | awk '/192\.168\.50\./ && /lladdr/ {print}'
echo "--- 192.168.61 (samo laptop; kamera ovde = POGREŠAN DHCP) ---"
ip neigh show | awk '/192\.168\.61\./ && /lladdr/ {print}'
CAM_MAC="${CAM_MAC:-02:00:00:00:00:10}"
LOCK_MAC="${LOCK_MAC:-02:00:00:00:00:20}"
echo
echo "Tražim poznate MAC:"
ip neigh show | grep -i "$CAM_MAC" && ok "kamera MAC $CAM_MAC je u ARP" || bad "nema kamere $CAM_MAC u ARP"
ip neigh show | grep -i "$LOCK_MAC" && ok "brava MAC $LOCK_MAC je u ARP" || info "nema brave $LOCK_MAC u ARP (možda ugašena)"

echo
echo "Ako kamera FAIL: nije na SSID IoT-LAB, ili IP nije $CAM_IP, ili gateway na kameri nije $AP_IP."
echo "Ako STM32 FAIL: W5500 nije na Ethernetu $GW60/24, ili FILTER_IP nije $FILTER_IP."
echo "Ako brava FAIL: ESP nije flešovan / nije na IoT-LAB / nije $LOCK_IP."
echo "Ako se kamera vidi na 192.168.61.x: to je DHCP za laptop. Vrati je na statički $CAM_IP / gw $AP_IP."

echo
echo "=== WAN izolacija (očekivano FAIL) ==="
if ping -c 1 -W 2 -I "$WLAN_IF" 8.8.8.8 >/dev/null 2>&1; then
    bad "wlan ima izlaz na 8.8.8.8 — laboratorija NIJE izolovana"
else
    ok "nema izlaza sa AP interfejsa ka 8.8.8.8"
fi

echo
echo "=== ŠTA SLEDI NA LAPTOPU ==="
echo "  ping 192.168.50.1     MORA da prođe"
echo "  ping 192.168.60.50    MORA da prođe (STM upaljen)"
echo "  ping 192.168.50.10    MORA da padne"
echo "  ping 192.168.50.102   MORA da padne"
echo "  py.exe control\\iot_control.py status"
