# Настройки (изменение godot-client-ui-parity): главная и «Дополнительно», музыка и звуки отдельно,
# имя, чувствительность прицела, бот, клавиши. Хранится в user://settings.cfg.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const Controls = preload("res://scripts/input/controls.gd")

const LANGS := ["en"]            # как duel/i18n.py LANGS: ru и fi отложены до перевода скопом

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
	add_child(UI.back_button(func(): _escape()))           # «←» — как на всех экранах (= Esc)


# Строки страницы. Назад — «←» и Esc. Имени нет: оно нужно только в сети — на экране входа (прошлое подставлено). Язык — когда их больше одного. Сила бота — в консоли (/botlevel):
# в игре её выбирают при посадке бота. В браузере нет «Дополнительно» (файлы повторов) и полного экрана.
func rows() -> Array:
	if page == "advanced":
		return ["quick_items", "save_replays", "cast_range", "attack_range", "aggro_range", "damage_numbers", "replay_dir"]
	var out := ["lang", "aim_stick", "auto_melee", "auto_pause", "music", "sfx", "fullscreen", "sharp", "keys", "advanced"]
	if LANGS.size() <= 1:
		out.erase("lang")
	if OS.get_name() == "Web":
		out.erase("advanced")
		out.erase("fullscreen")
	return out


const TOGGLES := {                 # строки «да/нет»: раздел и ключ настроек, по умолчанию
	"quick_items": ["game", "quick_items", true], "save_replays": ["game", "save_replays", true],
	"auto_melee": ["game", "auto_melee", false], "auto_pause": ["game", "auto_pause", false],
	"cast_range": ["view", "cast_range", true], "attack_range": ["view", "attack_range", true],
	"aggro_range": ["view", "aggro_range", false], "damage_numbers": ["view", "damage_numbers", true], "fullscreen": ["video", "fullscreen", false]}
