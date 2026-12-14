# Обновление (scripts/app/updater.gd): версии сравниваются как у старого клиента (duel/update.py),
# суммы читаются из SHA256SUMS выпуска. Скачивание и установку проверяет CI с подставным выпуском
# (tools/fake_release.py, .github/workflows/release.yml).
extends "res://tests/test_case.gd"

const Updater = preload("res://scripts/app/updater.gd")


func test_versions_compare_by_numbers() -> void:
	check(Updater.parse("v0.15.1") == [0, 15, 1], "v0.15.1")
	check(Updater.parse("1.2") == [1, 2, 0], "1.2 → 1.2.0")
	check(Updater.parse("0.16.0rc1") == [0, 16, 0], "хвост после числа — не в счёт")
	check(Updater.is_newer("0.16.0", "0.15.9"), "0.16.0 новее 0.15.9")
	check(Updater.is_newer("0.15.10", "0.15.9"), "10 больше 9 (не по буквам)")
	check(not Updater.is_newer("0.15.1", "0.15.1"), "та же — не новее")
	check(not Updater.is_newer("0.14.0", "0.15.0"), "старее — не новее")


func test_sums_are_read_like_sha256sum() -> void:
	var a := "0123456789abcdef".repeat(4)
	var b := "ABCDEF0123456789".repeat(4)
	var sums := Updater.parse_sums("%s  spellgunners-linux.tar.gz\n%s *spellgunners-setup.exe\nмусор\n" % [a, b])
	check(sums.get("spellgunners-linux.tar.gz") == a, "строка с двумя пробелами")
	check(sums.get("spellgunners-setup.exe") == b.to_lower(), "строка со звёздочкой, в нижнем регистре")
	check(sums.size() == 2, "мусор пропущен")


func test_not_enabled_outside_a_build() -> void:
	var u := Updater.new()
	u.version = "dev"
	check(not u.enabled(), "в редакторе (версия dev) обновлений нет")
	u.free()
