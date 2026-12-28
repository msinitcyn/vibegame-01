# «Последние игры» (задача 5.4): список повторов сервера (recent) → replay_open по имени.
# Экран открывается сразу (start) с крутилкой, строки приходят частями (add: reset — начать заново, more — ещё
# будут); Esc и «←» уходят в любой момент — опоздавшие части тогда ничего не открывают (main.gd).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const LEFT := 24.0               # поля списка: строка повтора длинная — во всю ширину, без прокрутки вбок

var app
var box: VBoxContainer
var rows: Array = []
var loading := false
var status := ""                 # что ждём, пока строк нет («Starting the local server…»)
var spinner: Control
var empty: Label
var note: Label


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	_frame()


# Открыть пустым с крутилкой: дальше — add() по мере прихода частей.
func start(waiting := "") -> void:
	rows = []
	loading = true
	status = waiting
	_frame()


func add(msg: Dictionary) -> void:
	if msg.get("reset", true):
		rows = []
		UI.clear(box)
	var part: Array = msg.get("list", [])
	for row in part:
		if row is Dictionary:
			rows.append(row)
			box.add_child(_row_button(row))
	loading = bool(msg.get("more", false))
	status = ""
	_status()


# Пришёл новый пакет (тексты) — перерисовать как есть.
func refresh() -> void:
	_frame()


# Старый вызов (весь список разом).
func build(list: Array) -> void:
	start()
	add({"list": list, "reset": true, "more": false})


func _frame() -> void:
	UI.clear(self)
	var title := UI.label(_t("replays.title", "Replays"), 30, UI.ACCENT)
	title.position = Vector2(UI.BACK_TITLE_X, 22)
	add_child(title)
	add_child(UI.back_button(func(): app.nav.back()))     # туда, откуда открыт: меню или лобби
	box = UI.vbox([], 6)
	box.custom_minimum_size.x = 1000 - 2 * LEFT
	var scroll := ScrollContainer.new()
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.position = Vector2(LEFT, 80)
	scroll.size = Vector2(1000 - 2 * LEFT, 580)
	scroll.add_child(box)
	add_child(scroll)
	for row in rows:
		box.add_child(_row_button(row))
	spinner = Spinner.new()
	spinner.position = Vector2(500 - 16, 300)
	add_child(spinner)
	empty = UI.label("", 18, UI.DIM)
	empty.position = Vector2(0, 345)
	empty.size = Vector2(1000, 24)
	empty.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(empty)
	note = UI.label("", 16, Color8(255, 110, 90))
	note.position = Vector2(LEFT, 60)
	add_child(note)
	var hint := UI.label(_t("replays.hint", ""), 15, UI.DIM)
	hint.position = Vector2(LEFT, 676)
	add_child(hint)
	_status()


func _status() -> void:
	if spinner == null:
		return
	spinner.visible = loading and rows.is_empty()
	if rows.is_empty():
		empty.text = status if status != "" else (_t("replays.loading", "Loading replays…") if loading else _t("replays.empty", "No games yet"))
	else:
		empty.text = ""


func _row_button(row: Dictionary) -> Button:
	var b := UI.button(_row_text(row), func(): app.open_replay_room(str(row.get("id", ""))), 16)
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	b.clip_text = true
	return b


func _row_text(row: Dictionary) -> String:
	var mode: String = _t("replays.mode." + str(row.get("mode", "")), str(row.get("mode", "")))
	var players: Dictionary = row.get("players", {})
	var heroes: Dictionary = row.get("heroes", {})
	var who: String = "%s (%s) vs %s (%s)" % [players.get("blue", "?"), heroes.get("blue", "?"),
		players.get("red", "?"), heroes.get("red", "?")]
	var res := ""
	if row.get("winner") != null:
		var w := str(row["winner"])                 # сторона победителя → его имя и герой: кто blue, кто red — не помнят
		var who_won := "%s (%s)" % [players.get(w, w), heroes.get(w, "?")] if players.has(w) else w
		res = "  —  " + _t("replays.won", "{side} won").replace("{side}", who_won)
	else:
		res = "  —  " + _t("replays.unfinished", "unfinished")
	var lab := "   [%s]" % row["lab"] if row.get("lab") else ""      # партия проверки обучения ИИ: какая проверка
	return "%s   %s   %s%s%s" % [row.get("when", ""), mode, who, res, lab]


# Отказ сервера (повтор не открылся, свой сервер не поднялся) — строкой над списком.
func show_note(text: String) -> void:
	loading = false
	if note != null:
		note.text = text
	_status()


func _t(key: String, fallback: String) -> String:
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


# Esc — назад (туда, откуда открыт), как на остальных экранах; _input — чтобы не съело поле ввода.
func _input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE and is_visible_in_tree():
		get_viewport().set_input_as_handled()
		app.nav.back()


# Крутилка «грузится»: дуга, что вертится, пока видна.
class Spinner extends Control:
	var turn := 0.0

	func _ready() -> void:
		size = Vector2(32, 32)
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _process(dt: float) -> void:
		if visible:
			turn = fmod(turn + dt * TAU * 1.2, TAU)
			queue_redraw()

	func _draw() -> void:
		draw_arc(Vector2(16, 16), 13, 0, TAU, 32, Color8(60, 62, 80), 3.0, true)
		draw_arc(Vector2(16, 16), 13, turn, turn + TAU * 0.3, 16, Color8(255, 210, 80), 3.0, true)
