"""Servis katmanının ortak kimlik denetimi.

Her servis fonksiyonu business_id / customer_id gibi kimlikleri bu yardımcıdan
geçirir. Geçersiz bir değer sessizce yanlış işletmenin verisine düşmesin diye
programlama hatası olarak ValueError atılır. Var olmayan bir kimlik ise geçerlidir
ve sorgu boş sonuç döndürür.
"""


def require_id(value, name):
    """Pozitif tam sayı kimliği döndürür; değilse ValueError atar.

    bool, str (ör. URL'den gelen "1"), float ve None kabul edilmez.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} pozitif bir tam sayı olmalı, gelen: {value!r}")
    return value
