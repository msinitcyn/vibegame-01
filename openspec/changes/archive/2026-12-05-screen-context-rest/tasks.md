# Tasks

## 1. Контекст

- [x] 1.1 `screen_method` и `ScreenContext.memo`; `ctx.game` отсутствует
- [x] 1.2 Явные свойства полей и белый список экранных хелперов

## 2. Экраны

- [x] 2.1 `@screen_method` на меню, справке, выборе героев, лобби/сети, аддонах и админе
- [x] 2.2 Клавиши/щелчки меню и лобби идут через контекст
- [x] 2.3 `self.__dict__` экранных кэшей → `self.memo`

## 3. Проверки

- [x] 3.1 `pytest -q -m "not slow"` — зелёный
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток правил без пересохранения
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate screen-context-rest --strict`

## 4. Документация

- [x] 4.1 Обновить `docs/arch-tasks/B3c.md` и `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение
