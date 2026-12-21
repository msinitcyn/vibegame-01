# Кнопка «Tutorial» в лобби идёт через app.open_scenario: сессия отмечает вход в комнату и показывает поле.
# Голый scenario_open уводил игрока в комнату на сервере, а на экране оставалось лобби, где ничего не работает.
extends "res://tests/test_case.gd"

const LobbyScreen = preload("res://scripts/screens/lobby_screen.gd")
const Nav = preload("res://scripts/app/nav.gd")


class FakeAssets:
	func text(key: String) -> String:
		return key


class FakeApp:
	var assets = FakeAssets.new()
	var nav = Nav.new()
	var opened := []
	var sent := []
	func _init() -> void:
		nav.setup(self)
	func actions() -> Dictionary:             # как main.gd actions(): «Tutorial» — через open_scenario
		return {"tutorial": func(): open_scenario("shooting"), "replays": func(): send({"type": "recent"})}
	func open_scenario(name: String) -> void:
		opened.append(name)
	func send(msg: Dictionary) -> void:
		sent.append(msg)


func test_button_opens_scenario() -> void:
	var app := FakeApp.new()
	var sc = LobbyScreen.new()
	sc.setup(app)
	for b in sc.find_children("*", "Button", true, false):
		if b.text == "lobby.tutorial":
			b.pressed.emit()
	eq(app.opened, ["shooting"])
	eq(app.sent, [], "мимо сессии — нельзя")
	sc.free()
