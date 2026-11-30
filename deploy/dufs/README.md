# Dufs interfeysi (bizdaoson.uz/f)

[Dufs](https://github.com/sigoden/dufs) **v0.47.0** ning asl `assets/` fayllari (MIT / Apache-2.0).

Faqat `index.js` o'zgartirilgan: fayllar **90 MB'lik bo'laklarda** yuklanadi
(1-bo'lak `PUT`, qolganlari `PATCH` + `X-Update-Range: append`). Sabab: Cloudflare bepul
tarifi bitta so'rovda 100 MB dan katta ma'lumotni o'tkazmaydi. "Retry" tugmasi to'xtagan
joyidan davom ettiradi. O'zgarishlar `DUFS_CHUNK_SIZE`, `ajax()`, `chunkDone()` va
`progress()` da, `bizdaoson.uz o'zgartirishi` izohi bilan belgilangan.

Dufs yangilanganda: yangi versiyaning `assets/` fayllarini olib, shu o'zgarishni qayta qo'llang.
