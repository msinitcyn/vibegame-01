## 1. Правила

- [x] 1.1 `Mob`: `home`, `returning`, `unleashed`, `regen_t`; неуязвим, пока `returning`; Тьма — `unleashed`
- [x] 1.2 `mob_aggro` (агр по близости, поводок) и `mob_go_home` (домой, полные жизни после поводка, восстановление)
- [x] 1.3 Занятость слота — по живому мобу слота; `home` при спавне
- [x] 1.4 Конфиг: `MOB_AGGRO_R`, `MOB_AGGRO_R_RANGED`, `MOB_LEASH_R`, `MOB_HOME_REGEN`; жизни тиров ×1,5

## 2. Проверки

- [x] 2.1 `tests/test_mob_aggro.py`; `tests/test_mobs.py` — механика погони без поводка, новые жизни
- [x] 2.2 Ручки лаборатории в `tests/test_config_package.py`; отпечаток пересохранён
- [x] 2.3 Полный прогон тестов
