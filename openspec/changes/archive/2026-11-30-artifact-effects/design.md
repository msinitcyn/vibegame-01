# Design

## Context

- Эффект мага — запись `Unit.effects[имя] = оставшееся время` (`duel/entities.py`). Что эффект делает, решают разбросанные проверки: `speed_mult` (speed, bear, quickstep, sapped, slow), `radius` (grow2, shrink, bear), `can_fire` (nofire, bear, quake), `frozen` (freeze, quake), `shot_offsets` (triple), пауза выстрела (rapid), щит (shield), плюс `brain.py`, `rules/terrain.py`, `rules/combat.py`, `rules/mobs.py`.
- Списки свойств эффектов разнесены по файлам: `DURATION` (config), `WEAPON_ITEMS`, `BAD_EFFECTS` (items.py), `CHARGE_ITEMS`, `ITEM_LEVEL`, `HERO_ONLY_ITEMS` (config).
- Применение: `ItemsRules.apply_item` → `ITEM_HANDLERS[kind]`, иначе `foe_X` — эффект X сопернику, иначе эффект `kind` себе. 22 обработчика.
- Характеристики героя: `heroes.stat_of(u, name)` = база героя + прирост за уровень (`duel/heroes.py`).
- Отпечаток правил (`tools/fingerprint.py`) ловит любое изменение хода партии, в том числе порядок умножения чисел с плавающей точкой.
- `render.py` и `fx/` рисуют эффекты по именам из снимка — имена эффектов менять нельзя.

## Goals / Non-Goals

**Goals:**
- Новый эффект-модификатор — одна строка в таблице; новый простой артефакт — одно описание без кода.
- Перенос старых артефактов без изменения поведения (отпечаток тот же).
- Общий призыв для питомцев, турелей и блоков.
- Пилоты: 7 артефактов новых героев на новой схеме.

**Non-Goals:**
- Остальные ~57 артефактов из `docs/artifacts.md` — следующим изменением (можно отдать другому агенту).
- Уникальная графика новых артефактов: пока вид и звук по умолчанию.
- Баланс чисел, переделка старых обработчиков сверх переноса, сеть 2×2 сверх снимка.
- Язык описаний вне Python (JSON/YAML) — описания остаются Python-данными.

## Decisions

### 1. Таблица эффектов — `duel/effects.py`

```python
EFFECTS = {
    # имя: Effect(...)
    "speed":     Effect(mods={"speed": mul("SPEED_FACTOR")}),
    "bear":      Effect(mods={"speed": mul("BEAR_SPEED"), "size": mul("BEAR_SIZE")}, flags={"nofire"}),
    "quickstep": Effect(mods={"speed": mul_plus("SPEEDSTEAL")}),       # ×(1+SPEEDSTEAL)
    "sapped":    Effect(mods={"speed": mul_minus("SPEEDSTEAL")}, bad=True),
    "slow":      Effect(mods={"speed": mul_minus("WATER_SLOW")}, bad=True),
    "rapid":     Effect(mods={"shot_cd": mul("RAPID_FACTOR")}, weapon=True),
    "nofire":    Effect(flags={"nofire"}, bad=True),
    "quake":     Effect(bad=True, stack="reset"),                       # оглушение по фазам — свой код
    "hexed":     Effect(mods={"taken": mul("HEX_TAKEN")}, bad=True),    # пилот «Порча»
    ...
}
```

- `Effect(mods, flags, bad, weapon, stack="add"|"reset", duration="ИМЯ_КОНСТАНТЫ")`. Значения — имена констант config, читаются в момент вызова (лаборатория их крутит).
- `BAD_EFFECTS`, `WEAPON_ITEMS`, `DURATION` строятся из таблицы (старые имена остаются как производные, чтобы не трогать потребителей разом).
- Новые «характеристики» для модификаторов: `size` (радиус), `taken` (множитель получаемого урона), `dealt` (множитель урона мага). Базовое значение 1.0, в `heroes.STATS` не попадают — это не характеристики героя, а только модификаторы.
- **Порядок умножения.** Множители применяются в порядке таблицы, а не словаря `effects`, и только активных эффектов. Порядок записей в таблице повторяет нынешний порядок в `speed_mult`/`radius`, поэтому числа совпадают бит в бит. Это проверяется отпечатком.
- `effects.mult(u, stat)` и `effects.has_flag(u, flag)` — две функции, которыми заменяются проверки. `speed_mult`, `radius`, `can_fire`, `frozen` остаются свойствами `Unit`, но считаются через них.
- `stat_of(u, name)` = прежнее значение × `effects.mult(u, name)` для `shot_cd`, `damage`, `melee_damage`, `range`; скорость по-прежнему умножается на `speed_mult` в одном месте — так не меняется порядок операций.
- Эффекты со сложной логикой (quake — фазы, shield — запас, freeze — счёт попаданий, invisible — проявление, triple — веер) остаются кодом, но тоже числятся в таблице (bad/weapon/stack).

### 2. Описание артефакта — `ARTIFACTS` в `duel/items.py`

