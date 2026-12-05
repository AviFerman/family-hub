"""Auto-detect which parser handles an uploaded file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from app.ingest import cal_poalim, hapoalim, isracard, max, poalim_card_totals
from app.ingest.base import ParseError, ParseResult

# Order matters: most specific detectors first.
PARSERS: list[ModuleType] = [isracard, max, cal_poalim, poalim_card_totals, hapoalim]

ALLOWED_SUFFIXES = {".xlsx", ".xls", ".pdf"}


def detect(path: Path) -> ModuleType | None:
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        return None
    for parser in PARSERS:
        try:
            if parser.detect(path):
                return parser
        except Exception:  # a detector must never crash the upload; try the next one
            continue
    return None


def parse_file(path: Path) -> ParseResult:
    parser = detect(path)
    if parser is None:
        raise ParseError("unknown file format")
    parse: Callable[[Path], ParseResult] = parser.parse
    return parse(path)
