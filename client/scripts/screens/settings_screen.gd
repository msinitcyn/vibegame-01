# Настройки (изменение godot-client-ui-parity): главная и «Дополнительно», музыка и звуки отдельно,
# имя, чувствительность прицела, бот, клавиши. Хранится в user://settings.cfg.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const Controls = preload("res://scripts/input/controls.gd")

const LANGS := ["en"]            # как duel/i18n.py LANGS: ru и fi отложены до перевода скопом
const BOTS := ["easy", "normal", "hard"]

var app
var page := "main"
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
		return
	var list := RowList.new()
	list.screen = self
	add_child(list)
	var back := UI.button("←", func(): _escape(), 18)      # «←» в левом верхнем углу — как Esc
	back.position = Vector2(16, 14)
	back.size = Vector2(56, 32)
	add_child(back)


# Строки страницы (duel/game.py: main_rows, advanced_rows). В браузере нет прицела «по движению»
# (там одна раскладка) и «Дополнительно» (файлы повторов).
func rows() -> Array:
	if page == "advanced":
		return ["quick_items", "save_replays", "cast_range", "attack_range", "aggro_range", "damage_numbers", "replay_dir", "back"]
	var out := ["lang", "name", "aim_mode", "aim_stick", "auto_melee", "bot_level", "music", "sfx", "fullscreen", "sharp", "keys", "advanced", "back"]
	if OS.get_name() == "Web":
		out.erase("aim_mode")
		out.erase("advanced")
		out.erase("fullscreen")
	return out


const TOGGLES := {                 # строки «да/нет»: раздел и ключ настроек, по умолчанию
	"quick_items": ["game", "quick_items", true], "save_replays": ["game", "save_replays", true],
	"auto_melee": ["game", "auto_melee", false],
	"cast_range": ["view", "cast_range", true], "attack_range": ["view", "attack_range", true],
	"aggro_range": ["view", "aggro_range", false], "damage_numbers": ["view", "damage_numbers", true], "fullscreen": ["video", "fullscreen", false]}
const TOGGLE_TEXT := {"quick_items": "settings.quick_items", "save_replays": "settings.save_replays",
	"auto_melee": "settings.auto_melee",
	"cast_range": "settings.show_cast_range", "attack_range": "settings.show_attack_range",
	"aggro_range": "settings.show_aggro_range", "damage_numbers": "settings.show_damage_numbers"}
const NUMBERS := {                 # строки-числа: раздел, ключ, по умолчанию, от, до
	"aim_stick": ["aim", "stick", 6, 1, 10], "music": ["audio", "music", 5, 0, 10], "sfx": ["audio", "sfx", 5, 0, 10]}
const LANG_NAMES := {"en": "English", "ru": "Русский", "fi": "Suomi"}