```python
ARTIFACTS = {
    "shield":     Art(target="self", steps=[give("self", "shield")]),
    "foe_freeze": Art(target="foe", steps=[give("foe", "freeze")]),
    "speedsteal": Art(target="foe", steps=[give("self", "quickstep"), give("foe", "sapped")]),
    "watertrio":  Art(target="self", charges="WATER_SHOTS", steps=[custom("watertrio")]),
    "hexed":      ...
    "hex":        Art(hero="witch", level=2, target="foe", bot="fight", steps=[give("foe", "hexed")]),
    "ratesteal":  Art(hero="shadow", level=2, target="foe", bot="fight",
                      steps=[steal("shot_cd", "RATESTEAL")]),
    "shadowstep": Art(hero="shadow", level=3, target="foe", bot="fight", steps=[teleport("behind_foe")]),
    "whirlpool":  Art(hero="tide", level=3, target="land", bot="fight",
                      steps=[pull(at="cursor", r="WHIRL_R", force="WHIRL_FORCE", time="WHIRL_TIME")]),
    "napalm":     Art(hero="bomber", level=2, target="self", bot="farm", steps=[damage("mobs", "NAPALM_DAMAGE")]),
    "wolf":       Art(hero="beastmaster", level=2, target="self", bot="fight", steps=[summon("wolf")]),
    "cloud":      Art(hero="storm", level=3, target="land", bot="fight", steps=[summon("cloud", at="cursor")]),
}
```

- Поля `Art`: `hero` (заменяет `HERO_ONLY_ITEMS`), `level` (`ITEM_LEVEL`), `target` (`ITEMS[kind][0]`), `targets`/`range` (`ITEM_TARGETS`/`ITEM_RANGE`), `charges` (`CHARGE_ITEMS`), `color`, `bot`, `steps`. Цена остаётся в `ITEM_PRICES` (её крутит лаборатория).
- Старые таблицы (`ITEMS`, `HERO_ONLY_ITEMS`, `ITEM_LEVEL`, `CHARGE_ITEMS`, `ITEM_TARGETS`) строятся из `ARTIFACTS`, чтобы не переписывать сразу все места чтения. Позже их можно убрать.
- Шаги — маленькие классы с методом `run(rules, p, foe, art)`:
  - `give(who, effect, time=None)` — who: self / foe / allies / area(r);
  - `damage(who, amount)` / `heal(who, amount)` — who: foe / mobs / area(at, r);
  - `steal(stat, amount)` — даёт себе эффект `+stat`, сопернику `−stat` (пара эффектов `steal_<stat>_up/down` в таблице);
  - `pull` / `push(at, r, force, time)` — зона, которая тянет или отталкивает магов, мобов и призывы;
  - `dash(dist)` / `teleport(where)` — where: cursor / behind_foe; безопасная точка: не в стене, не за краем поля, не в чужом призыве (общая функция `safe_spot`);
  - `clear_bullets(owner)`;
  - `summon(kind, at="self"|"cursor")`;
  - `custom(name)` — вызывает старый метод `ItemsRules.use_<name>`.
- «Дубовая кора» (immune) и `deflects` остаются в `apply_item` до шагов — как сейчас.
- Подсказка боту `bot`: `fight` (рядом соперник), `farm` (рядом мобы), `escape` (мало жизней), `any`. `brain.py` выбирает применение по ней для артефактов без особого правила; старые правила бота не трогаем.

### 3. Призыв — `Summon` в `entities.py`

- `SUMMONS = {"wolf": Kind(hp=..., life=..., r=..., speed=..., act="chase", damage=..., cd=...), "cloud": Kind(act="turret", ...), ...}` — числа именами констант.
- Поведение `act`: `chase` (бежит к ближайшему врагу, кусает вплотную), `turret` (стоит, стреляет по врагу в радиусе пулей хозяина с уроном призыва), `block` (стоит, держит пули). Пули и удары по призыву ранят его (как двойников/стражей).
- Хранятся в `match.summons`; пропадают по времени, при смерти и смене жизни хозяина.
- Снимок: `summons: [{kind, x, y, r, hp, side}]`; рисует `fx/summons.py`: кружок цвета стороны с буквой/иконкой артефакта — пока без спрайтов.
- Старые `Sentry`, `Clone`, зомби не переводим: у них своя тонкая логика и анимации, перенос сломает отпечаток без пользы.

### 4. Магазин

`shop_items(hero)`: свои артефакты героя, затем артефакты основателя фракции до `HERO_SHOP_SIZE` (=4); у Воздуха без основателя — как сейчас (общий набор).

### 5. Порядок работы

1. Таблица эффектов + `mult`/`has_flag`, перевод проверок — отпечаток без изменений.
2. `ARTIFACTS` + исполнитель шагов, перевод 28 старых (простые — шагами, сложные — `custom`) — отпечаток без изменений.
3. Призыв, остальные шаги, пилоты, бот, магазин, справка — новый эталон отпечатка.

## Risks / Trade-offs

- **Плавающая точка.** Другой порядок умножения меняет отпечаток при том же поведении. → Порядок таблицы = нынешний; если не совпадает — разбираться, а не пересохранять эталон на шагах 1–2.
- **Производные таблицы.** Пока живут и `ARTIFACTS`, и старые имена, легко поправить одно и забыть другое. → Старые строятся из `ARTIFACTS` автоматически; руками их не править.
- **`custom` как лазейка.** Можно всё сложить в `custom`, и схема не поможет. → Пилоты обязаны обходиться общими шагами; `custom` — только для перенесённых старых и действительно уникальных.
- **Вид по умолчанию** скучный. → Сознательно: фундамент проверяется по правилам; графика — отдельно.
- **Сеть.** Новое поле снимка → `PROTO` +1, старые клиенты не подключатся (как обычно).
