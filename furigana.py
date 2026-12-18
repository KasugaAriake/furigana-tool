#!/usr/bin/env python3
"""CLI for Yu-Gi-Oh! Japanese Furigana Tool.

Examples:
    py furigana.py "このカードがL召喚した場合、フィールドのカード1枚を対象として発動できる。"
    py furigana.py -i input.txt -o output.txt
    py furigana.py --strip "[L(リンク)]モンスターを[含(ふく)]む"
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from ygo_furigana import FuriganaEngine, strip_furigana


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="furigana.py",
        description="游戏王日文效果文本自动注音工具（输出 [漢(かん)] / [L(リンク)] 格式）",
    )
    p.add_argument(
        "text",
        nargs="?",
        help="要处理的日文文本；省略时从 -i 文件或标准输入读取",
    )
    p.add_argument("-i", "--input", help="输入文本文件路径（UTF-8）")
    p.add_argument("-o", "--output", help="输出文本文件路径（UTF-8）")
    p.add_argument(
        "--dict",
        dest="dict_path",
        default=None,
        help="指定自定义词典 JSON 路径（默认使用 data/custom_dict.json）",
    )
    p.add_argument(
        "--strip",
        action="store_true",
        help="去除 [漢(かん)] 注音，还原为纯文本",
    )
    p.add_argument(
        "--word-level",
        action="store_true",
        help="按词组合并注音（如 [攻撃力(こうげきりょく)]），默认逐字注音",
    )
    p.add_argument(
        "--no-quotes",
        action="store_true",
        help="不对「」引号内的卡名/字段启用内置词典（仅应用自定义词典）",
    )
    p.add_argument(
        "--no-abbrevs",
        action="store_true",
        help="不对 L/S/X/P/EX 缩写自动注音",
    )
    p.add_argument(
        "--annotate-lp",
        action="store_true",
        help="同时为 LP 注音为 [LP(ライフポイント)]",
    )
    p.add_argument(
        "--normalize-width",
        action="store_true",
        help="将全角数字和全角大写字母转为半角（１２Ｌ→12L）",
    )
    p.add_argument(
        "--show-warnings",
        action="store_true",
        help="在 stderr 输出常规推断字与未识别汉字提示",
    )
    return p


def main(argv: Optional[List[str]] = None) -> int:
    # Ensure UTF-8 console I/O on Windows
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    args = build_parser().parse_args(argv)

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            source = f.read()
    elif args.text is not None:
        source = args.text
    elif not sys.stdin.isatty():
        source = sys.stdin.read()
    else:
        build_parser().print_help(sys.stderr)
        return 2

    if args.strip:
        result_text = strip_furigana(source)
        fallback_hits = []
        unknown_kanji = []
    else:
        engine = FuriganaEngine(custom_dict_path=args.dict_path)
        res = engine.annotate(
            source,
            per_char=not args.word_level,
            annotate_quotes=not args.no_quotes,
            annotate_abbrevs=not args.no_abbrevs,
            annotate_lp=args.annotate_lp,
            normalize_width=args.normalize_width,
        )
        result_text = res.text
        fallback_hits = res.fallback_hits
        unknown_kanji = res.unknown_kanji

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(result_text)
    else:
        sys.stdout.write(result_text)
        if result_text and not result_text.endswith("\n"):
            sys.stdout.write("\n")

    if args.show_warnings:
        if fallback_hits:
            items = " ".join(f"{h['kanji']}({h['reading']})" for h in fallback_hits)
            sys.stderr.write(f"[提示] 常规单字推断（建议核对）: {items}\n")
        if unknown_kanji:
            sys.stderr.write(f"[警告] 未识别汉字（未注音）: {' '.join(unknown_kanji)}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
