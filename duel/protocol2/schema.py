"""Схема сообщений протокола v2 — одно место описания для сервера, тестов и других клиентов (Godot).

Из неё `tools/protocol_docs.py` делает `docs/protocol.md` (таблицы) и `assets/protocol/schema.json`
(JSON Schema). `validate(msg, direction)` — проверка сообщения без сторонних библиотек.

Правила совместимости: основная версия PROTO2 растёт при несовместимом изменении (поле убрано,
сменило тип или смысл); новое необязательное поле — без роста, клиент незнакомые поля пропускает.
"""
from dataclasses import dataclass, field as _field, fields as _dc_fields

from ..commands import Command
from ..wire import NETWORK_FIELDS, WIRE_NAMES

PROTO2 = 2                       # основная версия протокола v2
S2C, C2S = "s2c", "c2s"          # сервер → клиент, клиент → сервер

TYPES = {
    "int": (int,),
    "num": (int, float),
    "str": (str,),
    "bool": (bool,),
    "list": (list,),
    "dict": (dict,),
    "any": None,
}


@dataclass(frozen=True)
class Field:
    name: str
    type: str                    # ключ TYPES; "int?" — может быть null
    doc: str = ""
    required: bool = True

    @property
    def base(self):
        return self.type.rstrip("?")

    @property
    def nullable(self):
        return self.type.endswith("?")


@dataclass(frozen=True)
class Message:
    type: str
    direction: str
    doc: str
    fields: tuple = _field(default_factory=tuple)


def F(name, type_, doc="", required=True):
    return Field(name, type_, doc, required)


def O(name, type_, doc=""):
    return Field(name, type_, doc, required=False)


# Команда такта: поля — из Command (новое поле команды попадает в схему само)
_CMD_TYPES = {"move": "list?", "fire": "bool", "melee": "bool", "use_slot": "int?", "aim": "num?",
              "reach": "num?", "pick": "str?", "swap": "list?", "burn": "bool", "hold": "bool", "summon_to": "list?",
              "aim_at": "list?"}
_CMD_DOC = {"move": "[dx, dy], каждое −1, 0 или 1", "fire": "нажат выстрел", "melee": "нажат ближний удар",
            "use_slot": "ячейка инвентаря 0–3", "aim": "прицел, радианы (ось Y вниз)",
            "reach": "до курсора, пикс", "pick": "герой после гибели", "swap": "[из ячейки, в ячейку]",
            "burn": "«Жжение земли»", "hold": "атака зажата (луч держится, пока true)", "aim_at": "[x, y] — точка прицела; сервер целится в неё от настоящего места мага", "summon_to": "[x, y] — куда послать ястреба; [x, y, 1] — приказ зомби, [x, y, 2] — лесным стражам; или список до трёх таких приказов (по одному каждой группе) — выделение рамкой"}


def _cmd_fields():
    names = [f.name for f in _dc_fields(Command) if f.name in NETWORK_FIELDS]
    return tuple(O(WIRE_NAMES.get(n, n), _CMD_TYPES.get(n, "any"), _CMD_DOC.get(n, "")) for n in names)


