"""Подставной выпуск GitHub для проверки обновления без настоящего выпуска (CI и вручную).

    python tools/fake_release.py ПАПКА --version 9.9.9 --port 8765 ФАЙЛ...

Кладёт файлы в ПАПКУ, пишет SHA256SUMS и api.json — такой же ответ, как
https://api.github.com/repos/…/releases/latest (tag_name, assets[].name, assets[].browser_download_url) —
и раздаёт папку по http://127.0.0.1:ПОРТ/, пока его не остановят. Игре дать:
    -- --update-selftest --update-api http://127.0.0.1:8765/api.json --update-version 0.0.1 --update-target ПАПКА2
(client/scripts/app/updater.gd). --sums-wrong — испортить сумму (игра должна отказаться ставить).
"""
import argparse
import functools
import hashlib
import http.server
import json
import shutil
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def make(folder, version, port, files, sums_wrong=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for f in files:
        f = Path(f)
        if f.resolve() != (folder / f.name).resolve():
            shutil.copy2(f, folder / f.name)
        names.append(f.name)
    lines = []
    for n in names:
        h = sha256(folder / n)
        if sums_wrong:
            h = ("0" if h[0] != "0" else "1") + h[1:]
        lines.append(f"{h}  {n}")
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    base = f"http://127.0.0.1:{port}/"
    assets = [{"name": n, "browser_download_url": base + n} for n in names + ["SHA256SUMS"]]
    (folder / "api.json").write_text(json.dumps({"tag_name": f"v{version}", "assets": assets}), encoding="utf-8")
    return base + "api.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--version", default="9.9.9")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--sums-wrong", action="store_true")
    a = ap.parse_args()
    url = make(a.folder, a.version, a.port, a.files, a.sums_wrong)
    print("выпуск:", url, flush=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=a.folder)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler).serve_forever()


if __name__ == "__main__":
    main()
