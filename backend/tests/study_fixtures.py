"""Shared records for the verification study tests (see fixtures/study/README.md)."""
import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "study"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def package() -> dict:
    return load("pkg-2026-002.package.json")


def project_record() -> dict:
    return load("pkg-2026-002.project.json")


def horizon_tx() -> dict:
    return load("pkg-2026-002.horizon-tx.json")


def clone(value):
    return copy.deepcopy(value)
