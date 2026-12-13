# Выбор героя: карточка/фон следуют за выбранным (preview), а не за наведением.
extends "res://tests/test_case.gd"

const RoomScreen = preload("res://scripts/screens/room_screen.gd")


class FakeAssets:
	var content := {"heroes": {"faction": {}, "card_stats": {}}, "shops": {}}


class FakeApp:
	var assets = FakeAssets.new()


func test_hover_does_not_change_hero() -> void:
	var r := RoomScreen.new()
	r.app = FakeApp.new()
	r.room = {"pick": {"sides": {"blue": {"preview": "frost", "stage": 0}, "red": {"preview": "fire"}}}}
	r._hover["blue"] = "light"
	eq(r._display_hero("blue"), "frost", "наведение не должно менять героя")
