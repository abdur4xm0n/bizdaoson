#!/usr/bin/env bash
# @bizdaosonbot - Telegram botini o'rnatish yoki yangilash (Amazon Linux 2023, nginx)
#
# Birinchi marta yoki tokenni almashtirish (sirlar stdin orqali, KEY=VALUE qatorlar:
# token, api_id, api_hash, claim):
#   sudo bash /opt/bizdaoson/deploy/bot-sozlash.sh < telegram.txt
# Kod yangilangach (sirlar saqlanadi):
#   sudo bash /opt/bizdaoson/deploy/bot-sozlash.sh
set -euo pipefail

LOYIHA=/opt/bizdaoson
VENV=/opt/bizdaoson-bot/venv
[[ $EUID -eq 0 ]] || { echo "sudo bilan ishga tushiring"; exit 1; }

echo "==> 1/5 Python 3.12 va kutubxonalar"
command -v python3.12 >/dev/null || dnf install -y -q python3.12 python3.12-pip
[[ -x $VENV/bin/python ]] || python3.12 -m venv "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check -r "$LOYIHA/bot/requirements.txt"
"$VENV/bin/python" -c 'import telethon, aiohttp, cryptg; print("    telethon", telethon.__version__, "| aiohttp", aiohttp.__version__, "| cryptg bor")'

echo "==> 2/5 Foydalanuvchi"
id bizbot >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /var/lib/bizdaoson-bot --shell /sbin/nologin bizbot
install -d -o bizbot -g bizbot -m 0700 /var/lib/bizdaoson-bot

echo "==> 3/5 Sirlar"
install -d -m 0750 -o root -g bizbot /etc/bizdaoson-bot
if [[ ! -t 0 ]]; then
  sirlar=$(cat)
  if [[ -n $sirlar ]]; then
    printf '%s\n' "$sirlar" | python3 "$LOYIHA/deploy/bot-env.py" /etc/bizdaoson-bot/env
  fi
  unset sirlar
fi
[[ -s /etc/bizdaoson-bot/env ]] || { echo "Sirlar hali berilmagan - stdin orqali bering."; exit 1; }
chown root:bizbot /etc/bizdaoson-bot/env
chmod 640 /etc/bizdaoson-bot/env

echo "==> 4/5 Xizmat"
cp "$LOYIHA/deploy/bizdaoson-bot.service" /etc/systemd/system/bizdaoson-bot.service
systemctl daemon-reload
systemctl enable bizdaoson-bot >/dev/null 2>&1
systemctl restart bizdaoson-bot
sleep 6
if ! systemctl is-active --quiet bizdaoson-bot; then
  journalctl -u bizdaoson-bot -n 30 --no-pager -o cat
  echo "Bot ishga tushmadi"
  exit 1
fi
journalctl -u bizdaoson-bot -n 4 --no-pager -o cat | sed 's/^/    /'

echo "==> 5/5 nginx"
NG=/etc/nginx/conf.d/bizdaoson.conf
if [[ -f $NG ]] && ! cmp -s "$LOYIHA/deploy/nginx-bizdaoson.conf" "$NG"; then
  zaxira="/root/bizdaoson.conf.bak-$(date +%Y%m%d-%H%M%S)"
  cp "$NG" "$zaxira"
  cp "$LOYIHA/deploy/nginx-bizdaoson.conf" "$NG"
  if nginx -t 2>/dev/null; then
    systemctl reload nginx
    echo "    nginx yangilandi (zaxira: $zaxira)"
  else
    nginx -t || true
    cp "$zaxira" "$NG"
    echo "    nginx sozlamasida xato - eski sozlama qaytarildi"
    exit 1
  fi
else
  echo "    nginx sozlamasi o'zgarmagan"
fi
echo "Tayyor: https://t.me/bizdaosonbot  |  https://bizdaoson.uz/t/"