const TOGGLE_TEXT := {"quick_items": "settings.quick_items", "save_replays": "settings.save_replays",
	"auto_melee": "settings.auto_melee", "auto_pause": "settings.auto_pause",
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
		"keys", "advanced":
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


func title() -> String:
	return _t("settings.advanced_title" if page == "advanced" else "settings.title", "Settings")


# Изменить строку: step −1 / +1 (стрелки), 0 — Enter.
func change(row: String, step: int) -> void:
	var dir := 1 if step >= 0 else -1
	match row:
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


# Список строк страницы: строки шириной W по центру — как кнопки меню (ui.gd theme: тёмная плашка, выбранная —
# светлее с жёлтой рамкой и жёлтым текстом); заголовок — правее «←», как на других экранах.
# Щелчок по левой половине строки — «◀», по правой — «▶».
class RowList extends Control:
	const W := 460.0
	const TOP := 96.0
	var screen
	var index := 0

	func _ready() -> void:
		size = Vector2(1000, 724)
		mouse_filter = Control.MOUSE_FILTER_PASS

	func _step(n: int) -> float:
		return minf(48.0, floorf((640.0 - TOP) / maxf(1, n)))

	func _rect(i: int, n: int) -> Rect2:
		var st := _step(n)
		return Rect2(500 - W / 2, TOP + i * st, W, st - 8)

	func _process(_dt: float) -> void:
		queue_redraw()             # мигающий курсор в строках с текстом

	func _draw() -> void:
		var rows: Array = screen.rows()
		index = clampi(index, 0, rows.size() - 1)
		var font: Font = get_theme_default_font()
		draw_string(font, Vector2(UI.BACK_TITLE_X, 22 + 29), screen.title(), HORIZONTAL_ALIGNMENT_LEFT, -1, 30, UI.ACCENT)
		for i in rows.size():
			var sel: bool = i == index
			var r := _rect(i, rows.size())
			var box := StyleBoxFlat.new()
			box.bg_color = Color8(55, 60, 82) if sel else Color8(40, 44, 60)
			box.border_color = UI.ACCENT if sel else Color8(90, 80, 120)
			box.set_border_width_all(1)
			box.set_corner_radius_all(6)
			draw_style_box(box, r)
			var txt: String = screen.row_text(rows[i], sel)
			var fs := 18
			var tw := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
			draw_string(font, Vector2(r.get_center().x - tw / 2, r.get_center().y + fs * 0.36), txt,
				HORIZONTAL_ALIGNMENT_LEFT, -1, fs, UI.ACCENT if sel else UI.TEXT)
		draw_string(font, Vector2(0, 690), screen.hint_text(rows[index]), HORIZONTAL_ALIGNMENT_CENTER, 1000, 15, UI.DIM)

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
					if row in ["keys", "advanced", "name", "replay_dir"]:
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
				screen.change(row, 0 if row in ["keys", "advanced"] or NUMBERS.has(row) else 1)
			_:
				return
		vp.set_input_as_handled()


# Клавиши: таблица «действие | основная | запасная | ↺». Щелчок по ячейке — ждёт клавишу или кнопку мыши
# (занятая другой ячейкой — меняются местами), Delete — пусто, Esc — отмена; «↺» — строку как было.
const KEY_ACTIONS := ["up", "down", "left", "right", "fire", "melee", "burn", "shop", "item1", "item2", "item3", "item4",
	"potion1", "potion2", "self"]
const RESERVED := [KEY_ESCAPE, KEY_QUOTELEFT, KEY_F11]      # Esc — меню, ~ — консоль, F11 — полный экран
const CELL := Vector2(190, 30)
var waiting_slot := 0


func _keys() -> void:
	var head := UI.label(_t("keys.title", "Keys"), 30, UI.ACCENT)
	head.position = Vector2(UI.BACK_TITLE_X, 22)
	add_child(head)
	add_child(UI.back_button(func(): _escape()))
	var reset_all := UI.button(_t("keys.reset", "Reset to defaults"), func(): _reset(), 16)
	reset_all.position = Vector2(1000 - 16 - reset_all.get_combined_minimum_size().x, UI.BACK_RECT.position.y + 4)
	add_child(reset_all)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 12)
	grid.add_theme_constant_override("v_separation", 5)
	for h in [_t("keys.action", "Action"), _t("keys.slot1", "Main"), _t("keys.slot2", "Alternative"), ""]:
		var l := UI.label(h, 15, UI.DIM)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER if h != _t("keys.action", "Action") else HORIZONTAL_ALIGNMENT_LEFT
		grid.add_child(l)
	for action in KEY_ACTIONS:
		var label_key: String = "keys.move_" + action if action in ["left", "right"] else "keys." + action
		var what := UI.label(_t(label_key, action), 17)
		what.custom_minimum_size = Vector2(270, CELL.y)
		what.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		grid.add_child(what)
		var cur: Array = Controls.slots(action)
		for i in 2:
			var shown := _input_name(cur[i])
			if waiting == action and waiting_slot == i:
				shown = _t("keys.press", "press a key…")
			var b := UI.button(shown, func(): _wait(action, i), 16)
			b.custom_minimum_size = CELL
			if waiting == action and waiting_slot == i:
				b.add_theme_color_override("font_color", UI.ACCENT)
			grid.add_child(b)
		var undo := UI.button("↺", func(): _reset_one(action), 16)
		undo.custom_minimum_size = Vector2(40, CELL.y)
		undo.tooltip_text = _t("keys.reset_one", "Default")
		undo.disabled = cur == _default_slots(action)
		grid.add_child(undo)
	var sel_name := UI.label(_t("keys.select", "Select summons (drag a box)"), 17)
	sel_name.custom_minimum_size = Vector2(270, CELL.y)
	sel_name.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	grid.add_child(sel_name)
	var sel := Controls.select_binding()                   # рамка выбора призванных: модификатор + кнопка
	var sel_btn := UI.button(_select_name(sel), func(): _cycle_select(sel), 16)
	sel_btn.custom_minimum_size = CELL
	grid.add_child(sel_btn)
	grid.add_child(Control.new())
	var sel_undo := UI.button("↺", func(): Settings.set_value("mouse", "select", Controls.SELECT_DEFAULT); build(), 16)
	sel_undo.custom_minimum_size = Vector2(40, CELL.y)
	sel_undo.disabled = sel == Controls.SELECT_DEFAULT
	grid.add_child(sel_undo)
	grid.position = Vector2((1000 - grid.get_combined_minimum_size().x) / 2, 78)
	add_child(grid)
	var hint := UI.label(_t("keys.hint_wait", "") if waiting != "" else _t("keys.hint_table", ""), 15, UI.DIM)
	hint.position = Vector2(0, 664)
	hint.size = Vector2(1000, 20)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(hint)
	var fixed := UI.label(_t("keys.fixed", ""), 14, UI.DIM)
	fixed.position = Vector2(0, 688)
	fixed.size = Vector2(1000, 20)
	fixed.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(fixed)


