# Консоль (~), как в старом клиенте (duel/client_chat.py): строка ввода внизу, над ней — история ответов.
# Команды игры (/give, /money, /mana, /level, /ammo, /hp, /bot, /drops, /test, /items, /help) разбирает сервер
# (duel/server/console.py): сюда — только текст и ответ строками. Свои, без сервера: /net, /pause, /disconnect, /clear.
# ↑/↓ — прежние команды, PgUp/PgDn и колесо — листать ответы, Enter — выполнить (консоль остаётся открытой),
# Esc или ~ — закрыть. Пока консоль открыта, маг не управляется (play_screen._can_act).
extends Control

const Perf = preload("res://scripts/app/perf.gd")
const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const KEEP := 200                     # строк истории ответов
const HISTORY := 50                   # прежних команд
const LINE_PX := 20                   # шаг листания колесом (строка ответа)

var app
var lines: Array = []                 # [текст, цвет]
var history: Array = []
var _hist_i := 0
var edit: LineEdit
var box: RichTextLabel                 # ответы: всё, что влезло по высоте над строкой ввода, с прокруткой (новое —
                                      # внизу); длинные строки переносятся; выделяются мышью, Ctrl+C — скопировать


func setup(a) -> void:
	app = a
	visible = false
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var back := ColorRect.new()
	back.color = Color(0.06, 0.05, 0.08, 0.86)
	back.mouse_filter = Control.MOUSE_FILTER_STOP
	back.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(back)
	box = RichTextLabel.new()
	box.selection_enabled = true
	box.context_menu_enabled = true
	box.focus_mode = Control.FOCUS_CLICK
	box.scroll_active = true
	box.scroll_following = true           # новый ответ — прокрутить вниз
	box.clip_contents = true              # не залезать под строку ввода
	box.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_theme_font_size_override("normal_font_size", 15)
	box.add_theme_stylebox_override("focus", StyleBoxEmpty.new())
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
	if visible:
		_refresh()


func on_message(msg: Dictionary) -> void:
	for l in msg.get("lines", []):
		add_line(str(l))


func _refresh() -> void:
	box.clear()
	for i in lines.size():
		var l = lines[i]
		if i > 0:
			box.newline()
		box.push_color(l[1])
		box.add_text(str(l[0]))
		box.pop()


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
		"botlevel":
			_bot_level(text)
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


# /botlevel [easy|normal|hard] — сила бота по умолчанию (партия с ботом из лобби и бот на свободное место);
# без слова — какая сейчас. Настройка [bot] level, в меню настроек её нет.
func _bot_level(text: String) -> void:
	const LEVELS := ["easy", "normal", "hard"]
	var words := text.trim_prefix("/").split(" ", false)
	if words.size() > 1:
		var lv := words[1].to_lower()
		if not lv in LEVELS:
			add_line("Bot level: easy, normal or hard", UI.DIM)
			return
		Settings.set_value("bot", "level", lv)
	add_line("Bot level: " + str(Settings.get_value("bot", "level", "normal")))


# /net — панель замеров вкл/выкл; /net report — сводка за последние две минуты сюда и в буфер обмена.
func _net(text: String) -> void:
	if text.to_lower().ends_with(" report"):
		var rows := Perf.report(str(ProjectSettings.get_setting("application/config/version", "")))
		for r in rows:
			add_line(r)
		if OS.has_feature("web"):
			_web_text("\n".join(rows))
		else:
			DisplayServer.clipboard_set("\n".join(rows))
			add_line("Copied to clipboard", UI.DIM)
		return
	app.net_stats.visible = not app.net_stats.visible
	add_line(app.assets.text("cmd.net_on" if app.net_stats.visible else "cmd.net_off"))


# Браузер не всегда даёт игре буфер обмена: показываем сводку обычным полем страницы поверх игры — текст уже
# выделен, копируется как на любом сайте. Esc или Close — убрать и вернуть клавиши игре.
func _web_text(text: String) -> void:
	JavaScriptBridge.eval("""(function (text) {
		var old = document.getElementById('sg-text');
		if (old) old.remove();
		var back = document.createElement('div');
		back.id = 'sg-text';
		back.style.cssText = 'position:fixed;left:5%%;right:5%%;top:8%%;z-index:1000;background:#14161e;border:1px solid #889;padding:12px;font:14px sans-serif;color:#dde';
		var area = document.createElement('textarea');
		area.value = text;
		area.readOnly = true;
		area.style.cssText = 'display:block;box-sizing:border-box;width:100%%;height:220px;margin-bottom:8px;background:#0c0d12;color:#dde;font:13px monospace';
		var note = document.createElement('span');
		note.textContent = ' Ctrl+C to copy, Esc to close';
		function close() { back.remove(); var c = document.getElementById('canvas'); if (c) c.focus(); }
		var copy = document.createElement('button');
		copy.textContent = 'Copy';
		copy.onclick = function () { area.focus(); area.select(); note.textContent = document.execCommand('copy') ? ' Copied' : ' Press Ctrl+C'; };
		var shut = document.createElement('button');
		shut.textContent = 'Close';
		shut.onclick = close;
		back.addEventListener('keydown', function (e) { e.stopPropagation(); if (e.key === 'Escape') close(); });
		back.append(area, copy, shut, note);
		document.body.appendChild(back);
		setTimeout(function () { area.focus(); area.select(); }, 50);
	})(%s)""" % JSON.stringify(text), true)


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
		# щёлкнули по ответам, чтобы выделить, — следующая буква снова идёт в строку ввода
		if not edit.has_focus() and e.unicode >= 32 and not e.ctrl_pressed and not e.meta_pressed:
			edit.grab_focus()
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
				_scroll_px(-box.size.y * 0.8)
			KEY_PAGEDOWN:
				_scroll_px(box.size.y * 0.8)
			KEY_ESCAPE, KEY_QUOTELEFT:
				toggle()
			_:
				return
		get_viewport().set_input_as_handled()
	elif e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		_scroll_px(-3 * LINE_PX if e.button_index == MOUSE_BUTTON_WHEEL_UP else 3 * LINE_PX)
		get_viewport().set_input_as_handled()


func _set_text(t: String) -> void:
	edit.text = t
	edit.caret_column = t.length()


# Листать ответы на px пикселей (вверх — меньше нуля).
func _scroll_px(px: float) -> void:
	var bar := box.get_v_scroll_bar()
	bar.value = clampf(bar.value + px, 0.0, bar.max_value)
