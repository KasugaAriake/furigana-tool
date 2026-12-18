"""Yu-Gi-Oh! Japanese Furigana Tool core package."""

from .engine import (
    AnnotationResult,
    FuriganaEngine,
    annotate,
    strip_furigana,
    to_ruby_html,
)
from .custom_dict import (
    DEFAULT_CUSTOM_DICT_PATH,
    load_custom_dict,
    save_custom_dict,
    parse_ruby_notation,
)

__all__ = [
    "AnnotationResult",
    "FuriganaEngine",
    "annotate",
    "strip_furigana",
    "to_ruby_html",
    "DEFAULT_CUSTOM_DICT_PATH",
    "load_custom_dict",
    "save_custom_dict",
    "parse_ruby_notation",
]
