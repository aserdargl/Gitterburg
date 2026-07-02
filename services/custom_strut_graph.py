from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from constants import CUSTOM_STRUT_GRAPH_FILE
from core.research_lattice_graphs import Edge, Node

DEFAULT_CUSTOM_STRUT_TEXT = """{
  "nodes": [[0, 0, 0], [1, 1, 1], [0.5, 0.5, 0.5]],
  "edges": [[0, 2], [2, 1]]
}"""


@dataclass(frozen=True)
class CustomStrutSaveResult:
    """Result of validating and saving a custom strut graph."""

    ok: bool
    message: str


def load_custom_strut_edges(state_file: Path | None = None) -> tuple[Edge, ...]:
    """Load and validate the saved normalized custom strut graph."""
    path = state_file or _state_file_path()
    if not path.exists():
        raise ValueError("Define and save the Custom Strut graph in App Settings first.")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return _validated_edges(raw)


def load_custom_strut_text(state_file: Path | None = None) -> str:
    """Return editable custom graph JSON or the starter template."""
    path = state_file or _state_file_path()
    return path.read_text(encoding="utf-8") if path.exists() else DEFAULT_CUSTOM_STRUT_TEXT


def save_custom_strut_text(
    text: str,
    state_file: Path | None = None,
) -> CustomStrutSaveResult:
    """Validate and persist a normalized custom strut graph."""
    try:
        raw = json.loads(text)
        _validated_edges(raw)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return CustomStrutSaveResult(False, str(exc))
    path = state_file or _state_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return CustomStrutSaveResult(True, "Custom Strut graph saved.")


def _validated_edges(raw: object) -> tuple[Edge, ...]:
    if not isinstance(raw, dict):
        raise ValueError("Custom Strut definition must be a JSON object.")
    nodes = tuple(_node(value) for value in raw.get("nodes", []))
    edges = tuple(_edge(value, nodes) for value in raw.get("edges", []))
    if not nodes or not edges:
        raise ValueError("Custom Strut requires at least one node and one edge.")
    if len(set(edges)) != len(edges):
        raise ValueError("Custom Strut contains duplicate edges.")
    return edges


def _node(raw: object) -> Node:
    if not isinstance(raw, list) or len(raw) != 3:
        raise ValueError("Every node must contain exactly three coordinates.")
    node = tuple(float(value) for value in raw)
    if any(value < 0.0 or value > 1.0 for value in node):
        raise ValueError("Node coordinates must remain between 0 and 1.")
    return node  # type: ignore[return-value]


def _edge(raw: object, nodes: tuple[Node, ...]) -> Edge:
    if not isinstance(raw, list) or len(raw) != 2:
        raise ValueError("Every edge must contain exactly two node indices.")
    start, end = (int(value) for value in raw)
    if start == end or min(start, end) < 0 or max(start, end) >= len(nodes):
        raise ValueError("Edge indices must reference two different existing nodes.")
    return nodes[start], nodes[end]


def _state_file_path() -> Path:
    base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    app_data_dir = Path(base_dir) if base_dir else Path.home() / ".gitterburg"
    return app_data_dir / CUSTOM_STRUT_GRAPH_FILE

