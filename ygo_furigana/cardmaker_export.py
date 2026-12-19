"""Exporter from MDPro3 DIY Studio pack/card JSON to YGOCardMaker JSON format.

Verified against `D:\\Cardmaker\\Batch\\cardmaker_batch.py` and user reference
exports (`星光之吉米奈.json`, `星月之吉米奈 永恒誓约.json`).
"""

from __future__ import annotations

import base64
import copy
import json
import os
import re
import struct
import zlib
from typing import Any, Dict, List, Optional, Tuple

from .engine import FuriganaEngine
from .ygo_cn2jp import load_cn2jp_dict, translate_cn_to_jp

# Default MDPro3 DIY Studio packs directory
DEFAULT_STUDIO_PACKS_DIR = r"D:\Project\mdpro3-diy-studio\workspace\packs"

# Attribute bitmask -> YGOCardMaker attribute character
ATTR_MAP: Dict[int, str] = {
    1: "地",
    2: "水",
    4: "炎",
    8: "风",
    16: "光",
    32: "暗",
    64: "神",
}

# Link marker bitmask order -> 8-element `link_status` array (↖ ↑ ↗ ← → ↙ ↓ ↘)
LINK_ARROW_BITS: Tuple[int, ...] = (64, 128, 256, 8, 32, 1, 2, 4)

# YGOPro race bitmask -> YGOCardMaker race dropdown index
# Verified: 0x1000000 (Cyberse / 电子界族) == 22 in both user reference JSONs.
RACE_BIT_TO_MAKER_INDEX: Dict[int, int] = {
    0x1: 0,         # 战士族
    0x2: 1,         # 魔法师族
    0x4: 2,         # 天使族
    0x8: 3,         # 恶魔族
    0x10: 4,        # 不死族
    0x20: 5,        # 机械族
    0x40: 6,        # 水族
    0x80: 7,        # 炎族
    0x100: 8,       # 岩石族
    0x200: 9,       # 鸟兽族
    0x400: 10,      # 植物族
    0x800: 11,      # 昆虫族
    0x1000: 12,     # 雷族
    0x2000: 13,     # 龙族
    0x4000: 14,     # 兽族
    0x8000: 15,     # 兽战士族
    0x10000: 16,    # 恐龙族
    0x20000: 17,    # 鱼族
    0x40000: 18,    # 海龙族
    0x80000: 19,    # 爬虫类族
    0x100000: 20,   # 念动力族
    0x800000: 21,   # 幻龙族
    0x1000000: 22,  # 电子界族 (verified!)
    0x2000000: 23,  # 幻想魔族
    0x200000: 24,   # 幻神兽族
    0x400000: 25,   # 创造神族
}

# Template policy presets
TEMPLATE_POLICIES: Dict[str, str] = {
    "series8_link_modern": "默认：连接=现代 / 灵摆=第9期 / 其余=第8期",
    "modern": "全部使用现代卡模（template=0）",
    "series8": "全部使用第8期卡模（template_index=4）",
    "series9": "全部使用第9期卡模（template_index=5）",
    "series10": "全部使用第10期卡模（template_index=6）",
}

def _make_placeholder_png_b64(w: int = 16, h: int = 16, rgba: Tuple[int, int, int, int] = (242, 243, 246, 255)) -> str:
    """Create a tiny valid RGBA PNG (base64) so YGOCardMaker never crashes on empty image."""
    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    ihdr = struct.pack("!IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")
    return base64.b64encode(png_bytes).decode("ascii")


# Tiny ~112-byte valid blank PNG placeholder (YGOCardMaker crashes if "image" is "")
BLANK_PLACEHOLDER_PNG_B64: str = _make_placeholder_png_b64()

