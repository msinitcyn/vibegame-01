# Холод и вода: лужи, ледяной дождь, «Волна», «Промахи», льдинки «Ледяной тропы» и её каст —
# перенос duel/fx/water.py и частей duel/fx/spells.py (draw_ice_piece, icewalk_cast, snow_at_feet).
extends RefCounted

const Fx = preload("res://scripts/render/fx.gd")
const ACID_DARK := Color8(40, 80, 130)
const ACID_MID := Color8(140, 210, 245)
const ACID_LIGHT := Color8(235, 250, 255)
const CLOUD_DARK := Color8(80, 100, 125)
const CLOUD_LIGHT := Color8(170, 190, 210)
const SURGE_COL := Color8(80, 175, 235)
const SURGE_FOAM := Color8(225, 245, 255)

var fx
var assets


func _init(f, a) -> void:
	fx = f
	assets = a


static func _outline(ci: CanvasItem, pts, col: Color, width := 1.0) -> void:
	var arr: PackedVector2Array = pts if pts is PackedVector2Array else PackedVector2Array(pts)
	if arr.size() > 1:
		ci.draw_polyline(arr + PackedVector2Array([arr[0]]), col, width)


# Лужа: вода — синяя с бликами и кругами, земля после обмена — коричневая.
func puddle(ci: CanvasItem, w: Dictionary, time: float) -> void:
	var c := Vector2(w["x"], w["y"])
	var r := float(w.get("r", 55))
	var earth: bool = w.get("earth") == true
	var life := clampf(float(w.get("life", 1)), 0.0, 1.0)
	var body: Color = Color8(96, 70, 42) if earth else Color8(30, 120, 170)
	var edge: Color = Color8(170, 128, 76) if earth else Color8(110, 225, 255)
	var shine: Color = Color8(220, 184, 120) if earth else Color8(210, 250, 255)
	var body_a := (150.0 if earth else 135.0) * life
	var edge_a := (220.0 if earth else 210.0) * life
	var pts := PackedVector2Array()
	for i in 40:
		var a := i * TAU / 40.0
		var wob := 1 + 0.07 * sin(a * 3 + time * 1.3) + 0.035 * sin(a * 7 - time * 0.9)
		pts.append(c + Vector2(cos(a) * r * wob, sin(a) * r * 0.72 * wob))
	Fx._poly(ci, pts, Fx.with_a(body, body_a))
	_outline(ci, pts, Fx.with_a(edge, edge_a), 2)
	for i in 3:                                       # круги на воде
		var q := fmod(time * 0.55 + i / 3.0, 1.0)
		var rr := r * (0.35 + 0.55 * q)
		Fx._ellipse_ring(ci, c, rr, rr * 0.55, Fx.with_a(shine, 150 * (1 - q) * life), 1)
	for i in 5:                                       # блики
		var a := time * 1.8 + i * 1.7
		var s := c + Vector2(cos(a) * r * 0.62, sin(a * 1.3) * r * 0.30)
		ci.draw_circle(s, 2, Fx.with_a(shine, 210 * life))


# Псевдослучайное 0..1 — одно и то же для капли i (без хранения частиц).
static func _rnd(i: int, k: int) -> float:
	var v := sin(i * 12.9898 + k * 78.233) * 43758.5453
	return v - floorf(v)


