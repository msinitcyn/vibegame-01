"""Точка входа сборки сервера (tools/build.py --server): то же, что `python -m duel.server`."""
import sys

# Журнал сервера — по-русски. Собранный сервер (PyInstaller) переменную PYTHONUTF8 не слушает, и на Windows
# вывод идёт в cp1252: первая же русская строка роняла сервер (UnicodeEncodeError). Без окна (своя партия
# Godot-клиента) потока вывода может не быть вовсе — тогда трогать нечего.
for stream in (sys.stdout, sys.stderr):
    if stream is not None and hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

from duel.server import main  # noqa: E402  — после настройки вывода

if __name__ == "__main__":
    main()