MESSAGES = (
    Message("hello", C2S, "Первое сообщение клиента v2: просит протокол v2.", (
        F("proto", "int", "2 — протокол v2 (без поля — прежний v1)"),
        F("proto2", "int", "основная версия v2 клиента (PROTO2)"),
        O("client", "str", "вид клиента: pygame, godot, web"),
        O("version", "str", "версия клиента"),
        O("content", "str", "хеш пакета содержимого в кеше клиента"),
    )),
    Message("hello", S2C, "Сервер здоровается сразу при подключении (форма v1: proto — номер v1); на hello "
            "клиента v2 отвечает вторым hello с proto=2 и proto2.", (
        F("proto", "int", "2 — ответ v2; иначе — номер протокола v1"),
        O("proto2", "int", "основная версия v2 сервера; другая — клиент пишет «обновите игру»"),
        F("server", "str", "имя сервера"),
        F("version", "str", "версия игры на сервере"),
        F("features", "list", "возможности сервера (строки)"),
        O("content", "str", "хеш пакета содержимого"),
        O("content_url", "str", "адрес пакета (если раздаёт прокси); иначе http://<адрес сервера>:content_port/"),
        O("content_port", "int", "порт HTTP пакета на том же адресе; файлы — /files/<путь>?<sha>"),
    )),
    Message("join", C2S, "Войти в комнату: игроком (одно или несколько мест — хотсит) или зрителем.", (
        O("room", "int", "номер комнаты; без него — быстрая комната или своя по token"),
        O("seats", "list", "места для этого соединения: [\"blue\", \"red\"] — хотсит"),
        O("role", "str", "player или spectator"),
        O("token", "str", "ключ места для переподключения"),
        O("name", "str", "имя игрока"),
    )),
    Message("room_state", S2C, "Состояние комнаты — при изменении (поля — как у state v1, без снимка).", (
        F("room", "int"),
        F("phase", "str", "lobby, countdown, play, over; replay, scenario — комнаты v2"),
        O("game", "int", "номер партии в комнате"),
        O("waiting", "bool", "ждём игроков (лобби комнаты)"),
        O("paused", "bool"),
        O("countdown", "num", "отсчёт до начала или после паузы, с"),
        O("hold", "any", "кто держит паузу"),
        O("menus", "dict", "место → открыто меню"),
        O("can_hold", "dict", "место → может поставить паузу"),
        O("stats", "dict", "место → статистика связи"),
        O("seats", "any", "места: кто сидит, готов, герой"),
        O("spectators", "int", "сколько зрителей"),
        O("mode", "str", "1v1, 2v2"),
        O("captains", "dict"),
        O("bot_level", "str?"),
        O("bots", "any", "уровни ботов на местах"),
        O("test_mode", "bool"),
        O("open", "bool", "своя комната открыта людям из лобби (видна в списке партий)"),
        O("pick", "dict?", "выбор героев (в лобби комнаты)"),
        O("queue", "dict?", "все готовы, но на сервере уже идёт предел партий: pos — место в очереди, limit — предел"),
        O("speed", "num", "комната повтора: скорость"),
        O("replay", "dict", "комната повтора: length (с), done"),
        O("scenario", "dict", "комната-сценарий: name, you (место игрока), goals, done"),
    )),
    Message("static", S2C, "Статика партии — при входе, переподключении и смене поля.", (
        F("room", "int"),
        F("static", "dict", "field, obstacles, shops, fountains, stumps (см. «Объекты снимка»)"),
    )),
    Message("snap", S2C, "Снимок такта: опорный (key) или разность от прошлого (см. duel/protocol2/delta.py).", (
        F("room", "int"),
        F("tick", "int", "такт сервера (60 в секунду)"),
        F("key", "bool", "true — опорный снимок: state целиком (без статики)"),
        O("state", "dict", "опорный: все поля и списки объектов"),
        O("top", "dict", "разность: изменившиеся поля верхнего уровня"),
        O("untop", "list", "разность: исчезнувшие поля верхнего уровня"),
        O("lists", "dict", "разность: вид → {add, set, del, order}"),
        O("whole", "dict", "разность: вид без ключа → список целиком"),
        O("events", "list", "события этого такта (звуки, надписи)"),
    )),
    Message("cmd", C2S, "Команда такта места (поля — как у Command, шлются только нужные).",
            (O("seat", "str", "место; без него — единственное место соединения"),) + _cmd_fields()),
    Message("replay_open", C2S, "Открыть повтор комнатой повтора: имя из «Последних игр» или файл кусками.", (
        O("name", "str", "имя записи на сервере"),
        O("i", "int", "номер куска загрузки"),
        O("n", "int", "всего кусков"),
        O("data", "str", "кусок файла (base64)"),
    )),
    Message("replay_ctl", C2S, "Управление повтором.", (
        O("pause", "bool"),
        O("speed", "num", "0.25–8"),
        O("seek", "num", "секунда партии"),
    )),
    Message("scenario_open", C2S, "Открыть комнату-сценарий (обучение, сценка с управлением).", (
        F("name", "str", "имя сценария"),
    )),
    Message("replay_error", S2C, "Повтор не открыть.", (
        F("error", "str", "noreplay — нет такой записи, bad — битый файл, version — другая версия игры, full — занято"),
    )),
    Message("scenario_error", S2C, "Комнату-сценарий не открыть.", (
        F("error", "str", "noscenario — нет такого сценария, full — занято"),
    )),
    Message("hint", S2C, "Подсказка сценария.", (
        F("key", "str", "ключ текста в пакете содержимого"),
        O("args", "dict", "подстановки"),
    )),
    Message("goal_done", S2C, "Задание сценария выполнено.", (
        F("goal", "str"),
    )),
    Message("adventure_open", C2S, "Открыть уровень приключения (свой сервер, настольная версия).", (
        O("hero", "str", "герой мага"),
        O("seed", "int", "зерно уровня; нет — случайное"),
    )),
    Message("adventure_again", C2S, "Уровень приключения заново (то же зерно)."),
    Message("level_over", S2C, "Уровень приключения кончился.", (
        F("won", "bool", "дошёл до выхода (иначе погиб)"),
    )),
)

