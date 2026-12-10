"""Phrozen build volumes, panel settings, and UVtools export targets."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ResinPrinterPreset:
    width: str
    depth: str
    pixels_x: int
    pixels_y: int
    height: int
    target: str
    motion: tuple[str, ...]
    mirror_x: bool = True
    gamma: str = "1"
    version: int = 0
    encoder: str = "auto"
    png_zip: bool = False


# Geometry and formats cross-checked against Phrozen's consumer and dental
# manual slicer setup guides. Motion defaults follow the matching UVtools
# PrusaSlicer preset, or the same printer family for newer variants.
# https://github.com/sn4k3/UVtools/tree/940a9db010a54458aeb14586b93d336b82fa7bf3/PrusaSlicer/printer
_MODERN = (
    "BottomWaitTimeBeforeCure_3", "WaitTimeBeforeCure_2.5",
    "BottomWaitTimeAfterCure_3", "WaitTimeAfterCure_1",
    "BottomLiftHeight_7", "LiftHeight_5", "BottomLiftSpeed_80", "LiftSpeed_80",
    "BottomWaitTimeAfterLift_0", "WaitTimeAfterLift_0", "RetractSpeed_150",
)


def _legacy_motion(bottom_height, height, bottom_speed, speed, retract=150):
    return (
        "LightOffDelay_0", "BottomLightOffDelay_0", f"BottomLiftHeight_{bottom_height}",
        f"LiftHeight_{height}", f"BottomLiftSpeed_{bottom_speed}", f"LiftSpeed_{speed}",
        f"RetractSpeed_{retract}",
    )


_SMALL_CTB = _legacy_motion(5, 5, 65, 65)
_SHUFFLE = ResinPrinterPreset("67.68", "120.32", 1440, 2560, 200, "ZIP", _legacy_motion(6, 5, 100, 100, 200), False)
_SHUFFLE_XL = ResinPrinterPreset("192", "120", 2560, 1600, 200, "ZIP", _legacy_motion(8, 6, 100, 100), False)
_TRANSFORM = ResinPrinterPreset("291.84", "164.16", 3840, 2160, 400, "ZIP", _legacy_motion(10, 8, 65, 65), False)
_MIGHTY_12K = ResinPrinterPreset("218.88", "123.12", 11520, 5120, 235, "ENCRYPTED.CTB", _MODERN)
_REVO_16K = ResinPrinterPreset("211.68", "118.37", 15120, 6230, 235, "ENCRYPTED.CTB", _MODERN)

PHROZEN_SLA_PRESETS = {
    "Phrozen Make": ResinPrinterPreset(
        "67.68", "120.32", 1440, 2560, 200, "ZIP",
        _legacy_motion(6, 5, 100, 100, 200), False, png_zip=True,
    ),
    "Phrozen Sonic Mini": ResinPrinterPreset("68.04", "120.96", 1080, 1920, 130, "PHZ",
                                              _legacy_motion(5, 5, 100, 150, 200), False),
    "Phrozen Sonic Mini 4K": ResinPrinterPreset("134.4", "75.6", 3840, 2160, 130, "CTB", _SMALL_CTB, version=3),
    "Phrozen Sonic Mini 8K": ResinPrinterPreset("165", "71.28", 7500, 3240, 180, "ENCRYPTED.CTB", _MODERN),
    "Phrozen Sonic Mini 8K S": ResinPrinterPreset("165.792", "71.28", 7536, 3240, 170, "PRZ", _MODERN),
    "Phrozen Sonic Mighty 4K": ResinPrinterPreset("199.68", "124.8", 3840, 2400, 220, "CTB",
                                                 _legacy_motion(8, 6, 60, 60), version=3),
    "Phrozen Sonic Mighty 8K": ResinPrinterPreset("218.88", "123.12", 7680, 4320, 235, "ENCRYPTED.CTB", _MODERN),
    "Phrozen Sonic Mighty 12K": _MIGHTY_12K,
    "Phrozen Sonic Mighty 12K Upgrade Kit": _MIGHTY_12K,
    "Phrozen Sonic Mighty Revo 14K": ResinPrinterPreset("223.776", "126.976", 13320, 5120, 235, "ENCRYPTED.CTB", _MODERN),
    "Phrozen Sonic Mighty Revo 16K": _REVO_16K,
    "Phrozen Sonic Mighty 16K Upgrade Kit": _REVO_16K,
    "Phrozen Sonic Mighty Revo 16K MAX": ResinPrinterPreset("302.4", "161.98", 15104, 6230, 300, "PRZ", _MODERN),
    "Phrozen Sonic Mega 8K": ResinPrinterPreset("330.24", "185.76", 7680, 4320, 400, "ENCRYPTED.CTB", _MODERN, False),
    "Phrozen Sonic Mega 8K S": ResinPrinterPreset("330.24", "185.76", 7680, 4320, 300, "ENCRYPTED.CTB", _MODERN),
    "Phrozen Sonic Mega 8K V2": ResinPrinterPreset("330.24", "185.76", 7680, 4320, 400, "ENCRYPTED.CTB", _MODERN, False),
    "Phrozen Sonic": ResinPrinterPreset("68.04", "120.96", 1080, 1920, 170, "ZIP", _legacy_motion(6, 5, 100, 100, 200)),
    "Phrozen Sonic 4K": ResinPrinterPreset("134.4", "75.6", 3840, 2160, 200, "CTB", _SMALL_CTB, version=3),
    # The 2022 printers use Chitu-style ZIP jobs, rather than the older
    # Phrozen ZIP encoder. Phrozen publishes different dimensions for the
    # stock Sonic 4K 2022 LCD and its replacement panel kit.
    "Phrozen Sonic 4K 2022": ResinPrinterPreset(
        "133.4", "74.6", 3840, 2160, 200, "ZIP", _SMALL_CTB, encoder="ChituboxZipFile",
    ),
    "Phrozen Sonic 4K 2022 Upgrade Kit": ResinPrinterPreset(
        "134.4", "84", 3840, 2400, 200, "ZIP", _SMALL_CTB, encoder="ChituboxZipFile",
    ),
    "Phrozen Sonic XL 4K": ResinPrinterPreset("192", "120", 3840, 2400, 200, "ZIP", _SMALL_CTB),
    "Phrozen Sonic XL 4K 2022": ResinPrinterPreset(
        "196.68", "120.3", 3840, 2400, 200, "ZIP", _SMALL_CTB, encoder="ChituboxZipFile",
    ),
    "Phrozen Sonic XL 4K Plus": ResinPrinterPreset("196.68", "120.3", 3840, 2400, 200, "PRZ", _MODERN),
    "Phrozen Lumii DLP": ResinPrinterPreset("130", "73", 2560, 1440, 160, "PRZ", _MODERN),
    "Phrozen Shuffle 2018": _SHUFFLE,
    "Phrozen Shuffle 2019": _SHUFFLE,
    "Phrozen Shuffle 4K": ResinPrinterPreset("68.04", "120.96", 2160, 3840, 170, "ZIP",
                                            _legacy_motion(6, 5, 100, 100), False),
    "Phrozen Shuffle 16": ResinPrinterPreset("337.92", "190.08", 3840, 2160, 400, "CTB",
                                            _legacy_motion(10, 8, 65, 65), version=3),
    "Phrozen Shuffle Lite": ResinPrinterPreset("68.04", "120.96", 1440, 2560, 170, "ZIP",
                                              _legacy_motion(6, 5, 100, 100, 200), False),
    "Phrozen Shuffle XL 2018": _SHUFFLE_XL,
    "Phrozen Shuffle XL 2019": _SHUFFLE_XL,
    "Phrozen Shuffle XL Lite": ResinPrinterPreset("192", "120", 2560, 1600, 200, "CBDDLP",
                                                 _legacy_motion(5, 5, 65, 65)),
    "Phrozen Transform Standard": _TRANSFORM,
    "Phrozen Transform Fast": _TRANSFORM,
}
