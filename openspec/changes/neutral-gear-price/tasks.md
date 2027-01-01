## 1. Цены

- [ ] 1.1 `GEAR_PRICES` вдвое выше в `duel/config/balance.py`; проверить, что цены снаряжения нигде не зашиты числом (`grep -rn "20\b" duel/items.py duel/bots`, тесты магазина) — тесты `tests/test_shops.py`, `tests/test_items.py` проходят
- [ ] 1.2 Тест сценария «не скупить всё сразу»: стартовые деньги < суммы двух самых дешёвых вещей снаряжения
- [ ] 1.3 Пересохранить эталон `tools/fingerprint.py --save tests/data/fingerprint.json`, перезаписать ролики `tools/record_scene.py`; полный `pytest`, тесты клиента, pyflakes
