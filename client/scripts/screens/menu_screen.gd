# Главное меню — как у pygame-клиента (duel/client_menus.py: base_menu): 1×1 и 2×2 на своём сервере,
# игра по сети, «Как играть», настройки, выход. Тексты — из скачанного раньше пакета; нет пакета —
# английские строки по умолчанию (FALLBACK).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const FALLBACK := {"menu.two": "1 vs 1", "menu.team": "2 vs 2", "menu.server": "Create server", "menu.net": "Play online", "menu.vs_bot": "Play vs bot", "menu.feedback": "Feedback & bugs", "menu.replays": "Replays",
	"menu.help": "How to play", "menu.settings": "Settings", "menu.quit": "Quit", "title": "Spellgunners"}

var app
var note: Label
var buttons: Array = []
var index := 0
var note_text := ""
var box: Control
var hint: Label
var pads_label: Label
var quit_btn: Button
var version: Label
var update_btn: Button                # обновление игры (app.updater): «Update to X», ход скачивания, ошибка


func setup(a) -> void:
	app = a
	build()


func tr_(key: String) -> String:
	var s: String = app.assets.text(key) if app.assets else key
	return FALLBACK.get(key, key) if s == key else s     # в пакете (старом, из кеша) нет — запасной текст


func _feedback_url() -> String:
	if app.assets == null:
		return ""
	return str(app.assets.content.get("config", {}).get("FEEDBACK_URL", ""))


func build() -> void:
	UI.clear(self)
	# компьютер: 1×1 и 2×2 — на своём сервере (запускается сам), как раньше; браузер — только сервер сайта
	var items := []
	if OS.get_name() != "Web":
		items += [["menu.two", func(): app.play_local("1v1")], ["menu.team", func(): app.play_local("2v2")],
			["menu.replays", func(): app.open_local_replays()]]      # свой сервер: его повторы и партии проверок ИИ
	else:                            # сайт: первым — сразу партия с ботом (в лобби новичка, скорее всего, никого)
		items += [["menu.vs_bot", func(): app.play_online_bot()]]
	items += [["menu.net", func(): app.open_online()], ["menu.help", func(): app.open_help()],
		["menu.settings", func(): app.open_settings()]]
	var feedback := _feedback_url()
	if feedback != "":                 # куда писать об ошибках и идеях (config FEEDBACK_URL)
		items += [["menu.feedback", func(): OS.shell_open(feedback)]]
	box = UI.vbox([UI.label(tr_("title"), 46, UI.TEXT)], 12)
	buttons.clear()
	for i in items.size():
		var it = items[i]
		var act: Callable = it[1]
		var b := UI.button(tr_(it[0]), func(): _activate(act), 21)
		b.custom_minimum_size = Vector2(340, 44)
		box.add_child(b)
		buttons.append(b)
	note = UI.label(note_text, 16, Color8(255, 110, 90))
	box.add_child(note)
	add_child(box)
	note_text = ""
	hint = UI.label("↑/↓ — move,  Enter — select", 15, UI.DIM)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(hint)
	var pads := Input.get_connected_joypads().size()
	var pad_text := "Gamepads: %d" % pads if pads > 0 else "No gamepads connected"
	pads_label = UI.label(pad_text, 15, UI.DIM)
	pads_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(pads_label)
	quit_btn = null
	if OS.get_name() != "Web":
		quit_btn = UI.button(tr_("menu.quit"), func(): app.quit(), 16)
		quit_btn.size = Vector2(110, 34)
		add_child(quit_btn)
	version = null
	var own: String = app.updater.version if app.updater != null and app.updater.enabled() else ""
	if own != "" or app.assets != null:
		version = UI.label("v" + (own if own != "" else str(app.assets.content.get("game", ""))), 13, UI.DIM)
		version.size = Vector2(120, 20)
		version.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		add_child(version)
	update_btn = UI.button("", func(): app.run_update(), 15)
	update_btn.size = Vector2(320, 32)
	add_child(update_btn)
	show_update()
	relayout()


# Кнопка обновления: есть что сказать — видна; нажать можно, когда выпуск есть или прошлая попытка не удалась.
func show_update() -> void:
	if update_btn == null or app.updater == null:
		return
	var t: String = app.updater.label()
	update_btn.text = t
	update_btn.visible = t != ""
	update_btn.disabled = app.updater.state not in ["available", "error"]


# Меню — во всю ширину окна (окно шире сцены 1000 — экран раздвигается на app.margin с каждой стороны):
# пункты — по центру окна, «Выход» — в левом нижнем углу окна, версия — в правом. Ничего не растягивается.
func relayout() -> void:
	var m: float = app.margin
	var w := 1000.0 + 2.0 * m
	position = Vector2(-m, 0)
	size = Vector2(w, 724)
	if box == null:
		return
	box.position = Vector2((w - box.get_combined_minimum_size().x) / 2.0, 100)
	hint.position = Vector2(0, 640)
	hint.size = Vector2(w, 20)
	pads_label.position = Vector2(0, 664)
	pads_label.size = Vector2(w, 20)
	if quit_btn != null:
		quit_btn.position = Vector2(20, 672)
	if version != null:
		version.position = Vector2(w - 140, 684)
	if update_btn != null:
		update_btn.position = Vector2(w - 340, 644)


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
	# клавиатура: только стрелки и Enter (без цифр); первое нажатие стрелки — показать, где выбор
	if not (e is InputEventKey) or not e.pressed or e.echo or buttons.is_empty():
		return
	var focused: bool = buttons[index].has_focus()
	match e.keycode:
		KEY_UP:
			if focused:
				index = (index - 1 + buttons.size()) % buttons.size()
			buttons[index].grab_focus()
		KEY_DOWN:
			if focused:
				index = (index + 1) % buttons.size()
			buttons[index].grab_focus()
		KEY_ENTER, KEY_KP_ENTER:
			buttons[index].pressed.emit()
		_:
			return
	get_viewport().set_input_as_handled()


# Пункт меню. Пока идёт подключение к серверу в сети — новые нажатия не принимаются. Свой сервер (поднят при
# запуске, session.local) не мешает: повторное «1 vs 1» — та же комната, сервер не перезапускается.
func _activate(act: Callable) -> void:
	if app.session.is_open() and not app.session.local:
		show_note("Starting… please wait")
		return
	act.call()


func show_note(text: String) -> void:
	note_text = text
	note.text = text
