# Подземелье приключения (openspec dungeon-look-and-hazards): объёмные стены (камень, кирпич, треснувшая,
# решётка), лава, ловушки (шипы, огненная полоса, турель), факелы. Параметры вида — assets/effects/dungeon.json.
#
# Объём — только вид: стена на полу — капсула правил; рисуется «коробка» высотой face_h вверх по экрану. Порядок
# как по y: стены режутся на куски по sort_piece; все куски рисуются до существ, а куски, за которыми (выше по
# экрану) стоит существо, — ещё раз после них (pieces_over), чтобы грань закрыла ноги стоящего за стеной.
extends RefCounted

const Fx = preload("res://scripts/render/fx.gd")

const KINDS := ["maze_wall", "maze_brick", "maze_cracked", "maze_grate"]

var fx
var P: Dictionary = {}
var _key := -1                              # стены не менялись — куски из кэша (ломают редко)
var _cached: Array = []
var changed := false                        # последний pieces() пересобрал куски (слой стен — перерисовать)


func _init(f) -> void:
	fx = f


func _p() -> Dictionary:
	if P.is_empty():
		P = fx.params("dungeon")
	return P


static func is_wall(o: Dictionary) -> bool:
	return str(o.get("kind")) in KINDS


# ------------------------------------------------------------------ стены

# Куски стен в области view (пикс поля): [{o, a, b, r, bottom, top, x0, x1, hull, top_q}] — a, b — концы куска на
# полу; bottom/top — по y следа; hull — грань, top_q — верх. Куски считаются раз, пока стены те же.
func pieces(obstacles: Array, view: Rect2) -> Array:
	var walls := []
	var key := 0
	for o in obstacles:
		if o.get("hidden") or not is_wall(o) or float(o.get("len", 0.0)) <= 0.0:
			continue
		walls.append(o)
		key = (key * 31 + int(o.get("id") if o.get("id") != null else 0) * 7
			   + int(o.get("hp") if o.get("hp") != null else -1)) % 2147483647
	changed = key != _key
	if changed:
		_key = key
		_cached = _build(walls)
	var h := float(_p().get("face_h", 34))
	var out := []
	for pc in _cached:
		if pc["x1"] >= view.position.x and pc["x0"] <= view.end.x and pc["bottom"] >= view.position.y \
				and pc["top"] - h <= view.end.y:
			out.append(pc)
	return out


func _build(walls: Array) -> Array:
	var step := float(_p().get("sort_piece", 60))
	var h := float(_p().get("face_h", 34))
	var out := []
	for o in walls:
		var p := Vector2(o["x"], o["y"])
		var d := Vector2(cos(o["angle"]), sin(o["angle"]))
		var s0 := float(o["start"])
		var ln := float(o["len"])
		var n := maxi(1, ceili(ln / step))
		var r := float(o["r"])
		for i in n:
			var a := p + d * (s0 + ln * i / n)
			var b := p + d * (s0 + ln * (i + 1) / n)
			var pc := {"o": o, "a": a, "b": b, "r": r, "bottom": maxf(a.y, b.y) + r, "top": minf(a.y, b.y) - r,
						"x0": minf(a.x, b.x) - r, "x1": maxf(a.x, b.x) + r, "first": i == 0, "last": i == n - 1}
			var dd := (b - a).normalized()
			var nn := Vector2(-dd.y, dd.x) * r
			var a2 := a - dd * r if i == 0 else a        # торцы: стена — капсула, крайние куски длиннее
			var b2 := b + dd * r if i == n - 1 else b
			var q := PackedVector2Array([a2 + nn, b2 + nn, b2 - nn, a2 - nn])
			var up := Vector2(0, -h)
			var pts := PackedVector2Array()
			for v in q:
				pts.append(v)
				pts.append(v + up)
			pc["floor"] = q
			pc["a2"] = a2
			pc["b2"] = b2
			pc["hull"] = Geometry2D.convex_hull(pts)
			pc["top_q"] = PackedVector2Array([q[0] + up, q[1] + up, q[2] + up, q[3] + up, q[0] + up])
			out.append(pc)
	out.sort_custom(func(x, y): return x["bottom"] < y["bottom"])
	return out


