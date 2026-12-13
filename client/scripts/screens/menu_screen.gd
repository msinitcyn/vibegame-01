# Главное меню — как у pygame-клиента (duel/client_menus.py: base_menu): 1×1 и 2×2 на своём сервере,
# игра по сети, «Как играть», настройки, выход. Тексты — из скачанного раньше пакета; нет пакета —
# английские строки по умолчанию (FALLBACK).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const FALLBACK := {"menu.two": "1 vs 1", "menu.team": "2 vs 2", "menu.hotseat": "Play together", "menu.server": "Create server", "menu.net": "Play online",
	"menu.help": "How to play", "menu.settings": "Settings", "menu.quit": "Quit", "title": "Spellgunners"}

var app
var note: Label
var buttons: Array = []
var index := 0
var note_text := ""


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	build()


func tr_(key: String) -> String:
	return app.assets.text(key) if app.assets else FALLBACK.get(key, key)


func build() -> void:
	UI.clear(self)
	# компьютер: 1×1 и 2×2 — на своём сервере (запускается сам), как раньше; браузер — только сервер сайта
	var items := []
	if OS.get_name() != "Web":
		items += [["menu.two", func(): _choose_opponent()], ["menu.team", func(): app.play_local("2v2")]]
	items += [["menu.net", func(): app.open_online()], ["menu.help", func(): app.open_help()],
		["menu.settings", func(): app.open_settings()]]
	var box := UI.vbox([UI.label(tr_("title"), 46, UI.TEXT)], 12)
	buttons.clear()
	for i in items.size():
		var it = items[i]
		var b := UI.button("%d. %s" % [i + 1, tr_(it[0])], it[1], 21)
		b.custom_minimum_size = Vector2(340, 44)
		box.add_child(b)
		buttons.append(b)
	note = UI.label(note_text, 16, Color8(255, 110, 90))
	box.add_child(note)
	box.position = Vector2(320, 100)
	add_child(box)
	note_text = ""
	var hint := UI.label(tr_("menu.hint").replace("{n}", str(items.size())), 15, UI.DIM)
	hint.position = Vector2(0, 640)
	hint.size = Vector2(1000, 20)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(hint)
	var pads := Input.get_connected_joypads().size()
	var pad_text := "Gamepads: %d" % pads if pads > 0 else "No gamepads connected"
	var pl := UI.label(pad_text, 15, UI.DIM)
	pl.position = Vector2(0, 664)
	pl.size = Vector2(1000, 20)
	pl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(pl)
	if OS.get_name() != "Web":
		var quit := UI.button(tr_("menu.quit"), func(): app.quit(), 16)
		quit.position = Vector2(20, 672)
		quit.size = Vector2(110, 34)
		add_child(quit)
	if app.assets != null:
		var v := UI.label("v" + str(app.assets.content.get("game", "")), 13, UI.DIM)
		v.position = Vector2(860, 684)
		v.size = Vector2(120, 20)
		v.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		add_child(v)


func _choose_opponent() -> void:
	var box := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color8(24, 26, 36)
	sb.border_color = UI.ACCENT
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(10)
	box.add_theme_stylebox_override("panel", sb)
	var col := UI.vbox([
		UI.label("1 vs 1", 24, UI.ACCENT),
		UI.button("Two players (hotseat)", func(): box.queue_free(); app.play_local("hotseat"), 18),
		UI.button("Play with bot", func(): box.queue_free(); app.play_local("1v1"), 18),
		UI.button("Cancel", func(): box.queue_free(), 16)], 8)
	box.add_child(col)
	box.position = Vector2(350, 250)
	add_child(box)


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventJoypadButton and e.pressed and not buttons.is_empty():
		match e.button_index:
			JOY_BUTTON_DPAD_UP:
				index = (index - 1 + buttons.size()) % buttons.size()
				buttons[index].grab_focus()
			JOY_BUTTON_DPAD_DOWN:
				index = (index + 1) % buttons.size()
				buttons[index].grab_focus()
			JOY_BUTTON_A:
				buttons[index].pressed.emit()
		return
	if not (e is InputEventKey) or not e.pressed or e.echo or buttons.is_empty():
		return
	if e.keycode in [KEY_W, KEY_UP]:
		index = (index - 1 + buttons.size()) % buttons.size()
		buttons[index].grab_focus()
	elif e.keycode in [KEY_S, KEY_DOWN]:
		index = (index + 1) % buttons.size()
		buttons[index].grab_focus()
	elif e.keycode in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
		buttons[index].pressed.emit()
	elif e.keycode >= KEY_1 and e.keycode <= KEY_9:
		var i := int(e.keycode - KEY_1)
		if i < buttons.size():
			buttons[i].pressed.emit()


func show_note(text: String) -> void:
	note_text = text
	note.text = text
