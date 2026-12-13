"""Kuruş cinsinden tutarların gösterimi."""


def tl(kurus):
    """1234567 -> '12.345,67 TL'"""
    lira, kurus = divmod(kurus, 100)
    return f"{lira:,}".replace(",", ".") + f",{kurus:02d} TL"
