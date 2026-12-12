# Ауры эффектов на маге — перенос duel/fx/arts.py (draw_auras) и aura_nullified из duel/fx/light.py.
# Каждая аура рисуется, пока эффект в снимке; цвет и числа — из effects/<имя>.json пакета.
# Различаются формой и движением, а не только цветом: дальтоникам тоже видно.
extends RefCounted

const Fx = preload("res://scripts/render/fx.gd")
const WHITE := Color8(250, 250, 240)

var fx


func _init(f) -> void:
	fx = f


# Все ауры мага u (снимок): effects = {имя: сколько осталось}. glow — слой сложения для нимбов.
func draw(ci, glow, u: Dictionary, time: float) -> void:
	var effects: Dictionary = u.get("effects", {}) if u.get("effects") is Dictionary else {}
	var pos := Vector2(u["x"], u["y"])
	var r: float = u["r"]
	for name in effects:
		var method := "_aura_" + str(name)
		if has_method(method):
			var left := float(effects[name])
			call(method, ci, glow, pos, r, fx.since_start(str(name), left), left, time)
	if u.get("evil_eye") == true:                     # «Дурной глаз»: следующее заклинание — против него
		_eye(ci, Vector2(pos.x, _above(pos, r, 18.0 if _has_aura(effects) else 0.0)), 1.0, time)


func _has_aura(effects: Dictionary) -> bool:
	for name in effects:
		if has_method("_aura_" + str(name)):
			return true
	return false


# ------------------------------------------------------------------ помощники

func _appear(since: float, t := 0.25) -> float:
	return clampf(since / t, 0.0, 1.0)


func _fade(left: float, t := 0.4) -> float:
	return clampf(left / t, 0.0, 1.0)


func _col(name: String, key: String, default: Color) -> Color:
	return fx.rgb(fx.params(name).get(key), default)


func _above(pos: Vector2, r: float, lift := 0.0) -> float:
	return fx.hp_bar_top(pos.y, r) - 10.0 - lift


static func _poly(ci: CanvasItem, pts, col: Color) -> void:
	var arr: PackedVector2Array = pts if pts is PackedVector2Array else PackedVector2Array(pts)
	if Geometry2D.triangulate_polygon(arr).size() > 0:
		ci.draw_colored_polygon(arr, col)


static func _outline(ci: CanvasItem, pts, col: Color, width := 1.0) -> void:
	var arr: PackedVector2Array = pts if pts is PackedVector2Array else PackedVector2Array(pts)
	if arr.size() > 1:
		ci.draw_polyline(arr + PackedVector2Array([arr[0]]), col, width)


static func _ellipse_fill(ci: CanvasItem, c: Vector2, rx: float, ry: float, col: Color) -> void:
	var pts := PackedVector2Array()
	for i in 24:
		pts.append(c + Vector2(cos(TAU * i / 24.0) * rx, sin(TAU * i / 24.0) * ry))
	_poly(ci, pts, col)


static func _ellipse_ring(ci: CanvasItem, c: Vector2, rx: float, ry: float, col: Color, width := 2.0) -> void:
	var pts := PackedVector2Array()
	for i in 25:
		pts.append(c + Vector2(cos(TAU * i / 24.0) * rx, sin(TAU * i / 24.0) * ry))
	ci.draw_polyline(pts, col, width)


static func _ellipse_arc(ci: CanvasItem, c: Vector2, rx: float, ry: float, a0: float, a1: float,
		col: Color, width := 2.0) -> void:
	var pts := PackedVector2Array()
	var n := 14
	for i in n + 1:
		var a := a0 + (a1 - a0) * i / n
		pts.append(c + Vector2(cos(a) * rx, sin(a) * ry))
	ci.draw_polyline(pts, col, width)


