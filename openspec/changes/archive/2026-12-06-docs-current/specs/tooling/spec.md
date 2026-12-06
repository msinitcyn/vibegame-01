# Spec Delta

## ADDED Requirements

### Requirement: Пути в документах проверяются

Документы `docs/**/*.md` и `openspec/specs/**/*.md` SHALL проверяться на полные пути
`duel/...py`, `tests/...py`, `tools/...py`; несуществующие пути MUST быть исправлены или
внесены в whitelist с причиной. Короткие имена и шаблоны (`...`) не проверяются.

#### Scenario: Несуществующий путь

- **WHEN** в документе есть `duel/no_such_file.py`
- **THEN** `tools/check_docs.py` сообщает файл и строку, код возврата 1

#### Scenario: Инструкции и спеки

- **WHEN** проверяются README/A11–A13 и `openspec/specs/`
- **THEN** несуществующих путей нет, тест зелёный