# Ледяной дождь: наледь с инеем, сверху туча, между — градины; каждый тик — вспышка по луже.
func acid(ci: CanvasItem, a: Dictionary, time: float) -> void:
	var c := Vector2(a["x"], a["y"])
	var r := float(a.get("r", 90))
	var left := float(a.get("life", 1))
	var total := float(a.get("total", fx.cfg("ACID_TIME", 5)))
	var tick := float(fx.cfg("ACID_TICK", 0.8))
	var age := total - left
	var fade := minf(1.0, minf(age / 0.4, left / 0.5))
	var pulse := fmod(age, tick) / tick
	var flash := maxf(0.0, 1.0 - pulse / 0.25)
	ci.draw_circle(c, r, Fx.with_a(ACID_DARK, 60 * fade))
	ci.draw_circle(c, r * 0.92, Fx.with_a(ACID_MID, (25 + 60 * flash) * fade))
	ci.draw_circle(c, r * 0.6, Fx.with_a(ACID_DARK, 40 * fade))
	for i in 40:                                      # край — шипящий пунктир
		var ang := i * TAU / 40.0 + time * 0.4
		var wob := r * (1 + 0.04 * sin(time * 6 + i * 2.3))
		ci.draw_circle(c + Vector2(cos(ang) * wob, sin(ang) * wob), 2 if i % 2 == 0 else 1,
			Fx.with_a(ACID_LIGHT, 170 * fade))
	for i in 12:                                      # иней: снежинки на наледи
		var d := r * 0.8 * sqrt(_rnd(i, 2))
		var ang := TAU * _rnd(i, 3)
		var at := c + Vector2(cos(ang) * d, sin(ang) * d)
		var tw := 0.5 + 0.5 * sin(time * 3 + i * 1.9)
		var s := 2.0 + int(2 * tw)
		var col := Fx.with_a(ACID_LIGHT, (90 + 140 * tw) * fade)
		ci.draw_line(at - Vector2(s, 0), at + Vector2(s, 0), col, 1)
		ci.draw_line(at - Vector2(0, s), at + Vector2(0, s), col, 1)
		ci.draw_line(at + Vector2(-s + 1, -s + 1), at + Vector2(s - 1, s - 1), col, 1)
	for i in 26:                                      # градины падают наискось, у земли — брызги
		var ph := fmod(time * 1.6 + _rnd(i, 4), 1.0)
		var cyc := int(time * 1.6 + _rnd(i, 4))
		var d := r * 0.95 * sqrt(_rnd(i, 5 + cyc))
		var ang := TAU * _rnd(i, 6 + cyc)
		var g := c + Vector2(cos(ang) * d, sin(ang) * d)
		if ph < 0.75:
			var k := ph / 0.75
			var h := 46 * (1 - k)
			var s := g + Vector2(h * 0.35, -h)
			ci.draw_line(s, s + Vector2(2, -7), Fx.with_a(ACID_MID, 160 * fade), 1)
			ci.draw_circle(s, 2, Fx.with_a(ACID_LIGHT, 230 * fade))
		else:
			var k2 := (ph - 0.75) / 0.25
			var col := Fx.with_a(ACID_LIGHT, 200 * fade * (1 - k2))
			ci.draw_arc(g, 2 + 6 * k2, 0, TAU, 12, col, 1)
			for s in [-1, 1]:
				ci.draw_circle(g + Vector2(s * 6 * k2, -5 * k2 + 6 * k2 * k2), 1,
					Fx.with_a(ACID_LIGHT, 220 * fade * (1 - k2)))
	for i in 9:                                       # туча по краю сверху
		var ang := PI + i * PI / 8.0 + 0.15 * sin(time * 0.6 + i)
		var pr := r * (0.16 + 0.05 * _rnd(i, 7))
		var p := c + Vector2(cos(ang) * r * 0.85, sin(ang) * r * 0.7 - r * 0.15)
		ci.draw_circle(p, pr, Fx.with_a(CLOUD_DARK, 85 * fade))
		ci.draw_circle(p + Vector2(-pr * 0.25, -pr * 0.3), pr * 0.55, Fx.with_a(CLOUD_LIGHT, 70 * fade))


# «Волна»: выгнутый гребень с пеной и полоса воды позади.
# Полоса воды «Волны»: простилается от мага, по ней катятся фронты; к концу тает.
func lane(ci: CanvasItem, ln: Dictionary, time: float) -> void:
	var o := Vector2(ln["x"], ln["y"])
	var a := float(ln["ang"])
	var dir := Vector2(cos(a), sin(a))
	var nrm := Vector2(-dir.y, dir.x)
	var length := float(ln["len"])
	var half := float(ln["w"]) / 2.0
	var k := clampf(float(ln["left"]) / 0.5, 0.0, 1.0)      # последние полсекунды — тает
	if length <= 1.0:
		return
	var poly := PackedVector2Array([o + nrm * half, o + nrm * half + dir * length,
		o - nrm * half + dir * length, o - nrm * half])
	ci.draw_colored_polygon(poly, Fx.with_a(SURGE_COL, 70 * k))
	for side in [-1.0, 1.0]:                               # берега полосы
		ci.draw_line(o + nrm * half * side, o + nrm * half * side + dir * length, Fx.with_a(SURGE_FOAM, 120 * k), 2)
	var step := 46.0
	var shift := fmod(time * 60.0, step)
	var d := shift
	while d < length:                                      # рябь поперёк течения
		var c := o + dir * d
		var wob := sin(time * 4 + d * 0.05) * 6
		ci.draw_line(c - nrm * (half - 12) + dir * wob, c + nrm * (half - 12) + dir * wob, Fx.with_a(SURGE_FOAM, 55 * k), 1)
		d += step


