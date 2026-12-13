# Группировка артефактов справки по землям: центральный магазин и фракции.
extends "res://tests/test_case.gd"

const HelpScreen = preload("res://scripts/screens/help_screen.gd")


class FakeAssets:
	var content := {}


class FakeApp:
	var assets = FakeAssets.new()


func _screen() -> HelpScreen:
	var app := FakeApp.new()
	app.assets.content = {
		"shops": {"fire": {"stock": {"mob": ["boots"], "neutral": ["heal"], "land": ["rapid"]},
			"casts": ["rapid", "firering"]}},
		"items": {"rapid": {"hero": "fire"}}}
	var h := HelpScreen.new()
	h.app = app
	return h


func test_lands() -> void:
	var h := _screen()
	eq(h._land_items("arena"), ["boots"], "центральный магазин")
	check(not ("neutral" in h.LANDS), "нейтрального магазина в справке больше нет")
	eq(h._land_items("fire"), ["rapid", "firering"], "касты фракции")
