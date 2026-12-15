# Загрузка пакета (content/pack.gd): что входит в первую часть, полоса в байтах, ответы прошлой загрузки.
extends "res://tests/test_case.gd"

const Pack = preload("res://scripts/content/pack.gd")


# Вместо сети — список запросов; ответ даёт тест. На диск ничего не пишем.
class FakePack extends Pack:
	var asked := {}
	var bad := Callable()
	func _fetch(rel: String, done: Callable, _bad := Callable(), _attempt := 1) -> HTTPRequest:
		asked[rel.get_slice("?", 0)] = done
		bad = _bad
		return null
	func _pump() -> void:
		pass


func test_first_music_is_in_core_and_bytes_counted() -> void:
	var p = FakePack.new()
	p._have_manifest({"version": "v", "first_music": "music/first.mp3", "files": {"нет/a.json": {"sha": "1", "size": 100},
		"music/first.mp3": {"sha": "нет", "size": 50}, "music/other.mp3": {"sha": "нет", "size": 999}}})
	eq(p.core_total, 2, "файл и первая дорожка")
	eq(p.core_bytes, 150, "байты без остальной музыки")
	eq(p.queue[-1], "music/other.mp3", "остальная музыка — последней")
	p.free()


func test_start_latest_asks_manifest() -> void:
	var p = FakePack.new()
	p.start_latest("https://site/content")
	check(p.asked.has("manifest.json"), "версию узнаём из манифеста")
	eq(p.base, "https://site/content/", "адрес")
	p.free()


func test_bundle_first_time_files_later() -> void:
	var files := {"нет/a.json": {"sha": "1", "size": 100}, "music/other.mp3": {"sha": "нет", "size": 999}}
	var p = FakePack.new()
	p._have_manifest({"version": "v", "files": files.duplicate(), "bundle": {"path": "core.zip", "size": 120}})
	check(p.asked.has("core.zip") and p.core_bytes == 120, "нет почти ничего — архив")
	p.bad.call()
	eq(p.core_bytes, 100, "архив не скачался — по файлу")
	eq(p.queue.size(), 2, "и музыка в очереди")
	p.free()
	p = FakePack.new()
	p._have_manifest({"version": "v", "files": files, "bundle": {"path": "core.zip", "size": 5000}})
	check(not p.asked.has("core.zip"), "изменился один файл — архив не нужен")
	p.free()