# Куски, за которыми стоит кто-то из units ([x, y, r]): ноги выше следа куска и в пределах его ширины.
func pieces_over(all: Array, units: Array) -> Array:
	var reach := float(_p().get("face_h", 34)) + float(_p().get("behind_reach", 56))
	var pad := float(_p().get("behind_pad", 16))
	var out := []
	for pc in all:
		for u in units:
			var ux := float(u[0])
			var uy := float(u[1])
			if uy < pc["bottom"] - 2.0 and uy > pc["top"] - reach and ux > pc["x0"] - pad and ux < pc["x1"] + pad:
				if uy < (pc["a"].y + pc["b"].y) / 2.0 + 2.0:     # за стеной (выше середины следа), не перед ней
					out.append(pc)
					break
	return out


# Все куски, без отсечения (слой стен: записывается раз, пока стены те же).
func all_pieces() -> Array:
	return _cached


func draw_pieces(ci: CanvasItem, list: Array) -> void:
	for pc in list:
		_piece(ci, pc)


func _piece(ci: CanvasItem, pc: Dictionary) -> void:
	var o: Dictionary = pc["o"]
	var kind := str(o["kind"])
	var h := float(_p().get("face_h", 34))
	if kind == "maze_grate":
		_grate(ci, pc["a2"], pc["b2"], pc["r"], h)
		return
	var look := kind.trim_prefix("maze_").replace("wall", "stone")
	ci.draw_colored_polygon(pc["hull"], Fx.rgb(_p().get(look + "_face", "#5a544b")))
	var top_q: PackedVector2Array = pc["top_q"]
	ci.draw_colored_polygon(top_q.slice(0, 4), Fx.rgb(_p().get(look + "_top", "#8a8478")))
	ci.draw_polyline(top_q, Fx.rgb(_p().get("edge_color", "#2a2622")), 1.0)
	if kind == "maze_brick":
		_bricks(ci, pc["floor"], h)
	elif kind == "maze_cracked":
		_cracks(ci, o, pc, h)


# Кирпичная кладка на передней грани (нижняя по экрану сторона следа).
func _bricks(ci: CanvasItem, q: PackedVector2Array, h: float) -> void:
	var line := Fx.rgb(_p().get("brick_line", "#4a2e22"))
	var bh := float(_p().get("brick_h", 9))
	var bw := float(_p().get("brick_w", 22))
	var lo: Vector2 = q[0] if q[0].y + q[1].y > q[2].y + q[3].y else q[3]
	var hi: Vector2 = q[1] if lo == q[0] else q[2]
	if absf(hi.x - lo.x) < 4.0:
		return                                  # грань смотрит вбок — кладку не видно
	var x0 := minf(lo.x, hi.x)
	var x1 := maxf(lo.x, hi.x)
	var row := 0
	var y := 0.0
	while y < h - 1.0:
		var k := (y + bh)
		var f := func(x: float) -> float: return lerpf(lo.y, hi.y, (x - lo.x) / (hi.x - lo.x))
		ci.draw_line(Vector2(x0, f.call(x0) - k), Vector2(x1, f.call(x1) - k), line, 1.0)
		var off := bw / 2.0 if row % 2 else 0.0
		var x := x0 + off
		while x < x1:
			ci.draw_line(Vector2(x, f.call(x) - y), Vector2(x, f.call(x) - minf(k, h)), line, 1.0)
			x += bw
		y = k
		row += 1


# Трещины: чем меньше прочности, тем больше зигзагов (детерминированно от id стены и куска).
func _cracks(ci: CanvasItem, o: Dictionary, pc: Dictionary, h: float) -> void:
	var hp = o.get("hp")
	var mx = o.get("max_hp")
	var hurt := 0.0
	if hp != null and mx != null and float(mx) > 0.0:
		hurt = 1.0 - float(hp) / float(mx)
	var count := 1 + int(hurt * 3.0)
	var col := Fx.rgb(_p().get("crack_color", "#1e1b17"))
	var w := float(_p().get("crack_width", 2))
	var seed_base := int(o.get("id", 0)) * 131 + int(pc["a"].x) * 7 + int(pc["a"].y)
	var a: Vector2 = pc["a"]
	var b: Vector2 = pc["b"]
	for k in count:
		var rng := RandomNumberGenerator.new()
		rng.seed = seed_base + k * 977
		var p := a.lerp(b, rng.randf_range(0.2, 0.8)) + Vector2(0, -h * rng.randf_range(0.1, 0.3))
		var pts := PackedVector2Array([p])
		for s in 4:
			p += Vector2(rng.randf_range(-7, 7), -h * 0.18)
			pts.append(p)
		ci.draw_polyline(pts, col, w)


