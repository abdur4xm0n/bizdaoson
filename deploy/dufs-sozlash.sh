#!/usr/bin/env bash
# bizdaoson.uz/f - Dufs fayl omborini o'rnatish yoki yangilash (nginx ishlayotgan server)
#
# Birinchi marta (yuklash parolini stdin orqali bering, u faqat xesh holida saqlanadi):
#   printf '%s' 'PAROL' | sudo bash /opt/bizdaoson/deploy/dufs-sozlash.sh
# Keyingi safar (eski parol saqlanadi):
#   sudo bash /opt/bizdaoson/deploy/dufs-sozlash.sh
# Parolni almashtirish: birinchi marta kabi, yangi parol bilan.
# Loginni almashtirish (standart: usta):
#   printf '%s' 'PAROL' | sudo DUFS_LOGIN=yangi bash /opt/bizdaoson/deploy/dufs-sozlash.sh
set -euo pipefail

VER=v0.47.0
LOYIHA=/opt/bizdaoson
[[ $EUID -eq 0 ]] || { echo "sudo bilan ishga tushiring"; exit 1; }
[[ $(uname -m) == x86_64 ]] || { echo "Faqat x86_64 qo'llab-quvvatlanadi"; exit 1; }

echo "==> 1/5 Dufs $VER"
if ! /usr/local/bin/dufs --version 2>/dev/null | grep -q "${VER#v}"; then
  asset="dufs-${VER}-x86_64-unknown-linux-musl.tar.gz"
  json=$(curl -fsSL "https://api.github.com/repos/sigoden/dufs/releases/tags/${VER}")
  digest=$(python3 -c 'import sys, json
d = json.loads(sys.stdin.read())
print(next(a["digest"] for a in d["assets"] if a["name"] == sys.argv[1]).split(":", 1)[1])' "$asset" <<<"$json")
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/$asset" "https://github.com/sigoden/dufs/releases/download/${VER}/${asset}"
  echo "$digest  $tmp/$asset" | sha256sum -c -
  tar -xzf "$tmp/$asset" -C "$tmp"
  install -m 0755 "$(find "$tmp" -type f -name dufs | head -1)" /usr/local/bin/dufs
  rm -rf "$tmp"
fi
echo "    $(/usr/local/bin/dufs --version)"

echo "==> 2/5 Foydalanuvchi va papka"
id dufs >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /srv/fayllar --shell /sbin/nologin dufs
install -d -o dufs -g dufs -m 0755 /srv/fayllar

echo "==> 3/5 Sozlama"
install -d -m 0750 -o root -g dufs /etc/dufs
if [[ ! -t 0 ]]; then
  parol=$(cat)
  if [[ -n $parol ]]; then
    printf '%s' "$parol" | openssl passwd -6 -stdin > /etc/dufs/usta.hash
    echo "    Yangi parol o'rnatildi (faqat xeshi saqlandi)."
  fi
  unset parol
fi
[[ -s /etc/dufs/usta.hash ]] || { echo "Parol hali o'rnatilmagan - uni stdin orqali bering."; exit 1; }
if [[ -n ${DUFS_LOGIN:-} ]]; then
  [[ $DUFS_LOGIN =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Login faqat harf, raqam, . _ - dan iborat bo'lsin"; exit 1; }
  printf '%s\n' "$DUFS_LOGIN" > /etc/dufs/login
  echo "    Login o'rnatildi."
fi
[[ -s /etc/dufs/login ]] || printf 'usta\n' > /etc/dufs/login
login=$(cat /etc/dufs/login)
sed -e "s|__LOGIN__|${login}|" -e "s|PAROL_XESHI|$(cat /etc/dufs/usta.hash)|" \
  "$LOYIHA/deploy/dufs-config.example.yaml" > /etc/dufs/config.yaml
chown root:dufs /etc/dufs/config.yaml /etc/dufs/usta.hash /etc/dufs/login
chmod 640 /etc/dufs/config.yaml /etc/dufs/usta.hash /etc/dufs/login

echo "==> 4/5 Xizmat"
cp "$LOYIHA/deploy/dufs.service" /etc/systemd/system/dufs.service
systemctl daemon-reload
systemctl enable dufs >/dev/null 2>&1
systemctl restart dufs
sleep 1
systemctl is-active --quiet dufs || { journalctl -u dufs -n 20 --no-pager; echo "Dufs ishga tushmadi"; exit 1; }
curl -fsS -o /dev/null http://127.0.0.1:5000/f/ && echo "    Dufs ishlayapti (127.0.0.1:5000/f/)"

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
echo "Tayyor: https://bizdaoson.uz/f/"
