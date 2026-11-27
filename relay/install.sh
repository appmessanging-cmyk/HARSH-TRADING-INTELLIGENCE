#!/usr/bin/env bash
# One-time setup on a fresh Ubuntu 24.04 server with a static IP. Run as: sudo bash install.sh
set -e
IP=$(curl -s https://checkip.amazonaws.com | tr -d '[:space:]')
HOST="${IP//./-}.sslip.io"
apt-get update -y >/dev/null && apt-get install -y python3 caddy >/dev/null
mkdir -p /etc/hti /var/lib/hti /opt/hti
[ -s /etc/hti/relay.key ] || (head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > /etc/hti/relay.key)
chmod 600 /etc/hti/relay.key
cp "$(dirname "$0")/relay.py" /opt/hti/relay.py
cat > /etc/systemd/system/hti-relay.service <<EOF
[Unit]
Description=Harsh_Trading_Intelligence order relay
After=network-online.target
[Service]
ExecStart=/usr/bin/python3 /opt/hti/relay.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/caddy/Caddyfile <<EOF
$HOST {
  reverse_proxy 127.0.0.1:8787
}
EOF
systemctl daemon-reload && systemctl enable --now hti-relay && systemctl restart caddy
sleep 5
echo
echo "================ Harsh_Trading_Intelligence relay is installed ================"
echo "Static IP (register this in Upstox and Kotak):  $IP"
echo "Relay address (Cloudflare secret RELAY_URL):    https://$HOST"
echo "Relay key (Cloudflare secret RELAY_KEY):        $(cat /etc/hti/relay.key)"
echo "Health check:"; curl -s "https://$HOST/health" || echo "(certificate may take a minute - re-run: curl https://$HOST/health)"
echo "=============================================================================="
