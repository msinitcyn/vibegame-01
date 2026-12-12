# Настройки (задача 6.1): громкость звуков, полный экран, язык, назначение клавиш (физические).
# Хранится в user://settings.cfg и применяется сразу.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const Controls = preload("res://scripts/input/controls.gd")

const LANGS := ["en", "ru", "fi"]

var app
var keys_mode := false
var waiting := ""
var bindings := {}


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	bindings = Controls.load_bindings()
	if keys_mode:
		_keys()
	else:
		_main()


func _main() -> void:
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
	var lang := str(Settings.get_value("lang", "code", "en"))
	var box := UI.vbox([
		UI.label(_t("settings.title", "Settings"), 32, UI.ACCENT),
		UI.hbox([sfx_label, sfx], 16),
		UI.hbox([UI.label(_t("settings.fullscreen", "Full screen"), 18), full], 16),
		UI.hbox([UI.label(_t("settings.lang", "Language").replace("{lang}", lang.to_upper()), 18),
			UI.button("EN / RU / FI", func(): _cycle_lang(), 18)], 16),
		UI.hbox([UI.label(_t("settings.aim_mode", "Aim").replace("{mode}", str(Settings.get_value("settings", "aim_mode", "mouse"))), 18),
			UI.button("Mouse / Movement", func(): _cycle_aim(), 18)], 16),
		UI.hbox([UI.button(_t("settings.keys", "Keys…"), func(): keys_mode = true; build(), 18)], 16),
		UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 20)], 18)
	box.position = Vector2(250, 140)
	add_child(box)


func _cycle_lang() -> void:
	var lang := str(Settings.get_value("lang", "code", "en"))
	var i := LANGS.find(lang)
	Settings.set_value("lang", "code", LANGS[(i + 1) % LANGS.size()])
	app.apply_settings()
	build()


func _cycle_aim() -> void:
	var mode := str(Settings.get_value("settings", "aim_mode", "mouse"))
	Settings.set_value("settings", "aim_mode", "move" if mode == "mouse" else "mouse")
	build()


func _keys() -> void:
	var rows := [UI.label(_t("keys.title", "Keys"), 32, UI.ACCENT)]
	for action in ["up", "down", "left", "right", "fire", "melee", "burn", "item1", "item2", "item3", "item4"]:
		var label_key: String = "keys.move_" + action if action in ["left", "right"] else "keys." + action
		var key = bindings[action][0]
		var shown: String = key if key is String else OS.get_keycode_string(int(key))
		if waiting == action:
			shown = _t("keys.press", "press a key…")
		rows.append(UI.hbox([UI.label(_t(label_key, action), 18), UI.button(shown,
			func(): waiting = action; build(), 18)], 16))
	rows.append(UI.hbox([
		UI.button(_t("keys.reset", "Reset to defaults"), func(): _reset(), 18),
		UI.button(_t("settings.back", "Back"), func(): keys_mode = false; waiting = ""; build(), 18)], 16))
	var box := UI.vbox(rows, 10)
	box.position = Vector2(300, 60)
	add_child(box)


func _reset() -> void:
	for action in Controls.DEFAULTS:
		Settings.set_value("keys", action, -1)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


func _unhandled_input(event: InputEvent) -> void:
	if waiting == "":
		return
	if event is InputEventKey and event.pressed and not event.echo:
		Settings.set_value("keys", waiting, int(event.physical_keycode))
		Controls.setup("g_", Controls.load_bindings())
		waiting = ""
		build()
		get_viewport().set_input_as_handled()


func _sfx_text(n: int) -> String:
	return app.assets.text_args("settings.sfx", {"n": n}) if app.assets else "Sounds: %d" % n


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s
