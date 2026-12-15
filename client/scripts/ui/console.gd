# Консоль (~), как в старом клиенте (duel/client_chat.py): строка ввода внизу, над ней — история ответов.
# Команды игры (/give, /money, /mana, /level, /ammo, /hp, /bot, /drops, /test, /items, /help) разбирает сервер
# (duel/server/console.py): сюда — только текст и ответ строками. Свои, без сервера: /net, /pause, /disconnect, /clear.
# ↑/↓ — прежние команды, PgUp/PgDn и колесо — листать ответы, Enter — выполнить (консоль остаётся открытой),
# Esc или ~ — закрыть. Пока консоль открыта, маг не управляется (play_screen._can_act).
extends Control

const Perf = preload("res://scripts/app/perf.gd")
const UI = preload("res://scripts/ui/ui.gd")
const KEEP := 200                     # строк истории ответов
const SHOW := 14                      # строк на экране
const HISTORY := 50                   # прежних команд

var app
var lines: Array = []                 # [текст, цвет]
var history: Array = []
var _hist_i := 0
var _scroll := 0                      # на сколько строк пролистано назад
var edit: LineEdit
var box: VBoxContainer


func setup(a) -> void:
	app = a
	visible = false
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var back := ColorRect.new()
	back.color = Color(0.06, 0.05, 0.08, 0.86)
	back.mouse_filter = Control.MOUSE_FILTER_STOP
	back.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(back)
	box = VBoxContainer.new()
	box.add_theme_constant_override("separation", 1)
	box.position = Vector2(10, 6)
	add_child(box)
	edit = LineEdit.new()
	edit.placeholder_text = "/help"
	edit.text_submitted.connect(_submit)
	add_child(edit)
	resized.connect(_layout)
	add_line(app.assets.text("cmd.console_local"), UI.DIM)


func _layout() -> void:
	edit.position = Vector2(8, size.y - 38)
	edit.size = Vector2(size.x - 16, 32)
	box.size = Vector2(size.x - 20, size.y - 48)


const SLIDE := 0.15                   # секунд выезда снизу
var shown_at := Vector2.ZERO          # где стоит открытая (задаёт main.gd: низ экрана)
var _tween: Tween
var opened := false                   # открыта (видна и во время выезда; при уезде — уже нет)


# Открыть/закрыть: выезжает снизу и уезжает вниз.
func toggle() -> void:
	if _tween != null:
		_tween.kill()
	var hidden_at := Vector2(shown_at.x, shown_at.y + size.y)
	_tween = create_tween()
	opened = not opened
	if opened:
		visible = true
		position = hidden_at
		_layout()
		_refresh()
		edit.clear()
		edit.grab_focus.call_deferred()
		_tween.tween_property(self, "position", shown_at, SLIDE)
	else:
		edit.release_focus()
		_tween.tween_property(self, "position", hidden_at, SLIDE)
		_tween.tween_callback(hide)


func add_line(text: String, color := Color(0.85, 0.85, 0.9)) -> void:
	lines.append([text, color])
	lines = lines.slice(-KEEP)
	_scroll = 0
	if visible:
		_refresh()


func on_message(msg: Dictionary) -> void:
	for l in msg.get("lines", []):
		add_line(str(l))


func _refresh() -> void:
	UI.clear(box)
	var end: int = lines.size() - _scroll
	for l in lines.slice(maxi(0, end - SHOW), end):
		var lab := UI.label(str(l[0]), 15, l[1])
		lab.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		lab.custom_minimum_size = Vector2(size.x - 24, 0)
		box.add_child(lab)


func _submit(text: String) -> void:
	text = text.strip_edges()
	edit.clear()
	if text == "":
		return
	if history.is_empty() or history[-1] != text:
		history = (history + [text]).slice(-HISTORY)
	_hist_i = history.size()
	add_line("> " + text, Color(1, 0.85, 0.45))
	var word := text.trim_prefix("/").split(" ", false)[0].to_lower() if text.trim_prefix("/") != "" else ""
	match word:
		"clear":
			lines.clear()
			_refresh()
		"pause":                                # пауза стоит — снять, нет — поставить
			var held: bool = app.play_screen.room.get("hold") != null
			app.send({"type": "pause", "pause": not held})
		"net", "stats":
			_net(text)
		"disconnect":
			add_line(app.assets.text("cmd.disconnect"))
			app.session.drop_connection()
		"help", "?":
			add_line(app.assets.text("cmd.console_local"), UI.DIM)
			_send(text)
		_:
			if text.begins_with("/"):
				_send(text)
			else:                                # без «/» — в чат комнаты
				app.send({"type": "chat", "text": text})


# /net — панель замеров вкл/выкл; /net report — сводка за последние две минуты сюда и в буфер обмена.
func _net(text: String) -> void:
	if text.to_lower().ends_with(" report"):
		var rows := Perf.report(str(ProjectSettings.get_setting("application/config/version", "")))
		for r in rows:
			add_line(r)
		DisplayServer.clipboard_set("\n".join(rows))
		add_line("Copied to clipboard", UI.DIM)
		return
	app.net_stats.visible = not app.net_stats.visible
	add_line(app.assets.text("cmd.net_on" if app.net_stats.visible else "cmd.net_off"))


func _send(text: String) -> void:
	if not app.session.server_features.has("console"):
		add_line(app.assets.text("cmd.server_old"))
		return
	app.send({"type": "console", "text": text})


# Клавиши консоли — раньше поля ввода и экранов (_input): история, листание, закрыть. ~ открывает main.gd.
func _input(e: InputEvent) -> void:
	if not opened:
		return
	if e is InputEventKey and e.pressed:
		match e.keycode:
			KEY_UP:
				if not history.is_empty():
					_hist_i = maxi(0, _hist_i - 1)
					_set_text(history[_hist_i])
			KEY_DOWN:
				if _hist_i < history.size() - 1:
					_hist_i += 1
					_set_text(history[_hist_i])
				else:
					_hist_i = history.size()
					_set_text("")
			KEY_PAGEUP:
				_scroll_by(SHOW - 2)
			KEY_PAGEDOWN:
				_scroll_by(-(SHOW - 2))
			KEY_ESCAPE, KEY_QUOTELEFT:
				toggle()
			_:
				return
		get_viewport().set_input_as_handled()
	elif e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		_scroll_by(3 if e.button_index == MOUSE_BUTTON_WHEEL_UP else -3)
		get_viewport().set_input_as_handled()


func _set_text(t: String) -> void:
	edit.text = t
	edit.caret_column = t.length()


func _scroll_by(n: int) -> void:
	_scroll = clampi(_scroll + n, 0, maxi(0, lines.size() - SHOW))
	_refresh()
