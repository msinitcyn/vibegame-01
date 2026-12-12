# Настройки (часть задачи 6.1): громкость звуков, полный экран. Хранятся в user://settings.cfg.
# Назначение клавиш и язык — позже (6.1, тексты пока только английские).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	var t = app.assets
	var sfx := HSlider.new()
	sfx.min_value = 0
	sfx.max_value = 10
	sfx.step = 1
	sfx.value = Settings.get_value("audio", "sfx", 5)
	sfx.custom_minimum_size = Vector2(300, 24)
	var sfx_label := UI.label(_sfx_text(int(sfx.value)), 18)
	sfx_label.custom_minimum_size = Vector2(140, 0)
	sfx.value_changed.connect(func(v):
		Settings.set_value("audio", "sfx", int(v))
		sfx_label.text = _sfx_text(int(v))
		app.apply_settings())
	var full := CheckButton.new()
	full.button_pressed = Settings.get_value("video", "fullscreen", false)
	full.toggled.connect(func(on):
		Settings.set_value("video", "fullscreen", on)
		app.apply_settings())
	var box := UI.vbox([
		UI.label(_t("settings.title", "Settings"), 32, UI.ACCENT),
		UI.hbox([sfx_label, sfx], 16),
		UI.hbox([UI.label(_t("settings.fullscreen", "Full screen"), 18), full], 16),
		UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 20)], 18)
	box.position = Vector2(250, 160)
	add_child(box)


func _sfx_text(n: int) -> String:
	return app.assets.text_args("settings.sfx", {"n": n}) if app.assets else "Sounds: %d" % n


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s
