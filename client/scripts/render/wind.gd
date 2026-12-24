# Ветер: касты и срабатывания (телепорт, порыв, кража из магазина, ускорение), полосы «Попутного ветра»,
# «Воздушная петля» и орёл-ястреб — перенос duel/fx/wind.py и duel/fx/windkit.py.
# Числа — assets/effects/wind.json пакета, геометрия — та же, что в pygame.
extends RefCounted

const Sheets = preload("res://scripts/render/sheets.gd")
const Fx = preload("res://scripts/render/fx.gd")
const AIR_DEFAULT := Color8(215, 245, 255)
const LOOP := Color8(170, 225, 255)
const HAWK_BOLT := Color8(190, 225, 255)
const WHITE := Color8(255, 255, 255)
const GUST_SIZE := 64.0                    # «Попутный ветер»: порыв на поле, пикс (лист — 96)
const GUST_SPEED := 240.0                  # …летит по ветру, пикс/с
const GUST_FPS := 14.0                     # …кадров анимации в секунду
const GUST_ALPHA := 0.75
const GUST_TILT := 0.5                     # порыв в листе идёт наискосок вверх-вправо — довернуть вдоль ветра, рад
const EAGLE_SIZE := 54.0                    # орёл на поле, пикс (размах крыльев)
const EAGLE_ORBIT := 34.0                   # кружит над точкой по кругу такого радиуса
const EAGLE_PERIOD := 3.2                   # …за столько секунд круг

var fx
var assets


func _init(f, a) -> void:
	fx = f
	assets = a


func _air() -> Color:
	return fx.rgb(fx.params("wind").get("air"), AIR_DEFAULT)


# Дуга воздуха: от угла a0 на span радиан, толщина width (wind._arc).
static func _arc(ci: CanvasItem, color: Color, center: Vector2, radius: float, a0: float, span: float,
		width: float, alpha: float) -> void:
	if radius < 2 or alpha <= 0:
		return
	var n := maxi(3, int(absf(span) * radius / 6))
	var pts := PackedVector2Array()
	for i in n + 1:
		var a := a0 + span * i / n
		pts.append(center + Vector2(cos(a), sin(a)) * radius)
	ci.draw_polyline(pts, Fx.with_a(color, clampf(alpha, 0, 255)), width)


static func _ring(ci: CanvasItem, c: Vector2, r: float, color: Color, width: float) -> void:
	if r > 0:
		ci.draw_arc(c, r - width / 2.0, 0, TAU, maxi(12, int(r)), color, width)


# Общий каст Ветра: дуги воздуха кружат вокруг мага и стягиваются к нему (k — доля каста).
func swirl(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float, color: Color, inward := true) -> void:
	var air := _air()
	for i in 5:
		var q := fmod(time * 1.6 + i / 5.0, 1.0)
		var rad := r * (2.8 - 1.7 * q) if inward else r * (1.0 + 1.8 * q)
		var a0 := time * 7.0 + i * TAU / 5.0
		var alpha := 255 * sin(PI * q) * (0.55 + 0.45 * k)
		_arc(ci, WHITE, pos, rad, a0, 1.5, 5, alpha * 0.25)      # мягкий ореол
		_arc(ci, air if i % 2 else color, pos, rad, a0, 1.5, 3, alpha)
	_ring(ci, pos, r * (1.1 + 0.3 * k), Fx.with_a(air, 50 + 70 * k), 2)


# Маленький вихрь (точка телепорта): растёт с кастом.
func mini_vortex(ci: CanvasItem, pos: Vector2, size: float, k: float, time: float, color: Color) -> void:
	var rr := size * (0.4 + 0.6 * Fx.ease_out(k))
	var air := _air()
	for i in 3:
		_arc(ci, air if i != 1 else color, pos, rr * (0.45 + 0.28 * i), time * (9 - i * 2) + i * 2.1, 3.6, 3,
			230 * (0.5 + 0.5 * k))


func teleport_cast(ci: CanvasItem, pos: Vector2, r: float, k: float, aim, time: float, color: Color,
		dist := 360.0) -> void:
	swirl(ci, pos, r, k, time, color)
	if aim != null:
		mini_vortex(ci, pos + Vector2(cos(aim), sin(aim)) * dist, r * 1.2, k, time, color)


