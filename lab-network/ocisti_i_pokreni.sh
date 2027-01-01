#!/bin/bash
# JEDINA skripta za IoT-LAB na Jetsonu.
# Čisti klonove hostapd/dnsmasq/skripti i diže AP + putanju ka STM32.
#
#   sudo bash /root/iot-lab/lab-network/ocisti_i_pokreni.sh
#
# NE: sh ocisti_i_pokreni.sh
# NE dira l4tbr0 / rndis0 / usb0 / 192.168.55.x (USB SSH).

if [ -z "${BASH_VERSION:-}" ]; then
    exec /bin/bash "$0" "$@"
fi
if grep -q $'\r' "$0" 2>/dev/null; then
    sed -i 's/\r$//' "$0"
    exec /bin/bash "$0" "$@"
fi

set -u

if [ "$(id -u)" -ne 0 ]; then
    echo "Pokreni: sudo bash $0" >&2
    exit 1
fi

SSID="IoT-LAB"
PASSPHRASE="${IOTLAB_PSK:?set IOTLAB_PSK}"
WLAN_CIDR="192.168.50.1/24"
CLIENT_CIDR="192.168.61.1/24"
CLIENT_NET="192.168.61.0/24"
ETH_CIDR="192.168.60.1/24"
CAM_IP="192.168.50.10"
CAM_MAC="${CAM_MAC:-02:00:00:00:00:10}"
LOCK_IP="192.168.50.102"
LOCK_MAC="${LOCK_MAC:-02:00:00:00:00:20}"
FILTER_IP="192.168.60.50"
IOT_NET="192.168.50.0/24"
CANON="/root/iot-lab/lab-network"
SMECE="/root/iotlab-smece-$(date +%Y%m%d-%H%M%S)"

run_to() {
    local sec="$1"
    shift
    echo ">>> [timeout ${sec}s] $*"
    timeout "$sec" "$@" || echo "    (preskočeno ili timeout posle ${sec}s)"
}

iface_exists() { ip link show "$1" >/dev/null 2>&1; }

wait_iface() {
    local ifc="$1"
    local n=0
    while [ "$n" -lt 40 ]; do
        if iface_exists "$ifc"; then
            return 0
        fi
        sleep 1
        n=$((n + 1))
    done
    return 1
}

# --- 1) sačekaj USB Wi-Fi (wlan0 na ovom Jetsonu je dongle, ne ugrađeni čip)
echo "=== IoT-LAB: čistim i dižem mrežu ==="
echo "[1/8] čekam wlan0 (USB dongle kasni na bootu)"
if ! wait_iface wlan0; then
    echo "Nema wlan0 posle 40s. Ubaci USB Wi-Fi i ponovi." >&2
    ip -br link
    exit 1
fi
WLAN_IF="wlan0"
if [ -n "${IOTLAB_WLAN_IF:-}" ] && iface_exists "$IOTLAB_WLAN_IF"; then
    WLAN_IF="$IOTLAB_WLAN_IF"
fi

# SSH je na l4tbr0 (192.168.55.1). eth0 je slobodan za W5500.
ETH_IF="${IOTLAB_ETH_IF:-eth0}"
if ! iface_exists "$ETH_IF"; then
    echo "Nema $ETH_IF — AP ide, STM segment se preskače. Ubaci W5500 u Ethernet."
    ETH_IF=""
fi

echo "  Wi-Fi AP : $WLAN_IF  $WLAN_CIDR  (uređaji) + $CLIENT_CIDR (laptop)"
if [ -n "$ETH_IF" ]; then
    echo "  STM32    : $ETH_IF  $ETH_CIDR"
else
    echo "  STM32    : (nema Ethernet)"
fi

# --- 2) smeće u jedan folder, ostaje samo $CANON
echo "[2/8] sklanjam klonove (ako ih ima)"

move_if_exists() {
    local p="$1"
    if [ -e "$p" ]; then
        mkdir -p "$SMECE$(dirname "$p")"
        mv "$p" "$SMECE$p"
        echo "    sklonjeno $p"
    fi
}

