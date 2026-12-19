"""Yu-Gi-Oh! Japanese Furigana & YGOCardMaker JSON Generator package."""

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
from .ygo_cn2jp import (
    DEFAULT_CN2JP_DICT_PATH,
    load_cn2jp_dict,
    save_cn2jp_dict,
    translate_cn_to_jp,
)
from .cardmaker_export import (
    BLANK_PLACEHOLDER_PNG_B64,
    DEFAULT_STUDIO_PACKS_DIR,
    TEMPLATE_POLICIES,
    convert_studio_card,
    list_studio_packs,
    load_studio_pack,
    resolve_template_mode,
    sanitize_filename,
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
    "DEFAULT_CN2JP_DICT_PATH",
    "load_cn2jp_dict",
    "save_cn2jp_dict",
    "translate_cn_to_jp",
    "BLANK_PLACEHOLDER_PNG_B64",
    "DEFAULT_STUDIO_PACKS_DIR",
    "TEMPLATE_POLICIES",
    "convert_studio_card",
    "list_studio_packs",
    "load_studio_pack",
    "resolve_template_mode",
    "sanitize_filename",
]
