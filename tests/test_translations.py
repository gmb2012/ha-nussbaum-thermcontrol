"""All languages must offer the same keys."""

import json
from pathlib import Path

ROOT = Path(__file__).parents[1] / "custom_components" / "nussbaum_thermcontrol"


def keys(node, prefix=""):
    if not isinstance(node, dict):
        return {prefix}
    return {key for name, value in node.items() for key in keys(value, f"{prefix}.{name}")}


def test_same_keys():
    files = [ROOT / "strings.json", *sorted((ROOT / "translations").glob("*.json"))]
    loaded = [keys(json.loads(file.read_text(encoding="utf-8"))) for file in files]
    assert len(loaded) == 3
    assert all(found == loaded[0] for found in loaded)
