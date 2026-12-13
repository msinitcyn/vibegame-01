# Выбор героя: карточка/фон следуют за preview с сервера; отдельного «ховера» в старом экране нет.
extends "res://tests/test_case.gd"

const RoomScreen = preload("res://scripts/screens/room_screen.gd")


class FakeAssets:
	var content := {"heroes": {"faction": {}, "card_stats": {}}, "shops": {}}


class FakeApp:
	var assets = FakeAssets.new()


func test_card_follows_preview() -> void:
	var r := RoomScreen.new()
	r.app = FakeApp.new()
	r.room = {"pick": {"sides": {"blue": {"preview": "frost", "stage": 0}, "red": {"preview": "fire"}}}}
	eq(r._display_hero("blue"), "frost", "карточка показывает preview")
