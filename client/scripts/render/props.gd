# Предметы поля: стена-зеркало, луч, области (святая земля, котёл, огненная полоса), воронки притяжения, пни —
# перенос duel/render.py (draw_wall, draw_stump), duel/fx/spells.py (draw_mirror, draw_beam), duel/fx/arts.py.
extends RefCounted

const Fx = preload("res://scripts/render/fx.gd")

var fx
var assets


func _init(f, a) -> void:
	fx = f
	assets = a


static func _poly(ci: CanvasItem, pts, col: Color) -> void:
	Fx._poly(ci, pts, col)


# Стена-зеркало: тыл (к хозяину) — обсидиан с рунами, лицо — серебряное зеркало с бликами; растёт, трескается.
func wall(ci: CanvasItem, w: Dictionary, color: Color, time: float) -> void:
	var P: Dictionary = fx.params("mirror")
	var life := float(w["life"])
	var total := float(w.get("total", fx.cfg("WALL_TIME")))          # срок и длина — по рангу (из снимка)
	var width := float(fx.cfg("WALL_W"))
	var half_h := float(w.get("h", 0)) / 2.0
	if half_h <= 0:
		half_h = float(fx.cfg("WALL_H")) / 2.0
	var since := total - life
	var grow := minf(1.0, since / maxf(0.01, float(P.get("grow_time", 0.35))))
	var crack_t := float(P.get("crack_time", 0.8))
	var fall_t := float(P.get("fall_time", 0.35))
	var back_c: Color = fx.rgb(P.get("back_color"), Color8(42, 34, 56))
	var glass: Color = fx.rgb(P.get("glass_color"), Color8(200, 210, 230))
	var light: Color = fx.rgb(P.get("glass_light"), Color8(244, 248, 255))
	var dark: Color = fx.rgb(P.get("glass_dark"), Color8(126, 136, 160))
	var hh := half_h * grow
	var top := -hh
	var h := 2 * hh
	var half := width / 2.0
	var back_x := -half                              # back_dir = -1: тыл слева, лицо справа
	var face_x := 0.0
	if life < fall_t:                                 # осыпается: осколки падают
		var q := 1 - life / fall_t
		for i in 12:
			var fx_ := face_x + (i % 3) * half * 0.6 + q * 10 * ((i % 2) * 2 - 1)
			var fy := top + (i / 12.0) * (2 * half_h) + 80 * q * q
			var s := 5.0
			var pts := [Vector2(fx_, fy), Vector2(fx_ + s, fy + s * 0.6), Vector2(fx_ + s * 0.3, fy + s * 1.4)]
			_poly(ci, pts, light if i % 2 else glass)
			ci.draw_polyline(PackedVector2Array(pts + [pts[0]]), Fx.INK, 1)
		return
	ci.draw_set_transform(Vector2(w["cx"], w["cy"]), float(w.get("angle", 0)), Vector2.ONE)
	ci.draw_rect(Rect2(minf(back_x, face_x) - 1, top - 2, width + 2, h + 4), Fx.INK)
	ci.draw_rect(Rect2(back_x, top, half, h), back_c)
	for i in int(h / 22.0):                           # руны на тыле — мерцают
		var ry := top + 10 + i * 22
		var a := 120.0 + 120.0 * (0.5 + 0.5 * sin(time * 4 + i))
		var rc := Color(color.r * a / 255, color.g * a / 255, color.b * a / 255)
		ci.draw_line(Vector2(back_x + 1, ry), Vector2(back_x + half - 2, ry + 4), rc, 1)
		ci.draw_line(Vector2(back_x + half / 2.0, ry - 3), Vector2(back_x + half / 2.0, ry + 6), rc, 1)
	ci.draw_rect(Rect2(face_x, top, half, h), glass)
	ci.draw_line(Vector2(face_x + half - 1, top), Vector2(face_x + half - 1, top + h), dark)
	ci.draw_line(Vector2(face_x, top), Vector2(face_x, top + h), light)
	for k in int(P.get("glints", 2)):                # блики бегут сверху вниз
		var gy := top + fmod(time * 90 + k * h / float(maxf(1, int(P.get("glints", 2)))), maxf(1.0, h))
		ci.draw_line(Vector2(face_x, gy), Vector2(face_x + half - 1, gy - 6), Color8(255, 255, 255), 2)
	ci.draw_rect(Rect2(face_x, top, half, h), color, false, 1)
	if grow < 1:                                      # растёт — искры на концах
		for ey in [top, top + h]:
			ci.draw_circle(Vector2(0, ey), 3, light)
	if life < crack_t:                                # трескается
		var q := 1 - life / crack_t
		var k := int(2 + 6 * q)
		var pts := PackedVector2Array()
		for i in k + 1:
			pts.append(Vector2(face_x + (i % 2) * (half - 1), top + h * i / float(k)))
		ci.draw_polyline(pts, Fx.INK, 1)
	ci.draw_set_transform(Vector2.ZERO)


