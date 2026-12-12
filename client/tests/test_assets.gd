# Ресурсы из пакета содержимого (scripts/content/assets.gd) на маленьком образце tests/fixtures/content.
extends "res://tests/test_case.gd"

const Assets = preload("res://scripts/content/assets.gd")


func _assets():
	var content = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fixtures/content/content.json"))
	return Assets.new("res://tests/fixtures/content/", content)


func test_texture_sound_text() -> void:
	var a = _assets()
	var tex = a.texture("icons/lasso.png")
	check(tex != null and tex.get_width() > 0, "значок не загрузился")
	check(a.sound("sounds/tiny.mp3") != null, "звук не загрузился")
	eq(a.text("title"), "Spellgunners")
	eq(a.text_args("hint.n", {"n": 3}), "Targets left: 3")
	eq(a.item_name("lasso"), "Fire lasso")


func test_missing_falls_back() -> void:
	var a = _assets()
	a.lang = "fi"
	eq(a.text("title"), "Spellgunners", "нет перевода — английский")
	eq(a.text("no.such.key"), "no.such.key", "нет ключа — сам ключ")
	check(a.texture("icons/none.png") == null, "нет файла — null")
