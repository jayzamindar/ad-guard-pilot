"""OpenAPI 3.0 schema sanitization for Gemini structured output (responseSchema)."""

from __future__ import annotations

import copy
from typing import Any

ALLOWED_GEMINI_FIELDS: frozenset[str] = frozenset(
    {
        "type",
        "description",
        "nullable",
        "enum",
        "properties",
        "items",
        "required",
        "title",
    }
)


def _resolve_refs(node: Any, defs: dict[str, Any]) -> Any:
    """Recursively inline $ref pointers from $defs."""
    if isinstance(node, list):
        return [_resolve_refs(item, defs) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        ref_target = str(node["$ref"])
        ref_name = ref_target.rsplit("/", 1)[-1]
        if ref_name in defs:
            resolved = copy.deepcopy(defs[ref_name])
            merged = {k: v for k, v in node.items() if k != "$ref"}
            resolved.update(merged)
            return _resolve_refs(resolved, defs)

    return {k: _resolve_refs(v, defs) for k, v in node.items()}


def _sanitize_node(node: Any, *, exclude_fields: frozenset[str]) -> Any:
    """Collapse anyOf nullable unions and strip unsupported Gemini schema keys."""
    if isinstance(node, list):
        return [_sanitize_node(item, exclude_fields=exclude_fields) for item in node]
    if not isinstance(node, dict):
        return node

    working = dict(node)

    # Collapse Pydantic v2 {"anyOf": [{"type": "..."}, {"type": "null"}]}
    if "anyOf" in working and isinstance(working["anyOf"], list):
        variants = working["anyOf"]
        non_null = [v for v in variants if not (isinstance(v, dict) and v.get("type") == "null")]
        has_null = len(non_null) < len(variants)
        if len(non_null) == 1 and isinstance(non_null[0], dict):
            collapsed = dict(non_null[0])
            for key, value in working.items():
                if key != "anyOf":
                    collapsed.setdefault(key, value)
            if has_null:
                collapsed["nullable"] = True
            working = collapsed

    was_object = working.get("type") == "object" or "additionalProperties" in working or "properties" in working

    cleaned: dict[str, Any] = {}
    for key, value in working.items():
        if key not in ALLOWED_GEMINI_FIELDS:
            continue
        if key == "properties" and isinstance(value, dict):
            filtered_props = {
                prop_name: _sanitize_node(prop_schema, exclude_fields=exclude_fields)
                for prop_name, prop_schema in value.items()
                if prop_name not in exclude_fields
            }
            cleaned["properties"] = filtered_props
        elif key == "required" and isinstance(value, list):
            filtered_req = [req for req in value if req not in exclude_fields]
            if filtered_req:
                cleaned["required"] = filtered_req
        elif key == "items":
            cleaned["items"] = _sanitize_node(value, exclude_fields=exclude_fields)
        else:
            cleaned[key] = value

    # Preserve {"type": "object"} for variable metadata mapping dicts (Protobuf C++ safety)
    if was_object and "type" not in cleaned:
        cleaned["type"] = "object"

    return cleaned


def clean_gemini_schema(
    schema: dict[str, Any],
    *,
    exclude_fields: tuple[str, ...] = ("execution_payload",),
) -> dict[str, Any]:
    """Sanitize a Pydantic JSON schema into Gemini OpenAPI 3.0 responseSchema."""
    copied = copy.deepcopy(schema)
    defs = copied.pop("$defs", {})
    if not isinstance(defs, dict):
        defs = {}
    inlined = _resolve_refs(copied, defs)
    sanitized = _sanitize_node(inlined, exclude_fields=frozenset(exclude_fields))
    if not isinstance(sanitized, dict):
        return {"type": "object"}
    return sanitized
