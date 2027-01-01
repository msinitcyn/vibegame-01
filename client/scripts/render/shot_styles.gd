# Снаряды стилей атаки (openspec hero-attack-styles, п. 6): копьё Воды, камень Земли, серп Воздуха, сгусток
# Тьмы и их попадания. Параметры вида — assets/effects/shot_styles.json.
extends RefCounted

const Fx = preload("res://scripts/render/fx.gd")

var fx
var P: Dictionary = {}


func _init(f) -> void:
	fx = f


func _p() -> Dictionary:
	if P.is_empty():
		P = fx.params("shot_styles")
	return P


func _c(key: String, a: float = 1.0) -> Color:
	return Color(Fx.rgb(_p().get(key)), a)


# Снаряд bl (снимок bullets[] с "style"): ang — куда летит.
func shot(ci: CanvasItem, bl: Dictionary, ang: float, time: float) -> void:
	var c := Vector2(bl["x"], bl["y"])
	var d := Vector2(cos(ang), sin(ang))
	var n := Vector2(-d.y, d.x)
	var seed := int(bl.get("id") if bl.get("id") != null else 0)
	match str(bl["style"]):
		"spear":
			_spear(ci, c, d, n, time, seed)
		"bounce":
			_rock(ci, c, d, n, time, seed, bl.get("hop"))
		"push":
			_sickle(ci, c, d, n, time, seed)
		"toxin":
			_toxin(ci, c, d, n, time, seed)


# Ледяное копьё: длинная тонкая сосулька, блик, иней в следе.
func _spear(ci: CanvasItem, c: Vector2, d: Vector2, n: Vector2, time: float, seed: int) -> void:
	var L := float(_p()["spear_len"])
	var W := float(_p()["spear_w"])
	for i in int(_p()["spear_trail"]):
		var q := c - d * (L * 0.6 + i * 6.0) + n * sin(i * 2.1 + seed + time * 10.0) * 3.0
		ci.draw_circle(q, 1.5, _c("spear_frost", 0.8 - i * 0.12))
	var tip := c + d * L * 0.5
	var tail := c - d * L * 0.5
	var edge := PackedVector2Array([tip + d * 2, c + n * (W + 1), tail - d, c - n * (W + 1)])
	ci.draw_colored_polygon(edge, _c("spear_edge"))
	ci.draw_colored_polygon(PackedVector2Array([tip, c + n * W, tail, c - n * W]), _c("spear_body"))
	ci.draw_line(c - d * L * 0.3 + n, tip - d * 3, _c("spear_core"), 1.5)


# Прыгающий камень: крутится, пыльный след; hop — откуда прыгнул (дуга прыжка — пунктир).
func _rock(ci: CanvasItem, c: Vector2, d: Vector2, n: Vector2, time: float, seed: int, hop) -> void:
	var r := float(_p()["rock_r"])
	if hop is Array:
		var a := Vector2(hop[0], hop[1])
		var mid := (a + c) / 2.0 - Vector2(0, float(_p()["hop_arc"]))
		var pts := PackedVector2Array()
		for k in 9:
			var t := k / 8.0
			pts.append(a.lerp(mid, t).lerp(mid.lerp(c, t), t))
		for k in range(0, 8, 2):
			ci.draw_line(pts[k], pts[k + 1], _c("rock_dust", 0.6), 2.0)
	for i in int(_p()["rock_trail"]):
		var q := c - d * (r + 5.0 * (i + 1)) + n * sin(i * 1.9 + seed) * 3.0
		ci.draw_circle(q, r * (0.6 - i * 0.1), _c("rock_dust", 0.5 - i * 0.09))
	var spin := time * float(_p()["rock_spin"]) + seed
	var poly := PackedVector2Array()
	for k in 6:
		var an := spin + TAU * k / 6.0
		poly.append(c + Vector2(cos(an), sin(an)) * r * (0.8 + 0.25 * ((k * 7 + seed) % 3) / 2.0))
	ci.draw_colored_polygon(poly, _c("rock_edge"))
	ci.draw_circle(c, r * 0.75, _c("rock_body"))
	ci.draw_circle(c + Vector2(cos(spin), sin(spin)) * r * 0.3, r * 0.3, _c("rock_light"))


