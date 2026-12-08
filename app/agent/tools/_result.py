"""Araç sonucunun tek biçimi (SD-05/C).

Her araç şu sözlüğü döndürür:
    {"ok": bool, "data": dict | None, "message": str}

- ok: araç işini yapabildi mi
- data: modele verilecek yapılandırılmış veri (hata durumunda None)
- message: müşteriye olduğu gibi gösterilebilecek kısa Türkçe metin

Araç çerçevesi (SD-05/C) geldiğinde bu biçim oradaki ortak tipe taşınabilir.
"""


def ok(data, message=""):
    return {"ok": True, "data": data, "message": message}


def error(message):
    return {"ok": False, "data": None, "message": message}
