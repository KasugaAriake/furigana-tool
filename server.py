#!/usr/bin/env python3
"""Local Web UI server for Yu-Gi-Oh! Japanese Furigana Tool (pure Python stdlib)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import socket
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict
from urllib.parse import urlparse

from ygo_furigana import (
    DEFAULT_CUSTOM_DICT_PATH,
    FuriganaEngine,
    load_custom_dict,
    save_custom_dict,
    strip_furigana,
    to_ruby_html,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


class FuriganaRequestHandler(BaseHTTPRequestHandler):
    """Serves static frontend assets and JSON API endpoints."""

    server_version = "YGOFuriganaServer/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean unless debugging
        pass

    def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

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

        if path == "/api/custom-dict":
            entries = load_custom_dict(DEFAULT_CUSTOM_DICT_PATH)
            self._send_json({"ok": True, "entries": entries, "path": DEFAULT_CUSTOM_DICT_PATH})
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
            per_char = bool(body.get("per_char", True))
            annotate_quotes = bool(body.get("annotate_quotes", True))
            annotate_abbrevs = bool(body.get("annotate_abbrevs", True))
            annotate_lp = bool(body.get("annotate_lp", False))
            normalize_width = bool(body.get("normalize_width", False))

            engine = FuriganaEngine(custom_dict_path=DEFAULT_CUSTOM_DICT_PATH)
            res = engine.annotate(
                text,
                per_char=per_char,
                annotate_quotes=annotate_quotes,
                annotate_abbrevs=annotate_abbrevs,
                annotate_lp=annotate_lp,
                normalize_width=normalize_width,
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
            cleaned = {
                str(k).strip(): str(v).strip()
                for k, v in entries.items()
                if str(k).strip() and str(v).strip()
            }
            save_custom_dict(cleaned, DEFAULT_CUSTOM_DICT_PATH)
            self._send_json({"ok": True, "entries": load_custom_dict(DEFAULT_CUSTOM_DICT_PATH)})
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
    parser = argparse.ArgumentParser(description="启动游戏王日文效果注音工具 Web 界面")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    port = find_open_port(args.port)
    server = ThreadingHTTPServer((args.host, port), FuriganaRequestHandler)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"游戏王日文注音工具已启动: {url}")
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
