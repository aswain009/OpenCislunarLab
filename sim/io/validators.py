# Schema validators
from __future__ import annotations
from jsonschema import Draft202012Validator
import json, pathlib

def _schema(path: str) -> dict:
    p = pathlib.Path(path)
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)

def validate(instance: dict, schema_path: str) -> None:
    schema = _schema(schema_path)
    Draft202012Validator(schema).validate(instance)


