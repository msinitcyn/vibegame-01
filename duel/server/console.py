"""Консоль Godot-клиента (~): строка «/команда …» разбирается здесь, на сервере, — тонкий клиент только шлёт
текст и показывает ответ. Те же команды и слова, что в консоли старого клиента (duel/client_chat.py):

    /help                          — список команд
    /items                         — коды артефактов
    /give [кому] <артефакт>        — артефакт (код или часть названия)
    /ammo [кому] [N]  /hp [кому] N  /money [кому] N  /mana [кому] N  /level [кому] N
    /bot [кому] stop|fire|play|stand|walk|noshoot|shoot|use N   — только ботам
    /drops on|off                  — мобы дают деньги за добивание или нет
    /test on|off                   — тестовый режим комнаты (тогда команды работают и без бота)

Кому: me, all, bots, left/right [first/second], blue/red/blue2/red2 (duel/testcmd.py: parse_targets).
Сами действия — duel/testcmd.py: run. Ответ — строки на языке игры (сейчас английский).
"""
from .. import i18n, testcmd
from ..config import AMMO_PACK, XP_LEVELS
from ..items import item_name

COMMANDS = {
    "help": ("help", "?"),
    "items": ("items", "list"),
    "give": ("give",),
    "ammo": ("ammo",),
    "hp": ("hp", "lives"),
    "money": ("money", "gold"),
    "mana": ("mana",),
    "level": ("level", "lvl"),
    "drops": ("drops", "drop"),
    "bot": ("bot",),
    "test": ("test",),
}
BASIC = ("help", "items")      # на сервере в интернете (без dev_tools) — только эти
NUMBERED = {   # команда -> (do, наибольшее N, N по умолчанию или None — обязательно)
    "ammo": ("ammo", testcmd.AMMO_MAX_GIVE, AMMO_PACK),
    "hp": ("hp", testcmd.HP_MAX_GIVE, None),
    "money": ("money", testcmd.MONEY_MAX_GIVE, None),
    "mana": ("mana", testcmd.MANA_MAX_GIVE, None),
    "level": ("level", len(XP_LEVELS), None),
}


def tr(key, **kw):
    return i18n.t(key, **kw)


def allowed(room):
    """Тестовые команды: с галкой «тестовый режим», в партии с ботом или в своей комнате (все люди в ней — с
    одного компьютера: своя игра за одним компьютером)."""
    if room.test_mode or room.bot_seats():
        return True
    conns = {s.conn for s in room.seats.values() if s.conn is not None}
    return len(conns) == 1 and not room.open


def run(room, pid, line):
    """Выполнить строку консоли игрока pid. Вернуть строки ответа."""
    line = str(line or "").strip()
    if line.startswith("/"):
        line = line[1:]
    words = line.split()
    if not words:
        return []
    word, args = words[0].lower(), [w.lower() for w in words[1:]]
    cmd = next((c for c, names in COMMANDS.items() if word in names), None)
    if cmd is None:
        return [tr("cmd.unknown", cmd="/" + word)]
    if not getattr(room, "dev_tools", True) and cmd not in BASIC:
        return [tr("cmd.not_on_server", cmd="/" + word)]     # сервер в интернете: только /help и /items
    if cmd == "help":
        if not getattr(room, "dev_tools", True):
            return [tr("cmd.help_basic")]
        return [tr("cmd.help_test"), tr("cmd.target_help")] + ([] if allowed(room) else [tr("cmd.test_off")])
    if cmd == "items":
        out, cur = [], ""
        for code in sorted(testcmd.item_code(k) for k in testcmd.game_items()):   # что есть в игре — по нескольку в строку
            if len(cur) + len(code) > 90:
                out.append(cur.rstrip(", "))
                cur = ""
            cur += code + ", "
        return out + [cur.rstrip(", ")]
    if cmd == "test":
        if args and args[0] in ("on", "off"):
            room.test_mode = args[0] == "on"
            room.log(f"{pid}: тестовый режим {'вкл' if room.test_mode else 'выкл'} (консоль)")
        return [tr("cmd.test_state_on" if room.test_mode else "cmd.test_state_off")]
    if room.phase != "play" or room.match.winner:
        return [tr("cmd.console_in_match")]
    if not allowed(room):
        return [tr("cmd.test_off")]
    pids = [p.id for p in room.match.players]
    bot_pids = set(room.bot_seats())
    targets, rest = testcmd.parse_targets(args, pids, bot_pids, pid)
    if len(rest) == len(args) and rest:          # цель хвостом: /give lasso bot, /ammo 50 me
        if rest[-1] in testcmd.FOE_WORDS:
            targets, rest = sorted(bot_pids) or [room.match.other(room.match.player(pid)).id], rest[:-1]
        elif rest[-1] in testcmd.ME_WORDS:
            targets, rest = [pid], rest[:-1]
    label = ", ".join(targets) if targets else "—"
    if cmd == "drops":
        on = True if args and args[0] in testcmd.ON_WORDS else False if args and args[0] in testcmd.OFF_WORDS else None
        if on is None:
            return [tr("cmd.drops_usage")]
        return _do(room, pid, {"do": "drops", "on": on}, tr("cmd.drops_on" if on else "cmd.drops_off"))
    if cmd == "bot":
        if len(rest) == len(args):               # без цели — все боты
            targets = sorted(bot_pids)
        if not targets:
            return [tr("cmd.bot_none")]
        if not all(t in bot_pids for t in targets):
            return [tr("cmd.bot_only")]
        label = ", ".join(targets)
        w = rest[0] if rest else ""
        if w in testcmd.USE_WORDS:
            n = rest[1] if len(rest) > 1 else "1"
            if not n.isdigit() or not 1 <= int(n) <= 4:
                return [tr("cmd.bot_usage")]
            return _do(room, pid, {"do": "bot", "use": int(n) - 1, "targets": targets},
                       tr("cmd.bot_target", mode=f"use {n}", targets=label))
        mode = next((m for m, names in testcmd.MODE_WORDS.items() if w in names), None)
        if mode is None:
            return [tr("cmd.bot_usage")]
        return _do(room, pid, {"do": "bot", "mode": mode, "targets": targets},
                   tr("cmd.bot_target", mode=mode, targets=label))
    if not targets:
        return [tr("cmd.no_target")]
    if cmd == "give":
        if not rest:
            return [tr("cmd.give_usage")]
        kind = testcmd.find_item(" ".join(rest))
        if kind is None:
            return [tr("cmd.no_item", name=" ".join(rest))]
        return _do(room, pid, {"do": "give", "kind": kind, "targets": targets},
                   tr("cmd.gave_target", item=item_name(kind), targets=label))
    do, top, default = NUMBERED[cmd]
    n = rest[0] if rest else (str(default) if default is not None else "")
    if len(rest) > 1 or not n.isdigit() or not 1 <= int(n) <= top:
        return [tr(f"cmd.{cmd}_usage", max=top)]
    return _do(room, pid, {"do": do, "n": int(n), "targets": targets},
               tr(f"cmd.{cmd}_target", n=n, targets=label))


def _do(room, pid, msg, ok):
    bots = {p: room.bots[p] for p in room.bot_seats() if p in room.bots}
    if not testcmd.run(room.match, bots, pid, msg):
        return [tr("cmd.test_fail")]
    room.rec().action(pid, msg)                  # в повтор: команда игрока
    room.log(f"{pid} консоль: {msg}")
    return [ok]
