"""Тестовые команды игры с ботом: выдать артефакт себе или боту, поставить бота в режим.

Одна логика для всех мест, где играет бот: тестовый режим и разминка (свой матч на клиенте) и
сетевая партия против бота (сервер, сообщение {"type": "test", ...} — см. net.py, room.py).

Сообщение (клиент уже нашёл код артефакта и цели; сервер всё равно проверяет):
    {"do": "give", "kind": "lasso", "targets": ["red", "blue2"]}
    {"do": "bot", "mode": "play" | "stop" | "fire" | "stand" | "walk" | "noshoot" | "shoot", "targets": [...]}
    {"do": "bot", "use": 0..3, "targets": [...]}
    {"do": "ammo", "n": 1..999, "targets": [...]}     патроны
    {"do": "hp", "n": 1..HP_MAX_GIVE, "targets": [...]}   жизни: столько и есть, и максимум
    {"do": "drops", "on": bool}                        мобы дают деньги за добивание или нет
    {"do": "mana", "n": 1..MANA_MAX_GIVE, "targets": [...]}   мана: столько и есть, и запас
    {"do": "level", "n": 1..число уровней, "targets": [...]}  уровень: опыт до этого уровня (вниз — нельзя)
    Старые сообщения с "to": "me" | "foe" тоже понимаются.
"""
from .config import GEAR_ITEMS
from .items import INSTANT_ITEMS, ITEMS, SHELVED_ITEMS, item_name

HP_MAX_GIVE = 99999                  # /hp: не больше стольких жизней
AMMO_MAX_GIVE = 999                  # /ammo: не больше стольких патронов за раз
MONEY_MAX_GIVE = 99999               # /money: не больше стольких денег за раз
MANA_MAX_GIVE = 99999                # /mana: не больше стольких маны
BOT_MODES = ("play", "stop", "fire", "stand", "walk", "noshoot", "shoot")

# слова команд чата (и русские) — разбирает client_chat
ME_WORDS = ("me", "я", "мне", "себе")
FOE_WORDS = ("bot", "foe", "бот", "боту", "ему", "сопернику")
MODE_WORDS = {
    "play": ("play", "go", "играй", "играть", "иди"),
    "stop": ("stop", "стоп", "стой", "стоять"),
    "fire": ("fire", "огонь"),
    "stand": ("stand", "стоит", "неходи"),
    "walk": ("walk", "ходи", "ходит"),
    "noshoot": ("noshoot", "nofire", "нестреляй", "нестреляет", "тихо"),
    "shoot": ("shoot", "стреляй", "стреляет"),
}
ON_WORDS = ("on", "yes", "1", "вкл", "да")
OFF_WORDS = ("off", "no", "0", "выкл", "нет")
USE_WORDS = ("use", "slot", "ячейка", "применить", "примени")

# Кого лечить/наделять: сторона + место. Пример: «/give right first lasso».
SIDE_WORDS = {
    "left": "blue", "blue": "blue", "л": "blue", "левый": "blue", "левая": "blue", "синий": "blue",
    "right": "red", "red": "red", "п": "red", "правый": "red", "правая": "red", "красный": "red",
}
SEAT_WORDS = {
    "first": "", "1": "", "captain": "", "lead": "", "капитан": "", "первый": "", "первая": "",
    "second": "2", "2": "2", "mate": "2", "напарник": "2", "второй": "2", "вторая": "2",
}
ALL_WORDS = ("all", "everyone", "все", "всех", "каждый")
BOT_TARGET_WORDS = ("bots", "боты", "бот", "bot")


def _norm(text):
    return " ".join(text.lower().replace("ё", "е").replace("_", " ").replace("-", " ").split())


def item_code(kind):
    """Код вещи для консоли — из её английского названия, как в игре: «Bone Hands» → bone_hands."""
    import re
    from .i18n import TEXTS
    name = TEXTS["en"].get(f"item.{kind}", kind)
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or kind


def game_items():
    """Вещи, что есть в игре: в магазинах игровых героев (свои и нейтральные, снаряжение, банки)."""
    from .heroes import PLAYABLE_HEROES
    from .rules.economy import shop_items
    out = set()
    for h in PLAYABLE_HEROES:
        for kinds in shop_items(h).values():
            out |= set(kinds)
    return out


def parse_targets(tokens, pids, bot_pids, me):
    """Разобрать начало команды: ([pid, ...], остаток слов). Без цели — сам игрок.

    Понимает `me`, `all`, `bots`, `left/right [first/second]`, `blue/red [1/2]`, `blue2/red2`.
    """
    pids = list(pids)
    me = me if me in pids else (pids[0] if pids else None)
    if not tokens:
        return ([me] if me else []), tokens
    first = tokens[0]
    if first in ME_WORDS:
        return ([me] if me else []), tokens[1:]
    if first in ALL_WORDS:
        return pids, tokens[1:]
    if first in BOT_TARGET_WORDS:
        return sorted(bot_pids), tokens[1:]
    if first in SIDE_WORDS:
        pid = SIDE_WORDS[first]
        rest = tokens[1:]
        if rest and rest[0] in SEAT_WORDS:
            pid += SEAT_WORDS[rest[0]]
            rest = rest[1:]
        return ([pid] if pid in pids else []), rest
    if first in pids:
        return [first], tokens[1:]
    return ([me] if me else []), tokens


