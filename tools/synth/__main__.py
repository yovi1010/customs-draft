"""Render the synthetic packets: corpus/synthetic/specs/*.yaml -> corpus/synthetic/packets/.

    uv run python -m tools.synth          # (re)write every packet's files/, expected.json, notes.md

The files are committed: they are generated, contain no real data, and their bytes are
what the recordings are keyed on. Re-run after changing a spec or the renderer.
"""

import json
import sys
from pathlib import Path

import yaml

from tools.synth.expected import expected
from tools.synth.render import render_files
from tools.synth.spec import PacketSpec

ROOT = Path(__file__).resolve().parents[2] / "corpus" / "synthetic"


def main() -> int:
    specs = sorted((ROOT / "specs").glob("*.yaml"))
    for path in specs:
        spec = PacketSpec.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        packet = ROOT / "packets" / spec.packet
        files = packet / "files"
        files.mkdir(parents=True, exist_ok=True)
        for old in files.iterdir():
            old.unlink()
        for name, data in render_files(spec).items():
            (files / name).write_bytes(data)
        content = expected(spec).model_dump(mode="json", exclude_none=True)
        (packet / "expected.json").write_text(
            json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
        (packet / "notes.md").write_text(
            f"# {spec.packet}\n\nSynthetic (spec: `specs/{path.name}`). {spec.purpose}\n",
            encoding="utf-8",
            newline="\n",
        )
    print(f"synthetic: {len(specs)} packets -> {ROOT / 'packets'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
