"""Аддон «Тренировка ИИ» — обучение ИИ-ботов против сильного бота (duel/ai_runs.py, tools/ai_train.py).

«Запустить» — прогон отдельным процессом: игру можно закрыть, перезапустить, играть — он считает дальше.
«Остановить» — прогон доучивает шаг, сохраняет сеть, проводит итоговую проверку и выходит.
Отчёт: динамика побед над ботом по проверкам и статистика последней проверки (фарм, покупки, касты, где стоит).
Повторы проверочных партий — в «Повторах», отдельно от обычных партий.
"""
import time

from duel import ai_runs
from duel.heroes import PLAYABLE_HEROES

NAME = "Тренировка ИИ"
DESCRIPTION = "обучение ИИ-ботов против сильного бота: прогоны в фоне, отчёт, повторы"
API_VERSION = 0

ANY = "любой"
DEFAULTS = {"hero": "fire", "minutes": 480, "set": "", "selected": ""}
REFRESH = 2.0                          # раз в столько секунд — перечитать прогоны с диска (build — каждый кадр)

api = None
cache = {"at": 0.0, "runs": [], "report": {}, "note": ""}


def register(a):
    global api
    api = a
    for k, v in DEFAULTS.items():
        api.storage.setdefault(k, v)
    api.add_screen("Тренировка ИИ", build)


def setter(key):
    def change(v):
        api.storage[key] = v
        api.save()
        cache["at"] = 0.0
    return change


def refresh(force=False):
    if not force and time.time() - cache["at"] < REFRESH:
        return
    cache["at"] = time.time()
    cache["runs"] = ai_runs.list_runs()
    sel = selected()
    cache["report"] = {sel["name"]: ai_runs.report(sel["name"])} if sel else {}


def selected():
    runs = cache["runs"]
    if not runs:
        return None
    name = api.storage.get("selected")
    return next((r for r in runs if r["name"] == name), runs[0])


def state_ru(r):
    st = r["status"].get("state")
    if st == "running":
        return "идёт" if r["alive"] else "прервался"
    return {"stopped": "остановлен", "finished": "закончен"}.get(st, "запускается")


def build():
    refresh()
    st = api.storage
    heroes = [ANY] + list(PLAYABLE_HEROES)
    rows = [api.Label("Новый прогон: ИИ учится против ботов (лёгкий → обычный → сильный), проверка — против сильного"),
            api.Choice("Герой", heroes, st["hero"] if st["hero"] in heroes else heroes[1], setter("hero")),
            api.Number("Минут", st["minutes"], 5, 24 * 60, 5 if st["minutes"] < 60 else 30, setter("minutes")),
            api.TextInput("Подменить (через пробел)", st["set"], setter("set")),
            api.Button("Запустить", start)]
    if cache["note"]:
        rows.append(api.Label(cache["note"]))
    runs = cache["runs"]
    if not runs:
        rows.append(api.TextView(["Прогонов ещё нет."]))
        return rows
    sel = selected()
    names = {r["name"]: f"{r['name']} — {state_ru(r)}" for r in runs}
    rows.append(api.Choice("Прогон", [r["name"] for r in runs], sel["name"], setter("selected"), names))
    if sel["alive"]:
        if ai_runs.stop_requested(sel["name"]):
            rows.append(api.Label("останавливается: доучивает шаг и проводит итоговую проверку…"))
        else:
            rows.append(api.Button("Остановить", lambda: stop(sel["name"])))
        left = sel["status"].get("ends_at", 0) - time.time()
        if left > 0:
            total = float(sel["run"].get("args", {}).get("minutes", 1)) * 60
            rows.append(api.Progress(max(0.0, min(1.0, 1 - left / max(1.0, total))),
                                     f"осталось {left / 60:.0f} мин"))
    folders = [p for p in ai_runs.eval_folders() if p.parent.parent.name == sel["name"]]
    if folders:
        rows.append(api.Button("Смотреть партии последней проверки", lambda: api.open_replays(folders[0])))
    lines = cache["report"].get(sel["name"]) or []
    if lines:
        rows.append(api.Button("Копировать отчёт", lambda: api.copy_text("\n".join(lines))))
    rows.append(api.TextView(lines or ["…"]))
    return rows


def start():
    st = api.storage
    hero = None if st["hero"] == ANY else st["hero"]
    name = f"{hero or 'all'}-{time.strftime('%m%d-%H%M')}"
    try:
        ai_runs.start(name, hero, float(st["minutes"]), sets=st["set"].split())
        cache["note"] = f"запущен {name} — можно закрыть игру, прогон считает дальше"
        st["selected"] = name
        api.save()
    except OSError as e:
        cache["note"] = f"не запустился: {e}"
    cache["at"] = 0.0


def stop(name):
    ai_runs.stop(name)
    cache["at"] = 0.0
