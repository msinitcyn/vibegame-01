# Настройки (изменение godot-client-ui-parity): главная и «Дополнительно», музыка и звуки отдельно,
# имя, чувствительность прицела, бот, клавиши. Хранится в user://settings.cfg.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const Controls = preload("res://scripts/input/controls.gd")

const LANGS := ["en", "ru", "fi"]
const BOTS := ["easy", "normal", "hard"]

var app
var page := "main"
var keys_mode := false
var waiting := ""
var bindings := {}
var back_to := Callable()


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	bindings = Controls.load_bindings()
	if keys_mode:
		_keys()
	elif page == "advanced":
		_advanced()
	else:
		_main()


func _main() -> void:
	var box := UI.vbox([UI.label(_t("settings.title", "Settings"), 30, UI.ACCENT)], 10)
	box.position = Vector2(240, 30)
	box.add_child(UI.hbox([UI.label("Name", 17), _name_edit()], 12))
	box.add_child(UI.hbox([UI.label(_t("settings.lang", "Language").replace("{lang}", str(Settings.get_value("lang", "code", "en")).to_upper()), 17),
		UI.button("EN / RU / FI", func(): _cycle_lang(), 17)], 12))
	box.add_child(_slider_row("Music", "audio", "music", 5))
	box.add_child(_slider_row("Sounds", "audio", "sfx", 5))
	box.add_child(UI.hbox([UI.label(_t("settings.aim_mode", "Aim").replace("{mode}", str(Settings.get_value("settings", "aim_mode", "mouse"))), 17),
		UI.button("Mouse / Movement", func(): _cycle_aim(), 17)], 12))
	box.add_child(_slider_row(_t("aim.stick", "Stick sensitivity (1–10)"), "aim", "stick", 6))
	box.add_child(UI.hbox([UI.label(_t("settings.bot_level", "Bot").replace("{v}", str(Settings.get_value("bot", "level", "normal"))), 17),
		UI.button("Easy / Normal / Hard", func(): _cycle_bot(), 17)], 12))
	box.add_child(UI.hbox([
		UI.button(_t("settings.keys", "Keys…"), func(): keys_mode = true; build(), 17),
		UI.button(_t("settings.advanced", "Advanced…"), func(): page = "advanced"; build(), 17),
		UI.button(_t("settings.back", "Back"), func(): _back(), 17)], 10))
	var full := CheckButton.new()
	full.button_pressed = Settings.get_value("video", "fullscreen", false)
	full.toggled.connect(func(on): Settings.set_value("video", "fullscreen", on); app.apply_settings())
	box.add_child(UI.hbox([UI.label(_t("settings.fullscreen", "Full screen"), 17), full], 12))
	add_child(box)


func _advanced() -> void:
	var box := UI.vbox([UI.label(_t("settings.advanced_title", "Advanced"), 30, UI.ACCENT)], 8)
	box.position = Vector2(240, 30)
	for row in [["quick_items", "Quick artifact use"], ["save_replays", "Save replays"],
		["cast_range", "Show cast ranges"], ["attack_range", "Show attack ranges"], ["aggro_range", "Show mob aggro ranges"]]:
		var on := CheckButton.new()
		on.button_pressed = bool(Settings.get_value("game" if row[0] in ["quick_items", "save_replays"] else "view", row[0], row[0] in ["quick_items", "save_replays"]))
		on.toggled.connect(func(v):
			Settings.set_value("game" if row[0] in ["quick_items", "save_replays"] else "view", row[0], v))
		box.add_child(UI.hbox([UI.label(row[1], 17), on], 12))
	var dir := LineEdit.new()
	dir.text = str(Settings.get_value("replay", "dir", ""))
	dir.custom_minimum_size = Vector2(360, 30)
	dir.text_submitted.connect(func(s): Settings.set_value("replay", "dir", s.strip_edges()))
	box.add_child(UI.hbox([UI.label(_t("settings.replay_dir", "Replay folder"), 17), dir], 12))
	box.add_child(UI.hbox([UI.button(_t("settings.back", "Back"), func(): page = "main"; build(), 17)], 8))
	add_child(box)


func _name_edit() -> LineEdit:
	var e := LineEdit.new()
	e.text = str(Settings.get_value("player", "name", ""))
	e.custom_minimum_size = Vector2(300, 30)
	e.text_submitted.connect(func(s): Settings.set_value("player", "name", s.strip_edges()))
	e.focus_exited.connect(func(): Settings.set_value("player", "name", e.text.strip_edges()))
	return e


func _slider_row(label: String, section: String, key: String, default: int) -> Control:
	var s := HSlider.new()
	s.min_value = 0
	s.max_value = 10
	s.step = 1
	s.value = Settings.get_value(section, key, default)
	s.custom_minimum_size = Vector2(260, 24)
	var text := UI.label(label + ": " + str(int(s.value)), 17)
	s.value_changed.connect(func(v):
		Settings.set_value(section, key, int(v))
		text.text = label + ": " + str(int(v))
		app.apply_settings())
	return UI.hbox([text, s], 12)


func _cycle_lang() -> void:
	var i := LANGS.find(str(Settings.get_value("lang", "code", "en")))
	Settings.set_value("lang", "code", LANGS[(i + 1) % LANGS.size()])
	app.apply_settings()
	build()


func _cycle_aim() -> void:
	var mode := str(Settings.get_value("settings", "aim_mode", "mouse"))
	Settings.set_value("settings", "aim_mode", "move" if mode == "mouse" else "mouse")
	build()


func _cycle_bot() -> void:
	var i := BOTS.find(str(Settings.get_value("bot", "level", "normal")))
	Settings.set_value("bot", "level", BOTS[(i + 1) % BOTS.size()])
	build()


func _keys() -> void:
	var rows := [UI.label(_t("keys.title", "Keys"), 30, UI.ACCENT)]
	for action in ["up", "down", "left", "right", "fire", "melee", "burn", "item1", "item2", "item3", "item4"]:
		var label_key: String = "keys.move_" + action if action in ["left", "right"] else "keys." + action
		var key = bindings[action][0]
		var shown: String = key if key is String else OS.get_keycode_string(int(key))
		if waiting == action:
			shown = _t("keys.press", "press a key…")
		rows.append(UI.hbox([UI.label(_t(label_key, action), 17), UI.button(shown,
			func(): waiting = action; build(), 17)], 12))
	rows.append(UI.hbox([
		UI.button(_t("keys.reset", "Reset to defaults"), func(): _reset(), 17),
		UI.button(_t("settings.back", "Back"), func(): keys_mode = false; waiting = ""; build(), 17)], 10))
	var box := UI.vbox(rows, 8)
	box.position = Vector2(300, 20)
	add_child(box)


func _reset() -> void:
	for action in Controls.DEFAULTS:
		Settings.set_value("keys", action, -1)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE and waiting == "":
		if keys_mode:
			keys_mode = false
			build()
		elif page == "advanced":
			page = "main"
			build()
		else:
			app.open_menu()
		return
	if waiting == "":
		return
	if event is InputEventKey and event.pressed and not event.echo:
		Settings.set_value("keys", waiting, int(event.physical_keycode))
		Controls.setup("g_", Controls.load_bindings())
		waiting = ""
		build()
		get_viewport().set_input_as_handled()


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s


func _back() -> void:
	if back_to.is_valid():
		back_to.call()
	else:
		app.open_menu()