# Серп ветра: полупрозрачный полумесяц с завитками.
func _sickle(ci: CanvasItem, c: Vector2, d: Vector2, n: Vector2, time: float, seed: int) -> void:
	var r := float(_p()["sickle_r"])
	var w := float(_p()["sickle_w"])
	var col := _c("sickle_color", float(_p()["sickle_alpha"]))
	var base := d.angle()
	ci.draw_arc(c - d * r * 0.5, r, base - 1.3, base + 1.3, 14, col, w)
	ci.draw_arc(c - d * r * 0.5, r * 0.7, base - 1.0, base + 1.0, 10, Color(col, col.a * 0.5), w * 0.5)
	for k in int(_p()["sickle_curls"]):
		var q := c - d * (r + 8.0 * (k + 1)) + n * sin(time * 12.0 + k * 2.0 + seed) * 5.0
		ci.draw_arc(q, 3.0 + k, time * 8.0 + k, time * 8.0 + k + 4.0, 8, Color(col, col.a * (0.6 - k * 0.15)), 1.5)


# Ядовитый сгусток: капля тёмно-фиолетовой слизи, капли в следе.
func _toxin(ci: CanvasItem, c: Vector2, d: Vector2, n: Vector2, time: float, seed: int) -> void:
	var r := float(_p()["toxin_r"])
	for i in int(_p()["toxin_drops"]):
		var q := c - d * (r + 6.0 * (i + 1)) + n * sin(i * 2.7 + seed) * 2.5
		ci.draw_circle(q, r * (0.45 - i * 0.08), _c("toxin_body", 0.8 - i * 0.15))
	var drop := PackedVector2Array([c + d * r * 1.5, c + n * r, c - d * r, c - n * r])
	ci.draw_colored_polygon(drop, _c("toxin_body"))
	ci.draw_circle(c, r, _c("toxin_body"))
	ci.draw_circle(c + d * r * 0.3 - n * r * 0.3, r * 0.35, _c("toxin_light"))


# Попадание стиля (снимок hits[] с "style"): копьё о стену — осколки; камень — трещина-вспышка и крошка;
# серп — вихрь; сгусток — зелёные пузыри. True — нарисовано (обычную вспышку не рисовать).
func hit(ci: CanvasItem, h: Dictionary) -> bool:
	var age := float(h.get("age", 0.0))
	var life := float(_p()["hit_time"])
	if age > life:
		return true
	var k := age / life
	var c := Vector2(h["x"], h["y"])
	var seed := int(h.get("id") if h.get("id") != null else 0)
	match str(h["style"]):
		"spear":
			var count := int(_p()["spear_shards"]) if str(h.get("on")) == "wall" else 3
			for i in count:
				var an := TAU * i / count + seed
				var q := c + Vector2(cos(an), sin(an)) * (6.0 + 22.0 * k)
				ci.draw_line(q, q + Vector2(cos(an), sin(an)) * 5.0, _c("spear_body", 1.0 - k), 2.0)
		"bounce":
			for i in 5:
				var an := TAU * i / 5.0 + seed * 0.7
				ci.draw_line(c, c + Vector2(cos(an), sin(an)) * (8.0 + 10.0 * k), _c("crack_color", 1.0 - k), 2.0)
				ci.draw_circle(c + Vector2(cos(an + 0.5), sin(an + 0.5)) * 18.0 * k, 2.0, _c("rock_dust", 1.0 - k))
		"push":
			var vr := float(_p()["vortex_r"])
			for i in 3:
				ci.draw_arc(c, vr * (0.4 + 0.3 * i) * (0.6 + k), age * 14.0 + i * 2.0, age * 14.0 + i * 2.0 + 3.5, 12,
							_c("sickle_color", (1.0 - k) * 0.8), 2.0)
		"toxin":
			for i in int(_p()["bubbles"]):
				var an := TAU * i / float(_p()["bubbles"]) + seed
				var q := c + Vector2(cos(an) * 10.0, -8.0 - 20.0 * k + sin(an) * 4.0)
				ci.draw_arc(q, 2.0 + 2.0 * k, 0, TAU, 8, _c("bubble_color", 1.0 - k), 1.5)
		_:
			return false
	return true
