"""Tutar ve saat gösterimi (şablon filtreleri)."""
from datetime import timedelta

TR_FARKI = timedelta(hours=3)  # Türkiye 2016'dan beri yıl boyu UTC+3


def tl(kurus):
    """1234567 -> '12.345,67 TL'"""
    lira, kurus = divmod(kurus, 100)
    return f"{lira:,}".replace(",", ".") + f",{kurus:02d} TL"


def saat(zaman):
    """Veritabanındaki UTC zamanı Türkiye saatiyle: '25.12.2026 01:30'"""
    return (zaman + TR_FARKI).strftime("%d.%m.%Y %H:%M")