func surge(ci: CanvasItem, s: Dictionary, time: float) -> void:
	# Фронт «Волны» — катящийся валик из воды, пены и льда (вид сверху, катится по dir): сзади тёмная ложбина
	# и хвост пены, сам валик — цилиндр в оттенках от глубокой воды к светлой, гребень — бурлящая пена,
	# по валику кувыркаются льдинки, впереди — брызги и ледяная крошка.
	var pos := Vector2(s["x"], s["y"])
	var a := float(s["ang"])
	var dir := Vector2(cos(a), sin(a))
	var nrm := Vector2(-dir.y, dir.x)
	var half := float(fx.cfg("WAVE_WIDTH", 200)) / 2.0
	var seed := int(s.get("id", 0)) * 7919
	var R := 16.0                                         # «радиус» валика
	var pt := func(across: float, along: float) -> Vector2:
		var bend := (1 - pow(across / half, 2)) * 10      # середина чуть впереди — дугой
		return pos + nrm * across + dir * (along + bend)
	var line := func(along: float, wob: float, phase: float) -> PackedVector2Array:
		var pts := PackedVector2Array()
		for i in 25:
			var across := -half + i * (half * 2) / 24.0
			pts.append(pt.call(across, along + sin(time * 5 + i * 0.9 + phase) * wob))
		return pts
	# ложбина и хвост пены за валиком
	var trough := PackedVector2Array()
	trough.append_array(line.call(-R, 0.0, 0.0))
	var back: PackedVector2Array = line.call(-R - 46, 4.0, 1.3)
	back.reverse()
	trough.append_array(back)
	ci.draw_colored_polygon(trough, Fx.with_a(Color8(20, 70, 130), 110))
	for k in 3:                                           # полосы пены, отстающие от валика
		ci.draw_polyline(line.call(-R - 12 - k * 13, 3.0, k * 2.1), Fx.with_a(SURGE_FOAM, 120 - k * 35), 2)
	# тело валика: от тёмной задней стороны к светлой передней
	var shades := [Color8(30, 95, 165), Color8(50, 135, 205), Color8(80, 175, 235), Color8(140, 215, 250), Color8(195, 238, 255)]
	for i in shades.size():
		var along := -R + (i + 0.5) * (2 * R) / shades.size()
		var shade: Color = shades[i]
		ci.draw_polyline(line.call(along, 1.5, i * 0.7), Fx.with_a(shade, 235), 2 * R / shades.size() + 1.5)
	# кувыркающиеся льдинки: по кругу через верх валика (видны ярче, когда сверху)
	for i in 9:
		var across := -half + (i + 0.5 + 0.3 * sin(seed + i)) / 9.0 * half * 2
		var th := time * 7.0 + i * 2.3 + seed
		var along := -cos(th) * R * 0.9
		var up := (sin(th) + 1.0) * 0.5
		var c: Vector2 = pt.call(across, along)
		var sz := 3.0 + 2.5 * up
		var rot := th * 1.3
		var shard := PackedVector2Array()
		for j in 4:                                       # ромбик льда
			var ang := rot + j * PI / 2
			var rr := sz * (1.0 if j % 2 == 0 else 0.55)
			shard.append(c + Vector2(cos(ang), sin(ang)) * rr)
		ci.draw_colored_polygon(shard, Fx.with_a(Color8(225, 248, 255), 120 + 120 * up))
		_outline(ci, shard, Fx.with_a(Color8(120, 190, 235), 160 * up), 1)
	# гребень: бурлящая пена — валики пузырей вдоль переднего края
	var crest: PackedVector2Array = line.call(R * 0.55, 2.0, 0.4)
	ci.draw_polyline(crest, Fx.with_a(SURGE_FOAM, 245), 6)
	for i in 22:
		var across := -half + (i + 0.5) / 22.0 * half * 2
		var churn := sin(time * 11 + i * 1.9 + seed)
		var c: Vector2 = pt.call(across, R * 0.55 + churn * 4)
		ci.draw_circle(c, 3.5 + 2.0 * absf(sin(time * 6 + i)), Fx.with_a(Color.WHITE, 225))
		ci.draw_circle(c - dir * 3, 2.0, Fx.with_a(Color8(170, 220, 245), 160))
	# брызги и ледяная крошка впереди
	for i in 12:
		var across := -half + fmod(i * 37.0 + seed, half * 2)
		var t := fmod(time * 1.7 + i * 0.37, 1.0)
		var c: Vector2 = pt.call(across, R + 4 + t * 22)
		var col := Color8(240, 252, 255) if i % 3 else Color8(190, 230, 255)
		ci.draw_circle(c, 2.2 * (1 - t) + 0.6, Fx.with_a(col, 220 * (1 - t)))


# «Промахи»: вокруг мага бегут водяные кольца; видно недолго после уклонения.
func evasion(ci: CanvasItem, p: Dictionary, age: float) -> void:
	var pos := Vector2(p["x"], p["y"])
	var r := float(p["r"])
	var k := clampf(age / 0.45, 0.0, 1.0)
	for i in 2:
		var q := minf(1.0, k - i * 0.18)
		if q <= 0:
			continue
		Fx._ring(ci, pos, r + 4 + q * (r + 14), Fx.with_a(Color8(120, 225, 255), 170 * (1 - q)), 2)


