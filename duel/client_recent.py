"""«Последние игры» в лобби сервера: последние сетевые партии этого сервера (до 50) — список, просмотр повтора.

Список и повтор приходят по соединению лобби: {"type": "recent"} -> {"type": "recent", "list": [...]};
{"type": "recent_get", "id"} -> куски {"type": "recent_part", "id", "i", "n", "data"} (gzip в base64 — сообщение
не длиннее 64 КБ). Повтор играется у себя (duel/replay.py), Esc — обратно в список, ещё Esc — в лобби.
Вкладки «все» / «мои» (по имени аккаунта или своему имени). Работает и в браузере.
"""
import base64
import gzip
import json

from .i18n import t

VISIBLE = 9


class RecentMixin:
    def open_recent(self):
        """Кнопка «Последние игры» (или G) в лобби."""
        if not self.net_session.lobby_conn or not self.server_can("recent"):
            self.notify(t("recent.unsupported"))
            return
        self.state = "recent"
        self.recent_list, self.recent_index, self.recent_mine = None, 0, False
        self.recent_loading = None                 # id партии, которую качаем
        self.recent_parts = {}
        self.net_session.lobby_conn.send({"type": "recent"})

    def recent_rows(self):
        """Делегат: строки «Последних игр» — в duel/screen_recent.py."""
        from .screen_recent import rows
        return rows(self.context)

    def recent_message(self, msg):
        """Ответы сервера: список и куски повтора (из lobby_frame)."""
        kind = msg.get("type")
        if kind == "recent":
            self.recent_list = [r for r in msg.get("list") or [] if isinstance(r, dict)]
        elif kind == "recent_part" and msg.get("id") == getattr(self, "recent_loading", None):
            if msg.get("error"):
                self.recent_loading = None
                self.notify(t("recent.gone"))
                return
            self.recent_parts[int(msg.get("i", 0))] = str(msg.get("data") or "")
            n = int(msg.get("n", 1))
            if len(self.recent_parts) >= n:
                b64 = "".join(self.recent_parts[i] for i in range(n))
                self.recent_loading, self.recent_parts = None, {}
                try:
                    data = json.loads(gzip.decompress(base64.b64decode(b64)).decode("utf-8"))
                except (ValueError, OSError):
                    self.notify(t("recent.gone"))
                    return
                if self.state == "recent":
                    self.session.replay_back = "recent"
                    self.start_replay(data)

    def recent_watch(self, i):
        rows = self.recent_rows()
        if not rows or self.recent_loading:
            return
        self.recent_index = i
        self.recent_loading = rows[i]["id"]
        self.recent_parts = {}
        self.net_session.lobby_conn.send({"type": "recent_get", "id": rows[i]["id"]})

    def recent_key(self, sc):
        """Делегат: клавиши «Последних игр» — в duel/screen_recent.py."""
        from .screen_recent import key
        key(self.context, sc)

    def recent_wheel(self, dy):
        """Делегат: колесо «Последних игр» — в duel/screen_recent.py."""
        from .screen_recent import wheel
        wheel(self.context, dy)

    def recent_click(self, i):
        """Делегат: щелчок по строке — в duel/screen_recent.py."""
        from .screen_recent import click
        click(self.context, i)

    def draw_recent(self):
        """Делегат: экран «Последние игры» — в duel/screen_recent.py."""
        from .screen_recent import draw
        draw(self.context)

    @staticmethod
    def recent_players(r):
        """Делегат: имена сторон строки — в duel/screen_recent.py."""
        from .screen_recent import players
        return players(r)
