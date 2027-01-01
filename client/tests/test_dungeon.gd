# Подземелье (render/dungeon.gd): куски стен, отсечение по экрану, «за стеной» — кусок рисуется поверх мага.
extends "res://tests/test_case.gd"

const Dungeon = preload("res://scripts/render/dungeon.gd")


class FakeFx:
	func params(_name: String) -> Dictionary:
		return {"face_h": 34, "sort_piece": 60, "behind_reach": 56, "behind_pad": 16}

	func cfg(_key: String):
		return 0


func _wall(id: int, x: float, y: float, angle: float, ln: float) -> Dictionary:
	return {"id": id, "kind": "maze_wall", "x": x, "y": y, "angle": angle, "start": 0.0, "len": ln, "r": 12.0,
			"hp": null, "max_hp": null, "hidden": false}


func test_pieces_cut_and_culled() -> void:
	var d = Dungeon.new(FakeFx.new())
	var walls := [_wall(1, 0, 300, 0.0, 600), {"id": 2, "kind": "rock", "x": 50, "y": 50, "r": 20}]
	var all: Array = d.pieces(walls, Rect2(-100, 0, 2000, 2000))
	eq(all.size(), 10, "600 пикс по 60 — 10 кусков; камень не стена")
	var some: Array = d.pieces(walls, Rect2(0, 0, 200, 1000))
	check(some.size() < all.size() and some.size() >= 3, "вне экрана — не рисуем")


func test_behind_wall_is_redrawn() -> void:
	var d = Dungeon.new(FakeFx.new())
	var all: Array = d.pieces([_wall(1, 0, 300, 0.0, 600)], Rect2(-100, 0, 2000, 2000))
	var over: Array = d.pieces_over(all, [[100.0, 270.0, 12.0]])
	check(over.size() >= 1 and over.size() <= 2, "маг за стеной (выше) — куски у него поверх, прочие — нет")
	eq(d.pieces_over(all, [[100.0, 330.0, 12.0]]).size(), 0, "маг перед стеной — поверх не рисуем")
	eq(d.pieces_over(all, [[100.0, 100.0, 12.0]]).size(), 0, "маг далеко за стеной — грань его не достаёт")
