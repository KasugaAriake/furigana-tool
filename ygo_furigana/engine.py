"""Core Yu-Gi-Oh! Japanese furigana annotation engine."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .custom_dict import (
    KANJI_CHAR_RE,
    RUBY_TOKEN_RE,
    format_custom_value,
    load_custom_dict,
)
from .ygo_dict import (
    ABBREV_READINGS,
    EX_ABBREV_SUFFIXES,
    GENERAL_KANJI_FALLBACK,
    LP_READINGS,
    SINGLE_ABBREV_SUFFIXES,
    SUMMON_CHAIN_PRECEDING,
    YGO_MAX_KEY_LEN,
    YGO_PARSED_DICT,
    YGO_SINGLE_KANJI,
)

# Characters that indicate we are in the middle of an ASCII/fullwidth English word
LATIN_LETTER_RE = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]")

# Full-width digits and uppercase letters -> half-width map
_FW_TABLE = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
)


@dataclass
class AnnotationResult:
    """Structured result returned by `FuriganaEngine.annotate`."""

    text: str
    ruby_html: str
    fallback_hits: List[Dict[str, str]] = field(default_factory=list)
    unknown_kanji: List[str] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)


def _is_kanji(ch: str) -> bool:
    return bool(KANJI_CHAR_RE.match(ch))


def _emit_segments(
    segments: List[Tuple[str, Optional[str]]],
    per_char: bool = True,
) -> str:
    """Format (base, reading_or_None) segments into `[base(reading)]` syntax.

    When `per_char` is True (default), each annotated segment is emitted directly,
    producing `[攻(こう)][撃(げき)][力(りょく)]`.
    When `per_char` is False, adjacent annotated kanji segments within the same
    matched dictionary entry are merged into `[攻撃力(こうげきりょく)]`.
    """
    if per_char:
        parts: List[str] = []
        for base, reading in segments:
            if reading:
                parts.append(f"[{base}({reading})]")
            else:
                parts.append(base)
        return "".join(parts)

    parts = []
    acc_base: List[str] = []
    acc_read: List[str] = []

    def flush() -> None:
        if acc_base:
            parts.append(f"[{''.join(acc_base)}({''.join(acc_read)})]")
            acc_base.clear()
            acc_read.clear()

    for base, reading in segments:
        if reading:
            acc_base.append(base)
            acc_read.append(reading)
        else:
            flush()
            parts.append(base)
    flush()
    return "".join(parts)


class FuriganaEngine:
    """Yu-Gi-Oh! Japanese effect-text furigana annotator."""

    def __init__(
        self,
        custom_dict: Optional[Dict[str, str]] = None,
        custom_dict_path: Optional[str] = None,
    ) -> None:
        if custom_dict is not None:
            raw_custom = custom_dict
        elif custom_dict_path is not None:
            raw_custom = load_custom_dict(custom_dict_path)
        else:
            raw_custom = load_custom_dict()

        self.custom_parsed: Dict[str, List[Tuple[str, Optional[str]]]] = {
            k: format_custom_value(k, v)
            for k, v in raw_custom.items()
            if k
        }
        self.custom_max_len: int = max(
            (len(k) for k in self.custom_parsed), default=0
        )

    def _match_abbrev(
        self, text: str, pos: int, annotate_lp: bool = False
    ) -> Optional[Tuple[int, str, str]]:
        """Try to match a Yu-Gi-Oh! abbreviation (EX, L, S, X, P, optional LP)
        at `text[pos:]`. Returns `(length, surface, reading)` or `None`.
        """
        # Must not be immediately preceded by a Latin letter
        if pos > 0 and LATIN_LETTER_RE.match(text[pos - 1]):
            return None

        # 2-char abbreviations first: EX / ＥＸ, optional LP / ＬＰ
        two = text[pos : pos + 2]
        if two in ("EX", "ＥＸ"):
            after = text[pos + 2 :]
            if not (after and LATIN_LETTER_RE.match(after[0])):
                if any(after.startswith(suf) for suf in EX_ABBREV_SUFFIXES):
                    return 2, two, ABBREV_READINGS[two]
        if annotate_lp and two in LP_READINGS:
            after = text[pos + 2 :]
            if not (after and LATIN_LETTER_RE.match(after[0])):
                return 2, two, LP_READINGS[two]

        # 1-char abbreviations: L / S / X / P (half-width & full-width)
        one = text[pos]
        if one in ABBREV_READINGS:
            after = text[pos + 1 :]
            if after and LATIN_LETTER_RE.match(after[0]):
                return None
            # Followed by standard YGO suffix (e.g. Lモンスター, L召喚, L素材, S・X)
            if any(after.startswith(suf) for suf in SINGLE_ABBREV_SUFFIXES):
                return 1, one, ABBREV_READINGS[one]
            # Or immediately preceded by a summon-type chain prefix like 「融合・S・X・L」
            before = text[max(0, pos - 4) : pos]
            if any(before.endswith(pre) for pre in SUMMON_CHAIN_PRECEDING):
                return 1, one, ABBREV_READINGS[one]
        return None

    def _annotate_plain_span(
        self,
        text: str,
        *,
        per_char: bool,
        annotate_abbrevs: bool,
        annotate_lp: bool,
        allow_builtin: bool,
        fallback_seen: Set[str],
        fallback_hits: List[Dict[str, str]],
        unknown_seen: Set[str],
        unknown_kanji: List[str],
        counters: Dict[str, int],
    ) -> str:
        out: List[str] = []
        n = len(text)
        i = 0

        while i < n:
            # 1. Preserve already-annotated `[base(reading)]` tokens (idempotency)
            if text[i] == "[":
                m = RUBY_TOKEN_RE.match(text, i)
                if m:
                    out.append(m.group(0))
                    counters["preserved"] += 1
                    i = m.end()
                    continue

            # 2. Custom Dictionary (highest priority, applies even inside 「...」)
            if self.custom_max_len > 0:
                matched_custom = False
                max_l = min(self.custom_max_len, n - i)
                for length in range(max_l, 0, -1):
                    sub = text[i : i + length]
                    if sub in self.custom_parsed:
                        out.append(_emit_segments(self.custom_parsed[sub], per_char=per_char))
                        counters["custom"] += 1
                        i += length
                        matched_custom = True
                        break
                if matched_custom:
                    continue

            if not allow_builtin:
                out.append(text[i])
                i += 1
                continue

            # 3. Yu-Gi-Oh! Abbreviations (L, S, X, P, EX, optional LP)
            if annotate_abbrevs:
                ab = self._match_abbrev(text, i, annotate_lp=annotate_lp)
                if ab is not None:
                    length, surface, reading = ab
                    out.append(f"[{surface}({reading})]")
                    counters["abbrev"] += 1
                    i += length
                    continue

            # 4. Built-in Yu-Gi-Oh! Dictionary (longest-match)
            max_l = min(YGO_MAX_KEY_LEN, n - i)
            matched_ygo = False
            for length in range(max_l, 0, -1):
                sub = text[i : i + length]
                if sub in YGO_PARSED_DICT:
                    # Context guard: `1度に` / `１度に` means `いちどに` (ど), not `たびに`
                    if (
                        sub == "度に"
                        and i > 0
                        and text[i - 1] in "0123456789０１２３４５６７８９"
                    ):
                        continue
                    out.append(_emit_segments(YGO_PARSED_DICT[sub], per_char=per_char))
                    counters["ygo_dict"] += 1
                    i += length
                    matched_ygo = True
                    break
            if matched_ygo:
                continue

            ch = text[i]

            # 5. YGO Core Single Kanji
            if ch in YGO_SINGLE_KANJI:
                out.append(f"[{ch}({YGO_SINGLE_KANJI[ch]})]")
                counters["ygo_single"] += 1
                i += 1
                continue

            # 6. General Kanji Fallback (flagged for review)
            if ch in GENERAL_KANJI_FALLBACK:
                rd = GENERAL_KANJI_FALLBACK[ch]
                out.append(f"[{ch}({rd})]")
                counters["fallback"] += 1
                if ch not in fallback_seen:
                    fallback_seen.add(ch)
                    fallback_hits.append({"kanji": ch, "reading": rd})
                i += 1
                continue

            # 7. Truly unknown Kanji -> keep raw and report
            if _is_kanji(ch):
                out.append(ch)
                counters["unknown"] += 1
                if ch not in unknown_seen:
                    unknown_seen.add(ch)
                    unknown_kanji.append(ch)
                i += 1
                continue

            # 8. Non-kanji character (kana, digits, punctuation, spaces, newlines)
            out.append(ch)
            i += 1

        return "".join(out)

    def annotate(
        self,
        text: str,
        *,
        per_char: bool = True,
        annotate_quotes: bool = True,
        annotate_abbrevs: bool = True,
        annotate_lp: bool = False,
        normalize_width: bool = False,
    ) -> AnnotationResult:
        """Annotate Japanese Yu-Gi-Oh! card text with `[漢(かん)]` furigana."""
        if normalize_width:
            # Normalize full-width digits/uppercase letters outside existing ruby tokens
            parts: List[str] = []
            pos = 0
            for m in RUBY_TOKEN_RE.finditer(text):
                if m.start() > pos:
                    parts.append(text[pos : m.start()].translate(_FW_TABLE))
                parts.append(m.group(0))
                pos = m.end()
            if pos < len(text):
                parts.append(text[pos:].translate(_FW_TABLE))
            text = "".join(parts)

        fallback_seen: Set[str] = set()
        fallback_hits: List[Dict[str, str]] = []
        unknown_seen: Set[str] = set()
        unknown_kanji: List[str] = []
        counters: Dict[str, int] = {
            "custom": 0,
            "abbrev": 0,
            "ygo_dict": 0,
            "ygo_single": 0,
            "fallback": 0,
            "unknown": 0,
            "preserved": 0,
        }

        if annotate_quotes:
            annotated = self._annotate_plain_span(
                text,
                per_char=per_char,
                annotate_abbrevs=annotate_abbrevs,
                annotate_lp=annotate_lp,
                allow_builtin=True,
                fallback_seen=fallback_seen,
                fallback_hits=fallback_hits,
                unknown_seen=unknown_seen,
                unknown_kanji=unknown_kanji,
                counters=counters,
            )
        else:
            # Split by 「...」 so only custom_dict runs inside card/archetype quotes
            out_chunks: List[str] = []
            pos = 0
            for m in re.finditer(r"「[^」]*」", text):
                if m.start() > pos:
                    out_chunks.append(
                        self._annotate_plain_span(
                            text[pos : m.start()],
                            per_char=per_char,
                            annotate_abbrevs=annotate_abbrevs,
                            annotate_lp=annotate_lp,
                            allow_builtin=True,
                            fallback_seen=fallback_seen,
                            fallback_hits=fallback_hits,
                            unknown_seen=unknown_seen,
                            unknown_kanji=unknown_kanji,
                            counters=counters,
                        )
                    )
                inner = m.group(0)[1:-1]
                out_chunks.append(
                    "「"
                    + self._annotate_plain_span(
                        inner,
                        per_char=per_char,
                        annotate_abbrevs=False,
                        annotate_lp=False,
                        allow_builtin=False,
                        fallback_seen=fallback_seen,
                        fallback_hits=fallback_hits,
                        unknown_seen=unknown_seen,
                        unknown_kanji=unknown_kanji,
                        counters=counters,
                    )
                    + "」"
                )
                pos = m.end()
            if pos < len(text):
                out_chunks.append(
                    self._annotate_plain_span(
                        text[pos:],
                        per_char=per_char,
                        annotate_abbrevs=annotate_abbrevs,
                        annotate_lp=annotate_lp,
                        allow_builtin=True,
                        fallback_seen=fallback_seen,
                        fallback_hits=fallback_hits,
                        unknown_seen=unknown_seen,
                        unknown_kanji=unknown_kanji,
                        counters=counters,
                    )
                )
            annotated = "".join(out_chunks)

        return AnnotationResult(
            text=annotated,
            ruby_html=to_ruby_html(annotated),
            fallback_hits=fallback_hits,
            unknown_kanji=unknown_kanji,
            stats=counters,
        )


def strip_furigana(text: str) -> str:
    """Remove all `[base(reading)]` annotations, returning plain base text."""
    return RUBY_TOKEN_RE.sub(r"\1", text)


def to_ruby_html(annotated_text: str) -> str:
    """Convert `[base(reading)]` notation into safe HTML `<ruby>` markup."""
    out: List[str] = []
    pos = 0
    for m in RUBY_TOKEN_RE.finditer(annotated_text):
        if m.start() > pos:
            out.append(html.escape(annotated_text[pos : m.start()]))
        base = html.escape(m.group(1))
        rt = html.escape(m.group(2))
        out.append(f"<ruby>{base}<rt>{rt}</rt></ruby>")
        pos = m.end()
    if pos < len(annotated_text):
        out.append(html.escape(annotated_text[pos:]))
    return "".join(out).replace("\r\n", "\n").replace("\n", "<br>")


def annotate(
    text: str,
    *,
    custom_dict: Optional[Dict[str, str]] = None,
    custom_dict_path: Optional[str] = None,
    per_char: bool = True,
    annotate_quotes: bool = True,
    annotate_abbrevs: bool = True,
    annotate_lp: bool = False,
    normalize_width: bool = False,
) -> AnnotationResult:
    """Convenience one-shot annotation helper."""
    engine = FuriganaEngine(
        custom_dict=custom_dict,
        custom_dict_path=custom_dict_path,
    )
    return engine.annotate(
        text,
        per_char=per_char,
        annotate_quotes=annotate_quotes,
        annotate_abbrevs=annotate_abbrevs,
        annotate_lp=annotate_lp,
        normalize_width=normalize_width,
    )
