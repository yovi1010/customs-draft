"""Printed labels per language (data: labels.yaml). Adding a language adds a block."""

from pathlib import Path
from typing import Final

import yaml

LABELS: Final[dict[str, dict[str, str]]] = yaml.safe_load(
    (Path(__file__).parent / "labels.yaml").read_text(encoding="utf-8")
)