# Решётка: прутья от пола до верха, поперечины сверху и снизу; сквозь неё видно.
func _grate(ci: CanvasItem, a: Vector2, b: Vector2, r: float, h: float) -> void:
	var bar := Fx.rgb(_p().get("grate_bar", "#9aa0a8"))
	var rail := Fx.rgb(_p().get("grate_rail", "#6a7078"))
	var step := float(_p().get("grate_step", 10))
	var w := float(_p().get("grate_width", 2))
	var up := Vector2(0, -h)
	var n := maxi(1, int(a.distance_to(b) / step))
	for i in n + 1:
		var p := a.lerp(b, float(i) / n)
		ci.draw_line(p, p + up, bar, w)
	ci.draw_line(a, b, rail, w + 1.0)
	ci.draw_line(a + up, b + up, rail, w + 1.0)
	ci.draw_line(a + up * 0.5, b + up * 0.5, rail, w)


# ------------------------------------------------------------------ лава

func lava(ci: CanvasItem, lv: Dictionary, time: float) -> void:
	var a := Vector2(lv["x0"], lv["y0"])
	var b := Vector2(lv["x1"], lv["y1"])
	var w := float(lv["w"])
	var edge := Fx.rgb(_p().get("lava_edge", "#7a1e08"))
	var body := Fx.rgb(_p().get("lava_color", "#e8541c"))
	var core := Fx.rgb(_p().get("lava_core", "#ffc23a"))
	ci.draw_line(a, b, edge, w + 6.0)
	ci.draw_circle(a, (w + 6.0) / 2.0, edge)
	ci.draw_circle(b, (w + 6.0) / 2.0, edge)
	ci.draw_line(a, b, body, w)
	ci.draw_circle(a, w / 2.0, body)
	ci.draw_circle(b, w / 2.0, body)
	var pulse := 0.5 + 0.5 * sin(time * 2.0 + float(lv.get("id", 0)))
	ci.draw_line(a, b, Color(core, 0.45 + 0.3 * pulse), w * 0.35)
	var nb := int(_p().get("lava_bubbles", 6))
	var br := float(_p().get("lava_bubble_r", 4))
	var sp := float(_p().get("lava_speed", 0.6))
	var d := (b - a)
	var nrm := Vector2(-d.y, d.x).normalized()
	for i in nb:
		var ph := fmod(time * sp + i * 0.37 + float(lv.get("id", 0)) * 0.13, 1.0)
		var p := a + d * fmod(i * 0.618 + 0.1, 1.0) + nrm * (sin(i * 2.3) * w * 0.3)
		ci.draw_circle(p, br * sin(ph * PI), Color(core, 0.8 * (1.0 - ph)))


# ------------------------------------------------------------------ ловушки