# Сам луч: тёмный контур, мерцающее свечение цвета героя, белая сердцевина, искры вдоль и звезда на голове.
# Луч Света — основная атака: от края мага к концу p["ray"]; мерцает, в конце — искры.
func hero_ray(ci: CanvasItem, p: Dictionary, color: Color, time: float) -> void:
	var P: Dictionary = fx.params("hero_ray")
	var c := Vector2(p["x"], p["y"])
	var end := Vector2(p["ray"][0], p["ray"][1])
	var d := end - c
	if d.length() < 1:
		return
	var dir := d.normalized()
	var start := c + dir * (float(p["r"]) + 2)
	var w := float(P["width"]) + float(P["flicker"]) * sin(time * float(P["flicker_speed"]))
	ci.draw_line(start, end, Fx.INK, w + 4)
	ci.draw_line(start, end, Fx.rgb(P["glow_color"], color).lerp(color, 0.4), w)
	ci.draw_line(start, end, Fx.rgb(P["core_color"], Color.WHITE), maxf(1.0, w / 3.0))
	ci.draw_circle(end, float(P["end_r"]) + 1, Fx.INK)
	ci.draw_circle(end, float(P["end_r"]), Fx.rgb(P["core_color"], Color.WHITE))
	var n := int(P["sparks"])
	var spread := float(P["spark_spread"])
	for i in n:                                      # искры в точке попадания
		var a := time * 9.0 + i * TAU / n
		var k := fmod(time * 3.0 + i * 0.37, 1.0)
		ci.draw_circle(end + Vector2(cos(a), sin(a)) * spread * k, float(P["spark_r"]) * (1.0 - k) + 0.5,
			Fx.rgb(P["glow_color"], color))


func beam(ci: CanvasItem, b: Dictionary, color: Color, time: float) -> void:
	var P: Dictionary = fx.params("beam")
	var raw: Array = b.get("pts", [])
	if raw.size() < 2:
		return
	var pts := PackedVector2Array()
	for pt in raw:
		pts.append(Vector2(pt[0], pt[1]))
	var core: Color = fx.rgb(P.get("core_color"), Color8(255, 255, 235))
	var shimmer := float(P.get("beam_shimmer", 3)) * sin(time * 40)
	var grow := minf(1.0, float(b.get("age", 1)) / 0.08)
	var w := float(fx.cfg("BEAM_WIDTH")) + 2 + shimmer + 6 * (1 - grow)
	ci.draw_polyline(pts, Fx.INK, w + 4)
	ci.draw_polyline(pts, color, w)
	ci.draw_polyline(pts, core, maxf(1, w / 3.0))
	var total_len := 0.0
	for i in range(1, pts.size()):
		total_len += pts[i - 1].distance_to(pts[i])
	total_len = maxf(1.0, total_len)
	var n := int(P.get("beam_sparkles", 10))
	for i in n:                                       # искры бегут вдоль луча
		var f := fmod(i / float(n) + time * 1.7, 1.0)
		var d := f * total_len
		var at := pts[0]
		for j in range(1, pts.size()):
			var seg := pts[j - 1].distance_to(pts[j])
			if d <= seg and seg > 0:
				at = pts[j - 1] + (pts[j] - pts[j - 1]) * d / seg
				break
			d -= seg
		var off := sin(i * 2.3 + time * 20) * (w / 2.0 + 3)
		ci.draw_circle(at + Vector2(0, off), 1 + i % 2, Color8(255, 255, 255))
	var head := pts[pts.size() - 1]
	var flare := float(P.get("head_flare", 14)) * (0.8 + 0.2 * sin(time * 30))
	fx.star(ci, head, 4, flare, 0, core, time * 6, 2)
	ci.draw_circle(head, w / 2.0 + 2, core)


