"""Сеть и лобби клиента: соединение партии, комната, места, паузы и список серверов.

`Game` владеет одним `NetSession` и отдаёт его поля старыми именами (`game.net`, `game.net_seats`,
`game.lobby_players`, …) через свойства-адаптеры. `NetClientMixin` и `LobbyMixin` продолжают писать
эти имена, но состояние теперь в одном месте.

Проводной формат (`PROTO`) и `duel/room.py` не затрагиваются; диагностика связи (`net_log`,
`net_stats`, …) и чат лобби пока остаются на `Game` (см. `docs/arch-tasks/A5b.md`).
"""


class NetSession:
    """Соединение и лобби: всё, что клиент знает о сервере до и во время партии."""

    def __init__(self, address="localhost", net_port=None, discovery_port=None):
        self.net = None               # соединение сетевой партии
        self.me = None                # своё место (None — зритель)
        self.net_seats = {}           # места из сообщений сервера: кто сидит, имя, готовность
        self.net_waiting = False      # сервер ждёт второго игрока
        self.net_phase = "lobby"      # lobby / play / over
        self.net_paused = False       # кто-то потерял связь — партия на паузе
        self.net_hold = None          # кто поставил общую паузу
        self.net_menus = {}           # кто из игроков в меню
        self.net_pauses = {}          # сколько общих пауз осталось у каждого
        self.net_can_hold = {}        # можно ли сейчас поставить паузу
        self.net_countdown = 0.0      # отсчёт с сервера
        self.net_room = None          # номер/имя комнаты
        self.net_spectators = 0       # сколько зрителей у сетевой игры
        self.net_test_mode = False    # тестовый режим в сетевой комнате (приходит в state)
        self.net_pick = None          # выбор героев в лобби комнаты (PickSession.to_dict из state)
        self.net_bot_level = "normal" # выбранный бот комнаты
        self.net_bot_levels = ["easy", "normal", "hard"]
        self.net_addr = None          # куда возвращаться после обрыва
        self.net_token = None         # с каким ключом возвращаться
        self.net_end = "net.lost"     # почему закончилась сетевая игра (текст для меню)
        self.reconnect_until = None   # пока не None — связь потеряна, пытаемся вернуться
        self.menu_sent = False        # что последним сказали серверу про своё меню

        self.lobby_conn = None        # соединение с сервером на экране комнат
        self.lobby_addr = None
        self.lobby_server = None
        self.lobby_players = []
        self.lobby_games = []
        self.lobby_you = None
        self.lobby_index = 0
        self.lobby_error = None
        self.lobby_notice = None      # надпись в лобби («Соперник пришёл!»)
        self.lobby_id = None          # номер сервера (для запомненного входа)
        self.lobby_bots = []          # сети ботов сервера
        self.lobby_levels = ["easy", "normal", "hard"]
        self.finder = None            # поиск серверов в сети, пока открыт экран серверов
        self.notice_until = 0.0

        self.incoming = None          # окно вызова: входящий {"from", "name", "until"}
        self.outgoing = None          # окно вызова: исходящий
        self.seeking = False          # ищу соперника
        self.address = address        # последний адрес сервера (строка ручного ввода)
        self.join_error = None
        self.join_pick = None         # адрес выбранной найденной игры (None — ручной ввод)
        self.join_touched = False     # игрок листал или набирал — тогда игру сами не выбираем

        self.host_server = None       # свой сервер («Создать игру»), работает в фоновом потоке
        self.net_port = net_port      # порт своего сервера (тесты ставят 0 — любой свободный)
        self.discovery_port = discovery_port    # порт поиска игр (тесты ставят None — не отвечать)
        self.warmup = False           # разминка против бота, пока ждём соперника в лобби
        self.toast = None             # уведомление с сервера поверх меню (client_away.py)


def net_property(name):
    """Свойство `Game.<name>` → `Game.net_session.<name>` (совместимость; см. A5b/B2)."""
    def get(self):
        return getattr(self.net_session, name)

    def set_value(self, value):
        setattr(self.net_session, name, value)

    return property(get, set_value, doc=f"Адаптер NetSession.{name} (duel/net_session.py).")