# Текст строки, как в pygame-клиенте: с «◀ ▶», если меняется стрелками.
func row_text(row: String, selected: bool) -> String:
	var arrows := true
	var txt := ""
	match row:
		"lang":
			txt = _t("settings.lang", "Language: {lang}").replace("{lang}", LANG_NAMES.get(str(Settings.get_value("lang", "code", "en")), "English"))
		"name":
			var nm := str(Settings.get_value("player", "name", ""))
			if selected:
				nm += "_" if Time.get_ticks_msec() / 500 % 2 else " "
			elif nm.strip_edges() == "":
				nm = _t("settings.name_empty", "— (by colour)")
			txt = _t("settings.name", "Name: {name}").replace("{name}", nm)
			arrows = false
		"aim_mode":
			var mode := "aim_mode.move" if str(Settings.get_value("settings", "aim_mode", "mouse")) == "move" else "aim_mode.stick"
			txt = _t("settings.aim_mode", "Aim (two players): {mode}").replace("{mode}", _t(mode, mode))
		"bot_level":
			var lv := "bot_level." + str(Settings.get_value("bot", "level", "normal"))
			txt = _t("settings.bot_level", "Bot: {v}").replace("{v}", _t(lv, lv))
		"sharp":
			txt = "%s: %s" % [_t("settings.sharp", "Sharp picture (slower)"), _yes(Settings.sharp())]
		"fullscreen":
			txt = "%s: %s" % [_t("settings.fullscreen", "Full screen"), _yes(bool(Settings.get_value("video", "fullscreen", false)))]
		"replay_dir":
			var d := str(Settings.get_value("replay", "dir", ""))
			if selected:
				d += "_" if Time.get_ticks_msec() / 500 % 2 else " "
			if d.length() > 30:
				d = "…" + d.right(29)
			txt = _t("settings.replay_dir", "Replay folder: {path}").replace("{path}", d if d.strip_edges() != "" else _t("settings.replay_dir_default", "default"))
			arrows = false
		"keys", "advanced", "back":
			txt = _t("settings." + row, row)
			arrows = false
		_:
			if NUMBERS.has(row):
				var n: Array = NUMBERS[row]
				var key := "settings.aim_stick" if row == "aim_stick" else "settings." + row
				txt = _t(key, row + ": {n}").replace("{n}", str(int(Settings.get_value(n[0], n[1], n[2]))))
			elif TOGGLES.has(row):
				var tg: Array = TOGGLES[row]
				txt = _t(TOGGLE_TEXT.get(row, ""), row + ": {v}").replace("{v}", _yes(bool(Settings.get_value(tg[0], tg[1], tg[2]))))
	return "◀  %s  ▶" % txt if arrows else txt


func _yes(on: bool) -> String:
	return _t("yes", "yes") if on else _t("no", "no")


func hint_text(row: String) -> String:
	if row == "name":
		return _t("settings.name_hint", "")
	if row == "replay_dir":
		return _t("settings.replay_dir_hint", "")
	return _t("settings.hint", "W/S — move,  A/D or Enter — change,  Esc — back")


# Изменить строку: step −1 / +1 (стрелки), 0 — Enter.
func change(row: String, step: int) -> void:
	var dir := 1 if step >= 0 else -1
	match row:
		"back":
			_escape()
			return
		"keys":
			keys_mode = true
			build()
			return
		"advanced":
			page = "advanced"
			build()
			return
		"lang":
			var langs: Array = LANGS
			if langs.size() > 1:
				var i := langs.find(str(Settings.get_value("lang", "code", "en")))
				Settings.set_value("lang", "code", langs[posmod(i + dir, langs.size())])
				app.apply_settings()
		"aim_mode":
			var mode := str(Settings.get_value("settings", "aim_mode", "mouse"))
			Settings.set_value("settings", "aim_mode", "move" if mode == "mouse" else "mouse")
		"bot_level":
			var i := BOTS.find(str(Settings.get_value("bot", "level", "normal")))
			Settings.set_value("bot", "level", BOTS[posmod(i + dir, BOTS.size())])
		"name", "replay_dir":
			return
		"sharp":
			Settings.set_value("video", "sharp", not Settings.sharp())
			app.apply_settings()
		_:
			if NUMBERS.has(row):
				if step == 0:
					return
				var n: Array = NUMBERS[row]
				Settings.set_value(n[0], n[1], clampi(int(Settings.get_value(n[0], n[1], n[2])) + dir, n[3], n[4]))
				app.apply_settings()
			elif TOGGLES.has(row):
				var tg: Array = TOGGLES[row]
				Settings.set_value(tg[0], tg[1], not bool(Settings.get_value(tg[0], tg[1], tg[2])))
				if row == "fullscreen":
					app.apply_settings()


# Ввод текста в строки «Имя» и «Папка повторов».
func type_text(row: String, e: InputEventKey) -> bool:
	var sec := "player" if row == "name" else "replay"
	var key := "name" if row == "name" else "dir"
	var cur := str(Settings.get_value(sec, key, ""))
	if e.keycode == KEY_BACKSPACE:
		Settings.set_value(sec, key, cur.left(-1) if cur != "" else "")
		return true
	if e.keycode == KEY_V and e.ctrl_pressed:
		Settings.set_value(sec, key, cur + DisplayServer.clipboard_get().strip_edges())
		return true
	if e.unicode >= 32:
		if row == "name" and cur.length() >= 16:
			return true
		Settings.set_value(sec, key, cur + char(e.unicode))
		return true
	return false