# lab primerci van kanona
move_if_exists /home/jetson/99-iotlab-sysctl.conf
move_if_exists /home/jetson/dnsmasq.conf
move_if_exists /home/jetson/hostapd.conf
move_if_exists /home/jetson/iot-lab.conf
move_if_exists /home/jetson/pokreni_iot_mrezu.sh
move_if_exists /home/jetson/proveri_iot_mrezu.sh
move_if_exists /home/jetson/proveri_iot_mrezu.sh.save
move_if_exists /home/jetson/proveri_mrezu.sh
move_if_exists "/home/jetson/udo systemctl status dnsmasq"
move_if_exists /home/jetson/lab-network
move_if_exists /home/jetson/iot-lab

# stari backupi
if ls -d /root/iotlab-backup-* >/dev/null 2>&1; then
    mkdir -p "$SMECE/stari-backup"
    mv /root/iotlab-backup-* "$SMECE/stari-backup/" 2>/dev/null || true
    echo "    sklonjeni /root/iotlab-backup-*"
fi

# sistemski ostaci koji prave dupli DHCP/DNS
move_if_exists /etc/hostapd/hostapd.conf.save
move_if_exists /etc/dnsmasq.d/iot-lab.conf
move_if_exists /etc/dnsmasq.d/iot-lab.conf.save
move_if_exists /etc/dnsmasq.conf.orig

# stari ručni start sa PATH-a
if [ -e /usr/local/bin/pokreni_iot_mrezu.sh ]; then
    move_if_exists /usr/local/bin/pokreni_iot_mrezu.sh
fi

# --- 3) kanonski folder = ovaj direktorijum (ili kopija u /root/iot-lab)
echo "[3/8] kanonski fajlovi u $CANON"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$CANON"
if [ "$HERE" != "$CANON" ]; then
    cp -a "$HERE/." "$CANON/"
    echo "    kopirano $HERE -> $CANON"
