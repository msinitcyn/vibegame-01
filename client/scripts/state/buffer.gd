# Буфер снимков для плавной картинки: рисуем момент «последний снимок − DELAY» и ведём x, y между
# двумя соседними снимками (у объектов с одним ключом).
#
#   buf.push(state)            # после каждого snap (state — собранное Delta.apply состояние)
#   var view = buf.view(dt)    # раз в кадр: состояние для отрисовки (списки с x, y на нужный момент)
extends RefCounted

const Delta = preload("res://scripts/state/delta.gd")
const DELAY := 0.05             # запас сглаживания, с: снимков 30 в секунду — 1,5 снимка; меньше — задержка управления
const KEEP := 12
const SMOOTH := ["players", "mobs", "bullets", "mob_shots", "rockets", "summons", "clones"]

var snaps: Array = []          # [{t, state}] по возрастанию времени
var clock := -1.0              # время партии, которое рисуем


func push(state: Dictionary) -> void:
	var t: float = state.get("time", 0.0)
	if not snaps.is_empty() and t < snaps[-1]["t"]:
		snaps.clear()              # новая партия / перемотка
		clock = -1.0
	snaps.append({"t": t, "state": state})
	if snaps.size() > KEEP:
		snaps.pop_front()


func view(dt: float):
	if snaps.is_empty():
		return null
	var newest: float = snaps[-1]["t"]
	var target := newest - DELAY
	if clock < 0.0 or absf(clock - target) > 0.5:
		clock = target
	else:
		clock += dt
		clock += (target - clock) * 0.1      # мягко подтягиваемся к цели (сеть неровная)
	if clock <= snaps[0]["t"]:
		return snaps[0]["state"]
	for i in range(snaps.size() - 1, 0, -1):
		var a = snaps[i - 1]
		var b = snaps[i]
		if clock >= a["t"]:
			if clock >= b["t"]:
				return b["state"]
			var k: float = (clock - a["t"]) / maxf(b["t"] - a["t"], 0.0001)
			return _mix(a["state"], b["state"], k)
	return snaps[-1]["state"]


# Между двумя снимками показывается несколько кадров: кто из объектов кем был, ищем один раз на пару снимков.
var _pair_a = null
var _pair_b = null
var _pairs := {}               # вид -> [[было или null, стало], …]


func _match(a: Dictionary, b: Dictionary) -> void:
	_pair_a = a
	_pair_b = b
	_pairs = {}
	for kind in SMOOTH:
		if not b.has(kind) or not a.has(kind):
			continue
		var now: Array = b[kind]
		if now.is_empty():
			continue
		var before := {}
		for o in a[kind]:
			before[Delta.key_str(kind, o)] = o
		var list := []
		for o in now:
			var was = before.get(Delta.key_str(kind, o))
			list.append([was if was != null and o.has("x") and was.has("x") else null, o])
		_pairs[kind] = list


func _mix(a: Dictionary, b: Dictionary, k: float) -> Dictionary:
	if not is_same(a, _pair_a) or not is_same(b, _pair_b):
		_match(a, b)
	var out := b.duplicate()
	for kind in _pairs:
		var list := []
		for pair in _pairs[kind]:
			var was = pair[0]
			var o: Dictionary = pair[1]
			if was == null:
				list.append(o)
				continue
			var m: Dictionary = o.duplicate()
			m["x"] = lerpf(was["x"], o["x"], k)
			m["y"] = lerpf(was["y"], o["y"], k)
			if o.get("aim") is float and was.get("aim") is float:
				m["aim"] = lerp_angle(was["aim"], o["aim"], k)
			list.append(m)
		out[kind] = list
	return out