# Хлопок воздуха: кольцо и разлетающиеся завитки.
func puff(ci: CanvasItem, pos: Vector2, r: float, age: float, life: float, color: Color) -> void:
	var k := minf(1.0, age / life)
	var R := r * (0.8 + 1.8 * Fx.ease_out(k))
	var a := 255 * (1 - k)
	var air := _air()
	_ring(ci, pos, R, Fx.with_a(air, a * 0.8), 3)
	for i in 6:
		var ang := i * PI / 3.0 + 0.4
		_arc(ci, color if i % 2 else air, pos + Vector2(cos(ang), sin(ang)) * R * 0.6, R * 0.35, ang, 2.2, 3, a)


# Исчез — хлопок; появился — хлопок; между ними тает полоса ветра.
func teleport_release(ci: CanvasItem, frm: Vector2, to: Vector2, r: float, age: float, color: Color,
		life := 0.5) -> void:
	if age > life:
		return
	var k := age / life
	puff(ci, frm, r, age, life, color)
	puff(ci, to, r, age * 0.8, life, color)
	var d := frm.distance_to(to)
	if d < 4:
		return
	var nrm := Vector2(-(to.y - frm.y), to.x - frm.x) / d
	var air := _air()
	for j in [-1, 0, 1]:
		var pts := PackedVector2Array()
		for i in 13:
			var t := i / 12.0
			var w: float = sin(t * PI * 3 + j) * 4 * (1 - k)
			pts.append(frm + (to - frm) * t + nrm * (w + j * r * 0.35))
		ci.draw_polyline(pts, Fx.with_a(color if j == 0 else air, 230 * (1 - k)), 3 if j == 0 else 2)


# Порыв набирается: воздух стягивается к магу, плотнее к концу каста.
func gust_cast(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float, color: Color) -> void:
	swirl(ci, pos, r, k, time * 1.5, color, true)


# Порыв: кольцо дуг ветра расходится до радиуса порыва.
func gust_release(ci: CanvasItem, pos: Vector2, radius: float, age: float, color: Color, life := 0.45) -> void:
	if age > life:
		return
	var k := age / life
	var R := radius * Fx.ease_out(k)
	var air := _air()
	var a := 240 * (1 - k)
	for i in 10:
		var ang := i * TAU / 10.0 + k * 0.6
		_arc(ci, WHITE, pos, R, ang, 0.42, 7, a * 0.25)
		_arc(ci, air if i % 2 else color, pos, R, ang, 0.42, 4, a)
		_arc(ci, air, pos, R * 0.75, ang + 0.3, 0.3, 2, a * 0.8)


# Кража: от мага к магазину соперника тянется лента ветра — доходит к концу каста.
func shopsteal_cast(ci: CanvasItem, pos: Vector2, shop, r: float, k: float, time: float, color: Color) -> void:
	swirl(ci, pos, r, k, time, color)
	if shop == null:
		return
	var to: Vector2 = shop
	var dv := to - pos
	var d := dv.length()
	if d < 4:
		return
	var reach := Fx.ease_out(minf(1.0, k * 1.2))
	var nrm := Vector2(-dv.y, dv.x) / d
	var air := _air()
	for j in [0, 1]:
		var pts := PackedVector2Array()
		for i in 25:
			var t := reach * i / 24.0
			var w: float = sin(t * 14 - time * 10 + j * 1.5) * (6 + 6 * j) * sin(PI * maxf(t, 0.02) / maxf(reach, 0.05))
			pts.append(pos + dv * t + nrm * w)
		ci.draw_polyline(pts, Fx.with_a(color if j == 0 else air, 230 - 40 * j), 4 - j)
	var end := pos + dv * reach
	_ring(ci, end, 4 + 5 * k, Fx.with_a(air, 120 + 100 * k), 2)


# Добытое летит из магазина к магу по дуге и садится на него.
func shopsteal_release(ci: CanvasItem, shop, pos: Vector2, item: String, age: float, life := 0.7) -> void:
	if shop == null or age > life:
		return
	var k := Fx.ease_out(age / life)
	var to: Vector2 = shop
	var c := to + (pos - to) * k - Vector2(0, sin(PI * k) * 60)
	var tex = _icon(item)
	if tex != null:
		ci.draw_texture_rect(tex, Rect2(c - Vector2(12, 12), Vector2(24, 24)), false)
	_ring(ci, c, 16, Fx.with_a(_air(), 160 * (1 - k)), 2)


