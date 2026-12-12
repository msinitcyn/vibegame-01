# Главное меню — как у pygame-клиента (duel/client_menus.py: base_menu): 1×1 и 2×2 на своём сервере,
# игра по сети, «Как играть», настройки, выход. Тексты — из скачанного раньше пакета; нет пакета —
# английские строки по умолчанию (FALLBACK).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const FALLBACK := {"menu.two": "1 vs 1", "menu.team": "2 vs 2", "menu.hotseat": "Play together", "menu.server": "Create server", "menu.net": "Play online",
	"menu.help": "How to play", "menu.settings": "Settings", "menu.quit": "Quit", "title": "Spellgunners"}

var app
var note: Label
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
		items += [["menu.two", func(): app.play_local("1v1")], ["menu.team", func(): app.play_local("2v2")],
			["menu.hotseat", func(): app.play_local("hotseat")],
			["menu.server", func(): app.play_local("server")]]
	items += [["menu.net", func(): app.open_online()], ["menu.help", func(): app.open_help()],
		["menu.settings", func(): app.open_settings()]]
	if OS.get_name() != "Web":
		items.append(["menu.quit", func(): app.quit()])
	var box := UI.vbox([UI.label(tr_("title"), 48, UI.ACCENT)], 14)
	for it in items:
		var b := UI.button(tr_(it[0]), it[1], 22)
		b.custom_minimum_size = Vector2(320, 48)
		box.add_child(b)
	note = UI.label(note_text, 16, Color8(255, 110, 90))
	box.add_child(note)
	box.position = Vector2(340, 150)
	add_child(box)
	note_text = ""


func show_note(text: String) -> void:
	note_text = text
	note.text = text
