"""Чистота импортов (A10): правила не тянут pygame, новые модули не образуют циклов.

В текущем процессе pygame уже загружен `tests/conftest.py`, поэтому проверка — в отдельном
процессе: там `sys.modules` отражает только то, что действительно потянул импорт.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Правила и снимок должны импортироваться на сервере без окна: pygame — не зависимость правил.
PURE = r"""
import pkgutil
import sys

import duel.lives
import duel.match
import duel.protocols
import duel.rules
import duel.snapshot
import duel.pick

for info in pkgutil.iter_modules(duel.rules.__path__):
    __import__("duel.rules." + info.name)

APP = {"duel.game", "duel.app", "duel.render", "duel.audio", "duel.fx", "duel.screens",
       "duel.screens_menus", "duel.screens_net", "duel.client_common", "duel.client_input"}
bad = sorted(m for m in sys.modules
             if m == "pygame" or m.startswith("pygame.") or m in APP)
assert not bad, "правила потянули окно: " + ", ".join(bad)
"""

# Всё, что появилось в A1–A9, должно импортироваться вместе: это ловит циклы между новыми слоями.
NEW_LAYERS = r"""
import duel.app
import duel.config
import duel.entities
import duel.flow
import duel.inventory
import duel.net_session
import duel.play_view
import duel.protocols
import duel.screen_context
import duel.screen_stack
import duel.server
import duel.session
import duel.settings_view
import duel.ui.layout
import duel.ui.pointer
import duel.wire
"""


def _run(code):
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", DUEL_NO_UPDATE_CHECK="1")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)


def test_rules_import_without_pygame():
    result = _run(PURE)
    assert result.returncode == 0, result.stderr


def test_new_layers_import_without_cycles():
    result = _run(NEW_LAYERS)
    assert result.returncode == 0, result.stderr
