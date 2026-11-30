"""stdin'dagi KEY=VALUE qatorlardan bot env faylini yozadi. Sirlar ekranga chiqmaydi.

Kutiladigan kalitlar: token, api_id, api_hash (majburiy), claim (ixtiyoriy).
Ishlatish:  python3 bot-env.py /etc/bizdaoson-bot/env < telegram.txt
"""
import os
import re
import sys

KERAK = {"token": "TG_BOT_TOKEN", "api_id": "TG_API_ID", "api_hash": "TG_API_HASH"}

qiymat = {}
for qator in sys.stdin:
    # search (match emas): qator boshida BOM yoki boshqa ko'rinmas belgi bo'lsa ham topiladi
    m = re.search(r"([A-Za-z_]+)\s*=\s*(\S+)\s*$", qator.lstrip("﻿"))
    if m:
        qiymat[m.group(1).lower()] = m.group(2)

yoq = [k for k in KERAK if k not in qiymat]
if yoq:
    sys.exit("Yetishmaydi: " + ", ".join(yoq))
if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{30,}", qiymat["token"]):
    sys.exit("token formati noto'g'ri")
if not qiymat["api_id"].isdigit():
    sys.exit("api_id raqam bo'lishi kerak")
if not re.fullmatch(r"[0-9a-f]{32}", qiymat["api_hash"]):
    sys.exit("api_hash formati noto'g'ri")

qatorlar = [f"{env}={qiymat[k]}" for k, env in KERAK.items()]
if "claim" in qiymat:
    qatorlar.append(f"CLAIM_CODE={qiymat['claim']}")

fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
with os.fdopen(fd, "w") as fh:
    fh.write("\n".join(qatorlar) + "\n")
print("    Sirlar yozildi:", ", ".join(q.split("=", 1)[0] for q in qatorlar))