# Ускорение: позади мага тянутся струи воздуха (стоит — струи кружат вокруг ног).
func overclock_trail(ci: CanvasItem, pos: Vector2, r: float, time: float, mx: float, my: float, color: Color) -> void:
	var air := _air()
	if mx != 0 or my != 0:
		var d := sqrt(mx * mx + my * my)
		var back := Vector2(-mx, -my) / d
		var nrm := Vector2(-back.y, back.x)
		for i in 4:
			var q := fmod(time * 3.5 + i / 4.0, 1.0)
			var off := (i - 1.5) * r * 0.35
			var s: Vector2 = pos + back * r * (0.6 + q * 0.8) + nrm * off
			var ln := r * (1.1 - q * 0.6)
			ci.draw_line(s, s + back * ln, Fx.with_a(color if i % 2 else air, 240 * (1 - q)), 3)
	else:
		for i in 2:
			_arc(ci, air if i else color, pos + Vector2(0, r * 0.7), r * 0.9, time * 6 + i * PI, 1.6, 1, 150)


# Полоса потока: края и летящие по ветру порывы (анимированный лист RD) — по ним видно, куда дует.
func draw_wind(ci: CanvasItem, w: Dictionary, time: float) -> void:
	var x0 := float(w["x"])
	var y0 := float(w["y"])
	var ang := float(w["ang"])
	var length := float(w["len"])
	var width := float(w["w"])
	var life := float(w["life"])
	var total := float(w.get("total", life))
	var fade := minf(1.0, minf(life / 0.6, (total - life) / 0.3 + 0.2))
	var dir := Vector2(cos(ang), sin(ang))
	var nrm := Vector2(-dir.y, dir.x)
	var air := _air()
	var edge := Fx.with_a(air, 90 * fade)
	for side in [-1, 1]:                          # края полосы
		var s: Vector2 = Vector2(x0, y0) + nrm * width / 2 * side
		ci.draw_line(s, s + dir * length, edge, 2)
	var gust: Texture2D = assets.texture("sprites/wind_gust.png") if assets != null else null
	if gust == null:
		return
	# порывы (sprites/wind_gust.png, RD: 16 кадров 96×96, 4×4) летят по ветру рядами, каждый крутит свою анимацию
	var size := GUST_SIZE * minf(1.0, width / 100.0)
	var lanes := maxi(2, int(width / (size * 0.7)))
	var gap := size * 1.7
	for i in lanes:
		var off := ((i + 0.5) / lanes - 0.5) * (width - size * 0.4)
		var t := fmod(time * GUST_SPEED + i * gap * 0.37, gap) - size * 0.5
		var j := 0
		while t < length + size * 0.2:
			var k := clampf(minf(t + size * 0.5, length - t + size * 0.2) / (size * 0.8), 0.0, 1.0)   # у концов гаснет
			var fr := (int(time * GUST_FPS) + i * 5 + j * 7) % 16
			ci.draw_set_transform(Vector2(x0, y0) + dir * t + nrm * off, ang + GUST_TILT, Vector2(size / 96.0, size / 96.0))
			ci.draw_texture_rect_region(gust, Rect2(-48, -48, 96, 96), Rect2((fr % 4) * 96, (fr / 4) * 96, 96, 96),
				Color(1, 1, 1, GUST_ALPHA * fade * k))
			t += gap
			j += 1
	ci.draw_set_transform(Vector2.ZERO)


# Поводок от a до b длиной length: прямой, если натянут; иначе провисает дугой (вниз экрана).
static func leash_points(a: Vector2, b: Vector2, length: float, n := 12) -> PackedVector2Array:
	var d := a.distance_to(b)
	var slack := maxf(0.0, length - d)
	var sag := minf(60.0, sqrt(slack * maxf(d, 20.0)) * 0.6)
	var pts := PackedVector2Array()
	for i in n + 1:
		var t := i / float(n)
		pts.append(Vector2(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t + sag * 4 * t * (1 - t)))
	return pts


# «Воздушная петля»: точка-якорь, сжимающийся круг и поводок к пойманному.
func tether(ci: CanvasItem, p: Dictionary, color: Color, time: float) -> void:
	var t: Array = p["tether"]
	var anchor := Vector2(t[0], t[1])
	var rr: float = t[2]
	ci.draw_circle(anchor, rr, Fx.with_a(LOOP, 40))
	var n := 28                                    # круг — бегущим пунктиром (крутится)
	for i in n:
		if i % 2:
			continue
		var a0 := i * TAU / n + time * 1.5
		var a1 := a0 + PI / n
		ci.draw_line(anchor + Vector2(cos(a0), sin(a0)) * rr, anchor + Vector2(cos(a1), sin(a1)) * rr,
			Fx.with_a(LOOP, 200), 2)
	var pts := leash_points(anchor, Vector2(p["x"], p["y"]), rr)
	ci.draw_polyline(pts, Fx.INK, 5)
	ci.draw_polyline(pts, color, 3)
	ci.draw_polyline(pts, WHITE, 1)
	ci.draw_circle(anchor, 8, Fx.INK)
	ci.draw_circle(anchor, 6, LOOP)
	ci.draw_circle(anchor, 3, WHITE)