# Область артефакта на земле: «Святая земля» (лучи), «Котёл» (пузыри), огненная полоса (языки пламени).
func zone(ci: CanvasItem, z: Dictionary, color: Color, time: float) -> void:
	var r := float(z["r"])
	var k := minf(1.0, (float(z["total"]) - float(z["left"])) / 0.3) * minf(1.0, float(z["left"]) / 0.4)
	var kind := str(z.get("kind", "burn"))
	var fill: Color = {"holy": Color8(255, 225, 130), "slow": Color8(120, 200, 90),
		"burn": Color8(255, 120, 40)}.get(kind, Color8(255, 120, 40))
	var c := Vector2(z["x"], z["y"])
	ci.draw_circle(c, r, Fx.with_a(fill, 45 * k))
	var n := maxi(12, int(r / 6))
	for i in n:                                       # пунктирный край
		var a := time * 0.4 + i * TAU / n
		ci.draw_arc(c, r, a, a + TAU / n * 0.55, 8, Fx.with_a(fill, 200 * k), 2)
	if kind == "holy":
		fx.star(ci, c, 12, r * 0.85, r * 0.2, Fx.with_a(fill, 110 * k), time * 0.6, 2)
	elif kind == "slow":
		for i in 9:
			var ph := fmod(time * 0.9 + i / 9.0, 1.0)
			var a := i * 2.39
			var d := r * (0.25 + 0.65 * ((i * 0.37) - int(i * 0.37)))
			ci.draw_arc(c + Vector2(cos(a) * d, sin(a) * d), 2 + 4 * ph, 0, TAU, 10,
				Fx.with_a(fill, 200 * k * (1 - ph)), 1)
	else:
		for i in 10:
			var a := i * 2.39
			var d := r * (0.2 + 0.7 * ((i * 0.61) - int(i * 0.61)))
			var at := c + Vector2(cos(a) * d, sin(a) * d)
			var h := 6 + 4 * sin(time * 9 + i)
			_poly(ci, [at + Vector2(-4, 3), at + Vector2(0, -h), at + Vector2(4, 3)], Fx.with_a(fill, 200 * k))
			_poly(ci, [at + Vector2(-2, 2), at + Vector2(0, -h * 0.5), at + Vector2(2, 2)],
				Fx.with_a(Color8(255, 230, 120), 220 * k))


# Воронка притяжения (или толчка): закрученные рукава, пока зона действует.
func pull(ci: CanvasItem, z: Dictionary, color: Color, time: float) -> void:
	var radius := float(z["r"])
	var k := 1 - minf(1.0, float(z["left"]) / maxf(0.01, float(z["total"])))
	var push: bool = z.get("push") == true
	var c := Vector2(z["x"], z["y"])
	for arm in 4:
		var pts := PackedVector2Array()
		for j in 14:
			var t := j / 13.0
			var a := time * (-5 if push else 5) + arm * TAU / 4.0 + t * 3.0
			var rad := radius * (t if not push else 1 - t) * (0.4 + 0.6 * (1 - k))
			pts.append(c + Vector2(cos(a) * rad, sin(a) * rad))
		ci.draw_polyline(pts, Fx.with_a(color, 220 * (1 - k)), 3)


# Пень срубленного дерева (отрастёт).
func stump(ci: CanvasItem, s: Dictionary) -> void:
	var c := Vector2(s["x"], s["y"])
	_ellipse(ci, c + Vector2(0, 0.5), 9, 4.5, Color8(20, 16, 14))
	_ellipse(ci, c, 7, 3.5, Color8(88, 66, 46))
	_ellipse(ci, c + Vector2(0, 1), 4, 1.5, Color8(60, 44, 32))


static func _ellipse(ci: CanvasItem, c: Vector2, rx: float, ry: float, col: Color) -> void:
	var pts := PackedVector2Array()
	for i in 20:
		pts.append(c + Vector2(cos(TAU * i / 20.0) * rx, sin(TAU * i / 20.0) * ry))
	Fx._poly(ci, pts, col)