func trap(ci: CanvasItem, tr: Dictionary, time: float) -> void:
	var kind := str(tr["kind"])
	var ph = tr.get("phase")                    # null — помнится из тумана (фаза неизвестна)
	var warn: bool = ph == "warn"
	var hit: bool = ph == "hit"
	var blink := 0.5 + 0.5 * sin(time * float(_p().get("warn_blink", 8)) * TAU / 2.0)
	var wc := Fx.rgb(_p().get("warn_color", "#ff3c28"))
	var p := Vector2(tr["x"], tr["y"])
	if kind == "spikes":
		var rr := float(fx.cfg("SPIKES_R"))
		ci.draw_circle(p, rr, Fx.rgb(_p().get("spikes_base", "#4a4540")))
		var n := int(_p().get("spikes_n", 9))
		var sc := Fx.rgb(_p().get("spikes_color", "#d8d8d8"))
		for i in n:
			var an := TAU * i / n
			var q := p + Vector2(cos(an), sin(an)) * rr * (0.55 if i % 2 else 0.25)
			if hit:
				ci.draw_colored_polygon(PackedVector2Array([q + Vector2(-4, 0), q + Vector2(4, 0), q + Vector2(0, -14)]), sc)
			else:
				ci.draw_circle(q, 2.0, Color(sc, 0.6))
		if warn:
			ci.draw_arc(p, rr, 0, TAU, 32, Color(wc, 0.4 + 0.6 * blink), 3.0)
	elif kind == "fire_strip":
		var q := Vector2(tr.get("x1", tr["x"]), tr.get("y1", tr["y"]))
		var w := float(fx.cfg("FIRE_STRIP_W"))
		ci.draw_line(p, q, Fx.rgb(_p().get("strip_base", "#3a2a22")), w)
		if warn:
			ci.draw_line(p, q, Color(wc, 0.25 + 0.45 * blink), w * 0.5)
		elif hit:
			var fc := Fx.rgb(_p().get("strip_fire", "#ff7a1a"))
			var cc := Fx.rgb(_p().get("strip_core", "#ffd25a"))
			ci.draw_line(p, q, fc, w)
			var n := maxi(2, int(p.distance_to(q) / 14.0))
			for i in n:
				var f := p.lerp(q, (i + 0.5) / n)
				var fl := 6.0 + 5.0 * sin(time * 17.0 + i * 1.7)
				ci.draw_colored_polygon(PackedVector2Array([f + Vector2(-5, 0), f + Vector2(5, 0), f + Vector2(0, -fl - 8)]), cc)
	elif kind == "turret":
		if warn:                                 # турель вот-вот выстрелит: глаз разгорается
			ci.draw_circle(p + Vector2(0, -10), 6.0, Color(wc, 0.5 + 0.5 * blink))


# Турель-препятствие (obstacles, kind "turret"): тумба с дулом и глазом.
func turret(ci: CanvasItem, o: Dictionary) -> void:
	var p := Vector2(o["x"], o["y"])
	var r := float(o.get("r", 16))
	var body := Fx.rgb(_p().get("turret_body", "#5e6670"))
	var flash := float(o.get("flash", 0.0))
	ci.draw_circle(p, r, body.darkened(0.3))
	ci.draw_circle(p + Vector2(0, -8), r * 0.85, body.lerp(Color.WHITE, clampf(flash * 4.0, 0.0, 0.6)))
	ci.draw_circle(p + Vector2(0, -10), 4.0, Fx.rgb(_p().get("turret_eye", "#ff4a3a")))


# ------------------------------------------------------------------ факелы

func torch(ci: CanvasItem, at: Vector2, i: int, time: float) -> void:
	var h := float(_p().get("face_h", 34))
	var base := at + Vector2(0, -h * 0.6)       # на грани стены, выше пола
	var fl := 0.5 + 0.5 * sin(time * 9.0 + i * 1.9) * sin(time * 4.3 + i)
	var glow := Fx.rgb(_p().get("torch_glow", "#ff9a30"))
	ci.draw_circle(base + Vector2(0, -8), float(_p().get("torch_glow_r", 26)) * (0.9 + 0.2 * fl),
				   Color(glow, float(_p().get("torch_glow_a", 0.25))))
	ci.draw_line(base, base + Vector2(0, 10), Fx.rgb(_p().get("torch_stick", "#5a3a22")), 4.0)
	var flame := Fx.rgb(_p().get("torch_flame", "#ffb040"))
	var core := Fx.rgb(_p().get("torch_core", "#fff0a0"))
	var tip := base + Vector2(sin(time * 7.0 + i) * 2.0, -12.0 - 4.0 * fl)
	ci.draw_colored_polygon(PackedVector2Array([base + Vector2(-5, 0), base + Vector2(5, 0), tip]), flame)
	ci.draw_colored_polygon(PackedVector2Array([base + Vector2(-2.5, 0), base + Vector2(2.5, 0), base.lerp(tip, 0.6)]), core)
