from __future__ import annotations

import json
import os
from typing import Any, Dict

from runner.models import Episode


class SchemaGenerator:
    def __init__(self, output_path: str = "shared/contracts/runner_schema.json") -> None:
        self.output_path = output_path

    def build_schema(self, episode: Episode) -> Dict[str, Any]:
        document = episode.to_ui_document()
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "YakHack Runner Output",
            "type": "object",
            "required": ["episode", "segment", "summary"],
            "example": document,
            "properties": {
                "episode": {
                    "type": "object",
                    "additionalProperties": True,
                },
                "segment": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": True,
                    },
                },
                "summary": {
                    "type": "object",
                    "additionalProperties": True,
                },
            },
        }

    def write_schema(self, episode: Episode) -> Dict[str, Any]:
        schema = self.build_schema(episode)
        os.makedirs(os.path.dirname(self.output_path), exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as handle:
            json.dump(schema, handle, indent=2)
        return schema
