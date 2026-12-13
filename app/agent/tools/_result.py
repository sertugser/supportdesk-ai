"""Araç sonucunun tek biçimi (SD-05/C).

Her araç şu sözlüğü döndürür:
    {"ok": bool, "data": dict | None, "message": str}

- ok: araç işini yapabildi mi
- data: modele verilecek yapılandırılmış veri (hata durumunda None)
- message: müşteriye olduğu gibi gösterilebilecek kısa Türkçe metin

Araç çerçevesi (registry.execute, SD-05/C) her sonucu bu biçime zorlar;
biçimsiz sonuç ya da istisna hata sonucuna çevrilir.
"""


def ok(data, message=""):
    return {"ok": True, "data": data, "message": message}


def error(message):
    return {"ok": False, "data": None, "message": message}
