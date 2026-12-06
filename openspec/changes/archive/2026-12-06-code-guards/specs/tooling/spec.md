# Spec Delta

## ADDED Requirements

### Requirement: Сторожа кода

Имена `ScreenContext` SHALL вести к живым методам/полям (поздние поля — с причиной); ключи
`assets/lang/en.json` SHALL использоваться в коде; в `duel/` MUST NOT быть очевидно мёртвых методов.
Проверки MUST быть тестами; `ru.json`/`fi.json` не трогаются.

#### Scenario: Мёртвый ключ

- **WHEN** в `en.json` есть ключ, которого нет в коде и в известных префиксах
- **THEN** `tools/check_lang.py` и тест `test_i18n` краснеют

#### Scenario: Устаревшее имя контекста

- **WHEN** `_SCREEN_METHODS`/`_forward` содержит имя, которого нет на живом `Game` и нет в списке поздних
- **THEN** тест `test_screen_context_guard` краснеет

#### Scenario: Мёртвый метод

- **WHEN** метод `duel/` не встречается нигде, кроме определения
- **THEN** `tools/dead_methods.py` сообщает его, тест `test_dead_methods` краснеет
