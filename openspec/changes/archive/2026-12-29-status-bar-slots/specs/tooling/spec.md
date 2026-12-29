## ADDED Requirements

### Requirement: Выкладка на itch.io
Выпуск по тегу SHALL выкладывать веб-версию на Godot на itch.io (papanja/spellgunners, канал html5) через butler
с версией из тега; без секрета `BUTLER_API_KEY` шаг MUST пропускаться, не роняя выпуск.

#### Scenario: Новый тег
- **WHEN** запушен тег v0.20.0 и секрет задан
- **THEN** на itch.io появляется веб-версия 0.20.0
