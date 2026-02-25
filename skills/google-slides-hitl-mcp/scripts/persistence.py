"""JSON file persistence for project state."""
from __future__ import annotations

import json
import pathlib
from dataclasses import asdict
from typing import Any

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"


def save_project(project_dict: dict[str, Any]) -> pathlib.Path:
    """Write project state dict to data/<project_id>.json."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f"{project_dict['project_id']}.json"
    path.write_text(json.dumps(project_dict, indent=2, default=str), encoding="utf-8")
    return path


def load_project(project_id: str) -> dict[str, Any] | None:
    """Read project state from disk. Returns raw dict or None if not found."""
    path = DATA_DIR / f"{project_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_all_projects() -> dict[str, dict[str, Any]]:
    """Load all saved projects from data/ directory."""
    if not DATA_DIR.exists():
        return {}
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in DATA_DIR.glob("*.json")
    }


def delete_project(project_id: str) -> None:
    """Delete a project's persistence file."""
    path = DATA_DIR / f"{project_id}.json"
    path.unlink(missing_ok=True)