# Shared base template matching user's exact gold-title OCG style
_BASE_COMMON: Dict[str, Any] = {
    "name": "",
    "card_type": 0,
    "language": 2,
    "tc_type": 0,
    "translation": 0,
    "mt_type": 0,
    "color_flag": True,
    "color_option": 0,
    "title_color": [0, 0, 0],
    "color_advanced_activated": True,
    "mix_mode_flag": True,
    "mix_option": 1,
    "outline_enabled": True,
    "outline_enabled_c": True,
    "outline_color": [0, 0, 0],
    "outline_color_c": [0, 0, 0],
    "outline_thickess": 4,
    "outline_thickess_c": 4,
    "shadow_flag": True,
    "shadow_flag_c": True,
    "shadow_color": [0, 0, 0],
    "shadow_color_c": [0, 0, 0],
    "shadow_blur_size": 5,
    "shadow_blur_size_c": 4,
    "shadow_x_offset": 1,
    "shadow_x_offset_c": 1,
    "shadow_y_offset": 1,
    "shadow_y_offset_c": 1,
    "gradient_flag": True,
    "gradient_flag_c": True,
    "single_color": [0, 0, 0],
    "single_color_c": [240, 0, 0],
    "gradient_process_flag": [True, True, True, True, True, True],
    "gradient_process_flag_c": [True, True, True, True, True, True],
    "gradient_process_pos": [0, 0.23, 0.42, 0.52, 0.73, 1],
    "gradient_process_pos_c": [0, 0.23, 0.42, 0.52, 0.73, 1],
    "gradient_process_r": [255, 255, 255, 181, 255, 255],
    "gradient_process_r_c": [255, 255, 255, 181, 255, 255],
    "gradient_process_g": [220, 255, 220, 129, 220, 220],
    "gradient_process_g_c": [220, 255, 220, 129, 220, 220],
    "gradient_process_b": [0, 255, 0, 0, 0, 0],
    "gradient_process_b_c": [0, 255, 0, 0, 0, 0],
    "race": 22,
    "call_way": 1,
    "extra1": 0,
    "extra2": 0,
    "level": 1,
    "rank": 8,
    "attribute": "光",
    "ATK": "0",
    "DEF": "0",
    "cn_atk_def_flag": False,
    "link_status": [False, False, False, False, False, False, False, False],
    "effect_text": "",
    "lb_text": "",
    "lb_level": "",
    "text_sizeable": False,
    "text_size_change": 0,
    "text_weightable": False,
    "text_weight_change": 0,
    "cardpass": "",
    "cardpack": "",
    "holo": 0,
    "copyright": 0,
    "rare": 0,
    "watermark": 0,
    "cardpass_vis": True,
    "cardpack_vis": True,
    "holo_vis": False,
    "copyright_vis": False,
    "local_source_flag": False,
    "local_source_folder": "",
    "round_corner": True,
    "detail_custom_toggle": False,
    "detail_custom_text": "戰士族",
    "attr_hide": True,
    "full_effect": False,
    "LB_ratio": 0,
    "LB_Zack": False,
    "name_align": 0,
    "first_line_compress": False,
    "text_horizontal_align": 0,
    "text_vertical_align": 0,
    "text_lineheight_mode": 0,
    "text_line_height": 100,
    "text_letter_spacing": 0,
    "image": BLANK_PLACEHOLDER_PNG_B64,
    "free_text_visible": [False, False, False, False, False],
    "free_text_textFont": [0, 0, 0, 0, 0],
    "free_text_color": ["#000000", "#000000", "#000000", "#000000", "#000000"],
    "free_text_text": ["自定义文本1", "自定义文本2", "自定义文本3", "自定义文本4", "自定义文本5"],
    "free_text_x": [0, 0, 0, 0, 0],
    "free_text_y": [0, 0, 0, 0, 0],
    "free_text_scale": [100, 100, 100, 100, 100],
    "HD_img_flag": 0,
    "output_format": 0,
    "output_name": 0,
}


def resolve_template_mode(card_type_bits: int, policy: str = "series8_link_modern") -> Tuple[str, int]:
    """Return `('modern', 0)` or `('past', template_index)` for a card."""
    is_link = bool(card_type_bits & 0x4000000)
    is_pend = bool(card_type_bits & 0x1000000)
    if policy == "modern":
        return ("modern", 0)
    if policy == "series8":
        return ("modern", 0) if is_link else ("past", 4)
    if policy == "series9":
        return ("modern", 0) if is_link else ("past", 5)
    if policy == "series10":
        return ("modern", 0) if is_link else ("past", 6)
    # Default: series8_link_modern
    if is_link:
        return ("modern", 0)
    if is_pend:
        return ("past", 5)  # Series 9
    return ("past", 4)      # Series 8


def describe_card_category(card_type_bits: int) -> str:
    """Human-readable Chinese card category badge for UI."""
    if card_type_bits & 0x2:
        for bit, label in (
            (0x10000, "速攻魔法"), (0x20000, "永续魔法"), (0x40000, "装备魔法"),
            (0x80000, "场地魔法"), (0x80, "仪式魔法"),
        ):
            if card_type_bits & bit:
                return label
        return "通常魔法"
    if card_type_bits & 0x4:
        for bit, label in ((0x20000, "永续陷阱"), (0x100000, "反击陷阱")):
            if card_type_bits & bit:
                return label
        return "通常陷阱"
    parts: List[str] = []
    if card_type_bits & 0x4000000:
        parts.append("连接")
    elif card_type_bits & 0x800000:
        parts.append("超量")
    elif card_type_bits & 0x2000:
        parts.append("同调")
    elif card_type_bits & 0x40:
        parts.append("融合")
    elif card_type_bits & 0x80:
        parts.append("仪式")
    if card_type_bits & 0x1000000:
        parts.append("灵摆")
    if card_type_bits & 0x1000:
        parts.append("调整")
    if card_type_bits & 0x2000000:
        parts.append("特殊召唤")
    if not parts:
        parts.append("效果" if (card_type_bits & 0x20) else "通常")
    return "·".join(parts) + "怪兽"


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", (name or "card").strip()) or "card"


