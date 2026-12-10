"""Display labels and safe artifact identities for SetupMaker releases."""
from __future__ import annotations

import hashlib
import re

NUMERIC_VERSION = re.compile(r"V?(\d+)(?:\.(\d+))?(?:\.\d+)?", re.IGNORECASE)
MAX_LABEL_LENGTH = 80
RELEASE_SETUP_ASSET_NAME = "Gitterburg.Setup.exe"


def release_tag(sequence: int) -> str:
    """Use the build order in a tag newer than all version-only Gitterburg clients."""
    if sequence <= 0:
        raise ValueError("A GitHub release requires a positive update sequence.")
    return f"v4.0.{sequence}"


def compose_version_name(prefix: str, major: int, minor: int, suffix: str) -> str:
    """Join optional names around the numeric version with single separators."""
    return version_label(" ".join(part for part in (prefix.strip(), f"{major}.{minor}", suffix.strip()) if part))


def split_version_name(value: str) -> tuple[str, int, int, str]:
    """Restore optional text around the first numeric version in a release name."""
    text = str(value).strip()
    match = NUMERIC_VERSION.search(text)
    if not match:
        return (text, 1, 0, "")
    major, minor = numeric_version_parts(match.group())
    return (text[:match.start()].strip(), major, minor, text[match.end():].strip())


def numeric_version_parts(value: str) -> tuple[int, int]:
    """Seed numeric controls from a version or a number within a release name."""
    match = NUMERIC_VERSION.search(str(value))
    if not match:
        return (1, 0)
    major, minor = (int(part or 0) for part in match.groups())
    return (major + minor // 10, minor % 10)


def version_label(value: str) -> str:
    """Validate a release label without discarding its name or punctuation."""
    label = str(value or "").strip()
    if not label or not all(character.isprintable() for character in label):
        raise ValueError("Surum adi bos olamaz ve satir sonu iceremez.")
    return label


def normalize_release_version(value: str) -> str:
    """Retain named versions and the existing two-component numeric convention."""
    label = version_label(value)
    match = NUMERIC_VERSION.fullmatch(label)
    if not match:
        return label
    major, minor = (int(part or 0) for part in match.groups())
    return f"V{major + minor // 10}.{minor % 10}"


def selected_version_label(value: str) -> str:
    """Keep an explicitly entered numeric label free of an unsolicited V prefix."""
    label = version_label(value)
    normalized = normalize_release_version(label)
    if NUMERIC_VERSION.fullmatch(label) and not label.lower().startswith("v"):
        return normalized.removeprefix("V")
    return normalized


def installer_basename(value: str) -> str:
    """Name every generated installer using its display label and application name."""
    return f"{artifact_label(selected_version_label(value))} Gitterburg"


def release_identity(value: str, sequence: int) -> dict[str, str]:
    """Describe the published label, tag, installer file and asset for one release."""
    return {
        "version": selected_version_label(value),
        "tag": release_tag(int(sequence)),
        "filename": installer_basename(value) + ".exe",
        "asset": RELEASE_SETUP_ASSET_NAME,
    }


def artifact_label(value: str, *, tag: bool = False) -> str:
    """Create a bounded safe filename or Git tag with collision protection."""
    label = version_label(value)
    safe = re.sub(r"[^\w.-]+" if tag else r'[<>:"/\\|?*]', "-", label).strip(" .-")
    while ".." in safe:
        safe = safe.replace("..", "-")
    if tag and safe.endswith(".lock"):
        safe = safe[:-5] + "-lock"
    safe = safe[:MAX_LABEL_LENGTH].rstrip(" .-") or "release"
    if safe != label:
        safe += "-" + hashlib.sha256(label.encode("utf-8")).hexdigest()[:10]
    return safe


def target_version(current: str, mode: str, manual: str = "") -> str:
    """Resolve the preview using the same release rules as the build command."""
    if mode == "manual":
        return normalize_release_version(manual)
    label = normalize_release_version(current)
    if mode == "keep":
        return label
    match = NUMERIC_VERSION.fullmatch(label)
    if not match:
        raise ValueError("Isimli surumlerde Elle gir secenegini kullanin.")
    major, minor = (int(part or 0) for part in match.groups())
    return normalize_release_version(f"V{major + 1}.0" if mode == "major" else f"V{major}.{minor + 1}")
