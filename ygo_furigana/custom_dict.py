"""Custom user dictionary persistence and notation helpers."""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CUSTOM_DICT_PATH = os.path.join(BASE_DIR, "data", "custom_dict.json")

RUBY_TOKEN_RE = re.compile(r"\[([^\[\]\(\)]+)\(([^\[\]\(\)]+)\)\]")
KANJI_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf々〆ヵヶ]")


def parse_ruby_notation(notation: str) -> List[Tuple[str, Optional[str]]]:
    """Parse a notation string like '[白(はく)][辰(しん)]' or '[星月(ジェミニ)]'
    into a list of (surface, reading_or_None) segments.
    """
    segments: List[Tuple[str, Optional[str]]] = []
    pos = 0
    for m in RUBY_TOKEN_RE.finditer(notation):
        if m.start() > pos:
            for ch in notation[pos:m.start()]:
                segments.append((ch, None))
        segments.append((m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(notation):
        for ch in notation[pos:]:
            segments.append((ch, None))
    return segments


def format_custom_value(surface: str, value: str) -> List[Tuple[str, Optional[str]]]:
    """Convert a custom dictionary value into (base, reading) segments.

    Supported value formats:
    1. Explicit ruby notation: '[白(はく)][辰(しん)]' or '[星月(ジェミニ)]' or '[離(はな)]れた'
    2. Plain reading string (no brackets): 'ジェミニ' -> [(surface, 'ジェミニ')]
    """
    value = value.strip()
    if not value:
        return [(ch, None) for ch in surface]
    if "[" in value and "(" in value and RUBY_TOKEN_RE.search(value):
        return parse_ruby_notation(value)
    return [(surface, value)]


def load_custom_dict(path: Optional[str] = None) -> Dict[str, str]:
    """Load custom dictionary mapping surface -> ruby notation or reading."""
    target = path or DEFAULT_CUSTOM_DICT_PATH
    if not os.path.isfile(target):
        return {}
    try:
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    if isinstance(data, dict):
        if "entries" in data and isinstance(data["entries"], dict):
            return {str(k): str(v) for k, v in data["entries"].items() if str(k).strip()}
        return {
            str(k): str(v)
            for k, v in data.items()
            if not str(k).startswith("_") and isinstance(v, str) and str(k).strip()
        }
    return {}


def save_custom_dict(entries: Dict[str, str], path: Optional[str] = None) -> str:
    """Persist custom dictionary to JSON."""
    target = path or DEFAULT_CUSTOM_DICT_PATH
    os.makedirs(os.path.dirname(target), exist_ok=True)
    cleaned = {
        str(k).strip(): str(v).strip()
        for k, v in entries.items()
        if str(k).strip() and str(v).strip()
    }
    payload = {
        "_comment": "自定义词典：键为日文原文词条，值为 [漢字(よみ)] 格式或整体注音（如 ジェミニ）。会优先于内置游戏王词典生效。",
        "entries": dict(sorted(cleaned.items(), key=lambda kv: (-len(kv[0]), kv[0]))),
    }
    with open(target, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return target
