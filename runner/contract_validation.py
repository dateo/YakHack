from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

SPEAKER_OUTPUTS_SCHEMA = "shared/contracts/speaker_outputs_schema.json"

_JSON_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
}


class ContractViolation(ValueError):
    pass


def _resolve(schema: Dict[str, Any], root: Dict[str, Any]) -> Dict[str, Any]:
    ref = schema.get("$ref")
    if not ref:
        return schema
    if not ref.startswith("#/"):
        raise ContractViolation(f"Unsupported $ref target: {ref}")

    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _check(value: Any, schema: Dict[str, Any], root: Dict[str, Any], path: str, errors: List[str]) -> None:
    schema = _resolve(schema, root)

    expected = schema.get("type")
    if expected:
        python_type = _JSON_TYPES.get(expected)
        # bool is a subclass of int, so it must not satisfy number/integer.
        if python_type and (not isinstance(value, python_type) or (expected in {"number", "integer"} and isinstance(value, bool))):
            errors.append(f"{path}: expected {expected}, got {type(value).__name__}")
            return

    allowed = schema.get("enum")
    if allowed is not None and value not in allowed:
        errors.append(f"{path}: {value!r} is not one of {allowed}")
        return

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required property '{key}'")

        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                _check(item, properties[key], root, f"{path}.{key}", errors)
            elif isinstance(schema.get("additionalProperties"), dict):
                _check(item, schema["additionalProperties"], root, f"{path}.{key}", errors)

    elif isinstance(value, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _check(item, item_schema, root, f"{path}[{index}]", errors)


def validate_against_schema(document: Any, schema_path: str) -> List[str]:
    """
    Validate a document against a JSON Schema file.

    Supports the subset of JSON Schema used by the YakHack contracts (type,
    required, properties, items, additionalProperties and local $ref), so no
    external validator dependency is needed.

    Returns:
        A list of human-readable violations; empty means the document conforms.
    """
    with Path(schema_path).open("r", encoding="utf-8") as handle:
        schema = json.load(handle)

    errors: List[str] = []
    _check(document, schema, schema, "$", errors)
    return errors


def validate_speaker_outputs(document: Dict[str, Any], schema_path: Optional[str] = None) -> List[str]:
    """
    Validate a speakers/episode_speakers/audit snapshot against its contract.
    """
    return validate_against_schema(document, schema_path or SPEAKER_OUTPUTS_SCHEMA)


def assert_speaker_outputs_valid(document: Dict[str, Any], schema_path: Optional[str] = None) -> None:
    errors = validate_speaker_outputs(document, schema_path)
    if errors:
        raise ContractViolation("; ".join(errors))
