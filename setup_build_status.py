from __future__ import annotations


PYINSTALLER_STATUS_RULES = (
    ("checking Analysis", "Uygulama kaynaklari ve bagimliliklar analiz ediliyor."),
    ("Analyzing ", "Python modulleri ve uygulama dosyalari taraniyor."),
    ("Processing standard module hook", "Standart kutuphane baglantilari hazirlaniyor."),
    ("Processing module hooks", "Ek kutuphane baglantilari uygulaniyor."),
    ("Looking for dynamic libraries", "Gerekli sistem kutuphaneleri bulunuyor."),
    ("Performing binary vs. data reclassification", "Dosyalar calistirilabilir ve veri olarak siniflandiriliyor."),
    ("Building PYZ", "Python kodlari sikistirilmis pakete donusturuluyor."),
    ("Building PKG", "Uygulama paketinin ana arsivi olusturuluyor."),
    ("Building EXE", "Gitterburg calistirilabilir dosyasi olusturuluyor."),
    ("Building COLLECT", "Tum uygulama dosyalari son klasorde birlestiriliyor."),
    ("Build complete", "Gitterburg uygulama paketi tamamlandi."),
)


def pyinstaller_status(line: str) -> str | None:
    """Return a user-facing explanation for a PyInstaller output line."""
    return next((message for marker, message in PYINSTALLER_STATUS_RULES if marker in line), None)

