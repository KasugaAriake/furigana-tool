"""Yu-Gi-Oh! Chinese (K-Language) -> Japanese OCG effect text translator.

Pure Python, offline, deterministic phrase/clause-level SVO -> SOV translator
tailored for Yu-Gi-Oh! PSCT (Konami Japanese OCG wording).
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CN2JP_DICT_PATH = os.path.join(BASE_DIR, "data", "cn2jp_dict.json")

# Default archetype / term overrides inside 「...」 quotes
DEFAULT_QUOTE_MAP: Dict[str, str] = {
    "吉米奈": "ジェミナイ",
    "极其": "キワメテ",
}

RACE_CN2JP: Dict[str, str] = {
    "电子界族": "サイバース族",
    "魔法师族": "魔法使い族",
    "念动力族": "サイキック族",
    "不死族": "アンデット族",
    "龙族": "ドラゴン族",
    "幻想魔族": "幻想魔族",
    "幻神獣族": "幻神獣族",
    "幻神兽族": "幻神獣族",
    "创造神族": "創造神族",
    "兽战士族": "獣戦士族",
    "爬虫类族": "爬虫類族",
    "海龙族": "海竜族",
    "幻龙族": "幻竜族",
    "恐龙族": "恐竜族",
    "鸟兽族": "鳥獣族",
    "战士族": "戦士族",
    "机械族": "機械族",
    "岩石族": "岩石族",
    "植物族": "植物族",
    "昆虫族": "昆虫族",
    "天使族": "天使族",
    "恶魔族": "悪魔族",
    "兽族": "獣族",
    "鱼族": "魚族",
    "水族": "水族",
    "炎族": "炎族",
    "雷族": "雷族",
}

ATTR_CN2JP: Dict[str, str] = {
    "光属性": "光属性",
    "暗属性": "闇属性",
    "地属性": "地属性",
    "水属性": "水属性",
    "炎属性": "炎属性",
    "风属性": "風属性",
    "神属性": "神属性",
}

LOC_CN2JP: List[Tuple[str, str]] = [
    ("自己·对方除外状态", "自分・相手の除外状態"),
    ("自己·对方墓地", "自分・相手の墓地"),
    ("自己·对方场上", "自分・相手フィールド"),
    ("对方场上·手卡", "相手フィールド・手札"),
    ("自己手卡·场上（表侧表示）", "自分の手札・フィールド（表側表示）"),
    ("自己手卡·场上", "自分の手札・フィールド"),
    ("自己卡组·除外状态", "自分のデッキ・除外状態"),
    ("自己墓地·除外状态", "自分の墓地・除外状態"),
    ("自己卡组·墓地", "自分のデッキ・墓地"),
    ("自己手卡·墓地", "自分の手札・墓地"),
    ("卡组·除外状态", "デッキ・除外状態"),
    ("墓地·除外状态", "墓地・除外状態"),
    ("卡组·额外卡组", "デッキ・EXデッキ"),
    ("卡组·墓地", "デッキ・墓地"),
    ("手卡·墓地", "手札・墓地"),
    ("自己除外状态", "自分の除外状態"),
    ("对方除外状态", "相手の除外状態"),
    ("除外状态", "除外状態"),
    ("自己额外卡组", "自分のEXデッキ"),
    ("对方额外卡组", "相手のEXデッキ"),
    ("额外卡组", "EXデッキ"),
    ("自己卡组", "自分のデッキ"),
    ("对方卡组", "相手のデッキ"),
    ("卡组", "デッキ"),
    ("自己墓地", "自分の墓地"),
    ("对方墓地", "相手の墓地"),
    ("墓地", "墓地"),
    ("自己手卡", "自分の手札"),
    ("对方手卡", "相手の手札"),
    ("手卡", "手札"),
    ("自己场上", "自分フィールド"),
    ("对方场上", "相手フィールド"),
    ("场上", "フィールド"),
]

# General inline term replacements (applied longest-first inside noun phrases)
NP_TERMS: List[Tuple[str, str]] = sorted(
    [
        *RACE_CN2JP.items(),
        *ATTR_CN2JP.items(),
        ("所连接区的", "リンク先の"),
        ("所连接区", "リンク先"),
        ("这张卡以外的", "このカード以外の"),
        ("这张卡以外", "このカード以外"),
        ("调整以外的", "チューナー以外の"),
        ("调整以外", "チューナー以外"),
        ("魔法·陷阱卡", "魔法・罠カード"),
        ("魔法·陷阱", "魔法・罠"),
        ("连接怪兽", "Lモンスター"),
        ("同调怪兽", "Sモンスター"),
        ("超量怪兽", "Xモンスター"),
        ("灵摆怪兽", "Pモンスター"),
        ("融合怪兽", "融合モンスター"),
        ("仪式怪兽", "儀式モンスター"),
        ("效果怪兽", "効果モンスター"),
        ("通常怪兽", "通常モンスター"),
        ("怪兽的效果", "モンスターの効果"),
        ("怪兽效果", "モンスターの効果"),
        ("卡的效果", "カードの効果"),
        ("卡名不同的", "カード名が異なる"),
        ("卡名不同", "カード名が異なる"),
        ("表侧攻击表示", "表側攻撃表示"),
        ("表侧守備表示", "表側守備表示"),
        ("表侧守备表示", "表側守備表示"),
        ("裏侧守备表示", "裏側守備表示"),
        ("里侧守备表示", "裏側守備表示"),
        ("表侧表示的", "表側表示の"),
        ("表侧表示", "表側表示の"),
        ("里侧表示的", "裏側表示の"),
        ("里侧表示", "裏側表示"),
        ("攻击表示的", "攻撃表示の"),
        ("攻击表示", "攻撃表示"),
        ("守备表示的", "守備表示の"),
        ("守备表示", "守備表示"),
        ("连接召唤", "L召喚"),
        ("同调召唤", "S召喚"),
        ("超量召唤", "X召喚"),
        ("灵摆召唤", "P召喚"),
        ("融合召唤", "融合召喚"),
        ("仪式召唤", "儀式召喚"),
        ("特殊召唤", "特殊召喚"),
        ("通常召唤", "通常召喚"),
        ("反转召唤", "反転召喚"),
        ("连接素材", "L素材"),
        ("同调素材", "S素材"),
        ("超量素材", "X素材"),
        ("融合素材", "融合素材"),
        ("连接标记数总和", "リンクマーカーの数合計"),
        ("连接标记", "リンクマーカー"),
        ("怪兽", "モンスター"),
        ("调整", "チューナー"),
        ("魔法卡", "魔法カード"),
        ("陷阱卡", "罠カード"),
        ("魔法", "魔法"),
        ("陷阱", "罠"),
        ("以外的", "以外の"),
        ("以外", "以外"),
        ("以上的", "以上の"),
        ("以上", "以上"),
        ("以下的", "以下の"),
        ("以下", "以下"),
        ("原本攻击力", "元々の攻撃力"),
        ("原本守备力", "元々の守備力"),
        ("攻击力", "攻撃力"),
        ("守备力", "守備力"),
        ("等级合计为", "レベルの合計が"),
        ("等级", "レベル"),
        ("阶级", "ランク"),
        ("种类数量", "種類の数"),
        ("种类", "種類"),
        ("对象", "対象"),
        ("效果", "効果"),
        ("素材", "素材"),
        ("召唤", "召喚"),
        ("这张卡", "このカード"),
        ("那只怪兽", "そのモンスター"),
        ("那张卡", "そのカード"),
        ("那些卡", "それらのカード"),
        ("那些怪兽", "それらのモンスター"),
        ("卡", "カード"),
        ("自己的", "自分の"),
        ("对方的", "相手の"),
        ("自己", "自分"),
        ("对方", "相手"),
        ("的", "の"),
    ],
    key=lambda kv: -len(kv[0]),
)


def load_cn2jp_dict(path: Optional[str] = None) -> Dict[str, str]:
    """Load user CN->JP card/archetype name map."""
    target = path or DEFAULT_CN2JP_DICT_PATH
    if not os.path.isfile(target):
        return dict(DEFAULT_QUOTE_MAP)
    try:
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_QUOTE_MAP)
    raw = data.get("names", data) if isinstance(data, dict) else {}
    result: Dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if not str(k).startswith("_") and isinstance(v, str) and str(k).strip():
                result[str(k).strip()] = str(v).strip()
    return result


def save_cn2jp_dict(names: Dict[str, str], path: Optional[str] = None) -> str:
    """Persist CN->JP archetype/card name mappings."""
    target = path or DEFAULT_CN2JP_DICT_PATH
    os.makedirs(os.path.dirname(target), exist_ok=True)
    cleaned = {
        str(k).strip(): str(v).strip()
        for k, v in names.items()
        if str(k).strip() and str(v).strip()
    }
    payload = {
        "_comment": "中文到日文的系列字段/卡名映射，用于在翻译效果文本时替换「」内的字段名或卡名。",
        "names": dict(sorted(cleaned.items(), key=lambda kv: (-len(kv[0]), kv[0]))),
    }
    with open(target, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return target


class _QuoteProtector:
    """Protects `「...」` quoted names during grammar transformation."""

    def __init__(self, name_map: Dict[str, str]) -> None:
        self.name_map = name_map
        self.items: List[str] = []

    def protect(self, text: str) -> str:
        def repl(m: re.Match) -> str:
            inner = m.group(1)
            mapped = self.name_map.get(inner, inner)
            idx = len(self.items)
            self.items.append(f"「{mapped}」")
            return f"__Q{idx}__"

        return re.sub(r"「([^」]+)」", repl, text)

    def restore(self, text: str) -> str:
        for idx, val in enumerate(self.items):
            text = text.replace(f"__Q{idx}__", val)
        return text


def _translate_loc(loc: str) -> str:
    s = loc.strip()
    for cn, jp in LOC_CN2JP:
        if s == cn:
            return jp
    for cn, jp in LOC_CN2JP:
        s = s.replace(cn, jp)
    return s


def _translate_terms(text: str) -> str:
    """Translate standard YGO terms & level/ATK expressions inside a noun phrase."""
    s = text.strip()
    # Special compound phrases
    s = s.replace("和那只怪兽卡名不同的", "そのモンスターとはカード名が異なる")
    s = s.replace("和那张卡卡名不同的", "そのカードとはカード名が異なる")
    s = s.replace("卡名不同的", "カード名が異なる")
    s = re.sub(r"(\d+)星以下的?", r"レベル\1以下の", s)
    s = re.sub(r"(\d+)星以上的?", r"レベル\1以上の", s)
    s = re.sub(r"(\d+)星的?", r"レベル\1の", s)
    s = re.sub(r"等级(\d+)以外的?", r"レベル\1以外の", s)
    s = re.sub(r"等级(\d+)以下的?", r"レベル\1以下の", s)
    s = re.sub(r"等级(\d+)以上的?", r"レベル\1以上の", s)
    s = re.sub(r"等级(\d+)的?", r"レベル\1の", s)
    s = re.sub(r"攻击力(\d+)以下的?", r"攻撃力\1以下の", s)
    s = re.sub(r"攻击力(\d+)以上的?", r"攻撃力\1以上の", s)
    s = re.sub(r"原本攻击力(\d+)的?", r"元々の攻撃力が\1の", s)
    s = re.sub(r"等级合计为(\d+)的?", r"レベルの合計が\1になるように", s)

    # Locations (with optional 的)
    for cn, jp in LOC_CN2JP:
        s = s.replace(cn + "的", jp + "の")
        s = s.replace(cn, jp)

    # General terms
    for cn, jp in NP_TERMS:
        s = s.replace(cn, jp)

    # Clean duplicate particles like のの / のの
    s = re.sub(r"の{2,}", "の", s)
    s = s.replace("表側表示のカード", "表側表示カード")
    s = s.replace("表側表示のモンスター", "表側表示モンスター")
    s = s.replace("攻撃表示のモンスター", "攻撃表示モンスター")
    s = s.replace("守備表示のモンスター", "守備表示モンスター")
    s = s.replace("レベル4以下のサイバース族", "レベル4以下のサイバース族")
    s = s.replace("自分フィールドのの", "自分フィールドの")
    s = s.replace("自分のの", "自分の")
    s = s.replace("相手のの", "相手の")
    # Fix missing の after location before a noun/quote (but NOT before （） or particles)
    s = re.sub(
        r"(自分フィールド|相手フィールド|フィールド|自分の墓地|相手の墓地|墓地|自分の手札|相手の手札|手札|自分のデッキ|相手のデッキ|デッキ|EXデッキ|除外状態)(?=[^の・·、。をにがはへでと（(])",
        r"\1の",
        s,
    )
    # Insert の between モンスター and 種類の数
    s = s.replace("モンスター種類の数", "モンスターの種類の数")
    s = s.replace("カード種類の数", "カードの種類の数")
    s = s.replace("·", "・")
    # Fix missing の after 除外状態 etc. when followed by 「...」 placeholder __Q
    s = re.sub(r"(表側表示|裏側表示|攻撃表示|守備表示)の(?=の)", r"\1", s)
    s = re.sub(r"の{2,}", "の", s)
    return s


def _translate_np(phrase: str) -> str:
    """Translate a Chinese YGO noun phrase with quantifier reordering.

    Examples:
        '自己卡组·除外状态的1张「极其」魔法·陷阱卡'
            -> '自分のデッキ・除外状態の「キワメテ」魔法・罠カード1枚'
        '自己墓地1只4星以下的电子界族怪兽'
            -> '自分の墓地のレベル4以下のサイバース族モンスター1体'
        '包含自己除外状态卡在内的自己·对方除外状态的卡合计最多3张'
            -> '自分の除外状態のカードを含む、自分・相手の除外状態のカード合計3枚まで'
    """
    s = phrase.strip()

    # Special pattern: 包含A在内的B合计最多N张 / 最多N张
    m_incl = re.match(r"^包含(.+?)在内的(.+?)(合计)?最多(\d+)(张|只)$", s)
    if m_incl:
        a, b, gokei, num, unit = m_incl.groups()
        jp_unit = "枚" if unit == "张" else "体"
        prefix = "合計" if gokei else ""
        return f"{_translate_np(a)}を含む、{_translate_np(b)}{prefix}{num}{jp_unit}まで"

    # Special pattern: 包含X的Y (e.g. 包含连接怪兽的电子界族怪兽2只以上)
    m_inc2 = re.match(r"^包含(.+?)的(.+)$", s)
    if m_inc2:
        a, b = m_inc2.groups()
        return f"{_translate_np(a)}を含む{_translate_np(b)}"

    # Special pattern: A的B，合计为N的... -> levels summing to N
    m_lvsum = re.match(r"^(.+?)等级合计为(\d+)的(.+)$", s)
    if m_lvsum:
        loc_part, lv_num, mon_part = m_lvsum.groups()
        return f"レベルの合計が{lv_num}になるように{_translate_terms(loc_part)}の{_translate_terms(mon_part)}"

    # Trailing quantifier already at the end: X N只以上 / X N只 / X N张 / X最多N张
    m_tail = re.match(r"^(.+?)(合计)?(最多)?(\d+)(张|只)(以上|以下)?$", s)
    if m_tail:
        head, gokei, most, num, unit, bound = m_tail.groups()
        jp_unit = "枚" if unit == "张" else "体"
        q = f"{'合計' if gokei else ''}{num}{jp_unit}"
        if most:
            q += "まで"
        elif bound == "以上":
            q += "以上"
        elif bound == "以下":
            q += "以下"
        return _translate_terms(head) + q

    # Leading/middle quantifier: (optional loc/prefix)(的?)(合计?)(最多?)(N)(张|只)(的?)(rest)
    m_mid = re.match(r"^(.*?)(合计)?(最多)?(\d+)(张|只)的?(.+)$", s)
    if m_mid:
        pre, gokei, most, num, unit, rest = m_mid.groups()
        jp_unit = "枚" if unit == "张" else "体"
        q = f"{'合計' if gokei else ''}{num}{jp_unit}{'まで' if most else ''}"
        combined = _translate_terms((pre or "") + rest)
        return combined + q

    return _translate_terms(s)


def _translate_material_line(line: str) -> Optional[str]:
    """Translate Extra Deck summoning material lines (Link / Synchro / Fusion / Xyz)."""
    s = line.strip()
    # Synchro: X调整＋调整以外的Y
    if "＋" in s or "+" in s:
        parts = re.split(r"[＋+]", s)
        if any("调整" in p or "怪兽" in p for p in parts):
            return "＋".join(_translate_np(p) for p in parts)
    # Xyz: N星怪兽×M
    m_xyz = re.match(r"^(.+?)[×xX](\d+)(以上)?$", s)
    if m_xyz:
        base, cnt, more = m_xyz.groups()
        return f"{_translate_np(base)}×{cnt}{'以上' if more else ''}"
    # Link / simple material line (no period, ends with N只 / N只以上)
    if "。" not in s and re.search(r"\d+只(以上)?$", s):
        return _translate_np(s)
    return None


def _translate_header_sentence(sent: str) -> Optional[str]:
    """Translate OPT limits, rule clauses, and summoning conditions."""
    s = sent.strip()
    if not s:
        return ""

    # 这个卡名的①②的效果1回合各能使用1次
    m = re.match(r"^这个卡名的([①②③④]+)的?效果1回合(各能|只能)使用1次$", s)
    if m:
        nums, kind = m.groups()
        sore = "それぞれ" if kind == "各能" else ""
        return f"このカード名の{nums}の効果は{sore}1ターンに1度しか使用できない"

    # 这个卡名的效果1回合只能使用1次
    if s == "这个卡名的效果1回合只能使用1次":
        return "このカード名の効果は1ターンに1度しか使用できない"

    # 这个卡名的卡在1回合只能发动1张
    if s in ("这个卡名的卡在1回合只能发动1张", "这个卡名的卡1回合只能发动1张"):
        return "このカード名のカードは1ターンに1枚しか発動できない"

    # 这个卡名的①的方法的特殊召唤1回合只能有1次
    m = re.match(r"^这个卡名的([①②③])的方法的特殊召唤1回合只能有1次$", s)
    if m:
        return f"このカード名の{m.group(1)}の方法による特殊召喚は1ターンに1度しかできない"

    # 自己对「X」1回合只能有1次(连接|同调|特殊|...)召唤
    m = re.match(r"^自己对(__Q\d+__)1回合只能有1次(连接|同调|超量|融合|仪式|灵摆|特殊)?召唤$", s)
    if m:
        q, kind = m.groups()
        kmap = {
            "连接": "L召喚",
            "同调": "S召喚",
            "超量": "X召喚",
            "融合": "融合召喚",
            "仪式": "儀式召喚",
            "灵摆": "P召喚",
            "特殊": "特殊召喚",
            None: "召喚",
        }
        return f"自分は{q}を1ターンに1度しか{kmap[kind]}できない"

    # 这个卡名在规则上也当作「X」卡使用 / 这张卡在规则上也当作X使用
    m = re.match(r"^(这个卡名|这张卡)在规则上也当作(.+?)使用$", s)
    if m:
        subj = "このカード名は" if m.group(1) == "这个卡名" else "このカードは"
        return f"{subj}ルール上{_translate_terms(m.group(2))}としても扱う"

    # 这张卡不能通常召唤
    if s == "这张卡不能通常召唤":
        return "このカードは通常召喚できない"

    # 把...除外的场合才能从...特殊召唤
    m = re.match(r"^把(.+?)除外的场合才能从(.+?)特殊召唤$", s)
    if m:
        cond, loc = m.groups()
        # Handle level sum pattern specifically
        m_lv = re.match(r"^(.+?)等级合计为(\d+)的(.+)$", cond)
        if m_lv:
            loc_p, lv_n, mon_p = m_lv.groups()
            return (
                f"レベルの合計が{lv_n}になるように{_translate_terms(loc_p)}の"
                f"{_translate_terms(mon_p)}を除外した場合のみ{_translate_loc(loc)}から特殊召喚できる"
            )
        return f"{_translate_np(cond)}を除外した場合のみ{_translate_loc(loc)}から特殊召喚できる"

    return None


def _translate_condition_clause(clause: str) -> str:
    """Translate a Chinese activation/condition clause (before comma or 才能发动)."""
    c = clause.strip()
    if not c:
        return ""

    # Strip trailing 才能发动 / 发动 -> track verb ending
    ending = ""
    if c.endswith("才能发动"):
        c = c[:-4]
        ending = "発動できる"
    elif c.endswith("可以发动"):
        c = c[:-4]
        ending = "発動できる"
    elif c.endswith("发动"):
        c = c[:-2]
        ending = "発動する"

    def join_end(prefix: str, particle: str = "に") -> str:
        if not ending:
            return prefix
        if prefix.endswith(("て", "に", "で", "を", "ば")):
            return prefix + ending
        return prefix + particle + ending

    # Simple turn/phase timings
    timing_map = {
        "自己·对方回合": "自分・相手ターンに",
        "自己·对方的主要阶段": "自分・相手のメインフェイズに",
        "自己·对方主要阶段": "自分・相手のメインフェイズに",
        "自己主要阶段": "自分メインフェイズに",
        "自己的主要阶段": "自分メインフェイズに",
        "对方的主要阶段": "相手メインフェイズに",
        "对方主要阶段": "相手メインフェイズに",
        "自己战斗阶段开始时": "自分バトルフェイズ開始時に",
        "战斗阶段开始时": "バトルフェイズ開始時に",
        "结束阶段": "エンドフェイズに",
        "自己结束阶段": "自分エンドフェイズに",
        "对方结束阶段": "相手エンドフェイズに",
        "准备阶段": "スタンバイフェイズに",
    }
    if c in timing_map:
        return join_end(timing_map[c], "")

    # 只要这张卡在场上(攻击表示)?存在
    m = re.match(r"^只要这张卡在场上(攻击表示|守备表示)?存在$", c)
    if m:
        pos = f"{_translate_terms(m.group(1))}で" if m.group(1) else ""
        return f"このカードがフィールドに{pos}存在する限り"

    # 这张卡用X作为素材连接召唤的场合
    m = re.match(r"^这张卡用(.+?)作为素材(连接|同调|融合|超量)召唤的场合$", c)
    if m:
        mat, kind = m.groups()
        kmap = {"连接": "L召喚", "同调": "S召喚", "融合": "融合召喚", "超量": "X召喚"}
        return join_end(f"このカードが{_translate_np(mat)}を素材として{kmap[kind]}した場合")

    # 这张卡作为同调素材送去墓地的场合
    m = re.match(r"^这张卡作为(同调|连接|融合)素材送去墓地的场合$", c)
    if m:
        kmap = {"同调": "S素材", "连接": "L素材", "融合": "融合素材"}
        return join_end(f"このカードが{kmap[m.group(1)]}として墓地へ送られた場合")

    # 这张卡召唤·特殊召唤 / 连接召唤 / 同调召唤 / 除外 / 破坏 的场合
    m = re.match(
        r"^这张卡(召唤·特殊召唤|召唤|连接召唤|同调召唤|融合召唤|超量召唤|仪式召唤|特殊召唤|除外|被战斗破坏|被效果破坏|被战斗·效果破坏)的场合$",
        c,
    )
    if m:
        act_map = {
            "召唤·特殊召唤": "召喚・特殊召喚した",
            "召唤": "召喚した",
            "连接召唤": "L召喚した",
            "同调召唤": "S召喚した",
            "融合召唤": "融合召喚した",
            "超量召唤": "X召喚した",
            "仪式召唤": "儀式召喚した",
            "特殊召唤": "特殊召喚した",
            "除外": "除外された",
            "被战斗破坏": "戦闘で破壊された",
            "被效果破坏": "効果で破壊された",
            "被战斗·效果破坏": "戦闘・効果で破壊された",
        }
        return join_end(f"このカードが{act_map[m.group(1)]}場合")

    # 这张卡进行战斗的伤害计算后
    if c == "这张卡进行战斗的伤害计算后":
        return join_end("このカードが戦闘を行ったダメージ計算後")

    # (表侧表示的)?这张卡从场上离开的场合除外
    m = re.match(r"^(表侧表示的)?这张卡从场上离开的场合$", c)
    if m:
        pre = "表側表示の" if m.group(1) else ""
        return join_end(f"{pre}このカードがフィールドから離れた場合")

    # 这张卡是攻击表示的场合
    m = re.match(r"^这张卡是(攻击表示|守备表示)的场合$", c)
    if m:
        return f"このカードが{_translate_terms(m.group(1))}の場合"

    # 以X为对象
    m = re.match(r"^以(.+?)为对象$", c)
    if m:
        return join_end(f"{_translate_np(m.group(1))}を対象として", "")

    # 丢弃N张手卡
    m = re.match(r"^丢弃(\d+)张手卡$", c)
    if m:
        return join_end(f"手札を{m.group(1)}枚捨てて", "")

    # 从LOC把OBJ(除外|丢弃|送去墓地|解放)
    m = re.match(r"^从(.+?)把(.+?)(除外|丢弃|送去墓地|解放)$", c)
    if m:
        loc, obj, verb = m.groups()
        vmap = {"除外": "除外して", "丢弃": "捨てて", "送去墓地": "墓地へ送って", "解放": "リリースして"}
        return join_end(f"{_translate_loc(loc)}から{_translate_np(obj)}を{vmap[verb]}", "")

    # 把OBJ(解放|丢弃|除外|送去墓地)
    m = re.match(r"^把(.+?)(解放|丢弃|除外|送去墓地)$", c)
    if m:
        obj, verb = m.groups()
        vmap = {"解放": "リリースして", "丢弃": "捨てて", "除外": "除外して", "送去墓地": "墓地へ送って"}
        return join_end(f"{_translate_np(obj)}を{vmap[verb]}", "")

    # LOC没有OBJ存在(的场合)?
    m = re.match(r"^(.+?)没有(.+?)存在(的场合)?$", c)
    if m:
        loc, obj, cond = m.groups()
        suf = "場合" if cond else ""
        return join_end(f"{_translate_loc(loc)}に{_translate_np(obj)}が存在しない{suf}")

    # LOC有OBJ存在(的场合)?
    m = re.match(r"^(.+?)有(.+?)存在(的场合)?$", c)
    if m:
        loc, obj, cond = m.groups()
        suf = "場合" if cond else ""
        if not cond:
            return f"{_translate_loc(loc)}に{_translate_np(obj)}が存在し"
        return join_end(f"{_translate_loc(loc)}に{_translate_np(obj)}が存在する{suf}")

    # 对方把X发动时 / X发动时
    m = re.match(r"^对方把(.+?)发动时$", c)
    if m:
        return join_end(f"相手が{_translate_np(m.group(1))}を発動した時")
    m = re.match(r"^(.+?)发动时$", c)
    if m:
        return join_end(f"{_translate_np(m.group(1))}が発動した時")

    # X攻击的场合 / X向守备表示怪兽攻击的场合
    m = re.match(r"^(.+?)向守备表示怪兽攻击的场合$", c)
    if m:
        return f"{_translate_np(m.group(1))}が守備表示モンスターを攻撃した場合"
    m = re.match(r"^(.+?)攻击的场合$", c)
    if m:
        return f"{_translate_np(m.group(1))}が攻撃する場合"

    # 这个回合
    if c == "这个回合":
        return "このターン"

    # 可以根据X / 根据X
    m = re.match(r"^(?:可以)?根据(.+)$", c)
    if m:
        return f"{_translate_np(m.group(1))}によって"

    # 这张卡可以把X丢弃
    m = re.match(r"^这张卡可以把(.+?)丢弃$", c)
    if m:
        return f"このカードは{_translate_np(m.group(1))}を捨てて"

    # 包含这张卡的自己场上的怪兽作为连接素材
    m = re.match(r"^(.+?)作为(连接|同调|融合)素材$", c)
    if m:
        kmap = {"连接": "L素材", "同调": "S素材", "融合": "融合素材"}
        return f"{_translate_np(m.group(1))}を{kmap[m.group(2)]}として"

    return join_end(_translate_terms(c))


def _translate_action_sentence(sent: str) -> str:
    """Translate a Chinese effect resolution/continuous sentence to Japanese OCG."""
    s = sent.strip()
    if not s:
        return ""

    # Strip leading 那之后， / 那个场合，
    prefix = ""
    if s.startswith("那之后，"):
        prefix = "その後、"
        s = s[4:]
    elif s.startswith("那之后"):
        prefix = "その後、"
        s = s[3:]

    # Multi-clause comma-separated sentences
    if "，" in s:
        clauses = s.split("，")
        # Handle special two-clause continuous/effect pairs cleanly:
        # 1) "这个回合，..."
        if clauses[0] == "这个回合":
            return prefix + "このターン、" + _translate_action_sentence("，".join(clauses[1:]))
        # 2) "X攻击力上升N，不会被效果破坏"
        if len(clauses) == 2 and clauses[1] in ("不会被效果破坏", "不会被战斗破坏"):
            jp1 = _translate_action_sentence(clauses[0])
            if jp1.endswith("アップする"):
                jp1 = jp1[:-2] + "し"
            elif jp1.endswith("ダウンする"):
                jp1 = jp1[:-2] + "し"
            jp2 = "効果では破壊されない" if clauses[1] == "不会被效果破坏" else "戦闘では破壊されない"
            return prefix + jp1 + "、" + jp2
        # 3) "这张卡不会被效果破坏，对方不能把场上的这张卡作为效果对象"
        if len(clauses) == 2 and clauses[0] in ("这张卡不会被效果破坏", "这张卡不会被战斗破坏"):
            jp1 = "このカードは効果では破壊されず" if "效果" in clauses[0] else "このカードは戦闘では破壊されず"
            return prefix + jp1 + "、" + _translate_action_sentence(clauses[1])
        # 4) "场上的这张卡回到额外卡组，从额外卡组把..."
        if len(clauses) == 2 and clauses[0].endswith("回到额外卡组"):
            subj = clauses[0][:-6]
            return prefix + f"{_translate_np(subj)}をEXデッキに戻し、{_translate_action_sentence(clauses[1])}"
        # 5) "包含这张卡的...作为连接素材，把..."
        if len(clauses) == 2 and clauses[0].endswith("素材"):
            return prefix + f"{_translate_condition_clause(clauses[0])}、{_translate_action_sentence(clauses[1])}"
        # 6) "这张卡可以把...丢弃，从手卡特殊召唤"
        if len(clauses) == 2 and clauses[1].endswith("特殊召唤") and "丢弃" in clauses[0]:
            loc_m = re.match(r"^从(.+?)特殊召唤$", clauses[1])
            loc_jp = _translate_loc(loc_m.group(1)) + "から" if loc_m else ""
            return prefix + f"{_translate_condition_clause(clauses[0])}、{loc_jp}特殊召喚できる"
        # 7) "..., 这张卡可以从手卡特殊召唤"
        if clauses[-1] == "这张卡可以从手卡特殊召唤":
            conds = "、".join(_translate_condition_clause(x) for x in clauses[:-1])
            return prefix + f"{conds}、このカードは手札から特殊召喚できる"
        # 8) "..., 从以下效果选择1个发动"
        if clauses[-1].startswith("从以下效果选择1个"):
            conds = "、".join(_translate_condition_clause(x) for x in clauses[:-1])
            return prefix + f"{conds}、{_translate_action_sentence(clauses[-1])}"
        # 9) General: earlier clauses are conditions/timings, last clause is action/activation
        head_jp = [_translate_condition_clause(x) for x in clauses[:-1]]
        last = clauses[-1]
        if last.endswith(("才能发动", "可以发动", "发动")) and "不能把" not in last:
            tail_jp = _translate_condition_clause(last)
        else:
            tail_jp = _translate_action_sentence(last)
        # Join cleanly (avoid duplicate comma if a condition already ends with に/で/し)
        out = ""
        for idx, h in enumerate(head_jp):
            if idx > 0:
                out += "、"
            out += h
        if out and not out.endswith("、"):
            out += "、"
        return prefix + out + tail_jp

    # --- Single-clause sentences ---
    # 从以下效果选择1个适用 / 发动 (check BEFORE generic 发动 trigger!)
    if s == "从以下效果选择1个适用":
        return prefix + "以下の効果から1つを選択して適用する"
    if s == "从以下效果选择1个发动":
        return prefix + "以下の効果から1つを選択して発動できる"

    # Check if this single sentence is an activation trigger (e.g., "这张卡召唤的场合才能发动")
    if s.endswith(("才能发动", "可以发动")) or (s.endswith("发动") and not s.endswith("不能把卡的效果发动")):
        return prefix + _translate_condition_clause(s)

    # (表侧表示的)?这张卡从场上离开的场合除外
    m = re.match(r"^(表侧表示的)?这张卡从场上离开的场合除外$", s)
    if m:
        pre = "表側表示の" if m.group(1) else ""
        return prefix + f"{pre}このカードがフィールドから離れた場合に除外する"

    # 这个效果特殊召唤的怪兽从场上离开的场合除外
    if s == "这个效果特殊召唤的怪兽从场上离开的场合除外":
        return prefix + "この効果で特殊召喚したモンスターはフィールドから離れた場合に除外される"

    # 这个效果特殊召唤的怪兽效果无效化
    if s in ("这个效果特殊召唤的怪兽效果无效化", "这个效果特殊召唤的怪兽的效果无效化"):
        return prefix + "この効果で特殊召喚したモンスターの効果は無効化される"

    # 自己抽N张
    m = re.match(r"^自己抽(\d+)张$", s)
    if m:
        return prefix + f"自分は{m.group(1)}枚ドローする"

    # 这张卡可以直接攻击
    if s == "这张卡可以直接攻击":
        return prefix + "このカードは直接攻撃できる"

    # 这张卡变成守备表示 / 攻击表示
    m = re.match(r"^这张卡变成(守备表示|攻击表示)$", s)
    if m:
        return prefix + f"このカードを{_translate_terms(m.group(1))}にする"

    # 直到伤害步骤结束为止对方不能把卡的效果发动
    if s == "直到伤害步骤结束为止对方不能把卡的效果发动":
        return prefix + "相手はダメージステップ終了時までカードの効果を発動できない"

    # 给与对方为攻击力超过那个守备力的数值的2倍数值的战斗伤害
    if "超过那个守备力的数值的2倍" in s:
        return prefix + "その守備力を攻撃力が超えた分だけ相手に倍の戦闘ダメージを与える"

    # 这张卡战斗造成的对自己的伤害变成0
    if s in ("这张卡战斗造成的对自己的伤害变成0", "这张卡的战斗发生的对自己的战斗伤害变成0"):
        return prefix + "このカードの戦闘で発生する自分への戦闘ダメージは0になる"

    # 这张卡的攻击力上升作为连接素材的连接怪兽的连接标记数总和/数量合计×N
    m = re.match(r"^这张卡的攻击力上升作为连接素材的连接怪兽的连接标记(?:数总和|数量合计|的数量合计)×(\d+)$", s)
    if m:
        return prefix + f"このカードの攻撃力はL素材としたLモンスターのリンクマーカーの数合計×{m.group(1)}アップする"

    # (X)的?攻击力(·守备力)?上升N
    m = re.match(r"^(.+?)的?攻击力(·守备力)?上升(\d+)$", s)
    if m:
        subj, both, val = m.groups()
        stat = "攻撃力・守備力" if both else "攻撃力"
        return prefix + f"{_translate_np(subj)}の{stat}は{val}アップする"

    # (X)的攻击力直到回合结束时变成0
    m = re.match(r"^(.+?)的攻击力直到回合结束时?变成(\d+)$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}の攻撃力はターン終了時まで{m.group(2)}になる"

    # (X)的等级直到回合结束时变成N
    m = re.match(r"^(.+?)的等级直到回合结束时?变成(\d+)$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}のレベルはターン終了時まで{m.group(2)}になる"

    # (X)的效果直到回合结束(时)?无效
    m = re.match(r"^(.+?)的效果直到回合结束时?无效$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}の効果はターン終了時まで無効になる"

    # 那个(的?发动|的?效果)无效(并破坏|并除外)? / (X)的发动无效并(除外|破坏)
    m = re.match(r"^(.+?)(的?发动|的?效果)无效(并破坏|并除外)?$", s)
    if m:
        head, what, extra = m.groups()
        jp_what = "発動" if "发动" in what else "効果"
        if head == "那个":
            jp_head = "その"
        else:
            jp_head = _translate_np(head)
            if not jp_head.endswith("の"):
                jp_head += "の"
        if extra == "并破坏":
            return prefix + f"{jp_head}{jp_what}を無効にし破壊する"
        if extra == "并除外":
            return prefix + f"{jp_head}{jp_what}を無効にし除外する"
        return prefix + f"{jp_head}{jp_what}を無効にする"

    # X不会成为对方效果的对象 / 不会被效果破坏 / 不会被战斗破坏
    m = re.match(r"^(.+?)不会成为对方效果的对象$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}は相手の効果の対象にならない"
    m = re.match(r"^(.+?)不会被效果破坏$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}は効果では破壊されない"
    m = re.match(r"^(.+?)不会被战斗破坏$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}は戦闘では破壊されない"

    # 对方不能把X选为攻击对象 / 作为效果对象
    m = re.match(r"^对方不能把(.+?)(选为攻击对象|作为效果对象)$", s)
    if m:
        act = "攻撃対象に選択できない" if m.group(2) == "选为攻击对象" else "効果の対象にできない"
        return prefix + f"相手は{_translate_np(m.group(1))}を{act}"

    # 选对方场上·手卡1张卡回到卡组（从手卡是随机选）
    m = re.match(r"^选(.+?)回到卡组（从手卡是随机选）$", s)
    if m:
        return prefix + f"{_translate_np(m.group(1))}を選んでデッキに戻す（手札からはランダムに選ぶ）"

    # Optional wrapper: 可以(再)?...
    optional = False
    sarani = ""
    if s.startswith("可以再"):
        optional = True
        sarani = "さらに"
        s = s[3:]
    elif s.startswith("可以"):
        optional = True
        s = s[2:]

    def wrap_opt(jp: str) -> str:
        if not optional:
            return prefix + sarani + jp
        if jp.endswith("する"):
            return prefix + sarani + jp[:-2] + "できる"
        return prefix + sarani + jp + "事ができる"

    # 从LOC把OBJ(当作同调召唤)?(在...)?(特殊召唤|加入手卡|送去墓地|除外)
    m = re.match(
        r"^从(.+?)把(.+?)(当作同调召唤|当作连接召唤)?(?:在(这张卡的所连接区|自己场上))?(守备表示|攻击表示)?(特殊召唤|加入手卡|送去墓地|除外|在自己场上盖放)$",
        s,
    )
    if m:
        loc, obj, as_sum, dest, pos, verb = m.groups()
        parts = [f"{_translate_loc(loc)}から{_translate_np(obj)}を"]
        if dest == "这张卡的所连接区":
            parts.append("このカードのリンク先に")
        elif dest == "自己场上":
            parts.append("自分フィールドに")
        if pos:
            parts.append(f"{_translate_terms(pos)}で")
        if as_sum == "当作同调召唤":
            parts.append("S召喚扱いで")
        elif as_sum == "当作连接召唤":
            parts.append("L召喚扱いで")
        vmap = {
            "特殊召唤": "特殊召喚する",
            "加入手卡": "手札に加える",
            "送去墓地": "墓地へ送る",
            "除外": "除外する",
            "在自己场上盖放": "自分フィールドにセットする",
        }
        parts.append(vmap[verb])
        return wrap_opt("".join(parts))

    # 把X连接召唤
    m = re.match(r"^把(.+?)(连接召唤|同调召唤|融合召唤|超量召唤)$", s)
    if m:
        kmap = {"连接召唤": "L召喚する", "同调召唤": "S召喚する", "融合召唤": "融合召喚する", "超量召唤": "X召喚する"}
        return wrap_opt(f"{_translate_np(m.group(1))}を{kmap[m.group(2)]}")

    # (选|把)?OBJ + action verb
    m = re.match(
        r"^(?:选|把)?(.+?)(全部)?(在这张卡的所连接区特殊召唤|在自己场上盖放|守备表示特殊召唤|攻击表示特殊召唤|特殊召唤|加入手卡|里侧除外|除外|破坏|送去墓地|回到卡组·额外卡组|回到额外卡组|回到卡组)$",
        s,
    )
    if m:
        obj, all_flag, verb = m.groups()
        jp_obj = _translate_np(obj)
        if all_flag:
            jp_obj = f"{jp_obj}を全て"
        else:
            jp_obj = f"{jp_obj}を"
        vmap = {
            "在这张卡的所连接区特殊召唤": "このカードのリンク先に特殊召喚する",
            "在自己场上盖放": "自分フィールドにセットする",
            "守备表示特殊召唤": "守備表示で特殊召喚する",
            "攻击表示特殊召唤": "攻撃表示で特殊召喚する",
            "特殊召唤": "特殊召喚する",
            "加入手卡": "手札に加える",
            "里侧除外": "裏側で除外する",
            "除外": "除外する",
            "破坏": "破壊する",
            "送去墓地": "墓地へ送る",
            "回到卡组·额外卡组": "デッキ・EXデッキに戻す",
            "回到额外卡组": "EXデッキに戻す",
            "回到卡组": "デッキに戻す",
        }
        return wrap_opt(jp_obj + vmap[verb])

    return wrap_opt(_translate_terms(s))


def _translate_effect_body(body: str) -> str:
    """Translate a block of Chinese sentences (which may include ①②③ and ● bullets)."""
    # Split on numbered markers ①： ②： ③： ④： or bullets ● while preserving delimiters
    tokens = re.split(r"([①②③④]：|●)", body)
    out: List[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("①：", "②：", "③：", "④：", "●"):
            out.append(tok)
            i += 1
            continue
        if not tok:
            i += 1
            continue

        # Handle bullet prefix like `4种以上：`
        bullet_prefix = ""
        m_bul = re.match(r"^(\d+)(种|只|张|枚|体)(以上|以下)：(.*)$", tok)
        if m_bul:
            num, u, bnd, rest = m_bul.groups()
            umap = {"种": "種類", "只": "体", "体": "体", "张": "枚", "枚": "枚"}
            bullet_prefix = f"{num}{umap[u]}{'以上' if bnd == '以上' else '以下'}："
            tok = rest

        # Split into sentences by 。
        parts = tok.split("。")
        translated_sents: List[str] = []
        for idx, sent in enumerate(parts):
            if not sent.strip():
                if idx < len(parts) - 1:
                    translated_sents.append("")
                continue
            hdr = _translate_header_sentence(sent)
            if hdr is not None:
                translated_sents.append(hdr)
            else:
                translated_sents.append(_translate_action_sentence(sent))
        joined = "。".join(translated_sents)
        if tok.endswith("。") and not joined.endswith("。"):
            joined += "。"
        out.append(bullet_prefix + joined)
        i += 1
    return "".join(out)


def translate_cn_to_jp(
    cn_text: str,
    *,
    name_map: Optional[Dict[str, str]] = None,
    is_extra_deck: bool = False,
) -> str:
    """Translate Chinese Yu-Gi-Oh! card text into Japanese OCG text."""
    if not cn_text or not cn_text.strip():
        return ""

    effective_map = load_cn2jp_dict() if name_map is None else name_map
    protector = _QuoteProtector(effective_map)
    protected = protector.protect(cn_text.replace("\r\n", "\n"))

    lines = protected.split("\n")
    out_lines: List[str] = []

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            out_lines.append("")
            continue
        if idx == 0:
            mat = _translate_material_line(line)
            if mat is not None:
                out_lines.append(mat)
                continue
        out_lines.append(_translate_effect_body(line))

    # Extra Deck cards in OCG join the OPT restriction directly onto the ①②③ line
    # (Line 1: summoning materials, Line 2: OPT + ①：...②：...)
    if is_extra_deck and len(out_lines) >= 3 and "①：" in out_lines[2]:
        out_lines = [out_lines[0], out_lines[1] + out_lines[2], *out_lines[3:]]

    result = protector.restore("\n".join(out_lines))
    # Final cleanup of stray punctuation/spaces
    result = result.replace("·", "・")
    result = result.replace("。。", "。").replace("、、", "、").replace("：、", "：")
    result = result.replace("に、。", "に。").replace("て、発動できる", "て発動できる")
    return result