func _default_slots(action: String) -> Array:
	var d: Array = Controls.DEFAULTS[action]
	return [d[0] if d.size() > 0 else null, d[1] if d.size() > 1 else null]


func _input_name(v) -> String:
	if v == null:
		return "—"
	if v is String:
		return _mouse_name(v)
	return OS.get_keycode_string(int(v))


func _mouse_name(m: String) -> String:
	return _t("key.mouse_" + m, m.to_upper()) if m != "" else "—"


func _select_name(s: String) -> String:
	var parts := s.split("+")
	var btn := _mouse_name(parts[-1])
	return btn if parts.size() == 1 else "%s+%s" % [parts[0].capitalize(), btn]


func _cycle_select(cur: String) -> void:
	var c := Controls.SELECT_CHOICES
	Settings.set_value("mouse", "select", c[(c.find(cur) + 1) % c.size()])
	build()


func _wait(action: String, i: int) -> void:
	waiting = action
	waiting_slot = i
	call_deferred("build")            # щелчок, что начал ожидание, ещё не кончился — не поймать его самого


# Поставить в ячейку ожидания: такое уже стоит в другой ячейке — та получает прежнее значение этой.
func _assign(value) -> void:
	var old = Controls.slots(waiting)[waiting_slot]
	if value != null:
		for action in KEY_ACTIONS:
			var cur: Array = Controls.slots(action)
			for i in 2:
				if (action != waiting or i != waiting_slot) and cur[i] != null and typeof(cur[i]) == typeof(value) and cur[i] == value:
					Controls.set_slot(action, i, old)
	Controls.set_slot(waiting, waiting_slot, value)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


func _reset_one(action: String) -> void:
	Controls.reset_action(action)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


func _reset() -> void:
	for action in Controls.DEFAULTS:
		Controls.reset_action(action)
	Settings.set_value("mouse", "select", Controls.SELECT_DEFAULT)
	Controls.setup("g_", Controls.load_bindings())
	waiting = ""
	build()


# Ожидание клавиши — в _input (раньше кнопок): щелчок мышью тоже назначается, а не жмёт кнопку под курсором.
func _input(event: InputEvent) -> void:
	if not keys_mode or waiting == "" or not is_visible_in_tree():
		return
	if event is InputEventKey and event.pressed and not event.echo:
		var code := int(event.physical_keycode) if event.physical_keycode != 0 else int(event.keycode)
		if event.keycode == KEY_ESCAPE:
			waiting = ""
			build()
		elif event.keycode in [KEY_DELETE, KEY_BACKSPACE]:
			_assign(null)
		elif not code in RESERVED:
			_assign(code)
		get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and event.pressed:
		for m in Controls.MOUSE:
			if Controls.MOUSE[m] == event.button_index:
				_assign(m)
				get_viewport().set_input_as_handled()
				return


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE and waiting == "":
		if keys_mode:                    # остальные страницы — Esc ловит список строк (RowList)
			_escape()
			get_viewport().set_input_as_handled()


func _t(key: String, fallback: String) -> String:
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


func _back() -> void:
	app.nav.back()
