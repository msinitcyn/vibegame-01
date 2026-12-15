# Слой неподвижного (render/ground_layer.gd): рисуется заново, только когда что-то изменилось.
extends "res://tests/test_case.gd"

const GroundLayer = preload("res://scripts/render/ground_layer.gd")
const Buffer = preload("res://scripts/state/buffer.gd")


class FakeField:
	var units = null
	var fx = null


func test_redraws_only_on_change() -> void:
	var g = GroundLayer.new(FakeField.new())
	tree.root.add_child(g)
	var rock := {"id": 1, "kind": "rock", "x": 10.0, "y": 20.0, "r": 12.0}
	var st := {"shops": [], "fountains": [], "obstacles": [rock]}
	var heroes := {"blue": "fire", "red": "frost"}
	check(g.update(st, heroes), "первый раз")
	check(not g.update(st, heroes), "тот же снимок")
	check(not g.update(st.duplicate(true), heroes.duplicate()), "то же самое другими списками — не рисуем")
	var wall: Dictionary = st.duplicate(true)
	wall["obstacles"].append({"id": 2, "kind": "wall_block", "x": 1.0, "y": 1.0, "r": 5.0})
	check(not g.update(wall, heroes), "стенку рисует поле — фон не трогаем")
	var moved: Dictionary = st.duplicate(true)
	moved["obstacles"][0]["hidden"] = true
	check(g.update(moved, heroes), "камень пропал")
	check(g.update(moved, {"blue": "fire", "red": "earth"}), "сменился герой — другие камни")
	g.free()


func test_buffer_mixes_after_new_snapshot() -> void:
	var b = Buffer.new()
	for i in 4:
		b.push({"time": i * 0.1, "mobs": [{"id": 7, "x": i * 10.0, "y": 0.0}] + ([{"id": 8, "x": 5.0, "y": 5.0}] if i == 3 else [])})
	b.clock = 0.15
	var v: Dictionary = b.view(0.0)
	check(v["mobs"][0]["x"] > 10.0 and v["mobs"][0]["x"] < 20.0, "между вторым и третьим снимком")
	b.clock = 0.27
	v = b.view(0.0)
	check(v["mobs"][0]["x"] > 20.0 and v["mobs"][0]["x"] < 30.0, "следующая пара снимков: %s" % v["mobs"][0]["x"])
	eq(v["mobs"].size(), 2, "новый моб появился")