# Лобби и комната — как в v1 (`duel/server/protocol.py`, разбор — `duel/server/lobby.py`, `room.py`)
LOBBY = "лобби и комната (как v1)"
_L = []


def _lob(type_, direction, doc, *fields):
    _L.append(Message(type_, direction, doc, tuple(fields)))


_lob("rooms", S2C, "Список комнат.", F("server", "str"), F("rooms", "list"))
_lob("lobby", S2C, "Лобби: кто в нём, партии, боты.", F("server", "str"), F("you", "any"), F("players", "list"),
     F("games", "list"), F("bots", "list"), F("levels", "list"), F("admin", "bool"))
_lob("lobby_chat_log", S2C, "Чат лобби — последние строки.", F("lines", "list"))
_lob("lobby_chat", S2C, "Строка чата лобби.", F("from", "any"), F("name", "str"), F("text", "str"))
_lob("challenged", S2C, "Вас вызвали на партию.", F("from", "any"), F("name", "str"), F("left", "num"))
_lob("challenge_over", S2C, "Вызов снят.", F("from", "any"))
_lob("declined", S2C, "Вызов отклонён.", F("name", "str"), O("why", "str?"))
_lob("seat", S2C, "Место в комнате выдано.", F("room", "int"), F("you", "str"), F("token", "str"))
_lob("seats", S2C, "Все места соединения в комнате (за одним компьютером — несколько); после «seat» и при каждой "
     "смене мест (room_setup, смена режима).", F("room", "int"), F("you", "list", "места, первое — главное"),
     F("tokens", "dict", "место → ключ переподключения"))
_lob("watch", S2C, "Вошли зрителем.", F("room", "int"))
_lob("full", S2C, "Мест или комнат нет.", O("why", "str?"))
_lob("noroom", S2C, "Такой комнаты нет.")
_lob("room_closed", S2C, "Комната закрыта.", O("why", "str?"))
_lob("seat_held", S2C, "Ответ на seat_check: место ждёт игрока в этой комнате.", F("room", "int"))
_lob("seat_gone", S2C, "Ответ на seat_check: места нет; why — почему партию закрыли без игрока.", O("why", "str?"))
_lob("bots", S2C, "Сети ИИ на сервере (админ).", F("list", "list"), F("levels", "list"))
_lob("bot_error", S2C, "Ошибка загрузки или удаления сети.", F("error", "str"), O("name", "str"))
_lob("bot_uploaded", S2C, "Сеть загружена.", F("name", "str"))
_lob("bot_deleted", S2C, "Сеть удалена.", F("name", "str"))
_lob("auth", S2C, "Итог входа, регистрации, выхода.", F("ok", "bool"), O("user", "str?"), O("token", "str"),
     O("admin", "bool"), O("why", "str"))
