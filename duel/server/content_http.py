"""Раздача пакета содержимого (duel/content_pack.py) по HTTP — отдельным потоком, такты игры не ждут.

    GET /manifest.json      -> версия и список файлов с хешами
    GET /core.zip           -> почти весь пакет одним архивом (первый запуск клиента)
    GET /files/<путь>       -> файл пакета (только из списка)
Клиент берёт адрес из hello (content_url). За прокси (Caddy) папку можно отдавать и им —
тогда сервер запускают с --content-url, а этот поток не нужен.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

TYPES = {".json": "application/json", ".png": "image/png", ".ogg": "audio/ogg", ".wav": "audio/wav",
         ".mp3": "audio/mpeg", ".ttf": "font/ttf", ".otf": "font/otf", ".gz": "application/gzip",
         ".zip": "application/zip"}


def serve(folder, host="127.0.0.1", port=0):
    """Запустить раздачу папки пакета; вернуть (httpd, порт)."""
    folder = Path(folder).absolute()          # не resolve: пакет может подмениться целиком (Server.refresh_records)
    seen = {"mtime": None, "allowed": set()}

    def allowed():                            # список файлов — из манифеста; манифест сменился — перечитать
        mtime = (folder / "manifest.json").stat().st_mtime_ns
        if mtime != seen["mtime"]:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            seen["allowed"] = {"manifest.json", "core.zip"} | {"files/" + p for p in manifest["files"]}
            seen["mtime"] = mtime
        return seen["allowed"]
    allowed()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            rel = unquote(self.path.split("?", 1)[0]).lstrip("/")
            if rel not in allowed():
                self.send_error(404)
                return
            data = (folder / rel).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(Path(rel).suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")       # браузерный клиент с другого адреса
            if rel != "manifest.json":
                self.send_header("Cache-Control", "public, max-age=31536000")   # путь + хеш в манифесте
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, name="duel-content", daemon=True).start()
    return httpd, httpd.server_address[1]