# Кусок ледяной тропы: льдинка с трещинами и бликом; появляется — растёт, тает — бледнеет и сжимается.
func ice_piece(ci: CanvasItem, x: float, y: float, life: float, seed: int, color: Color, max_life: float,
		radius: float) -> void:
	var P: Dictionary = fx.params("ice")
	var since := max_life - life
	var grow := minf(1.0, since / maxf(0.01, float(P.get("piece_grow", 0.25))))
	var melt := minf(1.0, life / maxf(0.01, float(P.get("piece_melt", 1.5))))
	var ice: Color = fx.rgb(P.get("ice_color"), Color8(168, 220, 255))
	var light: Color = fx.rgb(P.get("ice_light"), Color8(234, 248, 255))
	var dark: Color = fx.rgb(P.get("ice_dark"), Color8(90, 156, 210))
	var crack: Color = fx.rgb(P.get("crack_color"), Color8(255, 255, 255))
	var alpha := float(P.get("piece_alpha", 150)) * melt
	var rr := radius * (0.3 + 0.7 * grow) * (0.85 + 0.15 * melt)
	var c := Vector2(x, y)
	var n := 7
	var pts := PackedVector2Array()
	for i in n:
		var a := i * TAU / n + (seed % 5) * 0.3
		var q := rr * (0.75 + 0.25 * ((seed * 7 + i * 13) % 9) / 8.0)
		pts.append(c + Vector2(cos(a) * q, sin(a) * q * 0.8))
	Fx._poly(ci, pts, Fx.with_a(ice, alpha))
	_outline(ci, pts, Fx.with_a(dark, minf(255, alpha + 40)), 1)
	for i in [0, 2, 4]:
		ci.draw_line(c, pts[(i + seed) % n], Fx.with_a(crack, alpha * 0.8), 1)
	ci.draw_circle(c + Vector2(-rr * 0.3, -rr * 0.25), maxf(1, rr * 0.2), Fx.with_a(light, alpha * 0.9))
	if grow < 1:                                      # хруст — кристаллы торчат
		fx.star(ci, c, 6, rr * 1.3, rr * 0.7, Fx.with_a(light, 220 * (1 - grow)), seed, 1)


# Каст «Ледяной тропы»: из-под ног кругом вырастают ледяные шипы и тают; иней расходится кольцом.
func icewalk_cast(ci: CanvasItem, pos: Vector2, r: float, k: float) -> void:
	var P: Dictionary = fx.params("ice")
	var light: Color = fx.rgb(P.get("ice_light"), Color8(234, 248, 255))
	var ice: Color = fx.rgb(P.get("ice_color"), Color8(168, 220, 255))
	var dark: Color = fx.rgb(P.get("ice_dark"), Color8(90, 156, 210))
	var fade := 1 - k
	var c := pos + Vector2(0, r * 0.7)
	Fx._ellipse_ring(ci, c, r * (1 + 3 * k) / 2.0, r * (0.5 + 1.5 * k) / 2.0, Fx.with_a(ice, 120 * fade), 3)
	var n := int(P.get("walk_spikes", 10))
	var h := r * 1.1 * sin(PI * minf(1.0, k * 1.3))
	for i in n:
		var a := i * TAU / n
		var b := pos + Vector2(cos(a) * r * 1.1, r * 0.6 + sin(a) * r * 0.5)
		var tip := Vector2(b.x + cos(a) * h * 0.3, b.y - h * (0.7 + 0.3 * (i % 2)))
		var spike := PackedVector2Array([b + Vector2(-3, 0), tip, b + Vector2(3, 0)])
		Fx._poly(ci, spike, Fx.with_a(ice, 230 * fade))
		_outline(ci, spike, Fx.with_a(dark, 255 * fade), 1)
		ci.draw_line(b + Vector2(-1, 0), tip, Fx.with_a(light, 255 * fade), 1)


# Пока действует «Ледяная тропа» — у ног кружатся снежинки.
func snow_at_feet(ci: CanvasItem, pos: Vector2, r: float, time: float) -> void:
	var P: Dictionary = fx.params("ice")
	var light: Color = fx.rgb(P.get("ice_light"), Color8(234, 248, 255))
	for i in int(P.get("flakes", 4)):
		var q := fmod(time * 1.3 + i / 4.0, 1.0)
		var a := time * 3 + i * 1.7
		var c := pos + Vector2(cos(a) * r * 0.9, r * 0.8 - q * r * 0.8)
		var s := 2.0 if q < 0.6 else 1.0
		ci.draw_line(c + Vector2(-s, 0), c + Vector2(s, 0), light, 1)
		ci.draw_line(c + Vector2(0, -s), c + Vector2(0, s), light, 1)
