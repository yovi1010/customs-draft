"""Versioned prompt files (``llm/prompts/<name>.v<n>.md``). Prompts are data, never built in code.

A prompt's sha256 is part of every call key and of the extractor version, so editing a
prompt file is a new extractor version (compare on the corpus, then switch).
"""

import hashlib
from importlib.resources import files

from pydantic import BaseModel, ConfigDict


class Prompt(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str  # e.g. "extract_invoice.v2"
    text: str
    sha256: str


def load_prompt(name: str) -> Prompt:
    text = files("docuai.llm").joinpath("prompts", f"{name}.md").read_text(encoding="utf-8")
    return Prompt(name=name, text=text, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