func _escape() -> void:
	waiting = ""
	if keys_mode:
		keys_mode = false
		build()
	elif page == "advanced":
		page = "main"
		build()
	else:
		_back()


# Список строк страницы — рисунок и мышь/клавиатура как duel/screen_settings.py: строки 460 пикс по центру,
# выбранная — светлее с голубой рамкой; щелчок по левой половине — «◀», по правой — «▶».
class RowList extends Control:
	const W := 460.0
	var screen
	var index := 0

	func _ready() -> void:
		size = Vector2(1000, 724)
		mouse_filter = Control.MOUSE_FILTER_PASS

	func _step(n: int) -> float:
		return minf(46.0, floorf((724.0 - 230.0) / maxf(1, n)))

	func _rect(i: int, n: int) -> Rect2:
		var st := _step(n)
		return Rect2(500 - W / 2, 170 + i * st - (st - 6) / 2, W, st - 6)

	func _process(_dt: float) -> void:
		queue_redraw()             # мигающий курсор в строках с текстом

	func _draw() -> void:
		var rows: Array = screen.rows()
		index = clampi(index, 0, rows.size() - 1)
		var font: Font = get_theme_default_font()
		var bold: Font = screen.app.assets.font("fonts/DejaVuSansCondensed-Bold.ttf") if screen.app.assets != null else null
		if bold == null:
			bold = font
		var white := Color8(235, 235, 235)
		var grey := Color8(120, 120, 130)
		var blue := Color8(130, 200, 255)
		var title: String = screen._t("settings.advanced_title" if screen.page == "advanced" else "settings.title", "Settings")
		draw_string(bold, Vector2(0, 92 + 20), title, HORIZONTAL_ALIGNMENT_CENTER, 1000, 56, white)
		for i in rows.size():
			var sel: bool = i == index
			var r := _rect(i, rows.size())
			var box := StyleBoxFlat.new()
			box.bg_color = Color8(40, 46, 66) if sel else Color8(26, 29, 40)
			box.border_color = blue if sel else grey
			box.set_border_width_all(2)
			box.set_corner_radius_all(10)
			draw_style_box(box, r)
			var txt: String = screen.row_text(rows[i], sel)
			var fs := 18
			var tw := bold.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
			draw_string(bold, Vector2(r.get_center().x - tw / 2, r.get_center().y + fs * 0.36), txt,
				HORIZONTAL_ALIGNMENT_LEFT, -1, fs, white if sel else grey)
		var hy := 170 + rows.size() * _step(rows.size())
		draw_string(font, Vector2(0, hy + 5), screen.hint_text(rows[index]), HORIZONTAL_ALIGNMENT_CENTER, 1000, 14, grey)

	func _gui_input(e: InputEvent) -> void:
		var rows: Array = screen.rows()
		if e is InputEventMouseMotion:
			for i in rows.size():
				if _rect(i, rows.size()).has_point(e.position):
					index = i
		elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			for i in rows.size():
				var r := _rect(i, rows.size())
				if r.has_point(e.position):
					index = i
					var row: String = rows[i]
					if row in ["back", "keys", "advanced", "name", "replay_dir"]:
						screen.change(row, 0)
					else:
						screen.change(row, -1 if e.position.x < r.get_center().x else 1)
					accept_event()
					return

	func _unhandled_key_input(e: InputEvent) -> void:
		if not (e is InputEventKey and e.pressed):
			return
		var vp := get_viewport()        # build() может убрать этот узел из дерева — вьюпорт взять заранее
		var rows: Array = screen.rows()
		var row: String = rows[clampi(index, 0, rows.size() - 1)]
		var k: Key = e.keycode
		if row in ["name", "replay_dir"]:
			if k == KEY_ESCAPE:
				screen._escape()
			elif k == KEY_UP:
				index = maxi(0, index - 1)
			elif k in [KEY_DOWN, KEY_ENTER, KEY_KP_ENTER]:
				index = mini(rows.size() - 1, index + 1)
			else:
				screen.type_text(row, e)
			vp.set_input_as_handled()
			return
		if e.echo and not k in [KEY_W, KEY_S, KEY_UP, KEY_DOWN, KEY_A, KEY_D, KEY_LEFT, KEY_RIGHT]:
			return
		match k:
			KEY_ESCAPE, KEY_BACKSPACE:
				screen._escape()
			KEY_W, KEY_UP:
				index = posmod(index - 1, rows.size())
			KEY_S, KEY_DOWN:
				index = posmod(index + 1, rows.size())
			KEY_A, KEY_LEFT:
				screen.change(row, -1)
			KEY_D, KEY_RIGHT:
				screen.change(row, 1)
			KEY_ENTER, KEY_KP_ENTER, KEY_SPACE:
				screen.change(row, 0 if row in ["back", "keys", "advanced"] or NUMBERS.has(row) else 1)
			_:
				return
		vp.set_input_as_handled()


