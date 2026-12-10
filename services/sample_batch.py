"""Validated Cartesian sample plans with deterministic, collision-free names."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite, prod
from pathlib import Path

from core.rust_backend import RustGridBackend
from services.sample_naming import sample_name

MAX_COMBINATIONS = 10000
_RUST_MATRIX = RustGridBackend()


def parse_values(text, varying=False, kind="text", choices=(), minimum=None, maximum=None):
    """Semicolon lists and inclusive start:stop:step numeric ranges."""
    text = text.strip()
    if varying and not text:
        raise ValueError("Enter at least one value.")
    if varying and kind in {"float", "int"} and ":" in text and ";" not in text:
        try:
            start, stop, step = (Decimal(part.strip()) for part in text.split(":"))
            if not all(value.is_finite() for value in (start, stop, step)):
                raise ValueError("Range values must be finite.")
            if not step or (stop - start) * step < 0:
                raise ValueError("Range step must lead towards the end value.")
            count = int((stop - start) / step) + 1
            if count > MAX_COMBINATIONS:
                raise ValueError(f"Maximum {MAX_COMBINATIONS} values per range.")
            parts = [str(start + step * index) for index in range(count)]
        except (InvalidOperation, ArithmeticError) as error:
            raise ValueError("Invalid numeric range. Use start:stop:step.") from error
    else:
        parts = text.split(";") if varying else [text]
    values = []
    for part in parts:
        part = part.strip()
        if kind == "bool":
            normalized = part.casefold()
            if normalized not in {"true", "false", "1", "0", "on", "off"}:
                raise ValueError("Use true or false.")
            value = normalized in {"true", "1", "on"}
        elif kind in {"float", "int"}:
            try:
                value = float(part)
            except ValueError as error:
                raise ValueError("Use numbers with a decimal point; separate values with ';'.") from error
            if not isfinite(value) or (kind == "int" and not value.is_integer()):
                raise ValueError("Invalid numeric value.")
            if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                raise ValueError(f"Value outside allowed range ({minimum}, {maximum}).")
            if kind == "int":
                value = int(value)
        else:
            value = part
        if choices and value not in choices:
            raise ValueError(f"Unknown choice '{value}'. Options: {'; '.join(map(str, choices))}")
        if value not in values:
            values.append(value)
    return tuple(values)


@dataclass(frozen=True)
class SampleAxis:
    key: str
    label: str
    values: tuple


class SamplePlan:
    def __init__(self, axes, rule, extension, existing=(), *, default_names=False,
                 derive_values=None, derived_keys=None):
        fields = rule.get("fields")
        if not fields and not default_names:
            raise ValueError("Select naming fields in R first.")
        self.axes, self.rule = tuple(axes), rule
        self._derive_values = derive_values
        self.derived_keys = derived_keys
        level_counts = tuple(len(axis.values) for axis in self.axes)
        self._matrix = _RUST_MATRIX.cartesian_sample_matrix(level_counts, MAX_COMBINATIONS)
        self.count = prod(level_counts) if self._matrix is None else self._matrix.row_count
        if not self.count or self.count > MAX_COMBINATIONS:
            raise ValueError(f"Combination count must be between 1 and {MAX_COMBINATIONS}.")
        self.filenames = []
        used = {str(name).casefold() for name in existing}
        next_suffix = {}
        derived_names = derived_keys is None or any(field["key"] in derived_keys for field in fields or ())
        for index in range(self.count):
            name = sample_name(rule, self.values(index, derive=derived_names)) if fields else f"EXP-{index + 1:04d}"
            if not name:
                raise ValueError("Naming fields must produce a non-empty filename for every sample.")
            filename, suffix = name + extension, next_suffix.get(name.casefold(), 2)
            def reserved(candidate):
                path = Path(candidate)
                return (candidate, f"{path.stem}_outer{path.suffix}", f"{path.stem}_core{path.suffix}")

            while any(candidate.casefold() in used for candidate in reserved(filename)):
                filename = f"{name}-{suffix:02d}{extension}"
                suffix += 1
            next_suffix[name.casefold()] = suffix
            used.update(candidate.casefold() for candidate in reserved(filename))
            self.filenames.append(filename)

    def values(self, index, *, derive=True):
        if not 0 <= index < self.count:
            raise IndexError(index)
        if self._matrix is not None:
            result = {axis.key: axis.values[offset] for axis, offset in
                      zip(reversed(self.axes), reversed(self._matrix.levels(index)))}
        else:
            result = {}
            for axis in reversed(self.axes):
                index, offset = divmod(index, len(axis.values))
                result[axis.key] = axis.values[offset]
        if derive and self._derive_values is not None:
            result.update(self._derive_values(result))
        return result


def publish_sample(staging, directory, paths):
    """Publish completed files without ever replacing an existing file."""
    import os
    from shutil import copyfileobj

    published = []
    try:
        for source in map(Path, paths):
            if source.parent.resolve() != Path(staging).resolve() or not source.is_file():
                raise ValueError("Exporter returned an invalid sample output.")
            target = Path(directory) / source.name
            # Source and target share a filesystem. link fails if the target exists.
            try:
                os.link(source, target)
            except FileExistsError:
                raise
            except OSError:
                # Removable/network filesystems may not support hard links.
                with target.open("xb") as output, source.open("rb") as input_file:
                    published.append(target)
                    copyfileobj(input_file, output, length=1024 * 1024)
            else:
                published.append(target)
        return [str(path) for path in published]
    except Exception:
        for path in published:
            path.unlink(missing_ok=True)
        raise