# Где орёл сейчас (кружит над точкой) и куда летит (угол, рад).
func eagle_pos(sm: Dictionary, time: float) -> Array:
	var x := float(sm["x"])
	var y := float(sm["y"])
	var dest = sm.get("dest")
	if dest is Array and dest.size() >= 2:
		return [Vector2(x, y), atan2(float(dest[1]) - y, float(dest[0]) - x)]
	var phase := time * TAU / EAGLE_PERIOD + float(sm.get("id") or 0) * 1.7
	return [Vector2(x + cos(phase) * EAGLE_ORBIT, y + sin(phase) * EAGLE_ORBIT), phase + PI / 2.0]


# Парящий орёл: тень на земле под ним, сам — повёрнут по ходу полёта.
func eagle(ci: CanvasItem, sm: Dictionary, time: float) -> void:
	var ep: Array = eagle_pos(sm, time)
	var pos: Vector2 = ep[0]
	var heading: float = ep[1]
	var deg := -90.0 - rad_to_deg(heading)        # картинка смотрит вверх
	var rot := -deg_to_rad(deg)                   # pygame поворачивает против часовой, Godot — по часовой
	var wing := 1.0 + 0.06 * sin(time * 2.4 + float(sm.get("id") or 0))
	var tex = Sheets.of(assets).texture("eagle") if assets != null else null
	if tex == null:
		return
	var rect := Rect2(-Vector2(EAGLE_SIZE, EAGLE_SIZE) / 2, Vector2(EAGLE_SIZE, EAGLE_SIZE))
	ci.draw_set_transform(pos + Vector2(10, 16), rot, Vector2(wing, 1))
	ci.draw_texture_rect(tex, rect, false, Color(0, 0, 0, 0.35))
	ci.draw_set_transform(pos, rot, Vector2(wing, 1))
	ci.draw_texture_rect(tex, rect, false)
	ci.draw_set_transform(Vector2.ZERO)


# Ястреб: тень зоны удара, путь к точке, сам орёл и молния.
func hawk(ci: CanvasItem, glow, sm: Dictionary, time: float) -> void:
	var pos := Vector2(sm["x"], sm["y"])
	var hawk_r := float(fx.cfg("HAWK_R", 140))
	ci.draw_circle(pos, hawk_r, Fx.with_a(HAWK_BOLT, 26))
	_ring(ci, pos, hawk_r, Fx.with_a(HAWK_BOLT, 70), 1)
	var dest = sm.get("dest")
	if dest is Array and dest.size() >= 2:        # куда летит
		var to := Vector2(dest[0], dest[1])
		var steps := int(pos.distance_to(to) / 14.0)
		for i in steps:
			if i % 2:
				continue
			var a := pos + (to - pos) * i / maxf(1.0, steps)
			var b := pos + (to - pos) * (i + 1) / maxf(1.0, steps)
			ci.draw_line(a, b, Fx.with_a(WHITE, 170), 2)
		ci.draw_arc(to, 9, 0, TAU, 20, Fx.with_a(WHITE, 150), 2)


# Сам орёл и его молния — над всеми (летает): field_view рисует это после магов и мобов.
func hawk_air(ci: CanvasItem, glow, sm: Dictionary, time: float) -> void:
	eagle(ci, sm, time)
	var zap = sm.get("zap")
	if zap is Array and zap.size() >= 3:
		var age := float(zap[0])
		for i in range(1, zap.size() - 1, 2):       # [возраст, x1, y1, x2, y2…]: ранг — несколько целей
			var target := Vector2(zap[i], zap[i + 1])
			if age < 0.22:                            # молния — из орла
				var ep: Array = eagle_pos(sm, time)
				fx._bolt(ci, ep[0], target, HAWK_BOLT, int(time * 30) + int(sm["x"]) + i, 7, 9, 3)
			fx.halo(glow, target, 14 + 30 * age, HAWK_BOLT, 0.35 * maxf(0.0, 1 - age / 0.35), 2)


func _icon(item: String):
	if assets == null or item == "":
		return null
	var it: Dictionary = assets.content.get("items", {}).get(item, {})
	var path := str(it.get("icon", ""))
	return assets.texture(path) if path != "" else null
