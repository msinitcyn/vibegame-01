# Spec Delta

## ADDED Requirements

### Requirement: Пакет server

Серверный код SHALL жить в пакете `duel/server/` (`protocol.py`, `room.py`, `runner.py`, `transport.py`, `lobby.py`), а старые импорты `duel.server` и `duel.room` MUST продолжать работать через реэкспорт. `Room` MUST NOT собирать JSON, транспорт MUST NOT знать правила партии. Команда `python -m duel.server` MUST работать без изменений.

#### Scenario: Старый клиент и старый импорт

- **WHEN** старый клиент присылает сообщения прежнего формата, а код импортирует `Server` из `duel.server` или `Room` из `duel.room`
- **THEN** сообщения разбираются и обрабатываются как до шага, импорты возвращают те же классы, а сетевой формат и `PROTO` не меняются