func _keys() -> void:
	var rows := [UI.label(_t("keys.title", "Keys"), 30, UI.ACCENT)]
	for action in ["up", "down", "left", "right", "fire", "melee", "burn", "shop", "item1", "item2", "item3", "item4", "potion1", "potion2", "self"]:
		var label_key: String = "keys.move_" + action if action in ["left", "right"] else "keys." + action
		var key = bindings[action][0]
		var shown: String = key if key is String else OS.get_keycode_string(int(key))
		if waiting == action:
			shown = _t("keys.press", "press a key…")
		var mouse := Controls.mouse_of(action)
		rows.append(UI.hbox([UI.label(_t(label_key, action), 17), UI.button(shown,
			func(): waiting = action; build(), 17),
			UI.button(_mouse_name(mouse), func(): _cycle_mouse(action, mouse), 17)], 12))
	var sel := Controls.select_binding()                   # рамка выбора призванных: модификатор + кнопка
	rows.append(UI.hbox([UI.label(_t("keys.select", "Select summons (drag a box)"), 17),
		UI.button(_select_name(sel), func(): _cycle_select(sel), 17)], 12))
	rows.append(UI.hbox([
		UI.button(_t("keys.reset", "Reset to defaults"), func(): _reset(), 17),
		UI.button(_t("settings.back", "Back"), func(): keys_mode = false; waiting = ""; build(), 17)], 10))
	var box := UI.vbox(rows, 8)
	box.position = Vector2(300, 20)
	add_child(box)


const MOUSE_CYCLE := ["", "left", "right", "middle"]     # кнопка мыши у действия: щелчок — следующая


func _mouse_name(m: String) -> String:
	return _t("key.mouse_" + m, m.to_upper()) if m != "" else _t("keys.mouse_none", "no mouse")


func _select_name(s: String) -> String:
	var parts := s.split("+")
	var btn := _mouse_name(parts[-1])
	return btn if parts.size() == 1 else "%s+%s" % [parts[0].capitalize(), btn]


func _cycle_mouse(action: String, cur: String) -> void:
	var nxt: String = MOUSE_CYCLE[(MOUSE_CYCLE.find(cur) + 1) % MOUSE_CYCLE.size()]
	Settings.set_value("mouse", action, nxt if nxt != "" else "none")
	Controls.setup("g_", Controls.load_bindings())
	build()


func _cycle_select(cur: String) -> void:
	var c := Controls.SELECT_CHOICES
	Settings.set_value("mouse", "select", c[(c.find(cur) + 1) % c.size()])
	build()


func _reset() -> void:
	for action in Controls.DEFAULTS:
		Settings.set_value("keys", action, -1)
		Settings.set_value("mouse", action, "")
	Settings.set_value("mouse", "select", Controls.SELECT_DEFAULT)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE and waiting == "":
		if keys_mode:                    # остальные страницы — Esc ловит список строк (RowList)
			_escape()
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
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


func _back() -> void:
	app.nav.back()
