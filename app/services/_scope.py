"""Servis katmanının ortak kimlik denetimi.

Her servis fonksiyonu business_id / customer_id gibi kimlikleri bu yardımcıdan
geçirir. Geçersiz bir değer sessizce yanlış işletmenin verisine düşmesin diye
programlama hatası olarak ValueError atılır. Var olmayan bir kimlik ise geçerlidir
ve sorgu boş sonuç döndürür.
"""

# SQLite INTEGER üst sınırı; daha büyüğü sürücüde OverflowError verir.
_EN_BUYUK_ID = 2**63 - 1


def require_id(value, name):
    """Pozitif tam sayı kimliği döndürür; değilse ValueError atar.

    bool, str (ör. URL'den gelen "1"), float, None ve 64 bit sınırını aşan
    sayılar (ör. modelin ürettiği aşırı büyük kimlik) kabul edilmez.
    """
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= _EN_BUYUK_ID:
        raise ValueError(f"{name} pozitif bir tam sayı olmalı, gelen: {value!r}")
    return value