def convert_studio_card(
    card: Dict[str, Any],
    *,
    pack_name: str = "DIY",
    index: int = 1,
    template_policy: str = "series8_link_modern",
    furigana_engine: Optional[FuriganaEngine] = None,
    cn2jp_names: Optional[Dict[str, str]] = None,
    custom_jp_text: Optional[str] = None,
    custom_jp_pend_text: Optional[str] = None,
    custom_annotated_text: Optional[str] = None,
    custom_annotated_pend_text: Optional[str] = None,
    custom_name: Optional[str] = None,
    custom_cardpack: Optional[str] = None,
    image_b64: Optional[str] = None,
    per_char: bool = True,
    annotate_quotes: bool = True,
    annotate_abbrevs: bool = True,
    annotate_lp: bool = False,
) -> Dict[str, Any]:
    """Convert one DIY Studio card dict into a YGOCardMaker-compatible JSON dict + metadata."""
    t = int(card.get("type", 0x21))
    kind = {1: 0, 2: 1, 4: 2}.get(t & 7, 0)
    is_extra_deck = kind == 0 and bool(t & (0x40 | 0x2000 | 0x800000 | 0x4000000))

    engine = furigana_engine or FuriganaEngine()
    name_map = load_cn2jp_dict() if cn2jp_names is None else cn2jp_names

    cn_desc = str(card.get("desc", "") or "")
    cn_pend = str(card.get("pend_desc", "") or "")

    # 1. Translate CN -> JP (unless user provided manual JP text)
    jp_text = (
        custom_jp_text
        if custom_jp_text is not None
        else translate_cn_to_jp(cn_desc, name_map=name_map, is_extra_deck=is_extra_deck)
    )
    jp_pend = (
        custom_jp_pend_text
        if custom_jp_pend_text is not None
        else (translate_cn_to_jp(cn_pend, name_map=name_map, is_extra_deck=False) if cn_pend else "")
    )

    # 2. Annotate JP with Furigana (unless user already supplied final annotated text)
    if custom_annotated_text is not None:
        ann_res = engine.annotate(
            custom_annotated_text,
            per_char=per_char,
            annotate_quotes=annotate_quotes,
            annotate_abbrevs=annotate_abbrevs,
            annotate_lp=annotate_lp,
        )
        effect_annotated = custom_annotated_text
        fallback_hits = ann_res.fallback_hits
        unknown_kanji = ann_res.unknown_kanji
    else:
        ann_res = engine.annotate(
            jp_text,
            per_char=per_char,
            annotate_quotes=annotate_quotes,
            annotate_abbrevs=annotate_abbrevs,
            annotate_lp=annotate_lp,
        )
        effect_annotated = ann_res.text
        fallback_hits = ann_res.fallback_hits
        unknown_kanji = ann_res.unknown_kanji

    if custom_annotated_pend_text is not None:
        pend_annotated = custom_annotated_pend_text
    elif jp_pend:
        pend_annotated = engine.annotate(
            jp_pend,
            per_char=per_char,
            annotate_quotes=annotate_quotes,
            annotate_abbrevs=annotate_abbrevs,
            annotate_lp=annotate_lp,
        ).text
    else:
        pend_annotated = ""

    # 3. Assemble YGOCardMaker JSON
    maker = copy.deepcopy(_BASE_COMMON)
    tpl_kind, tpl_val = resolve_template_mode(t, template_policy)
    if tpl_kind == "past":
        maker["template_index"] = tpl_val
        maker["ATK_DEF_style_index"] = 0
        maker["only_img"] = False
    else:
        maker["template"] = tpl_val
        maker["overframe"] = False

    card_name = custom_name if custom_name is not None else str(card.get("name", ""))
    cardpack = (
        custom_cardpack
        if custom_cardpack is not None
        else str(card.get("cardpack") or f"{pack_name.upper()}-JP{index:03d}")
    )

    maker["name"] = card_name
    maker["card_type"] = kind
    maker["effect_text"] = effect_annotated
    maker["cardpass"] = str(card.get("id", "")).zfill(8)
    maker["cardpack"] = cardpack
    maker["image"] = BLANK_PLACEHOLDER_PNG_B64 if image_b64 is None else image_b64

    # Title base color: white for Spell / Trap / Xyz / Link, black otherwise
    if kind != 0 or (t & (0x800000 | 0x4000000)):
        maker["title_color"] = [255, 255, 255]
    else:
        maker["title_color"] = [0, 0, 0]

    if kind != 0:
        # Spell or Trap
        mt_rules = (
            (0x10000, 6),   # 速攻
            (0x20000, 1),   # 永续
            (0x40000, 2),   # 装备
            (0x80000, 4),   # 场地
            (0x100000, 5),  # 反击
            (0x80, 3),      # 仪式
        )
        maker["mt_type"] = next((code for bit, code in mt_rules if t & bit), 0)
    else:
        # Monster
        race_bits = int(card.get("race", 0x1000000) or 0x1000000)
        maker["race"] = RACE_BIT_TO_MAKER_INDEX.get(race_bits, 22)
        attr_bits = int(card.get("attribute", 16) or 16)
        maker["attribute"] = ATTR_MAP.get(attr_bits, "光")

        frame_rules = (
            (0x4000000, 7),  # Link
            (0x800000, 5),   # Xyz
            (0x2000, 4),     # Synchro
            (0x40, 2),       # Fusion
            (0x80, 3),       # Ritual
            (0x4000, 6),     # Token
        )
        call_way = next((code for bit, code in frame_rules if t & bit), 1 if (t & 0x20) else 0)
        maker["call_way"] = call_way

        mod_rules = (
            (0x1000000, 9),  # Pendulum
            (0x1000, 2),     # Tuner
            (0x800, 3),      # Union
            (0x200, 4),      # Spirit
            (0x200000, 5),   # Flip
            (0x2000000, 6),  # Special Summon
            (0x400, 7),      # Gemini
            (0x400000, 8),   # Toon
        )
        extras = [code for bit, code in mod_rules if t & bit]
        if call_way >= 2 and (t & 0x10) and not (t & 0x20):
            extras.append(1)
        extras = (extras + [0, 0])[:2]
        maker["extra1"] = extras[0]
        maker["extra2"] = extras[1]

        lv = int(card.get("level", 1) or 1)
        maker["level"] = lv
        maker["rank"] = lv

        def fmt_stat(key: str) -> str:
            val = card.get(key, 0)
            if card.get(key + "_question") or val in (-2, "?"):
                return "?"
            return str(val)

        maker["ATK"] = fmt_stat("atk")
        maker["DEF"] = fmt_stat("def")

        if call_way == 7:
            lm = int(card.get("link_markers", 0) or 0)
            maker["link_status"] = [bool(lm & bit) for bit in LINK_ARROW_BITS]
        else:
            maker["link_status"] = [False] * 8

        if t & 0x1000000:
            maker["lb_level"] = str(card.get("lscale", 0))
            maker["lb_text"] = pend_annotated

    tpl_label = "现代卡模" if tpl_kind == "modern" else f"第{({4:8, 5:9, 6:10}.get(tpl_val, tpl_val))}期卡模"

    return {
        "id": int(card.get("id", 0) or 0),
        "cn_name": str(card.get("name", "")),
        "category": describe_card_category(t),
        "template_label": tpl_label,
        "cardpack": cardpack,
        "filename": f"{sanitize_filename(card_name)}.json",
        "cn_desc": cn_desc,
        "cn_pend_desc": cn_pend,
        "jp_text": jp_text,
        "jp_pend_text": jp_pend,
        "annotated_text": effect_annotated,
        "annotated_pend_text": pend_annotated,
        "fallback_hits": fallback_hits,
        "unknown_kanji": unknown_kanji,
        "maker_json": maker,
    }


