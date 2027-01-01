#!/bin/bash
# Snimi stanje Jetsona za čišćenje IoT-LAB mreže.
# Pokreni:  sudo bash snimi_stanje.sh
# Izlaz:    /tmp/iotlab-stanje.txt

if [ -z "${BASH_VERSION:-}" ]; then
    exec /bin/bash "$0" "$@"
fi
if grep -q $'\r' "$0" 2>/dev/null; then
    sed -i 's/\r$//' "$0"
    exec /bin/bash "$0" "$@"
fi

OUT="${1:-/tmp/iotlab-stanje.txt}"
exec > >(tee "$OUT") 2>&1

hr() { printf '\n======== %s ========\n' "$1"; }

hr "vreme / host"
date
hostname
uname -a
echo "user=$(id)  ssh=${SSH_CLIENT:-nema}  tty=$(tty 2>/dev/null || true)"
echo "PWD=$PWD  HOME=$HOME"

hr "interfejsi i rute"
ip -br link
echo
ip -br addr
echo
ip -4 route
echo
iw dev 2>/dev/null || echo "iw nema ili nema wlan"
echo
rfkill list 2>/dev/null || true

hr "ko slusa portove 53/67/80/67"
ss -lntup 2>/dev/null | grep -E ':(53|67|80|67)\s|hostapd|dnsmasq|dhcp' || ss -lntup

hr "procesi mreze"
ps aux | grep -E 'hostapd|dnsmasq|wpa_supplicant|NetworkManager|systemd-resolve' | grep -v grep

hr "systemd"
for u in hostapd dnsmasq NetworkManager systemd-resolved wpa_supplicant systemd-networkd; do
    echo "--- $u ---"
    systemctl is-enabled "$u" 2>/dev/null || echo "nema enable"
    systemctl is-active "$u" 2>/dev/null || echo "nije aktivan"
done

hr "/etc/hostapd"
ls -la /etc/hostapd /etc/default/hostapd 2>/dev/null
echo "----- /etc/default/hostapd -----"
cat /etc/default/hostapd 2>/dev/null || true
echo "----- /etc/hostapd/hostapd.conf -----"
sed 's/^wpa_passphrase=.*/wpa_passphrase=***/' /etc/hostapd/hostapd.conf 2>/dev/null || echo "(nema)"

hr "/etc/dnsmasq"
ls -la /etc/dnsmasq.conf /etc/default/dnsmasq /etc/dnsmasq.d 2>/dev/null
echo "----- /etc/default/dnsmasq -----"
cat /etc/default/dnsmasq 2>/dev/null || true
echo "----- /etc/dnsmasq.conf -----"
cat /etc/dnsmasq.conf 2>/dev/null || echo "(nema)"
if [ -d /etc/dnsmasq.d ]; then
    for f in /etc/dnsmasq.d/*; do
        [ -e "$f" ] || continue
        echo "----- $f -----"
        cat "$f"
    done
fi

hr "NetworkManager / resolved / sysctl"
ls -la /etc/NetworkManager/conf.d 2>/dev/null
for f in /etc/NetworkManager/conf.d/*; do
    [ -e "$f" ] || continue
    echo "----- $f -----"
    cat "$f"
done
echo "----- nmcli -----"
nmcli -t -f DEVICE,TYPE,STATE,CONNECTION dev 2>/dev/null || true
echo "----- resolved -----"
ls -la /etc/systemd/resolved.conf.d 2>/dev/null
cat /etc/systemd/resolved.conf.d/* 2>/dev/null || true
echo "----- sysctl iotlab / forward -----"
ls -la /etc/sysctl.d/*iot* /etc/sysctl.d/99-iotlab.conf 2>/dev/null
sysctl net.ipv4.ip_forward net.ipv4.conf.all.forwarding 2>/dev/null

hr "iptables"
iptables -L -n -v 2>/dev/null
echo "----- nat -----"
iptables -t nat -L -n -v 2>/dev/null

hr "sve kopije IoT-LAB skripti i conf (home + root + opt)"
find /home /root /opt /usr/local /etc -maxdepth 5 \
    \( -iname '*iot*' -o -iname '*hostapd*' -o -iname '*dnsmasq*' \
       -o -iname 'pokreni*' -o -iname 'postavi_ap*' -o -iname 'proveri_mrezu*' \) \
    2>/dev/null | sort

echo
echo "----- dupline po imenu -----"
find /home /root /opt -maxdepth 6 -type f \
    \( -name 'pokreni_iot_mrezu.sh' -o -name 'postavi_ap.sh' \
       -o -name 'hostapd.conf' -o -name 'dnsmasq.conf' \) \
    2>/dev/null | sort

hr "sadrzaj poznatih foldera"
for d in \
    /home/jetson/iot-lab \
    /home/jetson/iot-lab/lab-network \
    /home/jetson/lab-network \
    /root/iot-lab \
    /root/iot-lab/lab-network \
    /root/iotlab-backup-*
 do
    if [ -e "$d" ]; then
        echo "----- $d -----"
        ls -la "$d"
    fi
done

hr "journal hostapd / dnsmasq (poslednjih 40)"
journalctl -u hostapd -n 40 --no-pager 2>/dev/null || true
echo
journalctl -u dnsmasq -n 40 --no-pager 2>/dev/null || true

hr "kraj"
echo "Fajl: $OUT"
echo "Velicina: $(wc -c < "$OUT" 2>/dev/null || echo '?') B"
echo
echo "Sledece: sa Windowsa uradi scp (vidi UPUTSTVO), ili nalepi ovaj fajl u chat."
