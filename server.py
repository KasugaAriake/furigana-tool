#!/usr/bin/env python3
"""Local Web UI server for Yu-Gi-Oh! Furigana & YGOCardMaker JSON Generator."""

from __future__ import annotations

import argparse
import io
import json
import mimetypes
import os
import socket
import threading
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

from ygo_furigana import (
    DEFAULT_CN2JP_DICT_PATH,
    DEFAULT_CUSTOM_DICT_PATH,
    DEFAULT_STUDIO_PACKS_DIR,
    FuriganaEngine,
    TEMPLATE_POLICIES,
    convert_studio_card,
    list_studio_packs,
    load_cn2jp_dict,
    load_custom_dict,
    load_studio_pack,
    sanitize_filename,
    save_cn2jp_dict,
    save_custom_dict,
    strip_furigana,
    to_ruby_html,
    translate_cn_to_jp,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DEFAULT_EXPORT_DIR = os.path.join(BASE_DIR, "output")


class FuriganaRequestHandler(BaseHTTPRequestHandler):
    """Serves static frontend assets and JSON API endpoints."""

    server_version = "YGOFuriganaServer/2.0"
    studio_packs_dir = DEFAULT_STUDIO_PACKS_DIR

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, data: bytes, content_type: str, download_name: str = "") -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if download_name:
            # ASCII-safe fallback + RFC 5987 UTF-8 filename
            from urllib.parse import quote
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"export.zip\"; filename*=UTF-8''{quote(download_name)}",
            )
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, rel_path: str) -> None:
        clean = os.path.normpath(rel_path).lstrip("\\/")
        if clean in ("", "."):
            clean = "index.html"
        full_path = os.path.abspath(os.path.join(STATIC_DIR, clean))
        if not full_path.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full_path):
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        mime, _ = mimetypes.guess_type(full_path)
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/custom-dict":
            entries = load_custom_dict(DEFAULT_CUSTOM_DICT_PATH)
            self._send_json({"ok": True, "entries": entries, "path": DEFAULT_CUSTOM_DICT_PATH})
            return

        if path == "/api/cn2jp-dict":
            names = load_cn2jp_dict(DEFAULT_CN2JP_DICT_PATH)
            self._send_json({"ok": True, "names": names, "path": DEFAULT_CN2JP_DICT_PATH})
            return

        if path == "/api/studio-packs":
            packs = list_studio_packs(self.studio_packs_dir)
            self._send_json(
                {
                    "ok": True,
                    "packs": packs,
                    "packs_dir": self.studio_packs_dir,
                    "default_export_dir": DEFAULT_EXPORT_DIR,
                    "template_policies": TEMPLATE_POLICIES,
                }
            )
            return

        if path == "/api/studio-pack":
            name = (qs.get("name") or [""])[0].strip()
            if not name:
                self._send_json({"ok": False, "error": "缺少卡包名"}, HTTPStatus.BAD_REQUEST)
                return
            try:
                pack = load_studio_pack(name, packs_dir=self.studio_packs_dir)
            except (OSError, ValueError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"ok": True, "pack": pack})
            return

        if path == "/api/health":
            self._send_json({"ok": True})
            return

        self._serve_static(path.lstrip("/"))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json({"ok": False, "error": f"无效的 JSON 请求: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/annotate":
            text = str(body.get("text", ""))
            engine = FuriganaEngine(custom_dict_path=DEFAULT_CUSTOM_DICT_PATH)
            res = engine.annotate(
                text,
                per_char=bool(body.get("per_char", True)),
                annotate_quotes=bool(body.get("annotate_quotes", True)),
                annotate_abbrevs=bool(body.get("annotate_abbrevs", True)),
                annotate_lp=bool(body.get("annotate_lp", False)),
                normalize_width=bool(body.get("normalize_width", False)),
            )
            self._send_json(
                {
                    "ok": True,
                    "text": res.text,
                    "ruby_html": res.ruby_html,
                    "fallback_hits": res.fallback_hits,
                    "unknown_kanji": res.unknown_kanji,
                    "stats": res.stats,
                }
            )
            return

        if path == "/api/translate":
            text = str(body.get("text", ""))
            is_extra = bool(body.get("is_extra_deck", False))
            names = load_cn2jp_dict(DEFAULT_CN2JP_DICT_PATH)
            jp = translate_cn_to_jp(text, name_map=names, is_extra_deck=is_extra)
            engine = FuriganaEngine(custom_dict_path=DEFAULT_CUSTOM_DICT_PATH)
            ann = engine.annotate(
                jp,
                per_char=bool(body.get("per_char", True)),
                annotate_quotes=bool(body.get("annotate_quotes", True)),
                annotate_abbrevs=bool(body.get("annotate_abbrevs", True)),
                annotate_lp=bool(body.get("annotate_lp", False)),
            )
            self._send_json(
                {
                    "ok": True,
                    "jp_text": jp,
                    "annotated_text": ann.text,
                    "ruby_html": ann.ruby_html,
                    "fallback_hits": ann.fallback_hits,
                    "unknown_kanji": ann.unknown_kanji,
                }
            )
            return

        if path == "/api/convert-pack":
            pack = body.get("pack")
            pack_name = str(body.get("pack_name") or "").strip()
            if pack is None and pack_name:
                try:
                    pack = load_studio_pack(pack_name, packs_dir=self.studio_packs_dir)
                except (OSError, ValueError) as exc:
                    self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.NOT_FOUND)
                    return
            if not isinstance(pack, dict) or not isinstance(pack.get("cards"), list):
                self._send_json({"ok": False, "error": "无效的卡包数据"}, HTTPStatus.BAD_REQUEST)
                return

            effective_pack_name = str(pack.get("pack_name") or pack_name or "DIY").strip()
            template_policy = str(body.get("template_policy") or "series8_link_modern")
            per_char = bool(body.get("per_char", True))
            annotate_quotes = bool(body.get("annotate_quotes", True))
            annotate_abbrevs = bool(body.get("annotate_abbrevs", True))
            annotate_lp = bool(body.get("annotate_lp", False))

            engine = FuriganaEngine(custom_dict_path=DEFAULT_CUSTOM_DICT_PATH)
            name_map = load_cn2jp_dict(DEFAULT_CN2JP_DICT_PATH)

            converted: List[Dict[str, Any]] = []
            for idx, card in enumerate(pack["cards"], 1):
                item = convert_studio_card(
                    card,
                    pack_name=effective_pack_name,
                    index=idx,
                    template_policy=template_policy,
                    furigana_engine=engine,
                    cn2jp_names=name_map,
                    per_char=per_char,
                    annotate_quotes=annotate_quotes,
                    annotate_abbrevs=annotate_abbrevs,
                    annotate_lp=annotate_lp,
                )
                item["ruby_html"] = to_ruby_html(item["annotated_text"])
                item["pend_ruby_html"] = to_ruby_html(item["annotated_pend_text"]) if item["annotated_pend_text"] else ""
                item["studio_card"] = card
                item["index"] = idx
                converted.append(item)

            self._send_json(
                {
                    "ok": True,
                    "pack_name": effective_pack_name,
                    "cards": converted,
                }
            )
            return

        if path == "/api/convert-card":
            card = body.get("card")
            if not isinstance(card, dict):
                self._send_json({"ok": False, "error": "缺少卡片数据"}, HTTPStatus.BAD_REQUEST)
                return
            engine = FuriganaEngine(custom_dict_path=DEFAULT_CUSTOM_DICT_PATH)
            name_map = load_cn2jp_dict(DEFAULT_CN2JP_DICT_PATH)
            item = convert_studio_card(
                card,
                pack_name=str(body.get("pack_name") or "DIY"),
                index=int(body.get("index", 1) or 1),
                template_policy=str(body.get("template_policy") or "series8_link_modern"),
                furigana_engine=engine,
                cn2jp_names=name_map,
                custom_jp_text=body.get("custom_jp_text"),
                custom_jp_pend_text=body.get("custom_jp_pend_text"),
                custom_annotated_text=body.get("custom_annotated_text"),
                custom_annotated_pend_text=body.get("custom_annotated_pend_text"),
                custom_name=body.get("custom_name"),
                custom_cardpack=body.get("custom_cardpack"),
                per_char=bool(body.get("per_char", True)),
                annotate_quotes=bool(body.get("annotate_quotes", True)),
                annotate_abbrevs=bool(body.get("annotate_abbrevs", True)),
                annotate_lp=bool(body.get("annotate_lp", False)),
            )
            item["ruby_html"] = to_ruby_html(item["annotated_text"])
            item["pend_ruby_html"] = to_ruby_html(item["annotated_pend_text"]) if item["annotated_pend_text"] else ""
            self._send_json({"ok": True, "card": item})
            return

        if path == "/api/export-folder":
            cards = body.get("cards")
            pack_name = sanitize_filename(str(body.get("pack_name") or "DIY"))
            out_dir = str(body.get("output_dir") or "").strip() or os.path.join(DEFAULT_EXPORT_DIR, pack_name)
            name_by_id = bool(body.get("name_by_id", False))
            if not isinstance(cards, list) or not cards:
                self._send_json({"ok": False, "error": "没有可导出的卡片"}, HTTPStatus.BAD_REQUEST)
                return
            try:
                os.makedirs(out_dir, exist_ok=True)
                written: List[str] = []
                for item in cards:
                    mj = item.get("maker_json")
                    if not isinstance(mj, dict):
                        continue
                    if name_by_id:
                        fname = f"{str(mj.get('cardpass') or item.get('id', 'card')).zfill(8)}.json"
                    else:
                        fname = sanitize_filename(str(mj.get("name") or item.get("cn_name") or "card")) + ".json"
                    target = os.path.join(out_dir, fname)
                    with open(target, "w", encoding="utf-8") as f:
                        json.dump(mj, f, ensure_ascii=False)
                    written.append(target)
                self._send_json({"ok": True, "count": len(written), "output_dir": out_dir, "files": written})
            except OSError as exc:
                self._send_json({"ok": False, "error": f"写入目录失败：{exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/export-zip":
            cards = body.get("cards")
            pack_name = sanitize_filename(str(body.get("pack_name") or "DIY"))
            name_by_id = bool(body.get("name_by_id", False))
            if not isinstance(cards, list) or not cards:
                self._send_json({"ok": False, "error": "没有可导出的卡片"}, HTTPStatus.BAD_REQUEST)
                return
            buf = io.BytesIO()
            used_names: Dict[str, int] = {}
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for item in cards:
                    mj = item.get("maker_json")
                    if not isinstance(mj, dict):
                        continue
                    if name_by_id:
                        stem = str(mj.get("cardpass") or item.get("id", "card")).zfill(8)
                    else:
                        stem = sanitize_filename(str(mj.get("name") or item.get("cn_name") or "card"))
                    cnt = used_names.get(stem, 0)
                    used_names[stem] = cnt + 1
                    fname = f"{stem}.json" if cnt == 0 else f"{stem}_{cnt + 1}.json"
                    zf.writestr(fname, json.dumps(mj, ensure_ascii=False).encode("utf-8"))
            self._send_bytes(buf.getvalue(), "application/zip", download_name=f"{pack_name}-cardmaker-json.zip")
            return

        if path == "/api/strip":
            text = str(body.get("text", ""))
            plain = strip_furigana(text)
            self._send_json({"ok": True, "text": plain, "ruby_html": to_ruby_html(plain)})
            return

        if path == "/api/preview":
            text = str(body.get("text", ""))
            self._send_json({"ok": True, "ruby_html": to_ruby_html(text)})
            return

        if path == "/api/custom-dict":
            entries = body.get("entries")
            if not isinstance(entries, dict):
                self._send_json({"ok": False, "error": "entries 必须是对象"}, HTTPStatus.BAD_REQUEST)
                return
            save_custom_dict(entries, DEFAULT_CUSTOM_DICT_PATH)
            self._send_json({"ok": True, "entries": load_custom_dict(DEFAULT_CUSTOM_DICT_PATH)})
            return

        if path == "/api/cn2jp-dict":
            names = body.get("names")
            if not isinstance(names, dict):
                self._send_json({"ok": False, "error": "names 必须是对象"}, HTTPStatus.BAD_REQUEST)
                return
            save_cn2jp_dict(names, DEFAULT_CN2JP_DICT_PATH)
            self._send_json({"ok": True, "names": load_cn2jp_dict(DEFAULT_CN2JP_DICT_PATH)})
            return

        self._send_json({"ok": False, "error": "未知接口"}, HTTPStatus.NOT_FOUND)


def find_open_port(preferred: int) -> int:
    for port in (preferred, *range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="启动游戏王制卡器 JSON & 日文注音工具 Web 界面")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--packs-dir", default=DEFAULT_STUDIO_PACKS_DIR, help="制卡工坊卡包目录")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    FuriganaRequestHandler.studio_packs_dir = args.packs_dir
    port = find_open_port(args.port)
    server = ThreadingHTTPServer((args.host, port), FuriganaRequestHandler)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"游戏王制卡器 JSON & 注音工具已启动: {url}")
    print("按 Ctrl+C 停止服务。")

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