def list_studio_packs(packs_dir: str = DEFAULT_STUDIO_PACKS_DIR) -> List[Dict[str, Any]]:
    """List available MDPro3 DIY Studio pack JSON files."""
    if not os.path.isdir(packs_dir):
        return []
    result: List[Dict[str, Any]] = []
    for fname in sorted(os.listdir(packs_dir)):
        if not fname.lower().endswith(".json"):
            continue
        full = os.path.join(packs_dir, fname)
        try:
            with open(full, "r", encoding="utf-8") as f:
                data = json.load(f)
            cards = data.get("cards") if isinstance(data, dict) else None
            if not isinstance(cards, list):
                continue
            result.append(
                {
                    "pack_name": str(data.get("pack_name") or os.path.splitext(fname)[0]),
                    "path": full,
                    "card_count": len(cards),
                }
            )
        except (OSError, json.JSONDecodeError):
            continue
    return result


def load_studio_pack(pack_name_or_path: str, packs_dir: str = DEFAULT_STUDIO_PACKS_DIR) -> Dict[str, Any]:
    """Load a DIY Studio pack JSON by pack name or file path."""
    if os.path.isfile(pack_name_or_path):
        target = pack_name_or_path
    else:
        stem = pack_name_or_path[:-5] if pack_name_or_path.lower().endswith(".json") else pack_name_or_path
        target = os.path.join(packs_dir, f"{stem}.json")
    with open(target, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        raise ValueError(f"无效的工坊卡包 JSON：{target}")
    return data
