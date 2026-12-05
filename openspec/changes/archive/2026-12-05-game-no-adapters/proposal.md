# Proposal

## Why

A5/B1/B2/B3b/B3c вынесли владельцев состояния (`Session`, `App`, `NetSession`, `PlayView`,
`SettingsView`, `KeysView`), но `Game` до сих пор отдаёт их поля 87 свойствами-адаптерами. Из-за этого
у каждого поля два адреса (`game.match` и `game.session.match`), а `game.py` остаётся большим фасадом.
Это первая часть A11: убрать адаптеры и оставить короткий тестовый фасад.

## What Changes

- Код `duel/` (миксины `Game`, экраны, `ScreenContext`, ролики, `selftest`) читает и пишет состояние
  напрямую: `session.match`, `app.settings`, `net_session.net`, `play_view.pending`,
  `settings_view.page`, `keys_view.tab` и т. д.
- 87 свойств-адаптеров (`session_property`, `app_property`, `net_property`, `play_view_property`,
  `view_property`) удаляются из `Game`.
- На `Game` остаётся явный тестовый/аддонский фасад из шести свойств (`match`, `snap`, `settings`,
  `net`, `paused`, `countdown`) с комментарием «внутри `duel/` не использовать».
- `duel/` (кроме `game.py`) больше не использует имена фасада через `self` — это закрепляет тест.
- На время перехода `Game.__setattr__` запрещает присваивание удалённым именам с подсказкой, куда
  писать; сторож убирается в последней части A11.
- Тесты переводятся на прямые пути владельцев скриптом; шесть частых имён остаются на фасаде.
- Поведение, вид, снимок, команды, повторы, `PROTO` и баланс MUST NOT меняться.

**BREAKING (внутри кода):** обращение `game.<удалённое имя>` из `duel/` и тестов больше не работает;
вместо него — `game.<владелец>.<поле>`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: требования «Состояние партии в Session», «Окно, звук и цикл в App», «Состояние кадра
  партии в PlayView» и «Состояние настроек и клавиш» больше не требуют адаптеров `Game`; добавляется
  требование о прямом доступе к владельцам и коротком тестовом фасаде без изменения поведения.

## Impact

- Код: `duel/game.py`, `duel/client_*.py`, `duel/screens*.py`, `duel/screen_context.py`,
  `duel/screen_table.py`, `duel/movie*.py`, `duel/selftest.py`.
- Тесты: `tests/*` — замена `game.<адаптер>` на `game.<владелец>.<поле>`; новые тесты-сторожа.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md` (итог части 1).
- Не затрагивается: правила, баланс, `PROTO`, формат снимка/команд/реплеев, сервер, лаборатория.
