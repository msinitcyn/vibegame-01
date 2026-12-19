# Раскладка управления собирается в InputMap, геймпад висит на ней.
extends "res://tests/test_case.gd"

const Controls = preload("res://scripts/input/controls.gd")
const Delta = preload("res://scripts/state/delta.gd")


func test_layout() -> void:
	Controls.setup("g_", Controls.DEFAULTS)
	for action in ["up", "fire", "melee", "burn", "item1", "item4"]:
		check(InputMap.has_action("g_" + action), "нет g_" + action)
	check(InputMap.has_action("g_aim_reset"), "нет g_aim_reset")
	var fire := InputMap.action_get_events("g_fire")
	var has_pad := false
	for e in fire:
		if e is InputEventJoypadButton:
			has_pad = true
	check(has_pad, "на выстреле нет кнопки геймпада")


func test_delta_numeric_id() -> void:
	var s = Delta.apply(null, {"static": {"mobs": [{"id": 34, "x": 1, "hp": 3}]}})
	s = Delta.apply(s, {"lists": {"mobs": {"set": [{"id": 34.0, "hp": 1}]}}})
	eq(s["mobs"][0]["hp"], 1, "моб с id 34.0 не обновился")
