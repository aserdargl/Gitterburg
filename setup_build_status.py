from __future__ import annotations


PYINSTALLER_STATUS_RULES = (
    ("checking Analysis", 0.05, "Uygulama kaynaklari ve bagimliliklar analiz ediliyor."),
    ("Analyzing ", 0.15, "Python modulleri ve uygulama dosyalari taraniyor."),
    ("Processing standard module hook", 0.30, "Standart kutuphane baglantilari hazirlaniyor."),
    ("Processing module hooks", 0.45, "Ek kutuphane baglantilari uygulaniyor."),
    ("Looking for dynamic libraries", 0.55, "Gerekli sistem kutuphaneleri bulunuyor."),
    ("Performing binary vs. data reclassification", 0.60, "Dosyalar calistirilabilir ve veri olarak siniflandiriliyor."),
    ("Building PYZ", 0.70, "Python kodlari sikistirilmis pakete donusturuluyor."),
    ("Building PKG", 0.78, "Uygulama paketinin ana arsivi olusturuluyor."),
    ("Building EXE", 0.86, "Gitterburg calistirilabilir dosyasi olusturuluyor."),
    ("Building COLLECT", 0.94, "Tum uygulama dosyalari son klasorde birlestiriliyor."),
    ("Build complete", 1.00, "Gitterburg uygulama paketi tamamlandi."),
)


def pyinstaller_status(line: str) -> str | None:
    """Return a user-facing explanation for a PyInstaller output line."""
    stage = pyinstaller_stage(line)
    return stage[1] if stage else None


def pyinstaller_stage(line: str) -> tuple[float, str] | None:
    """Return normalized progress and explanation for a PyInstaller line."""
    return next(
        ((fraction, message) for marker, fraction, message in PYINSTALLER_STATUS_RULES if marker in line),
        None,
    )