_lob("recent", S2C, "«Последние игры» — список.", F("list", "list"))
_lob("recent_part", S2C, "Кусок записи «Последних игр».", F("id", "str"), O("i", "int"), O("n", "int"),
     O("data", "str"), O("error", "str"))
_lob("pong", S2C, "Ответ на ping.", F("t", "num"))
_lob("chat", S2C, "Строка чата комнаты.", F("from", "any"), F("name", "str"), F("text", "str"))
_lob("console", S2C, "Ответ консоли (~): строки на языке игры.", F("lines", "list"))
_lob("bye", S2C, "Сервер закрывает соединение.")

_lob("compress", C2S, "Включить сжатие потока сервер→клиент (zlib).")
_lob("crash", C2S, "Отчёт о падении игры.", O("text", "str"), O("version", "str"))
_lob("rooms", C2S, "Запросить список комнат.")
_lob("lobby", C2S, "Войти в лобби.", O("name", "str"), O("version", "str"))
_lob("recent", C2S, "Запросить «Последние игры».")
_lob("recent_get", C2S, "Скачать запись «Последних игр» (v2: смотреть — replay_open).", F("id", "str"))
_lob("admin_bots", C2S, "Список сетей ИИ (админ).")
_lob("bot_upload", C2S, "Загрузить сеть ИИ кусками (админ).", F("name", "str"), O("i", "int"), O("n", "int"),
     O("data", "str"))
_lob("bot_delete", C2S, "Удалить сеть ИИ (админ).", F("name", "str"))
_lob("lobby_chat", C2S, "Написать в чат лобби.", F("text", "str"))
_lob("challenge", C2S, "Вызвать игрока лобби.", F("to", "any"))
_lob("cancel", C2S, "Снять свой вызов.")
_lob("answer", C2S, "Ответить на вызов.", F("from", "any"), F("accept", "bool"))
_lob("seek", C2S, "Искать соперника.")
_lob("unseek", C2S, "Перестать искать.")
_lob("team_game", C2S, "Командная партия (2×2) из лобби.")
_lob("bot_game", C2S, "Партия с ботом (старое; новое — play и room_setup).", O("level", "str"))
_lob("play", C2S, "«Играть»: своя комната игрока (создаётся при первом play: 1×1, игрок на синем; ответ — seat и "
     "seats). Уже в комнате — повторно её места.")
_lob("room_setup", C2S, "Своя комната до отсчёта (любой человек комнаты): режим; кто на месте — bot (бот), local "
     "(второй игрок за этим компьютером, то же соединение), free (убрать бота или своё лишнее место); "
     "открыта ли людям из лобби.", O("mode", "str", "1v1, 2v2"), O("seat", "str"),
     O("who", "str", "bot, local, free (вместе с seat)"), O("open", "bool"))
_lob("wait", C2S, "Человек выбирает, как войти — не закрывать соединение.")
_lob("register", C2S, "Регистрация.", F("name", "str"), F("password", "str"))
_lob("login", C2S, "Вход.", F("name", "str"), F("password", "str"))
_lob("logout", C2S, "Выход.", O("token", "str"))
_lob("resume", C2S, "В лобби — вход по ключу (token); в комнате — снять паузу.", O("token", "str"))
_lob("create", C2S, "Создать комнату.", O("name", "str"), O("seats", "list", "места этому соединению (хотсит)"))
_lob("seat_check", C2S, "Новый запуск: ждёт ли место с этим ключом (ответ seat_held / seat_gone).", F("token", "str"))
_lob("seat_abandon", C2S, "Отказаться от места с этим ключом: партия закрывается.", F("token", "str"))
_lob("leave", C2S, "Уйти (из комнаты — в лобби; из лобби — закрыть).", O("journal", "any"))
_lob("buy", C2S, "Купить в магазине, на котором стоит маг.", F("kind", "str"), O("seat", "str"))
_lob("ready", C2S, "Готов / не готов.", F("ready", "bool"))
_lob("name", C2S, "Сменить имя.", F("name", "str"))
_lob("hero", C2S, "Смотреть героя (старый выбор).", F("hero", "str"))
_lob("draft", C2S, "Действие выбора героев.", F("action", "str"), O("hero", "str"), O("side", "str"),
     O("pool", "list"))
