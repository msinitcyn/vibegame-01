# «Последние игры» (задача 5.4): список повторов сервера (recent) → replay_open по имени.
extends Control

const UI = preload("res://scripts/ui/ui.gd")

var app
var box: VBoxContainer


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	box = UI.vbox([], 6)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(60, 90)
	scroll.size = Vector2(880, 560)
	scroll.add_child(box)
	add_child(scroll)
	var hint := UI.label(app.assets.text("replays.hint"), 15, UI.DIM)
	hint.position = Vector2(60, 670)
	add_child(hint)


func build(rows: Array) -> void:
	UI.clear(self)
	box = UI.vbox([], 6)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(60, 90)
	scroll.size = Vector2(880, 560)
	scroll.add_child(box)
	add_child(scroll)
	var title := UI.label(app.assets.text("replays.title"), 30, UI.ACCENT)
	title.position = Vector2(60, 30)
	add_child(title)
	var back_text: String = app.assets.text("settings.back") if app.session.local else app.assets.text("replays.leave")
	var back := UI.button(back_text, func():
		if app.session.local:                # свой сервер (из меню) — назад в меню
			app.open_menu()
		else:
			app.open_lobby(), 18)
	back.position = Vector2(940 - back.get_combined_minimum_size().x, 30)
	add_child(back)
	if rows.is_empty():
		box.add_child(UI.label(app.assets.text("replays.empty"), 18, UI.DIM))
		return
	for row in rows:
		box.add_child(UI.button(_row_text(row), func(): app.open_replay_room(str(row.get("id", ""))), 16))


func _row_text(row: Dictionary) -> String:
	var mode: String = app.assets.text("replays.mode." + str(row.get("mode", "")))
	var players: Dictionary = row.get("players", {})
	var heroes: Dictionary = row.get("heroes", {})
	var who: String = "%s (%s) vs %s (%s)" % [players.get("blue", "?"), heroes.get("blue", "?"),
		players.get("red", "?"), heroes.get("red", "?")]
	var res := ""
	if row.get("winner") != null:
		var w := str(row["winner"])                 # сторона победителя → его имя и герой: кто blue, кто red — не помнят
		var who_won := "%s (%s)" % [players.get(w, w), heroes.get(w, "?")] if players.has(w) else w
		res = "  —  " + app.assets.text("replays.won").replace("{side}", who_won)
	else:
		res = "  —  " + app.assets.text("replays.unfinished")
	var lab := "   [%s]" % row["lab"] if row.get("lab") else ""      # партия проверки обучения ИИ: какая проверка
	return "%s   %s   %s%s%s" % [row.get("when", ""), mode, who, res, lab]


# Отказ сервера (повтор не открылся) — строкой над списком.
func show_note(text: String) -> void:
	var note := UI.label(text, 16, Color8(255, 110, 90))
	note.position = Vector2(60, 66)
	add_child(note)
