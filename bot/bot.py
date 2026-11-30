"""@bizdaosonbot - bizdaoson.uz Telegram boti.

1. Telegram fayl ombori: egasi botga fayl yuboradi -> bot havola beradi (bizdaoson.uz/t/KOD).
   Fayllar Telegram'da turadi (2 GB gacha), server diski ishlatilmaydi.
   Yuklab olish MTProto orqali oqim bilan beriladi (Bot API ning 20 MB cheklovi yo'q).
2. bizdaoson.uz/f (Dufs) kuzatuvi: fayl yuklansa/o'chirilsa egasiga xabar.
3. Server holati: /holat buyrug'i va muammo bo'lsa avtomatik xabar.

Sozlamalar muhit o'zgaruvchilaridan (/etc/bizdaoson-bot/env):
  TG_API_ID, TG_API_HASH, TG_BOT_TOKEN, CLAIM_CODE (bir martalik egalik kodi),
  PUBLIC_URL (standart https://bizdaoson.uz), DATA_DIR, PORT (standart 5100).
"""
import asyncio
import html
import logging
import os
import re
import secrets
import shutil
import sqlite3
import time
import urllib.parse

from aiohttp import ClientSession, ClientTimeout, web
from telethon import TelegramClient, events, functions, types

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
BOT_TOKEN = os.environ["TG_BOT_TOKEN"]
CLAIM_CODE = os.environ.get("CLAIM_CODE", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://bizdaoson.uz").rstrip("/")
DATA_DIR = os.environ.get("DATA_DIR", "/var/lib/bizdaoson-bot")
PORT = int(os.environ.get("PORT", "5100"))
XIZMATLAR = ["nginx", "dufs", "pairdrop"]

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")
logging.getLogger("telethon").setLevel(logging.WARNING)

db = sqlite3.connect(os.path.join(DATA_DIR, "bot.db"))
db.executescript(
    """
    CREATE TABLE IF NOT EXISTS sozlama (k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS fayl (
        kod TEXT PRIMARY KEY, nomi TEXT, hajm INTEGER, mime TEXT,
        chat INTEGER, msg INTEGER, vaqt INTEGER);
    """
)

# Mijoz main() ichida yaratiladi (asyncio.run bilan bir event loop'da bo'lishi uchun)
client = None

YORDAM = (
    "Faylni shu yerga yuboring (2 GB gacha) - saqlab, havola beraman.\n"
    "Rasm/videoni sifati buzilmasligi uchun \"fayl sifatida\" yuboring.\n\n"
    "/fayllar - saqlangan fayllar\n"
    "/ochir KOD - faylni ro'yxatdan olib tashlash\n"
    "/holat - server holati\n\n"
    f"Hammasi bir joyda: {PUBLIC_URL}/t/\n"
    f"PowerShell'da: irm bizdaoson.uz/yukla | iex"
)


# ---------------------------------------------------------------- yordamchilar
def sozlama(k, standart=None):
    r = db.execute("SELECT v FROM sozlama WHERE k = ?", (k,)).fetchone()
    return r[0] if r else standart


def sozlama_yoz(k, v):
    db.execute("INSERT OR REPLACE INTO sozlama VALUES (?, ?)", (k, str(v)))
    db.commit()


def egasi():
    v = sozlama("owner")
    return int(v) if v else None


def egasimi(e):
    return egasi() is not None and e.sender_id == egasi()


def hajm(b):
    b = float(b or 0)
    for birlik in ("B", "KB", "MB", "GB"):
        if b < 1024 or birlik == "GB":
            return f"{b:.0f} {birlik}" if birlik in ("B", "KB") else f"{b:.1f} {birlik}"
        b /= 1024


async def egasiga(matn):
    o = egasi()
    if o is None:
        return
    try:
        await client.send_message(o, matn, link_preview=False)
    except Exception:
        log.exception("Egasiga xabar yuborilmadi")


async def uzun_javob(e, qatorlar):
    """Telegram 4096 belgi cheklovi - bo'lib yuboradi."""
    qism = ""
    for q in qatorlar:
        if len(qism) + len(q) + 2 > 3800:
            await e.reply(qism, link_preview=False)
            qism = ""
        qism += q + "\n\n"
    if qism:
        await e.reply(qism, link_preview=False)


# ---------------------------------------------------------------- bot buyruqlari
async def start(e):
    if not e.is_private:
        return
    arg = e.pattern_match.group(1)
    if egasi() is None:
        if CLAIM_CODE and arg and secrets.compare_digest(arg, CLAIM_CODE):
            sozlama_yoz("owner", e.sender_id)
            log.info("Bot egasi aniqlandi: %s", e.sender_id)
            await e.reply("Salom, usta! Siz bot egasisiz.\n\n" + YORDAM, link_preview=False)
        else:
            await e.reply("Bu shaxsiy bot.")
        return
    if egasimi(e):
        await e.reply(YORDAM, link_preview=False)
    else:
        await e.reply(f"Bu shaxsiy bot. Kompyuter xizmati kerak bo'lsa: {PUBLIC_URL}", link_preview=False)


async def fayl_keldi(e):
    if not egasimi(e):
        return
    f = e.file
    nomi = f.name or f"fayl-{e.id}{f.ext or ''}"
    while True:
        kod = secrets.token_urlsafe(4)
        if not db.execute("SELECT 1 FROM fayl WHERE kod = ?", (kod,)).fetchone():
            break
    db.execute(
        "INSERT INTO fayl VALUES (?, ?, ?, ?, ?, ?, ?)",
        (kod, nomi, f.size or 0, f.mime_type or "application/octet-stream", e.chat_id, e.id, int(time.time())),
    )
    db.commit()
    await e.reply(f"Saqlandi: {nomi} ({hajm(f.size)})\n{PUBLIC_URL}/t/{kod}", link_preview=False)


async def fayllar(e):
    if not egasimi(e):
        return
    rows = db.execute("SELECT kod, nomi, hajm FROM fayl ORDER BY vaqt DESC").fetchall()
    if not rows:
        await e.reply("Hali fayl yo'q. Faylni shu yerga yuboring.")
        return
    await uzun_javob(e, [f"{n} ({hajm(s)})\n{PUBLIC_URL}/t/{k}   /ochir_{k.replace('-', '_')}" for k, n, s in rows])


async def ochir(e):
    if not egasimi(e):
        return
    kod = e.pattern_match.group(1)
    r = db.execute("SELECT kod, nomi FROM fayl WHERE kod = ? OR replace(kod, '-', '_') = ?", (kod, kod)).fetchone()
    if not r:
        await e.reply("Bunday kodli fayl yo'q.")
        return
    db.execute("DELETE FROM fayl WHERE kod = ?", (r[0],))
    db.commit()
    await e.reply(f"Ro'yxatdan olib tashlandi: {r[1]}\n(Telegram'dagi xabar o'z joyida qoldi.)")


async def holat_buyruq(e):
    if not egasimi(e):
        return
    await e.reply(await holat_matni(), link_preview=False)


# ---------------------------------------------------------------- server holati
async def xizmat_holati(nomi):
    p = await asyncio.create_subprocess_exec(
        "systemctl", "is-active", nomi, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await p.communicate()
    return out.decode().strip() == "active"


async def sayt_holati():
    try:
        async with ClientSession(timeout=ClientTimeout(total=10)) as s:
            async with s.get("http://127.0.0.1/", headers={"Host": "bizdaoson.uz", "CF-Visitor": '{"scheme":"https"}'},
                             allow_redirects=False) as r:
                return r.status == 200
    except Exception:
        return False


async def tekshir():
    natija = {f"{x} xizmati": await xizmat_holati(x) for x in XIZMATLAR}
    natija["bizdaoson.uz sayti"] = await sayt_holati()
    d = shutil.disk_usage("/")
    natija["Diskda joy (10% dan ko'p)"] = d.free / d.total > 0.10
    return natija


async def holat_matni():
    d = shutil.disk_usage("/")
    mem = {}
    with open("/proc/meminfo") as fh:
        for line in fh:
            k, v = line.split(":", 1)
            mem[k] = int(v.split()[0]) * 1024
    with open("/proc/uptime") as fh:
        up = float(fh.read().split()[0])
    qatorlar = [f"{'OK' if ok else 'MUAMMO'} - {nomi}" for nomi, ok in (await tekshir()).items()]
    tg = db.execute("SELECT COUNT(*), COALESCE(SUM(hajm), 0) FROM fayl").fetchone()
    try:
        f_soni = sum(1 for _ in os.scandir("/srv/fayllar"))
    except OSError:
        f_soni = "?"
    return (
        "Server holati\n\n" + "\n".join(qatorlar) + "\n\n"
        f"Disk: {hajm(d.free)} bo'sh / {hajm(d.total)}\n"
        f"RAM: {hajm(mem.get('MemAvailable', 0))} bo'sh / {hajm(mem.get('MemTotal', 0))}\n"
        f"Ishlayapti: {int(up // 86400)} kun {int(up % 86400 // 3600)} soat\n\n"
        f"Telegram ombori: {tg[0]} ta fayl, {hajm(tg[1])}\n"
        f"bizdaoson.uz/f: {f_soni} ta element"
    )


async def holat_kuzatuvi():
    oldingi = None
    while True:
        try:
            hozir = await tekshir()
            if oldingi is None:
                # Ishga tushganda allaqachon muammo bo'lsa - darhol xabar
                yomon = [n for n, ok in hozir.items() if not ok]
                if yomon:
                    await egasiga("MUAMMO (bot ishga tushganda): " + ", ".join(yomon))
            else:
                for nomi, ok in hozir.items():
                    if oldingi.get(nomi) != ok:
                        await egasiga(("Tiklandi: " if ok else "MUAMMO: ") + nomi)
            oldingi = hozir
        except Exception:
            log.exception("Holat tekshiruvi")
        await asyncio.sleep(300)


# ---------------------------------------------------------------- /f (Dufs) kuzatuvi
DUFS_QATOR = re.compile(r'^(\S+)\s+(?:([^\s"]+)\s+)?"(\w+) (\S+)[^"]*" (\d{3})')
AMALLAR = {"PUT": "yuklandi", "DELETE": "o'chirildi", "MKCOL": "papka yaratildi", "MOVE": "ko'chirildi/nomi o'zgardi"}


async def dufs_kuzatuvi():
    while True:
        try:
            p = await asyncio.create_subprocess_exec(
                "journalctl", "-u", "dufs", "-f", "-n", "0", "-o", "cat",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            async for raw in p.stdout:
                m = DUFS_QATOR.match(raw.decode(errors="replace").strip())
                if not m:
                    continue
                ip, user, method, path, status = m.groups()
                if method not in AMALLAR or not status.startswith("2"):
                    continue
                yol = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
                await egasiga(f"bizdaoson.uz/f: {yol} - {AMALLAR[method]}\nKim: {user or '-'}, IP: {ip}")
        except Exception:
            log.exception("Dufs kuzatuvi")
        await asyncio.sleep(10)


# ---------------------------------------------------------------- veb: /t/
SAHIFA = """<!doctype html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>Telegram ombori - bizdaoson.uz</title><style>
:root{{--bg:#f6f8fc;--card:#fff;--text:#0f172a;--muted:#5a6477;--line:#e3e8f1;--brand:#1d4ed8}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0a0f1c;--card:#111827;--text:#e7ecf5;--muted:#98a3b8;--line:#223047;--brand:#5b8cff}}}}
*{{box-sizing:border-box}}body{{margin:0;padding:24px 16px;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,"Segoe UI",sans-serif}}
.w{{max-width:860px;margin:0 auto}}h1{{font-size:22px;margin:0 0 4px}}p{{color:var(--muted);margin:0 0 20px}}a{{color:var(--brand);text-decoration:none}}
ul{{list-style:none;padding:0;margin:0;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}}
li{{display:flex;gap:12px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line)}}li:last-child{{border-bottom:0}}
li a{{flex:1;min-width:0;overflow-wrap:anywhere;font-weight:600}}small{{color:var(--muted);white-space:nowrap}}
</style></head><body><div class="w"><h1>Telegram ombori</h1>
<p><a href="{url}">bizdaoson.uz</a> &middot; fayl nomini bosing - yuklab olinadi &middot; <a href="{url}/f/">/f ombori</a></p>
<ul>{qatorlar}</ul></div></body></html>"""


def fayllar_royxati():
    rows = db.execute("SELECT kod, nomi, hajm, vaqt FROM fayl ORDER BY vaqt DESC").fetchall()
    return [{"kod": k, "nomi": n, "hajm": s, "vaqt": v, "url": f"{PUBLIC_URL}/t/{k}"} for k, n, s, v in rows]


async def veb_royxat(req):
    royxat = fayllar_royxati()
    if "json" in req.query:
        return web.json_response({"fayllar": royxat}, headers={"Cache-Control": "no-cache"})
    qatorlar = "".join(
        f'<li><a href="/t/{html.escape(f["kod"])}">{html.escape(f["nomi"])}</a>'
        f'<small>{hajm(f["hajm"])} &middot; {time.strftime("%d.%m.%Y", time.localtime(f["vaqt"]))}</small></li>'
        for f in royxat
    ) or "<li><small>Hali fayl yo'q - botga fayl yuboring.</small></li>"
    return web.Response(text=SAHIFA.format(url=PUBLIC_URL, qatorlar=qatorlar), content_type="text/html",
                        headers={"Cache-Control": "no-cache"})


async def veb_yukla(req):
    kod = req.match_info["kod"]
    r = db.execute("SELECT nomi, mime, chat, msg FROM fayl WHERE kod = ?", (kod,)).fetchone()
    if not r:
        raise web.HTTPNotFound(text="Fayl topilmadi")
    nomi, mime, chat, msg = r
    m = await client.get_messages(chat, ids=msg)
    if not m or not m.file:
        raise web.HTTPGone(text="Fayl Telegram'dan o'chirilgan")
    ascii_nom = re.sub(r"[^A-Za-z0-9._-]", "_", nomi) or "fayl"
    resp = web.StreamResponse(headers={
        "Content-Type": mime or "application/octet-stream",
        "Content-Length": str(m.file.size),
        "Content-Disposition": f"attachment; filename=\"{ascii_nom}\"; filename*=UTF-8''{urllib.parse.quote(nomi)}",
        "Cache-Control": "no-cache",
        "X-Content-Type-Options": "nosniff",
    })
    await resp.prepare(req)
    if req.method == "HEAD":
        return resp
    async for bolak in client.iter_download(m.media, request_size=512 * 1024):
        await resp.write(bolak)
    await resp.write_eof()
    return resp


# ---------------------------------------------------------------- ishga tushirish
async def main():
    global client
    client = TelegramClient(os.path.join(DATA_DIR, "bot"), API_ID, API_HASH)
    client.parse_mode = None  # oddiy matn: fayl nomidagi _ * belgilar buzilmasin
    client.add_event_handler(start, events.NewMessage(pattern=r"^/start(?:@\w+)?(?:\s+(\S+))?$"))
    client.add_event_handler(fayl_keldi, events.NewMessage(func=lambda e: e.is_private and e.file is not None))
    client.add_event_handler(fayllar, events.NewMessage(pattern=r"^/fayllar(?:@\w+)?$"))
    client.add_event_handler(ochir, events.NewMessage(pattern=r"^/ochir(?:@\w+)?[ _](\S+)$"))
    client.add_event_handler(holat_buyruq, events.NewMessage(pattern=r"^/holat(?:@\w+)?$"))

    await client.start(bot_token=BOT_TOKEN)
    me = await client.get_me()
    log.info("Bot ishga tushdi: @%s (egasi: %s)", me.username, egasi() or "hali aniqlanmagan")
    try:
        await client(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopeDefault(), lang_code="",
            commands=[types.BotCommand("fayllar", "Saqlangan fayllar"),
                      types.BotCommand("holat", "Server holati"),
                      types.BotCommand("start", "Yordam")]))
    except Exception:
        log.warning("Buyruqlar menyusi o'rnatilmadi")

    app = web.Application()
    app.router.add_get("/t/", veb_royxat)
    app.router.add_get("/t/{kod}", veb_yukla)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    log.info("Veb: 127.0.0.1:%s/t/", PORT)

    asyncio.create_task(dufs_kuzatuvi())
    asyncio.create_task(holat_kuzatuvi())
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