fi
find "$CANON" -name '*.sh' -exec sed -i 's/\r$//' {} \;
chmod +x "$CANON"/*.sh 2>/dev/null || true

# jedan wrapper u PATH
cat >/usr/local/bin/iot-lab <<EOF
#!/bin/bash
exec /bin/bash $CANON/ocisti_i_pokreni.sh "\$@"
EOF
chmod +x /usr/local/bin/iot-lab

# --- 4) jedan hostapd, jedan dnsmasq (bez conf-dir)
echo "[4/8] pišem /etc/hostapd i /etc/dnsmasq.conf"
mkdir -p /etc/hostapd /etc/default /var/run/hostapd
cat >/etc/hostapd/hostapd.conf <<EOF
interface=$WLAN_IF
driver=nl80211
country_code=RS
ssid=$SSID
hw_mode=g
channel=6
ieee80211n=0
wmm_enabled=0
auth_algs=1
ignore_broadcast_ssid=0
wpa=2
wpa_passphrase=$PASSPHRASE
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
ap_isolate=1
ctrl_interface=/var/run/hostapd
ctrl_interface_group=0
EOF
echo 'DAEMON_CONF="/etc/hostapd/hostapd.conf"' >/etc/default/hostapd

# Ubuntu 18.04: CONFIG_DIR + conf-dir = dupli dhcp-host
if [ -f /etc/default/dnsmasq ]; then
    sed -i 's/^CONFIG_DIR=/#CONFIG_DIR=/' /etc/default/dnsmasq
fi

cat >/etc/dnsmasq.conf <<EOF
# IoT-LAB: sve DHCP opcije ovde. Nema conf-dir.
port=0
interface=$WLAN_IF
bind-interfaces
except-interface=lo
no-resolv
no-hosts
dhcp-authoritative
# Laptop: 192.168.61.0/24 (izolovan od uređaja).
dhcp-range=set:laptop,192.168.61.100,192.168.61.200,255.255.255.0,24h
dhcp-option=tag:laptop,3,192.168.61.1
dhcp-option=tag:laptop,6,192.168.61.1
# Kamera/brava: samo rezervacije na 192.168.50.0/24.
dhcp-range=set:uredjaj,192.168.50.0,static,255.255.255.0,24h
dhcp-option=tag:uredjaj,3,192.168.50.1
dhcp-option=tag:uredjaj,6,192.168.50.1
dhcp-host=$CAM_MAC,set:uredjaj,$CAM_IP,kamera,24h
dhcp-host=$LOCK_MAC,set:uredjaj,$LOCK_IP,brava,24h
EOF

if ! dnsmasq --test; then
    echo "dnsmasq --test FAIL" >&2
    exit 1
fi

# --- 5) NetworkManager ne dira AP ni eth ka W5500
echo "[5/8] NetworkManager + resolved"
mkdir -p /etc/NetworkManager/conf.d
NM_UNMANAGED="interface-name:wlan0;interface-name:wlan1;interface-name:eth0;interface-name:eth1"
printf '%s\n' "[keyfile]" "unmanaged-devices=$NM_UNMANAGED" \
    >/etc/NetworkManager/conf.d/99-iotlab-unmanaged.conf
run_to 8 nmcli connection reload
run_to 8 nmcli dev set "$WLAN_IF" managed no
run_to 8 nmcli dev disconnect "$WLAN_IF" 2>/dev/null || true
if [ -n "$ETH_IF" ]; then
    run_to 8 nmcli dev set "$ETH_IF" managed no
fi
# stari NM profil koji se bije sa hostapd
nmcli connection delete "IOT Network" 2>/dev/null || true

if timeout 5 systemctl is-active --quiet systemd-resolved 2>/dev/null; then
    mkdir -p /etc/systemd/resolved.conf.d
    printf '[Resolve]\nDNSStubListener=no\n' >/etc/systemd/resolved.conf.d/iotlab.conf
    run_to 15 systemctl restart systemd-resolved
fi

run_to 5 rfkill unblock wifi
run_to 5 rfkill unblock wlan
run_to 10 systemctl stop wpa_supplicant
run_to 8 systemctl stop "wpa_supplicant@${WLAN_IF}"
killall -q wpa_supplicant 2>/dev/null || true

# --- 6) adrese
echo "[6/8] adrese i sysctl"
mkdir -p /etc/sysctl.d
cat >/etc/sysctl.d/99-iotlab.conf <<'EOF'
net.ipv4.ip_forward=1
net.ipv4.conf.all.forwarding=1
net.ipv4.conf.default.forwarding=1
net.ipv6.conf.all.forwarding=0
EOF
sysctl -p /etc/sysctl.d/99-iotlab.conf >/dev/null 2>&1 || true
sysctl -w net.ipv4.ip_forward=1 >/dev/null
sysctl -w "net.ipv4.conf.${WLAN_IF}.forwarding=1" >/dev/null 2>&1 || true
sysctl -w "net.ipv4.conf.${WLAN_IF}.rp_filter=0" >/dev/null 2>&1 || true

ip link set "$WLAN_IF" down || true
ip addr flush dev "$WLAN_IF" || true
ip addr add "$WLAN_CIDR" dev "$WLAN_IF"
ip addr add "$CLIENT_CIDR" dev "$WLAN_IF"
ip addr del 192.168.60.1/24 dev "$WLAN_IF" 2>/dev/null || true
ip link set "$WLAN_IF" up
sleep 1
iw dev "$WLAN_IF" set ap_isolate on 2>/dev/null || true
if ! ip -4 addr show dev "$WLAN_IF" | grep -q '192.168.61.1/24'; then
    echo "FAIL: $WLAN_IF nema 192.168.61.1 — stara skripta ili add nije prošao." >&2
    ip -4 addr show dev "$WLAN_IF"
    exit 1
fi
echo "    $WLAN_IF: 192.168.50.1 i 192.168.61.1 OK"

if [ -n "$ETH_IF" ]; then
    sysctl -w "net.ipv4.conf.${ETH_IF}.forwarding=1" >/dev/null 2>&1 || true
    sysctl -w "net.ipv4.conf.${ETH_IF}.rp_filter=0" >/dev/null 2>&1 || true
    ip link set "$ETH_IF" down || true
    ip addr flush dev "$ETH_IF" || true
    ip addr add "$ETH_CIDR" dev "$ETH_IF"
    ip link set "$ETH_IF" up
fi

# --- 7) iptables: IOTLAB_FWD PRVI (Docker ima FORWARD DROP)
echo "[7/8] iptables IOTLAB_* ispred Dockera"
iptables -D FORWARD -j IOTLAB_FWD 2>/dev/null || true
iptables -F IOTLAB_FWD 2>/dev/null || true
iptables -X IOTLAB_FWD 2>/dev/null || true
iptables -t nat -D POSTROUTING -j IOTLAB_NAT 2>/dev/null || true
iptables -t nat -F IOTLAB_NAT 2>/dev/null || true
iptables -t nat -X IOTLAB_NAT 2>/dev/null || true
iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE 2>/dev/null || true
iptables -t nat -D POSTROUTING -o eth1 -j MASQUERADE 2>/dev/null || true

iptables -N IOTLAB_FWD
iptables -I FORWARD 1 -j IOTLAB_FWD
if [ -n "$ETH_IF" ]; then
    iptables -A IOTLAB_FWD -i "$ETH_IF" -o "$WLAN_IF" -s "$FILTER_IP" -d "$CAM_IP" -j ACCEPT
    iptables -A IOTLAB_FWD -i "$ETH_IF" -o "$WLAN_IF" -s "$FILTER_IP" -d "$LOCK_IP" -j ACCEPT
    iptables -A IOTLAB_FWD -i "$WLAN_IF" -o "$ETH_IF" -s "$CLIENT_NET" -d "$FILTER_IP" -j ACCEPT
fi
iptables -A IOTLAB_FWD -m state --state ESTABLISHED,RELATED -j ACCEPT
# Laptop (61.x) ne sme do uređaja na 50.x — ni ping, ni HTTP.
iptables -A IOTLAB_FWD -i "$WLAN_IF" -s "$CLIENT_NET" -d "$IOT_NET" -j DROP
iptables -A IOTLAB_FWD -i "$WLAN_IF" -d "$CAM_IP" -j DROP
iptables -A IOTLAB_FWD -i "$WLAN_IF" -d "$LOCK_IP" -j DROP
iptables -A IOTLAB_FWD -i "$WLAN_IF" -j DROP
if [ -n "$ETH_IF" ]; then
    iptables -A IOTLAB_FWD -i "$ETH_IF" -j DROP
    iptables -t nat -N IOTLAB_NAT
    iptables -t nat -I POSTROUTING 1 -j IOTLAB_NAT
    iptables -t nat -A IOTLAB_NAT -o "$WLAN_IF" -s "$FILTER_IP" -d "$CAM_IP" -j MASQUERADE
    iptables -t nat -A IOTLAB_NAT -o "$WLAN_IF" -s "$FILTER_IP" -d "$LOCK_IP" -j MASQUERADE
fi

# --- 8) servisi: hostapd/dnsmasq NE na bootu sami (gube trku sa USB wlan)
echo "[8/8] hostapd + dnsmasq + iot-lab.service"
systemctl unmask hostapd 2>/dev/null || true
systemctl disable hostapd dnsmasq 2>/dev/null || true
run_to 15 systemctl stop hostapd
run_to 15 systemctl stop dnsmasq
killall -q hostapd dnsmasq 2>/dev/null || true

if ! timeout 20 systemctl start dnsmasq; then
    echo "dnsmasq nije krenuo. Log:" >&2
    journalctl -u dnsmasq -n 20 --no-pager >&2
    dnsmasq --test 2>&1 || true
else
    echo "dnsmasq: active"
fi
if ! timeout 25 systemctl start hostapd; then
    echo "hostapd FAIL:" >&2
    journalctl -u hostapd -n 40 --no-pager >&2
    exit 1
fi
echo "hostapd: active"

cat >/etc/systemd/system/iot-lab.service <<EOF
[Unit]
Description=IoT-LAB AP i putanja ka STM32
After=network.target
Wants=network.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/bash $CANON/ocisti_i_pokreni.sh
TimeoutStartSec=120

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable iot-lab.service >/dev/null

echo
echo "=== gotovo ==="
systemctl is-active hostapd | awk '{print "hostapd : "$0}'
systemctl is-active dnsmasq | awk '{print "dnsmasq : "$0}'
ip -4 addr show dev "$WLAN_IF"
if [ -n "$ETH_IF" ]; then
    ip -4 addr show dev "$ETH_IF"
fi
iw dev "$WLAN_IF" info 2>/dev/null | head -n 8
echo
echo "Kanonski folder: $CANON"
echo "Smeće (ne diraj dok ne proveriš): $SMECE"
echo "Jedina komanda ubuduće:  sudo iot-lab"
echo "  ili: sudo bash $CANON/ocisti_i_pokreni.sh"
echo
echo "W5500 utakni u ugrađeni Ethernet (eth0). SSH ostaje na USB 192.168.55.1."
echo "Laptop: 192.168.61.2/24  gw 192.168.61.1  (NE 192.168.50.2)"
echo "Sa laptopa: ping 192.168.61.1 i 192.168.60.50. ping .10/.102 MORA da padne."
