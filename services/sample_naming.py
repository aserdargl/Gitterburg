"""Per-workspace sample naming rules and portable filename components."""

import json
import re
from pathlib import Path

from services.app_data_paths import app_data_file


def load_rules(path=None):
    try:
        data = json.loads(Path(path or app_data_file("sample_naming.json")).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_rule(context, rule, path=None):
    target = Path(path or app_data_file("sample_naming.json"))
    rules = load_rules(target)
    rules[context] = rule
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(rules, ensure_ascii=True, indent=2), encoding="utf-8")
    temporary.replace(target)


def sample_name(rule, values):
    parts = []
    for field in rule.get("fields", []):
        key = field["key"]
        if key not in values or values[key] is None or str(values[key]).strip() == "":
            continue
        value = values[key]
        text = format(value, ".12g") if isinstance(value, float) else str(value).strip()
        text = text.replace(".", rule.get("decimal", "."))
        if rule.get("labels"):
            text = f"{field.get('label', key)}={text}"
        text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text)
        text = re.sub(r"\s+", "_", text).strip(" .")
        if text:
            parts.append(text)
    name = rule.get("separator", "-").join(parts).strip(" .")[:180].rstrip(" .")
    if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        name = "_" + name
    return name


def unique_name(name, existing):
    used = {str(item).casefold() for item in existing}
    candidate, index = name, 2
    while candidate.casefold() in used:
        candidate = f"{name}-{index:02d}"
        index += 1
    return candidate
