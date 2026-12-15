# Правый маг — зеркало левого: посох в другой руке, а смотрит туда же (render/units.gd).
extends "res://tests/test_case.gd"

const Units = preload("res://scripts/render/units.gd")


func test_side_frames() -> void:
	eq(Units.side_frame({"id": "blue", "team": "blue"}, "dir0_walk1"), "dir0_walk1", "левый — как нарисован")
	eq(Units.side_frame({"id": "red", "team": "red"}, "dir0_walk1"), "dir2_walk1~", "правый вправо")
	eq(Units.side_frame({"id": "red2", "team": "red"}, "dir2"), "dir0~", "правый влево")
	eq(Units.side_frame({"id": "red"}, "dir1"), "dir1~", "правый вниз, команды в снимке нет")