static func _plus(ci: CanvasItem, x: float, y: float, s: float, col: Color) -> void:
	ci.draw_rect(Rect2(x - s, y - s / 3.0, 2 * s, 2 * (s / 3.0) + 1), col)
	ci.draw_rect(Rect2(x - s / 3.0, y - s, 2 * (s / 3.0) + 1, 2 * s), col)


static func _zigzag(ci: CanvasItem, a: Vector2, b: Vector2, col: Color, seed: float,
		n := 5, amp := 6.0, width := 2.0) -> void:
	var d := a.distance_to(b)
	if d < 0.001:
		return
	var dx := b.x - a.x
	var dy := b.y - a.y
	var nx := -dy / d
	var ny := dx / d
	var pts := PackedVector2Array([a])
	for i in range(1, n):
		var off := sin(seed * 12.9898 + i * 78.233) * amp
		pts.append(Vector2(a.x + dx * i / n + nx * off, a.y + dy * i / n + ny * off))
	pts.append(b)
	ci.draw_polyline(pts, col, width)


func _eye(ci: CanvasItem, c: Vector2, k: float, time: float) -> void:
	var w := 9.0 * k + 1
	var h := 5.0 * k + 1
	_ellipse_fill(ci, c, w + 1, h + 1, Fx.INK)
	_ellipse_fill(ci, c, w, h, Color8(240, 240, 220))
	var look := sin(time * 1.7) * 3
	ci.draw_circle(c + Vector2(look, 0), maxf(1, h - 1), Color8(150, 40, 160))
	ci.draw_circle(c + Vector2(look, 0), maxf(1, h / 2.0), Fx.INK)


# ------------------------------------------------------------------ ауры (fx/arts.py)

