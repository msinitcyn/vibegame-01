"""«Последние игры» в лобби сервера: последние сетевые партии этого сервера (до 50) — список, просмотр повтора.

Список и повтор приходят по соединению лобби: {"type": "recent"} -> {"type": "recent", "list": [...]};
{"type": "recent_get", "id"} -> куски {"type": "recent_part", "id", "i", "n", "data"} (gzip в base64 — сообщение
не длиннее 64 КБ). Повтор играется у себя (duel/replay.py), Esc — обратно в список, ещё Esc — в лобби.
Вкладки «все» / «мои» (по имени аккаунта или своему имени). Работает и в браузере.

A11-2b: это объект, а не примесь `Game`. Состояние — поля `Recent`; зависимости — конструктором:
сеть, стек экранов, `session` (куда вернуться из повтора), `start_replay()`, `notify()`,
`server_can()`, `account_user()`/`player_name()` (вкладка «мои») и `context()` — контекст экрана
для общих функций `duel/screen_recent.py`.
"""
import base64
import gzip
import json

from .i18n import t

VISIBLE = 9


class Recent:
    """Последние сетевые партии сервера: список, загрузка повтора кусками, вкладки «все/мои»."""

    def __init__(self, net_session, screen_stack, session, start_replay, notify, server_can,
                 account_user, player_name, context):
        self.net_session = net_session
        self.screen_stack = screen_stack
        self.session = session
        self.start_replay = start_replay
        self.notify = notify
        self.server_can = server_can
        self.account_user = account_user
        self.player_name = player_name
        self.context = context
        self.list = None                  # строки списка (None — ещё не пришёл)
        self.index = 0                    # выбранная строка
        self.mine = False                 # вкладка «мои»
        self.loading = None               # id партии, которую качаем
        self.parts = {}                   # куски повтора: номер -> base64

    def open(self):
        """Кнопка «Последние игры» (или G) в лобби."""
        if not self.net_session.lobby_conn or not self.server_can("recent"):
            self.notify(t("recent.unsupported"))
            return
        self.screen_stack.replace("recent")
        self.list, self.index, self.mine = None, 0, False
        self.loading = None                 # id партии, которую качаем
        self.parts = {}
        self.net_session.lobby_conn.send({"type": "recent"})

    def rows(self):
        """Строки списка с учётом вкладки «все» / «мои»."""
        from .screen_recent import rows_for
        return rows_for(self.list, self.mine, {self.account_user(), self.player_name()})

    def message(self, msg):
        """Ответы сервера: список и куски повтора (из lobby_frame)."""
        kind = msg.get("type")
        if kind == "recent":                      # список — частями: reset — начать заново, иначе дописать
            rows = [r for r in msg.get("list") or [] if isinstance(r, dict)]
            self.list = rows if msg.get("reset", True) else self.list + rows
        elif kind == "recent_part" and msg.get("id") == self.loading:
            if msg.get("error"):
                self.loading = None
                self.notify(t("recent.gone"))
                return
            self.parts[int(msg.get("i", 0))] = str(msg.get("data") or "")
            n = int(msg.get("n", 1))
            if len(self.parts) >= n:
                b64 = "".join(self.parts[i] for i in range(n))
                self.loading, self.parts = None, {}
                try:
                    data = json.loads(gzip.decompress(base64.b64decode(b64)).decode("utf-8"))
                except (ValueError, OSError):
                    self.notify(t("recent.gone"))
                    return
                if self.screen_stack.name == "recent":
                    self.session.replay_back = "recent"
                    self.start_replay(data)

    def watch(self, i):
        rows = self.rows()
        if not rows or self.loading:
            return
        self.index = i
        self.loading = rows[i]["id"]
        self.parts = {}
        self.net_session.lobby_conn.send({"type": "recent_get", "id": rows[i]["id"]})

    def key(self, ctx, sc):
        """Клавиши «Последних игр» — в duel/screen_recent.py (экран один на все платформы)."""
        from .screen_recent import key
        key(ctx, sc)

    def wheel(self, dy):
        """Колесо: та же прокрутка, что у экрана (duel/screen_recent.py)."""
        n = len(self.rows())
        if n:
            self.index = max(0, min(n - 1, self.index - 3 * dy))

    def click(self, i):
        """Щелчок: невыбранная — выбрать, выбранная — смотреть."""
        if i != self.index:
            self.index = i
        else:
            self.watch(i)

    def draw(self, ctx):
        """Экран «Последние игры» — в duel/screen_recent.py."""
        from .screen_recent import draw
        draw(ctx)

    @staticmethod
    def players(r):
        """Имена сторон строки — в duel/screen_recent.py."""
        from .screen_recent import players
        return players(r)
