# Proposal

## Why

A13-2: описание должно соответствовать коду. После A11/A12 README всё ещё говорил про 12 миксинов и
`duel/server.py`, план — про старые файлы, а несуществующие пути никто не ловил.

## What Changes

- `docs/arch-tasks/README.md`: «Проект за 1 минуту» — текущие `Game` без миксинов, объекты,
  `duel/ui/`, `duel/server/`, `duel/config/`, `duel/entities/`, `duel/pick/`, `screen_pick.py`.
- `docs/architecture-plan.md`: раздел 3 (долги/метрики), раздел 4 (фактическая раскладка),
  раздел 6 (A12/A13/pick-session), раздел 12 (ADR-002 выбора героев), метрика «После A13».
- `tools/check_docs.py`: полные пути `duel/...py`, `tests/...py`, `tools/...py` в `docs/**/*.md` и
  `openspec/specs/**/*.md`; исторические — в whitelist с причиной; короткие имена/`...` не проверяются.
- `tests/test_docs.py`: сторож — README/A11–A13/спеки без несуществующих путей; отрицательный тест.
- Поведение игры, `PROTO`, баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `tooling`: документы проверяются `tools/check_docs.py`; пути в инструкциях и спеках соответствуют
  репозиторию.

## Impact

- Документы: README, план, A12/A13, очередь.
- Инструменты: новый `tools/check_docs.py`; `tests/test_docs.py` +2.
- Код игры не меняется.