_lob("pick", C2S, "Выбор героя после гибели.", F("hero", "str"))
_lob("seat_bot", C2S, "Бот на место (1×1 и 2×2).", F("seat", "str"), F("on", "bool"))
_lob("switch", C2S, "Пересесть на свободное место (2×2).", F("seat", "str"))
_lob("bot", C2S, "Позвать бота на свободное место (1×1).")
_lob("bot_level", C2S, "Уровень или сеть бота.", F("level", "str"))
_lob("net_report", C2S, "Журнал связи после разрыва.", O("journal", "any"))
_lob("ping", C2S, "Пинг и статистика связи.", F("t", "num"), O("stats", "dict"))
_lob("chat", C2S, "Написать в чат комнаты.", F("text", "str"))
_lob("console", C2S, "Строка консоли (~): /help, /give, /money … — разбирает сервер (duel/server/console.py).",
     F("text", "str"), O("seat", "str"))
_lob("test_mode", C2S, "Тестовые команды вкл/выкл.", F("on", "bool"))
_lob("test", C2S, "Тестовая команда (с ботом или в тестовом режиме).", F("do", "str"))
_lob("menu", C2S, "Открыл/закрыл меню (пауза в партии с ботом).", F("open", "bool"))
_lob("pause", C2S, "Пауза; pause: false — снять (как resume).", O("pause", "bool"))

LOBBY_MESSAGES = tuple(_L)
MESSAGES = MESSAGES + LOBBY_MESSAGES

BY_KEY = {(m.direction, m.type): m for m in MESSAGES}


def validate(msg, direction):
    """Ошибки сообщения (пустой список — годится). Незнакомые поля — не ошибка."""
    if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
        return ["нет type"]
    spec = BY_KEY.get((direction, msg["type"]))
    if spec is None:
        return [f"неизвестное сообщение {direction}:{msg['type']}"]
    errors = []
    for f in spec.fields:
        if f.name not in msg:
            if f.required:
                errors.append(f"{msg['type']}: нет поля {f.name}")
            continue
        value = msg[f.name]
        if value is None:
            if not f.nullable and f.base != "any":
                errors.append(f"{msg['type']}.{f.name}: null")
            continue
        allowed = TYPES[f.base]
        if allowed is not None and (not isinstance(value, allowed) or (f.base in ("int", "num") and isinstance(value, bool))):
            errors.append(f"{msg['type']}.{f.name}: {type(value).__name__}, ждали {f.type}")
    return errors


_JSON_TYPES = {"int": "integer", "num": "number", "str": "string", "bool": "boolean", "list": "array",
               "dict": "object"}


def json_schema():
    """JSON Schema (draft 2020-12): одно определение на сообщение, s2c и c2s — отдельно."""
    defs = {}
    for m in MESSAGES:
        props = {"type": {"const": m.type}}
        for f in m.fields:
            if f.base == "any":
                props[f.name] = {"description": f.doc} if f.doc else {}
                continue
            t = _JSON_TYPES[f.base]
            prop = {"type": [t, "null"] if f.nullable else t}
            if f.doc:
                prop["description"] = f.doc
            props[f.name] = prop
        defs[f"{m.direction}_{m.type}"] = {
            "description": m.doc, "type": "object", "properties": props,
            "required": ["type"] + [f.name for f in m.fields if f.required],
        }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"Spellgunners protocol v2 (PROTO2={PROTO2})",
        "$defs": defs,
        "s2c": {"oneOf": [{"$ref": f"#/$defs/{k}"} for k in defs if k.startswith("s2c_")]},
        "c2s": {"oneOf": [{"$ref": f"#/$defs/{k}"} for k in defs if k.startswith("c2s_")]},
    }
