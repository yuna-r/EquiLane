"""Publish a verified four-platform report, including failures and partial runs."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .canonical import atomic_write, dump_bytes, remove_completion_marker
from .errors import EquiLaneError, ValidationError


def write_pipeline(directory, metadata: dict, collect: Callable, render: Callable) -> dict:
    """Regenerate both languages and write the completion marker last."""
    root = Path(directory).resolve()
    if not root.is_dir():
        raise ValidationError("expected a directory with execution results")
    path = root / "pipeline-summary.json"
    remove_completion_marker(path)
    report = {"schema_version": 1, **metadata}
    try:
        report.update(collect(root))
    except (EquiLaneError, OSError, ValueError, KeyError, TypeError) as exc:
        report.update(status="incomplete", exit_code=2, error=str(exc))
    for language, filename in (("ja", "index.html"), ("en", "index.en.html")):
        atomic_write(root / filename, render(report, language).encode())
    atomic_write(path, dump_bytes(report, newline=True))
    return report
