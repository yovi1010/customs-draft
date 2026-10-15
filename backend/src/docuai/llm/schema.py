"""JSON schema for structured outputs, generated from the Pydantic response model.

Strict mode (OpenAI-style, also accepted by Mistral): every property required, no
additional properties, no defaults. Optional fields stay optional through ``null``.
"""

from pydantic import BaseModel, JsonValue

from docuai.core.ids import stable_sha256

_DROP = {"default", "title"}


def strict_schema(model: type[BaseModel]) -> dict[str, JsonValue]:
    raw: dict[str, JsonValue] = model.model_json_schema(mode="validation")
    strict = _strict(raw)
    if not isinstance(strict, dict):
        raise TypeError("schema root must be an object")
    return strict


def schema_hash(schema: dict[str, JsonValue]) -> str:
    return stable_sha256(schema)


def _strict(node: JsonValue) -> JsonValue:
    if isinstance(node, list):
        return [_strict(item) for item in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, JsonValue] = {
        key: _strict(value) for key, value in node.items() if key not in _DROP
    }
    properties = out.get("properties")
    if out.get("type") == "object" and isinstance(properties, dict):
        out["required"] = list(properties)
        out["additionalProperties"] = False
    return out
