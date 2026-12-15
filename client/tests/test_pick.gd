# Выбор героя: карточка/фон следуют за preview с сервера; отдельного «ховера» в старом экране нет.
extends "res://tests/test_case.gd"

const RoomScreen = preload("res://scripts/screens/room_screen.gd")
const Assets = preload("res://scripts/content/assets.gd")


class FakeAssets:
	var content := {"heroes": {"faction": {}, "card_stats": {}}, "shops": {}}


class FakeApp:
	var assets = FakeAssets.new()


func test_card_follows_preview() -> void:
	var r := RoomScreen.new()
	r.app = FakeApp.new()
	r.room = {"pick": {"sides": {"blue": {"preview": "frost", "stage": 0}, "red": {"preview": "fire"}}}}
	eq(r._display_hero("blue"), "frost", "карточка показывает preview")


# Щелчок мышью по значку героя доходит до экрана (без перехвата в _input) и шлёт draft/preview;
# новое состояние комнаты не пересоздаёт значки — кнопка под мышью не пропадает между нажатием и отпусканием.
class ClickSession:
	var seat = "blue"
	var my_seats: Array = ["blue"]
	var hotseat := false
	var devices := {"blue": "g_", "red": "g2_"}
	var server_features: Array = ["room_setup"]
	var local := true


class ClickApp:
	var assets
	var session = ClickSession.new()
	var sent := []
	func send(m): sent.append(m)
	func leave_room(): pass


func _room(blue_preview: String) -> Dictionary:
	return {"mode": "1v1", "phase": "lobby", "seats": {}, "pick": {"pool": ["fire", "frost"], "stages": ["lock", "ready"],
		"sides": {"blue": {"preview": blue_preview, "stage": 0, "owners": ["blue"]},
			"red": {"preview": "frost", "stage": 0, "owners": ["red"]}}}}


func test_click_hero_in_place() -> void:
	var app := ClickApp.new()
	var content = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fixtures/content/content.json"))
	app.assets = Assets.new("res://tests/fixtures/content/", content)
	var r := RoomScreen.new()
	r.setup(app)
	var vp := SubViewport.new()                  # своё окошко размера сцены: корень окна до первого кадра скрыт
	vp.size = Vector2i(1000, 724)
	tree.root.add_child(vp)
	vp.add_child(r)
	r.show_room(_room("fire"))
	var tile: Control = r._halves["blue"]["tiles"][1]
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = true
	ev.position = tile.get_global_rect().get_center()
	vp.push_input(ev)
	eq(app.sent.back() if not app.sent.is_empty() else null,
		{"type": "draft", "side": "blue", "action": "preview", "hero": "frost"}, "щелчок по герою")
	r.show_room(_room("frost"))
	check(r._halves["blue"]["tiles"][1] == tile, "значки те же — не пересозданы")
	check(tile.selected, "отметка выбора переехала")
	vp.free()


# За бота героя выбирает игрок другой стороны: у стороны бота сервер ставит последний этап
# (PickSession.set_roles), щёлкать её героев можно, пока бот без героя; выбрал — нельзя, пока не отменит.
func test_bot_side_heroes_clickable_until_chosen() -> void:
	var r := RoomScreen.new()
	r.app = ClickApp.new()
	r.room = {"mode": "1v1", "pick": {"pool": ["fire", "frost"], "stages": ["lock", "ready"], "sides": {
		"blue": {"preview": "fire", "stage": 0, "owners": ["blue"]},
		"red": {"preview": "frost", "hero": null, "stage": 2, "bot": true, "owners": ["blue"]}}}}
	check(r._can_preview("red"), "бот без героя — его героев можно щёлкать")
	r.room["pick"]["sides"]["red"]["hero"] = "frost"
	check(not r._can_preview("red"), "боту выбран герой — щёлкать нельзя")
	r.room["pick"]["sides"]["blue"]["stage"] = 1
	check(not r._can_preview("blue"), "свой герой закреплён — щёлкать нельзя")
	r.free()
