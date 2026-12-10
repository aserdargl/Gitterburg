"""Read the printer metadata and preset references in OrcaSlicer's OPC v2 cache."""

from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path


_HEADER = struct.Struct("<4sIQI")
_VECTOR = 0x4000
_OPTION_BYTES = {1: 8, 2: 4, 4: 8, 5: 9, 6: 16, 7: 24, 8: 1}
_CATALOG_KEYS = {
    "printer_model", "printer_variant", "nozzle_diameter",
    "default_print_profile", "default_filament_profile", "compatible_printers",
    "printable_area", "printable_height", "bed_exclude_area",
}


class _Reader:
    def __init__(self, data: bytes):
        self.stream = io.BytesIO(data)
        self.size = len(data)

    def read(self, size: int) -> bytes:
        if size > self.size - self.stream.tell():
            raise ValueError("Truncated OrcaSlicer preset cache.")
        return self.stream.read(size)

    def number(self, fmt: str) -> int | float:
        return struct.unpack("<" + fmt, self.read(struct.calcsize("<" + fmt)))[0]

    def text(self) -> str:
        return self.read(self.number("Q")).decode("utf-8")

    def texts(self) -> list[str]:
        return [self.text() for _ in range(self.count())]

    def count(self, fmt: str = "Q") -> int:
        count = self.number(fmt)
        if count > self.size - self.stream.tell():
            raise ValueError("Invalid OrcaSlicer preset cache item count.")
        return count

    def option(self, kind: int, keep: bool, enum_names: list[str]):
        vector = bool(kind & _VECTOR)
        scalar = kind & ~_VECTOR
        if scalar == 9:
            values = []
            for _ in range(self.count("I")):
                index = self.number("H")
                value = enum_names[index] if index else self.number("i")
                if keep:
                    values.append(value)
            return values if vector else next(iter(values), None)
        count = self.count() if vector else 1
        if scalar == 3:
            values = [self.text() for _ in range(count)]
            return values if vector else values[0]
        if vector and scalar in {10, 11}:
            width = 16 if scalar == 10 else 4
            for _ in range(count):
                self.read(self.count() * width)
            return None
        if keep and scalar == 1:
            values = [self.number("d") for _ in range(count)]
            return values if vector else values[0]
        if keep and scalar == 6:
            points = [struct.unpack("<dd", self.read(16)) for _ in range(count)]
            return points if vector else points[0]
        self.read(_OPTION_BYTES[scalar] * count)
        return None

    def models(self) -> dict[str, tuple[str, str]]:
        models = {}
        for _ in range(self.count()):
            model, name, model_id = (self.text() for _ in range(3))
            technology = self.number("B")
            self.text()  # Family
            for _ in range(3):  # Variants, default materials, unsupported beds
                self.texts()
            for _ in range(9):  # Bed textures and other asset paths
                self.text()
            if technology == 0:  # FFF
                models[model] = (name, model_id)
        return models

    def presets(self, keys, types, enum_names) -> list[dict]:
        presets = []
        for _ in range(self.count("I")):
            name, _sub_path = self.text(), self.text()
            fields = {"name": name}
            for _ in range(self.count("I")):
                index = self.number("H")
                key = keys[index]
                keep = key in _CATALOG_KEYS
                value = self.option(types[index], keep, enum_names)
                if keep:
                    fields[key] = value
            fields["inherits"] = self.text()
            fields["include"] = self.texts()
            self.text()  # Description
            fields["instantiation"] = self.text()
            fields["setting_id"] = self.text()
            fields["filament_id"] = self.text()
            self.texts()  # Renamed presets
            presets.append(fields)
        return presets


def read_orca_profile_cache(path: Path) -> tuple[str, dict[str, tuple[str, str]], dict[str, list[dict]]]:
    """Read a shipped profile bundle without recreating its print settings."""
    with path.open("rb") as stream:
        header = stream.read(_HEADER.size)
        magic, version, size, checksum = _HEADER.unpack(header)
        if magic != b"ZCRO" or version != 2:
            raise ValueError(f"Unsupported OrcaSlicer preset cache in {path.name}.")
        if size != path.stat().st_size - _HEADER.size:
            raise ValueError(f"Invalid OrcaSlicer preset cache size in {path.name}.")
        data = stream.read()
    if zlib.crc32(data) != checksum:
        raise ValueError(f"Invalid OrcaSlicer preset cache checksum in {path.name}.")
    reader = _Reader(data)
    if reader.number("I") != version or reader.text() != path.stem:
        raise ValueError(f"Invalid OrcaSlicer preset cache header in {path.name}.")
    reader.text()  # Vendor version
    keys = reader.texts()
    types = [reader.number("H") for _ in range(reader.count())]
    enum_names = reader.texts()
    brand = path.stem
    models = {}
    for _ in range(reader.count()):
        reader.text()  # Vendor map key
        brand = reader.text()
        for _ in range(4):  # ID, version, update URL, changelog URL
            reader.text()
        models.update(reader.models())
        reader.texts()  # Default filaments
        reader.texts()  # Default SLA materials
    groups = {kind: reader.presets(keys, types, enum_names) for kind in ("process", "filament", "machine")}
    reader.number("Q")  # Source parse error count
    if reader.stream.tell() != reader.size:
        raise ValueError(f"Unexpected trailing data in OrcaSlicer preset cache {path.name}.")
    return brand, models, groups