def find_item(text):
    """Код артефакта по коду или части названия (на языке игры); None — не нашёлся или их несколько."""
    word = _norm(text)
    if not word:
        return None
    live = [k for k in ITEMS if k not in SHELVED_ITEMS]  # артефакты «на полке» консоль не знает
    raw = text.lower().strip()
    if raw in live:                                      # внутренний код (старые команды, повторы)
        return raw
    codes = {_norm(item_code(k)): k for k in live}       # код из английского названия (как в /items)
    if word in codes:
        return codes[word]
    names = {k: _norm(item_name(k)) for k in live}
    exact = [k for k, n in names.items() if n == word]
    if exact:
        return exact[0]
    found = [k for k, n in names.items() if word in n]
    return found[0] if len(found) == 1 else None


def grant(match, p, kind):
    """Артефакт магу — как при подборе: мгновенный срабатывает сразу, остальные — в ячейку или очередь."""
    if kind in INSTANT_ITEMS or kind in GEAR_ITEMS:     # снаряжение — сразу в свою ячейку
        match.apply_item(p, kind)
    else:
        p.inventory.add(kind)


def run(match, bots, pid, msg):
    """Выполнить тестовую команду игрока pid. True — выполнена.

    targets — список цветов; старые сообщения с to=me/foe тоже понимаются. Для /bot targets
    должны быть ботами, иначе команда не выполняется.
    """
    if not isinstance(msg, dict):
        return False
    do = msg.get("do")
    explicit = isinstance(msg.get("targets"), list) and bool(msg["targets"])
    targets = msg.get("targets") if explicit else []
    if not explicit and do == "bot" and isinstance(bots, dict) and bots:
        targets = list(bots)                     # старый /bot stop — все боты
    if not targets:
        to = msg.get("to")
        other = match.other(match.player(pid)).id
        targets = [other if to == "foe" else pid]
    targets = [t for t in targets if isinstance(t, str) and t in match.by_id]
    if not targets:
        return False
    if do == "give":
        kind = msg.get("kind")
        if not isinstance(kind, str) or kind not in ITEMS or kind in SHELVED_ITEMS:
            return False
        for t in targets:
            grant(match, match.player(t), kind)
        return True
    if do == "ammo":
        n = msg.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= AMMO_MAX_GIVE:
            return False
        for t in targets:
            match.player(t).ammo += n
        return True
    if do == "hp":
        n = msg.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= HP_MAX_GIVE:
            return False
        done = False
        for t in targets:
            p = match.player(t)
            if p.dead_at is not None:
                continue
            if p.bear_saved is not None:              # медведь: жизни мага (вернутся после превращения)
                p.bear_saved = n
            else:
                p.hp = n
            p.max_hp = n
            done = True
        return done
    if do == "money":
        n = msg.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MONEY_MAX_GIVE:
            return False
        for t in targets:
            match.player(t).money += n
        return True
    if do == "mana":
        n = msg.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MANA_MAX_GIVE:
            return False
        for t in targets:
            p = match.player(t)
            p.max_mana = max(p.max_mana, n)
            p.mana = float(n)
        return True
    if do == "level":
        from .config import XP_LEVELS
        n = msg.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(XP_LEVELS):
            return False
        for t in targets:
            p = match.player(t)
            need = XP_LEVELS[n - 1]
            if p.xp < need:
                match.gain_xp(p, need - p.xp)
        return True
    if do == "drops" and isinstance(msg.get("on"), bool):
        match.drops = msg["on"]
        return True
    if do == "bot":
        if not isinstance(bots, dict):
            bots = {t: bots for t in targets} if bots is not None else {}
        if not all(t in bots and bots[t] is not None for t in targets):
            return False
        use = msg.get("use")
        if isinstance(use, int) and not isinstance(use, bool) and 0 <= use <= 3:
            for t in targets:
                bots[t].use_next = use
            return True
        mode = msg.get("mode")
        if mode in BOT_MODES:
            for t in targets:
                set_bot_mode(bots[t], mode)
            return True
    return False


def set_bot_mode(bot, mode):
    """play / stop / fire — режим целиком; stand, walk, noshoot, shoot — по одному запрету в обычной игре."""
    if mode in ("play", "stop", "fire"):
        bot.mode = mode
        bot.walk = bot.shoot = True
        return
    bot.mode = "play"
    if mode in ("stand", "walk"):
        bot.walk = mode == "walk"
    else:
        bot.shoot = mode == "shoot"