func _aura_evasion(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("evasion", "color", Color8(120, 200, 255))
	for side in [-1, 1]:                              # дрожащий двойник-контур
		var dx: float = side * (4 + 3 * sin(time * 9 + side))
		ci.draw_arc(pos + Vector2(dx, 0), r * 0.95, 0, TAU, 32, Fx.with_a(col, 90 * k), 2)
	for i in 3:                                       # капли кружат
		var a := time * 2.6 + i * TAU / 3.0
		var x := pos.x + cos(a) * r * 1.35
		var y := pos.y + sin(a) * r * 1.35 * 0.55
		_poly(ci, [Vector2(x, y - 6), Vector2(x - 4, y + 2), Vector2(x + 4, y + 2)], Fx.with_a(col, 230 * k))
		ci.draw_circle(Vector2(x, y + 2), 4, Fx.with_a(col, 230 * k))


func _aura_bloodrage(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("bloodrage", "color", Color8(220, 40, 50))
	var beat := 0.5 + 0.5 * absf(sin(time * 6))
	ci.draw_arc(pos, r * (1.05 + 0.12 * beat), 0, TAU, 32, Fx.with_a(col, 200 * k * beat), 3)
	for i in 5:
		var ph := fmod(time * 0.9 + i / 5.0, 1.0)
		var x := pos.x + cos(i * 2.4) * r * 0.9
		var y := pos.y + r * 0.6 - ph * r * 2.0
		ci.draw_circle(Vector2(x, y), 3, Fx.with_a(col, 220 * k * (1 - ph)))


func _aura_firewings(_ci, _glow, _pos: Vector2, _r: float, _since: float, _left: float, _time: float) -> void:
	pass                                          # полёт рисует fx.wings_flight по направлению


func _aura_explosive(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var x := pos.x
	var y := _above(pos, r)
	ci.draw_circle(Vector2(x, y), 7, Fx.INK)
	ci.draw_circle(Vector2(x, y), 6, Color8(70, 70, 80))
	ci.draw_circle(Vector2(x - 2, y - 2), 2, Color8(150, 150, 160))
	ci.draw_line(Vector2(x + 4, y - 4), Vector2(x + 8, y - 9), Color8(200, 170, 110), 2)
	var spark := Color8(255, 230, 90) if int(time * 16) % 2 else Color8(255, 140, 40)
	if k > 0.2:
		fx.star(ci, Vector2(x + 9, y - 10), 6, 5 + 2 * sin(time * 20), 1, spark, time * 5, 1)


func _aura_scorch(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("scorch", "color", Color8(255, 210, 70))
	var c := Vector2(pos.x, _above(pos, r))
	fx.star(ci, c, 8, 10 * k + 1, 5, col, time * 2, 2)
	ci.draw_circle(c, 6, Fx.INK)
	ci.draw_circle(c, 5, col)


func _aura_heal_mobs(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("heal_mobs", "color", Color8(120, 230, 140))
	for i in 4:
		var ph := fmod(time * 0.7 + i / 4.0, 1.0)
		var x := pos.x + cos(i * 1.7 + 0.5) * r * 1.3
		var y := pos.y + r * 0.5 - ph * r * 1.8
		_plus(ci, x, y, 4, Fx.with_a(col, 230 * k * (1 - ph)))


func _aura_redemption(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("redemption", "color", Color8(255, 220, 110))
	fx.halo(glow, pos, r * 0.7, col, 0.25 * k, 3)
	var c := Vector2(pos.x, _above(pos, r, -2) + sin(time * 3) * 2)   # нимб
	_ellipse_ring(ci, c, r * 0.65 + 2, r * 0.225 + 2, Fx.INK, 2)
	_ellipse_ring(ci, c, r * 0.65, r * 0.225, col, 3)


func _aura_oath(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("oath", "color", Color8(240, 220, 150))
	var rad := r * (1.25 + 0.05 * sin(time * 4))
	var pts := PackedVector2Array()
	for i in 6:
		var a := time + i * TAU / 6.0
		pts.append(pos + Vector2(cos(a) * rad, sin(a) * rad))
	_outline(ci, pts, Fx.with_a(col, 200 * k), 2)
	for p in pts:
		ci.draw_circle(p, 3, Fx.with_a(col, 240 * k))


func _aura_wrath(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("wrath", "color", Color8(255, 120, 40))
	var tip := _col("wrath", "tip", Color8(255, 220, 90))
	var pts := PackedVector2Array()
	for i in 9:                                       # корона зубцов позади мага
		var a := PI + i * PI / 8.0
		var ln := r * (1.25 + (0.45 if i % 2 else 0.0) * (0.7 + 0.3 * sin(time * 11 + i)))
		pts.append(pos + Vector2(cos(a) * ln, sin(a) * ln))
	ci.draw_polyline(pts, Fx.with_a(col, 220 * k), 3)
	ci.draw_polyline(pts, Fx.with_a(tip, 160 * k), 1)


func _aura_blessed(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("blessed", "color", Color8(255, 245, 180))
	for i in 3:
		var a := time * 2.2 + i * TAU / 3.0
		var c := Vector2(pos.x + cos(a) * r * 1.3, pos.y + sin(a) * r * 0.8)
		var tw := 0.6 + 0.4 * sin(time * 9 + i * 2)
		fx.star(ci, c, 4, 7 * k * tw + 1, 0, col, 0, 2)


func _aura_guard(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("guard", "color", Color8(210, 200, 150))
	var rads := [r * 1.2, r * 0.9]
	for j in 2:
		var rad: float = rads[j]
		var t := time * (0.8 if j == 0 else -1.1)
		var pts := PackedVector2Array()
		for i in 4:
			var a := t + i * TAU / 4.0
			pts.append(pos + Vector2(cos(a) * rad, 0.5 * r + sin(a) * rad * 0.45))
		_outline(ci, pts, Fx.with_a(col, (200.0 if j == 0 else 130.0) * k), 2)


func _aura_homing(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("homing", "color", Color8(150, 230, 255))
	var a := time * 2.5
	var c := Vector2(pos.x + cos(a) * r * 1.4, pos.y + sin(a) * r * 0.9)
	var s := 6.0 + 2 * k
	ci.draw_arc(c, s + 1, 0, TAU, 24, Fx.INK, 3)
	ci.draw_arc(c, s, 0, TAU, 24, col, 1)
	for d in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
		ci.draw_line(c + d * (s - 3), c + d * (s + 4), col, 2)


func _aura_static(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("static", "color", Color8(190, 220, 255))
	var tick := int(time * 12)
	for i in 3:
		var a := fmod(tick * 2.3 + i * 2.1, TAU)
		var b := a + 0.9
		var p1 := pos + Vector2(cos(a) * r * 1.15, sin(a) * r * 1.15)
		var p2 := pos + Vector2(cos(b) * r * 1.15, sin(b) * r * 1.15)
		if k > 0.1:
			_zigzag(ci, p1, p2, col, tick + i, 4, 5, 2)


func _aura_vortex(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("vortex", "color", Color8(200, 235, 230))
	var orbit := float(fx.cfg("VORTEX_R", 130))       # рукава доходят до орбиты пуль
	for arm in 3:
		var pts := PackedVector2Array()
		for j in 10:
			var t := j / 9.0
			var a := time * 4 + arm * TAU / 3.0 + t * 2.2
			var rad := r * 0.9 + (orbit - r * 0.9) * t
			pts.append(pos + Vector2(cos(a) * rad, sin(a) * rad))
		ci.draw_polyline(pts, Fx.with_a(col, 170 * k), 2)


func _aura_updraft(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("updraft", "color", Color8(220, 240, 255))
	for i in 6:
		var ph := fmod(time * 1.6 + i / 6.0, 1.0)
		var x := pos.x + (i - 2.5) * r * 0.42
		var y := pos.y + r * 1.1 - ph * r * 2.4
		ci.draw_line(Vector2(x, y), Vector2(x, y - 10), Fx.with_a(col, 200 * k * sin(ph * PI)), 2)


func _aura_fog(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("fog", "color", Color8(200, 205, 215))
	for i in 7:
		var a := time * 0.6 + i * TAU / 7.0
		var rad := r * (1.0 + 0.2 * sin(time * 1.3 + i))
		ci.draw_circle(pos + Vector2(cos(a) * rad, sin(a) * rad * 0.7), r * 0.55, Fx.with_a(col, 70 * k))


func _aura_haze(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("haze", "color", Color8(210, 190, 230))
	for j in 3:
		var y0 := pos.y - r * 0.8 + j * r * 0.6
		var pts := PackedVector2Array()
		for i in 13:
			pts.append(Vector2(pos.x - r * 1.2 + i * r * 0.2, y0 + sin(time * 5 + i * 0.9 + j) * 3))
		ci.draw_polyline(pts, Fx.with_a(col, 150 * k), 2)


func _aura_backstab(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("backstab", "color", Color8(200, 190, 230))
	var c := Vector2(pos.x + r * 0.9, pos.y - r * 0.9 + sin(time * 3) * 2 - 4 * (1 - k))
	_poly(ci, [c + Vector2(0, -11), c + Vector2(3, 1), c + Vector2(-3, 1)], Fx.INK)
	_outline(ci, [c + Vector2(0, -11), c + Vector2(3, 1), c + Vector2(-3, 1)], col, 1)
	ci.draw_line(c + Vector2(-4, 2), c + Vector2(4, 2), Color8(120, 90, 60), 2)
	ci.draw_line(c + Vector2(0, 2), c + Vector2(0, 6), Color8(90, 60, 40), 2)
	if int(time * 3) % 3 == 0:
		ci.draw_line(c + Vector2(0, -9), c + Vector2(1, -3), WHITE, 1)


func _aura_damage_steal(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("damage_steal", "color", Color8(170, 120, 230))
	for i in 3:
		for j in 5:                                   # души-огоньки с хвостами
			var a := time * 2 + i * TAU / 3.0 - j * 0.15
			var c := pos + Vector2(cos(a) * r * 1.3, sin(a) * r * 0.9)
			ci.draw_circle(c, maxf(1, 4 - j / 2), Fx.with_a(col, 220 * k * (1 - j / 5.0)))


func _aura_harvest(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since, 0.1) * _fade(left, 0.2)
	var col := _col("harvest", "color", Color8(190, 230, 200))
	var a0 := since * 9
	ci.draw_arc(pos, r * 1.5, a0 - 2.2, a0, 24, Fx.with_a(col, 230 * k), 4)


func _aura_thorns(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("thorns", "color", Color8(170, 230, 220))
	for i in 10:
		var a := i * TAU / 10.0 + 0.1 * sin(time * 2)
		var ln := r * (1.45 + 0.5 * k)
		var b1 := pos + Vector2(cos(a - 0.14) * r * 1.1, sin(a - 0.14) * r * 1.1)
		var b2 := pos + Vector2(cos(a + 0.14) * r * 1.1, sin(a + 0.14) * r * 1.1)
		var tip := pos + Vector2(cos(a) * ln, sin(a) * ln)
		_poly(ci, [b1, tip, b2], col)
		_outline(ci, [b1, tip, b2], Fx.INK, 1)


func _aura_shards(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("shards", "color", Color8(160, 210, 255))
	for i in 4:
		var a := time * 1.8 + i * TAU / 4.0
		var c := Vector2(pos.x + cos(a) * r * 1.45, pos.y + sin(a) * r * 0.85)
		var s := 3 + 3 * k
		var pts := [c + Vector2(0, -s * 1.6), c + Vector2(s, 0), c + Vector2(0, s * 1.6), c + Vector2(-s, 0)]
		_poly(ci, pts, col)
		_outline(ci, pts, Fx.INK, 1)


func _aura_regen(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("regen", "color", Color8(130, 220, 255))
	for i in 5:
		var ph := fmod(time * 0.8 + i / 5.0, 1.0)
		var x := pos.x + sin(i * 2.1 + ph * 6) * r * 0.9
		var y := pos.y + r * 0.6 - ph * r * 2.0
		if k * (1 - ph) > 0.15:
			ci.draw_arc(Vector2(x, y), 3, 0, TAU, 12, col, 1)


func _aura_pelts(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("pelts", "color", Color8(170, 120, 70))
	for i in 7:                                       # меховой воротник на плечах
		var a := PI + 0.35 + i * (PI - 0.7) / 6.0
		var b := pos + Vector2(cos(a) * r * 0.85, sin(a) * r * 0.35 - r * 0.1)
		var ln := 8 + 2 * sin(time * 4 + i)
		var e := b + Vector2(cos(a) * ln * k, sin(a) * ln * k - 2)
		ci.draw_line(b, e, Fx.INK, 6)
		ci.draw_line(b, e, col, 4)


func _aura_alpha(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("alpha", "color", Color8(240, 200, 120))
	var c := Vector2(pos.x, _above(pos, r))
	for i in [-1, 0, 1]:                              # три когтистые полосы
		ci.draw_line(Vector2(c.x + i * 5 - 3, c.y - 6), Vector2(c.x + i * 5 + 3, c.y + 6), Fx.INK, 4)
		ci.draw_line(Vector2(c.x + i * 5 - 3, c.y - 6), Vector2(c.x + i * 5 + 3, c.y + 6), col, 2)
	var ph := fmod(time * 0.8, 1.0)
	ci.draw_arc(pos, r * (1.0 + 1.2 * ph), 0, TAU, 32, Fx.with_a(col, 140 * k * (1 - ph)), 2)


func _aura_dive(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since, 0.15) * _fade(left, 0.3)
	var col := _col("dive", "color", Color8(90, 170, 230))
	_ellipse_fill(ci, Vector2(pos.x, pos.y + r * 0.65), r * 1.3, r * 0.45, Fx.with_a(col, 120 * k))
	for i in 3:
		var ph := fmod(time * 1.2 + i / 3.0, 1.0)
		_ellipse_ring(ci, Vector2(pos.x, pos.y + r * 0.65), r * (0.8 + ph), r * (0.8 + ph) * 0.35,
			Fx.with_a(WHITE, 170 * k * (1 - ph)), 2)


func _aura_slow(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("slow", "color", Color8(80, 150, 230))
	_ellipse_fill(ci, Vector2(pos.x, pos.y + r * 0.9), r * 1.2, r * 0.4, Fx.with_a(col, 110 * k))
	for i in 3:
		var ph := fmod(time * 1.4 + i / 3.0, 1.0)
		var x := pos.x + (i - 1) * r * 0.6
		var y := pos.y - r * 0.3 + ph * r * 1.1
		ci.draw_circle(Vector2(x, y), 3, Fx.with_a(col, 230 * k))


func _aura_sealed(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("sealed", "color", Color8(230, 200, 120))
	var c := Vector2(pos.x, _above(pos, r) + 3 * (1 - k))
	ci.draw_rect(Rect2(c.x - 7, c.y - 3, 14, 11), Fx.INK)
	ci.draw_rect(Rect2(c.x - 6, c.y - 2, 12, 9), col)
	ci.draw_arc(c + Vector2(0, -4), 5, PI, TAU, 16, col, 2)     # дужка замка
	ci.draw_circle(c + Vector2(0, 2), 2, Fx.INK)


func _aura_judgement(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("judgement", "color", Color8(240, 210, 100))
	var c := Vector2(pos.x, _above(pos, r, 4))
	var tilt := sin(time * 2.5) * 0.3 * k
	var d := Vector2(cos(tilt) * 10, sin(tilt) * 10)
	ci.draw_line(c, c + Vector2(0, 12), col, 2)
	ci.draw_line(c - d, c + d, col, 2)
	for e in [c - d, c + d]:                          # чаши весов
		ci.draw_line(e, e + Vector2(0, 5), col, 1)
		ci.draw_arc(e + Vector2(0, 5), 4, 0, PI, 12, col, 2)


func _aura_airpit(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since, 0.1) * _fade(left, 0.25)
	var col := _col("airpit", "color", Color8(200, 225, 240))
	var c := Vector2(pos.x, pos.y + r * 0.7)
	for i in 3:                                       # воронка под ногами
		var rad := r * (1.3 - i * 0.35)
		var a := time * (6 + i * 2)
		_ellipse_arc(ci, c, rad, rad * 0.4, -a - 3.6, -a, Fx.with_a(col, 220 * k), 2)


func _aura_anchor(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("anchor", "color", Color8(170, 180, 195))
	var c := Vector2(pos.x + r * 0.9, pos.y + r * 0.9)
	ci.draw_line(c + Vector2(0, -8), c + Vector2(0, 6), col, 2)
	ci.draw_line(c + Vector2(-5, -4), c + Vector2(5, -4), col, 2)
	_ellipse_arc(ci, c + Vector2(0, 3), 7, 5, 0, PI, col, 2)
	ci.draw_arc(c + Vector2(0, -10), 2, 0, TAU, 8, col, 1)
	for i in 4:                                       # цепь к магу
		var t := (i + 0.5) / 4.0
		var e := c + Vector2(0, -10)
		var q := e + (pos - e) * t
		if k > 0.2:
			_ellipse_ring(ci, q, 3, 2, col, 1)


func _aura_bone_cage(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since, 0.2) * _fade(left, 0.3)
	var col := _col("bone_cage", "color", Color8(235, 230, 210))
	var top := pos.y - r * 1.2
	var bottom := pos.y + r * 0.9
	var h := (bottom - top) * k
	for i in 5:                                       # прутья-кости
		var x := pos.x + (i - 2) * r * 0.55
		ci.draw_line(Vector2(x, bottom), Vector2(x, bottom - h), Fx.INK, 5)
		ci.draw_line(Vector2(x, bottom), Vector2(x, bottom - h), col, 3)
		ci.draw_circle(Vector2(x, bottom - h), 3, col)
	if k >= 1:
		ci.draw_line(Vector2(pos.x - r * 1.2, top), Vector2(pos.x + r * 1.2, top), col, 3)


func _aura_hexed(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("hexed", "color", Color8(170, 230, 120))
	var c := Vector2(pos.x, _above(pos, r, 2))
	var rad := 8 * k + 1
	var pts := PackedVector2Array()
	for i in 5:
		var a := time + i * 2 * TAU / 5.0 - PI / 2.0
		pts.append(c + Vector2(cos(a) * rad, sin(a) * rad))
	_outline(ci, pts, col, 2)
	ci.draw_arc(c, rad + 2, 0, TAU, 20, col, 1)


func _aura_vampire(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	for i in 4:                                       # алые капли
		var a := time * 2.5 + i * TAU / 4.0
		var c := Vector2(pos.x + cos(a) * (r + 8), pos.y + sin(a) * (r + 8) * 0.6)
		ci.draw_circle(c, int(4 * k) + 1, Fx.INK)
		ci.draw_circle(c, int(3 * k) + 1, Color8(190, 20, 40))


func _aura_drained(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var c := Vector2(pos.x, _above(pos, r, 2))
	var rad := int(5 * k) + 1
	ci.draw_circle(c, rad + 2, Fx.INK)
	ci.draw_arc(c, rad + 1, 0, TAU, 16, Color8(90, 150, 255), 2)
	ci.draw_line(c + Vector2(0, -rad - 6), c + Vector2(-rad, -1), Color8(90, 150, 255), 2)
	ci.draw_line(c + Vector2(0, -rad - 6), c + Vector2(rad, -1), Color8(90, 150, 255), 2)


func _aura_mark(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("mark", "color", Color8(255, 90, 90))
	var s := r * (1.1 + 0.15 * sin(time * 5)) * (2 - k)
	for sx in [-1, 1]:                                # уголки прицельной метки
		for sy in [-1, 1]:
			var c := pos + Vector2(sx * s, sy * s)
			ci.draw_line(c, c - Vector2(sx * 7, 0), col, 2)
			ci.draw_line(c, c - Vector2(0, sy * 7), col, 2)


func _aura_pressure(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := _appear(since) * _fade(left)
	var col := _col("pressure", "color", Color8(90, 160, 220))
	var squeeze := 0.5 + 0.5 * sin(time * 4)
	for i in 4:                                       # стрелки давят со всех сторон
		var a := i * TAU / 4.0 + PI / 4.0
		var d := r * (1.9 - 0.4 * squeeze)
		var tip := pos + Vector2(cos(a) * d, sin(a) * d)
		var head := pos + Vector2(cos(a) * (d - 9 * k), sin(a) * (d - 9 * k))
		var n := Vector2(-sin(a) * 5, cos(a) * 5)
		var pts := [head, tip + n, tip - n]
		_poly(ci, pts, col)
		_outline(ci, pts, Fx.INK, 1)


func _aura_nullified(ci, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var k := minf(1.0, since / 0.25) * minf(1.0, left / 0.3)
	if k <= 0.02:
		return
	var col := Color8(255, 130, 170)
	var c := Vector2(pos.x, pos.y - r * 2.2 - 20)      # над полоской жизней
	var s := 9.0 + 1.5 * sin(time * 6)
	var a := 235 * k
	ci.draw_circle(c, s + 3, Color(20.0 / 255, 10.0 / 255, 20.0 / 255, a / 255.0))
	ci.draw_arc(c, s + 1, 0, TAU, 24, Fx.with_a(col, a), 3)
	var d := (s - 1) * 0.72
	ci.draw_line(c + Vector2(-d, d), c + Vector2(d, -d), Fx.with_a(col, a), 3)
	fx.halo(glow, pos, r * 1.25, col, 0.18 * k, 2)
