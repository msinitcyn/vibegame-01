# Сборка состояния (scripts/state/delta.gd) против образцов Python (tools/client_fixtures.py):
# после каждого expect собранное состояние должно совпасть с полным снимком сервера.
extends "res://tests/test_case.gd"

const Delta = preload("res://scripts/state/delta.gd")


func _run_stream(name: String) -> void:
	var state = null
	var checked := 0
	var n := 0
	for line in fixture_lines(name):
		n += 1
		var row: Dictionary = JSON.parse_string(line)
		if row.has("msg"):
			var msg: Dictionary = row["msg"]
			match msg.get("type"):
				"static":
					state = Delta.apply(state, {"static": msg["static"]})
				"snap":
					state = Delta.apply(state, msg)
		elif row.has("expect"):
			checked += 1
			if not eq(state, row["expect"], "%s, строка %d" % [name, n]):
				_explain(state, row["expect"])
				return
	check(checked > 10, "мало проверок: %d" % checked)


func _explain(got: Dictionary, want: Dictionary) -> void:
	for k in want:
		if not got.has(k) or got[k] != want[k]:
			failures.append("    поле %s: было %s / нужно %s" % [k, str(got.get(k)).substr(0, 300), str(want[k]).substr(0, 300)])
			return
	for k in got:
		if not want.has(k):
			failures.append("    лишнее поле %s" % k)
			return


func test_stream_1v1() -> void:
	_run_stream("stream_1v1.jsonl.gz")


func test_stream_2v2() -> void:
	_run_stream("stream_2v2.jsonl.gz")


func test_composite_keys_and_order() -> void:
	var s = Delta.apply(null, {"key": true, "state": {"supply": [
		{"kind": "ammo", "team": "blue", "x": 1, "y": 2, "n": 1},
		{"kind": "ammo", "team": "red", "x": 3, "y": 4, "n": 1}]}})
	s = Delta.apply(s, {"key": false, "lists": {"supply": {
		"set": [{"kind": "ammo", "team": "red", "x": 3, "y": 4, "n": 5}],
		"del": [["ammo", "blue", 1, 2]]}}})
	eq(s["supply"], [{"kind": "ammo", "team": "red", "x": 3, "y": 4, "n": 5}])
