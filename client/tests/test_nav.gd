# Навигация (app/nav.gd по client/config/navigation.json): правила целы, «назад» — туда, откуда открыт, и только
# если туда сейчас можно; дом — по состоянию связи; меню на сервере не показывается.
extends "res://tests/test_case.gd"

const Nav = preload("res://scripts/app/nav.gd")

const SCREEN_ACTIONS := {"lobby": ["seek", "play", "chat"]}   # действия самих экранов (lobby_screen._actions)
const APP_ACTIONS := ["local_1v1", "local_2v2", "local_replays", "vs_bot", "online", "help", "settings", "feedback",
	"replays", "tutorial", "disconnect"]                       # main.gd actions()


class FakeSession:
	var entered := false
	var away := false
	var joined := false
	var open := false
	func is_open() -> bool:
		return open


class FakeApp:
	var session = FakeSession.new()
	var remote = session
	var nav = Nav.new()
	var menu_screen = Control.new()
	var lobby_screen = Control.new()
	var entry_screen = Control.new()
	var room_screen = Control.new()
	var play_screen = Control.new()
	var help_screen = Control.new()
	var settings_screen = Control.new()
	var shown = null
	func _init() -> void:
		nav.setup(self)
	func show_screen(sc) -> void:
		shown = sc
	func current_screen():
		return shown
	func actions() -> Dictionary:
		var out := {}
		for a in APP_ACTIONS:
			out[a] = func(): pass
		return out
	func free_all() -> void:
		for sc in [menu_screen, lobby_screen, entry_screen, room_screen, play_screen, help_screen, settings_screen]:
			sc.free()


func _on_server(app) -> void:
	app.session.open = true
	app.session.joined = true


func test_rules_are_complete() -> void:
	var rules := Nav.load_rules()
	check(not rules.is_empty(), "navigation.json читается")
	var lang = JSON.parse_string(FileAccess.get_file_as_string(
		ProjectSettings.globalize_path("res://").path_join("../assets/lang/en.json")))
	check(lang is Dictionary, "assets/lang/en.json читается")
	for state in ["offline", "joining", "server", "room"]:
		check(rules["home"].has(state), "дом для состояния " + state)
	for screen_name in rules["buttons"]:
		for b in rules["buttons"][screen_name]:
			var act := str(b["action"])
			check(act in APP_ACTIONS or act in SCREEN_ACTIONS.get(screen_name, []), "%s: нет действия %s" % [screen_name, act])
			if lang is Dictionary:
				check(lang.has(str(b["text"])), "нет строки " + str(b["text"]))
	for screen_name in rules["keys"]:
		for k in rules["keys"][screen_name]:
			var act := str(rules["keys"][screen_name][k])
			check(act in APP_ACTIONS or act in SCREEN_ACTIONS.get(screen_name, []), "клавиша %s: нет действия %s" % [k, act])
			check(OS.find_keycode_from_string(k) != KEY_NONE, "нет клавиши " + k)


func test_home_by_state() -> void:
	var app := FakeApp.new()
	app.nav.go_home()
	eq(app.shown, app.menu_screen, "нет связи — меню")
	_on_server(app)
	app.nav.go_home()
	eq(app.shown, app.lobby_screen, "на сервере — лобби")
	app.session.entered = true
	app.nav.show_flow(app.room_screen)
	app.nav.go_home()
	eq(app.shown, app.room_screen, "в комнате — экран комнаты")
	app.free_all()


func test_back_returns_to_opener() -> void:
	var app := FakeApp.new()
	_on_server(app)
	app.nav.go_home()
	app.nav.open_over(app.help_screen)
	app.nav.open_over(app.settings_screen)
	app.nav.back()
	eq(app.shown, app.help_screen, "из настроек — в справку")
	app.nav.back()
	eq(app.shown, app.lobby_screen, "из справки — в лобби, а не в меню")
	app.nav.back()
	eq(app.shown, app.lobby_screen, "из лобби дальше некуда — лобби")
	app.free_all()


func test_menu_never_on_server() -> void:
	var app := FakeApp.new()
	app.nav.go_home()                          # меню, потом подключились из справки
	app.nav.open_over(app.help_screen)
	_on_server(app)
	app.nav.back()
	eq(app.shown, app.lobby_screen, "на сервере «назад» в меню не ведёт")
	check(not app.nav.allowed(app.menu_screen), "меню на сервере нельзя")
	app.session.open = false                   # связь закрылась
	app.session.joined = false
	app.nav.open_over(app.help_screen)
	app.nav.back()
	eq(app.shown, app.menu_screen, "без связи — меню")
	app.free_all()


func test_settings_from_game_return_to_game() -> void:
	var app := FakeApp.new()
	_on_server(app)
	app.session.entered = true
	app.nav.show_flow(app.play_screen)
	app.nav.open_over(app.settings_screen)
	app.nav.back()
	eq(app.shown, app.play_screen, "настройки из паузы — назад в партию")
	app.free_all()


func test_escape_does_nothing_on_home_screens() -> void:
	var app := FakeApp.new()
	eq(app.nav.key_action("lobby", KEY_ESCAPE), "", "Esc в лобби — ничего")
	eq(app.nav.key_action("menu", KEY_ESCAPE), "", "Esc в меню — ничего")
	eq(app.nav.key_action("lobby", KEY_F), "seek")
	app.free_all()


func test_buttons_by_platform() -> void:
	var app := FakeApp.new()
	var ids := app.nav.buttons("lobby", {"seek": func(): pass, "play": func(): pass}).map(func(b): return b["action"])
	check("help" in ids and "settings" in ids, "в лобби — справка и настройки")
	eq("disconnect" in ids, Nav.platform() == "desktop", "«Disconnect» — только на компьютере")
	var none := app.nav.buttons("lobby", {})
	check(not none.any(func(b): return b["action"] == "seek"), "нет действия — нет кнопки")
	app.free_all()
