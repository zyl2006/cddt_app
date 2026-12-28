#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
成都地铁实时查询 & 3D 监控大屏 统一本地代理服务器 (server.py)
================================================================
功能：
1. 自动托管同目录下的所有网页文件：
   - http://127.0.0.1:8787/chengdu_metro_official_query.html （仿官网实时查询页）
   - http://127.0.0.1:8787/chengdu_metro_25d.html            （全线网 3D 实时运行大屏）
2. 读取本地 .html 时自动将 https://app.cdmetro.chengdurail.cn 替换为同源空路径 ""，彻底解决浏览器跨域限制。
3. 并发反代 /op/* 到成都地铁实时接口（忽略系统代理与 SSL 证书校验异常）。
4. 反代并内存缓存 /amap-subway（高德成都地铁真实坐标 JSON）。

用法：
  把 server.py 和 chengdu_metro_official_query.html、chengdu_metro_25d.html 放在同一个文件夹，然后运行：
  python3 server.py
"""

import argparse
import os
import ssl
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM_CDMETRO = "https://app.cdmetro.chengdurail.cn"
AMAP_SUBWAY_URL = "https://map.amap.com/service/subway?srhdata=5101_drw_chengdu.json"

SSL_CTX = ssl._create_unverified_context()
OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    urllib.request.HTTPSHandler(context=SSL_CTX),
)

_AMAP_CACHE = {"data": None, "ts": 0.0}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class MetroProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # 仅打印重要访问日志，避免 1 秒轮询刷屏
        path = getattr(self, "path", "")
        if path.startswith("/op/"):
            return
        super().log_message(fmt, *args)

    def _send_bytes(self, status: int, content_type: str, body: bytes):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]

        # 1. 成都地铁实时接口反代 (/op/*)
        if self.path.startswith("/op/"):
            target = f"{UPSTREAM_CDMETRO}{self.path}"
            try:
                req = urllib.request.Request(
                    target,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Accept": "application/json, text/plain, */*",
                    },
                )
                with OPENER.open(req, timeout=8) as resp:
                    body = resp.read()
                    ctype = resp.headers.get("Content-Type", "application/json; charset=utf-8")
                    self._send_bytes(resp.status, ctype, body)
            except Exception as e:
                err = f'{{"code":-1,"msg":"proxy error: {str(e)}"}}'.encode("utf-8")
                self._send_bytes(502, "application/json; charset=utf-8", err)
            return

        # 2. 高德成都地铁真实坐标缓存代理 (/amap-subway)
        if path == "/amap-subway":
            now = time.time()
            if _AMAP_CACHE["data"] is not None and (now - _AMAP_CACHE["ts"] < 3600):
                self._send_bytes(200, "application/json; charset=utf-8", _AMAP_CACHE["data"])
                return
            try:
                req = urllib.request.Request(
                    AMAP_SUBWAY_URL,
                    headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                )
                with OPENER.open(req, timeout=10) as resp:
                    body = resp.read()
                    _AMAP_CACHE["data"] = body
                    _AMAP_CACHE["ts"] = now
                    self._send_bytes(200, "application/json; charset=utf-8", body)
            except Exception as e:
                err = f'{{"error":"amap proxy error: {str(e)}"}}'.encode("utf-8")
                self._send_bytes(502, "application/json; charset=utf-8", err)
            return

        # 3. 根目录自动路由或导航页
        if path == "/":
            for candidate in ("chengdu_metro_official_query.html", "chengdu_metro_25d.html"):
                if os.path.exists(os.path.join(BASE_DIR, candidate)):
                    path = "/" + candidate
                    break

        # 4. 托管同目录静态文件（自动重写 HTML 中的接口地址为同源）
        rel = path.lstrip("/")
        if ".." in rel or os.path.isabs(rel):
            self._send_bytes(403, "text/plain; charset=utf-8", b"Forbidden")
            return

        file_path = os.path.join(BASE_DIR, rel)
        if not os.path.isfile(file_path):
            html_files = sorted(f for f in os.listdir(BASE_DIR) if f.endswith(".html"))
            links = "".join(f'<li><a href="/{f}">{f}</a></li>' for f in html_files)
            msg = (
                f"<html><meta charset='utf-8'><body style='font-family:sans-serif;padding:24px'>"
                f"<h3>成都地铁本地代理服务已运行</h3><p>请选择同目录下的页面：</p><ul>{links}</ul></body></html>"
            ).encode("utf-8")
            self._send_bytes(200 if path == "/" else 404, "text/html; charset=utf-8", msg)
            return

        with open(file_path, "rb") as f:
            raw = f.read()

        if file_path.endswith(".html"):
            text = raw.decode("utf-8", errors="replace").replace(UPSTREAM_CDMETRO, "")
            self._send_bytes(200, "text/html; charset=utf-8", text.encode("utf-8"))
        elif file_path.endswith(".js"):
            self._send_bytes(200, "application/javascript; charset=utf-8", raw)
        elif file_path.endswith(".css"):
            self._send_bytes(200, "text/css; charset=utf-8", raw)
        elif file_path.endswith(".json"):
            self._send_bytes(200, "application/json; charset=utf-8", raw)
        else:
            self._send_bytes(200, "application/octet-stream", raw)


def main():
    parser = argparse.ArgumentParser(description="成都地铁本地反代服务器")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8787, help="监听端口，默认 8787")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), MetroProxyHandler)
    print("=" * 60)
    print(f"成都地铁本地代理服务已启动: http://{args.host}:{args.port}")
    html_files = sorted(f for f in os.listdir(BASE_DIR) if f.endswith(".html"))
    if html_files:
        print("可直接访问以下页面：")
        for f in html_files:
            print(f"  - http://{args.host}:{args.port}/{f}")
    else:
        print("提示：请将 chengdu_metro_official_query.html / chengdu_metro_25d.html 放在本脚本同目录下。")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
        server.server_close()


if __name__ == "__main__":
    main()