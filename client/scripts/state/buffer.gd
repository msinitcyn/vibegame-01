# Буфер снимков для плавной картинки: рисуем момент «последний снимок − DELAY» и ведём x, y между
# двумя соседними снимками (у объектов с одним ключом).
#
#   buf.push(state)            # после каждого snap (state — собранное Delta.apply состояние)
#   var view = buf.view(dt)    # раз в кадр: состояние для отрисовки (списки с x, y на нужный момент)
extends RefCounted

const Delta = preload("res://scripts/state/delta.gd")
# Запас сглаживания, с — по сети: средний промежуток между снимками + 3 разброса (ровная сеть — меньше задержка
# управления, неровная — картинка не обгоняет снимки и не замирает). До первых замеров — DELAY.
const DELAY := 0.1
const DELAY_MIN := 0.05
const DELAY_MAX := 0.2
const KEEP := 12
const SMOOTH := ["players", "mobs", "bullets", "mob_shots", "rockets", "summons", "clones"]

var snaps: Array = []          # [{t, state}] по возрастанию времени
var clock := -1.0              # время партии, которое рисуем
var delay := DELAY             # нынешний запас
var rate := 1.0                # сколько секунд партии на секунду у нас (сервер может идти чуть медленнее)
var _gap := 1.0 / 30.0         # средний промежуток между приходами снимков, с
var _dev := 0.0                # средний разброс промежутков, с
var _last_arrival := -1.0
var _last_t := -1.0


func push(state: Dictionary, now_s := -1.0) -> void:
	var t: float = state.get("time", 0.0)
	if not snaps.is_empty() and t < snaps[-1]["t"]:
		snaps.clear()              # новая партия / перемотка
		clock = -1.0
		_last_arrival = -1.0
	_measure(t, now_s if now_s >= 0.0 else Time.get_ticks_usec() / 1000000.0)
	snaps.append({"t": t, "state": state})
	if snaps.size() > KEEP:
		snaps.pop_front()


# Замер сети по приходу снимка: промежутки и их разброс — запас; время партии к нашему — темп часов.
func _measure(t: float, now: float) -> void:
	if _last_arrival >= 0.0:
		var da := now - _last_arrival
		var dt := t - _last_t
		if da > 0.002 and da < 1.0:            # пачка в одном кадре или пауза вкладки — не мерим
			var dev := absf(da - _gap)
			_gap += (da - _gap) * 0.05
			_dev += (dev - _dev) * 0.05
			if dt > 0.0:
				rate = clampf(rate + (clampf(dt / da, 0.5, 1.5) - rate) * 0.02, 0.8, 1.2)
			delay = clampf(_gap + 3.0 * _dev, DELAY_MIN, DELAY_MAX)
	_last_arrival = now
	_last_t = t


func view(dt: float):
	if snaps.is_empty():
		return null
	var newest: float = snaps[-1]["t"]
	var target := newest - delay
	if clock < 0.0 or absf(clock - target) > 0.5:
		clock = target
	else:
		clock += dt * rate                   # часы идут темпом партии (сервер бывает чуть медленнее наших)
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
