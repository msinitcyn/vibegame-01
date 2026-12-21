"""Документация протокола v2 из схемы (duel/protocol2/schema.py).

    python tools/protocol_docs.py            # docs/protocol.md и assets/protocol/schema.json
    python tools/protocol_docs.py --check    # код 1, если файлы устарели (тест зовёт)
    python tools/protocol_docs.py --objects  # docs/protocol-objects.md — поля объектов снимка
                                              # по партиям ботов (пересоздавать после правок снимка)
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from duel.protocol2 import schema  # noqa: E402

DOC = ROOT / "docs" / "protocol.md"
SCHEMA = ROOT / "assets" / "protocol" / "schema.json"
OBJECTS = ROOT / "docs" / "protocol-objects.md"

HEAD = """# Протокол v2 (тонкий клиент)

Сгенерировано `tools/protocol_docs.py` из `duel/protocol2/schema.py` — не править руками.
Машиночитаемо — `assets/protocol/schema.json`. Поля объектов снимка — `docs/protocol-objects.md`.

Провод: JSON-строки по TCP или кадры WebSocket, поток сервер→клиент сжат zlib (как v1).
Основная версия: PROTO2 = {proto2}. Незнакомые поля клиент пропускает; новое необязательное поле
версию не меняет.

Порядок: клиент шлёт `hello` с `proto: 2` → сервер `hello` → лобби (сообщения v1) → `join` →
`room_state`, `static`, затем `snap` (опорный раз в секунду, между ними — разности) и `room_state`
при изменениях. Сборка состояния из `static` и `snap` — `duel/protocol2/delta.py: apply`.

**Пакет содержимого.** В `hello` сервера — `content` (версия, хеш) и `content_port` (или `content_url`
за прокси). Клиент берёт `manifest.json` по HTTP (файлы и их хеши), докачивает только изменившиеся файлы
(`files/<путь>?<хеш>`) и кладёт к себе; `content.json` — числа конфига, артефакты, герои, магазины, эффекты,
тексты. Сборка — `duel/content_pack.py`. Не хватает больше половины пакета (первый запуск) — клиент берёт один
архив `core.zip` (`bundle` в манифесте): всё, кроме музыки, и музыка, нужная сразу (`core_music`: дорожка меню `first_music` и дорожки роликов); остальная музыка — потом.

**Номера.** Godot читает все числа JSON как дробные и возвращает номер участника или комнаты как `3.0`; сервер
принимает и такой (`protocol.number`).

**Несколько мест.** `join` с `seats: [...]` — хотсит на одном соединении; в `cmd` тогда поле `seat`.

**Комнаты одного соединения.** `replay_open` — повтор: сервер пересчитывает партию и шлёт тот же поток
(`room_state.phase = "replay"`), `replay_ctl` — пауза, скорость, перемотка. `scenario_open` — обучение:
клиент играет за `room_state.scenario.you`, сервер присылает `hint` (ключ текста) и `goal_done`.
`leave` — назад в лобби.

**Записи** (ролик, сценки справки) — файлы `records/*.rec.gz` из пакета: строка заголовка, затем кадры
`{{s, t, static?, snap, events?, cam, shake?}}` — те же `static`/`snap`, что в потоке
(`duel/protocol2/record.py`). Клиент проигрывает их сам, без сервера.

**Проверка.** `python tools/proto2_client.py` — тестовый клиент v2 (бот по снимкам);
`python -m duel.server --selftest` — сервер сам проходит обучение клиентом v2.
"""


def markdown():
    out = [HEAD.format(proto2=schema.PROTO2)]
    groups = ((schema.S2C, "Сервер → клиент", False), (schema.C2S, "Клиент → сервер", False),
              (schema.S2C, "Лобби и комната (как v1): сервер → клиент", True),
              (schema.C2S, "Лобби и комната (как v1): клиент → сервер", True))
    for direction, title, lobby in groups:
        out.append(f"\n## {title}\n")
        for m in schema.MESSAGES:
            if m.direction != direction or (m in schema.LOBBY_MESSAGES) != lobby:
                continue
            out.append(f"\n### `{m.type}`\n\n{m.doc}\n")
            if m.fields:
                out.append("\n| Поле | Тип | Обяз. | Что |\n|---|---|---|---|")
                for f in m.fields:
                    out.append(f"| `{f.name}` | {f.type} | {'да' if f.required else ''} | {f.doc} |")
    return "\n".join(out) + "\n"


def schema_json():
    return json.dumps(schema.json_schema(), ensure_ascii=False, indent=1) + "\n"


def objects_markdown(seconds=40):
    """Поля объектов снимка — по партиям ботов (1×1 и 2×2, все герои)."""
    from duel.brain import SmartBot
    from duel.commands import Command
    from duel.match import Match, STEP
    from duel.snapshot import snapshot
    heroes = ("fire", "light", "wind", "frost", "dark", "earth")
    seen, counts, top = {}, {}, {}
    games = [(i, "1v1", {"blue": heroes[i], "red": heroes[(i + 1) % 6]}) for i in range(6)] + [(9, "2v2", None)]
    for seed, mode, hs in games:
        m = Match(seed=seed, mode=mode, heroes=hs)
        m.start()
        bots = {p.id: SmartBot(m, p.id, "hard", seed + k) for k, p in enumerate(m.players)}
        for t in range(int(seconds / STEP)):
            m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
            if t % 30:
                continue
            for view in ("blue", None):
                snap = json.loads(json.dumps(snapshot(m, view)))
                for name, value in snap.items():
                    if isinstance(value, list) and all(isinstance(o, dict) for o in value):
                        kinds = seen.setdefault(name, {})
                        for o in value:
                            counts[name] = counts.get(name, 0) + 1
                            for k, v in o.items():
                                kinds.setdefault(k, [set(), 0])
                                kinds[k][0].add(type(v).__name__)
                                kinds[k][1] += 1
                    else:
                        top.setdefault(name, set()).add(type(value).__name__)
    out = ["# Объекты снимка (протокол v2)", "",
           "Сгенерировано `tools/protocol_docs.py --objects` по партиям ботов. «Всегда» — поле было у каждого",
           "увиденного объекта; иначе — бывает не всегда. Виды без примеров в этих партиях — без полей.", "",
           "## Поля верхнего уровня", "", "| Поле | Типы |", "|---|---|"]
    out += [f"| `{k}` | {', '.join(sorted(v))} |" for k, v in sorted(top.items())]
    for name in sorted(seen):
        out += ["", f"## `{name}`", ""]
        if not seen[name]:
            out.append("_(в этих партиях не встретились)_")
            continue
        out += ["| Поле | Типы | Всегда |", "|---|---|---|"]
        for k, (types, n) in sorted(seen[name].items()):
            out.append(f"| `{k}` | {', '.join(sorted(types))} | {'да' if n == counts[name] else ''} |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--objects", action="store_true")
    a = ap.parse_args()
    files = {DOC: markdown(), SCHEMA: schema_json()}
    if a.check:
        stale = [str(p.relative_to(ROOT)) for p, text in files.items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("устарели:", ", ".join(stale), "— python tools/protocol_docs.py")
            return 1
        return 0
    if a.objects:
        files = {OBJECTS: objects_markdown()}
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print("записан", p.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
