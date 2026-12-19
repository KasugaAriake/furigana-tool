#!/usr/bin/env python3
"""Batch CLI to convert MDPro3 DIY Studio packs into YGOCardMaker JSON files.

Examples:
    py export_cardmaker.py GMN1 -o output/GMN1
    py export_cardmaker.py GPT1 --ids 99204001,99204008 -o output/GPT1
    py export_cardmaker.py "D:\\Project\\mdpro3-diy-studio\\workspace\\packs\\DBAI.json"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from ygo_furigana import (
    DEFAULT_STUDIO_PACKS_DIR,
    FuriganaEngine,
    TEMPLATE_POLICIES,
    convert_studio_card,
    load_cn2jp_dict,
    load_studio_pack,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="export_cardmaker.py",
        description="将 MDPro3 制卡工坊卡包 JSON 一键转换为第三方 YGOCardMaker 可导入的日文注音单卡 JSON",
    )
    p.add_argument(
        "pack",
        help="工坊卡包名（如 GMN1、GPT1、DBAI）或卡包 JSON 文件完整路径",
    )
    p.add_argument(
        "-o",
        "--output",
        default=None,
        help="输出目录（默认：output/<卡包名>）",
    )
    p.add_argument(
        "--packs-dir",
        default=DEFAULT_STUDIO_PACKS_DIR,
        help=f"制卡工坊卡包目录（默认：{DEFAULT_STUDIO_PACKS_DIR}）",
    )
    p.add_argument(
        "--ids",
        default="",
        help="仅导出指定卡密（英文逗号分隔）",
    )
    p.add_argument(
        "--template-policy",
        choices=list(TEMPLATE_POLICIES.keys()),
        default="series8_link_modern",
        help="卡模策略（默认 series8_link_modern：连接=现代 / 灵摆=第9期 / 其余=第8期）",
    )
    p.add_argument(
        "--name-by-id",
        action="store_true",
        help="以 8 位卡密命名输出文件（默认按中文卡名命名，如 星光之吉米奈.json）",
    )
    p.add_argument("--word-level", action="store_true", help="按词组合并注音")
    p.add_argument("--no-quotes", action="store_true", help="不对「」内卡名启用内置注音")
    p.add_argument("--no-abbrevs", action="store_true", help="不对 L/S/X/P/EX 缩写注音")
    p.add_argument("--annotate-lp", action="store_true", help="同时为 LP 注音")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    args = build_parser().parse_args(argv)
    pack = load_studio_pack(args.pack, packs_dir=args.packs_dir)
    pack_name = str(pack.get("pack_name") or os.path.splitext(os.path.basename(args.pack))[0])
    out_dir = args.output or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "output", pack_name
    )
    os.makedirs(out_dir, exist_ok=True)

    id_filter = {x.strip() for x in args.ids.replace("，", ",").split(",") if x.strip()}
    engine = FuriganaEngine()
    name_map = load_cn2jp_dict()

    exported = 0
    for idx, card in enumerate(pack.get("cards", []), 1):
        cid = str(card.get("id", ""))
        if id_filter and cid not in id_filter:
            continue
        res = convert_studio_card(
            card,
            pack_name=pack_name,
            index=idx,
            template_policy=args.template_policy,
            furigana_engine=engine,
            cn2jp_names=name_map,
            per_char=not args.word_level,
            annotate_quotes=not args.no_quotes,
            annotate_abbrevs=not args.no_abbrevs,
            annotate_lp=args.annotate_lp,
        )
        fname = f"{cid.zfill(8)}.json" if args.name_by_id else res["filename"]
        out_path = os.path.join(out_dir, fname)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(res["maker_json"], f, ensure_ascii=False)
        exported += 1
        print(f"[{res['cardpack']}] {res['cn_name']} ({res['template_label']}) -> {out_path}")

    print(f"\n完成：共导出 {exported} 张制卡器 JSON 到 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
