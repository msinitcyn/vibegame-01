# Тьма и откат: чёрная дыра, костяные руки, призрак «Отката», превращение мобов в зомби,
# «Мобы на соперника» — перенос duel/fx/darkkit.py и частей duel/fx/spells.py, duel/fx/mage.py.
extends RefCounted

const Sheets = preload("res://scripts/render/sheets.gd")
const Fx = preload("res://scripts/render/fx.gd")
const HOLE_RIM := Color8(150, 80, 220)
const BONE := Color8(225, 215, 190)
const BONE_DARK := Color8(120, 105, 85)
const HOLE_FRAMES := 16
const HOLE_CELL := 96
const HOLE_FPS := 5                 # кадров вихря в секунду; было 10 (как в pygame) — по просьбе крутится вдвое медленнее

var fx
var assets


func _init(f, a) -> void:
	fx = f
	assets = a


# Чёрная дыра: вихрь во весь круг притяжения (анимация), край круга — тонкий пунктир.
func hole(ci: CanvasItem, h: Dictionary, time: float) -> void:
	var c := Vector2(h["x"], h["y"])
	var left := float(h["life"])
	var total := float(h.get("total", left))
	var fade := clampf(minf((total - left) / 0.3, left / 0.4), 0.0, 1.0)
	var hole_r := float(h.get("r", fx.cfg("HOLE_R", 120)))     # радиус — по рангу (из снимка)
	var size := int(2 * hole_r * 1.1 * (0.6 + 0.4 * fade))
	var frame := int(time * HOLE_FPS) % HOLE_FRAMES
	var tex = Sheets.of(assets).texture("blackhole") if assets != null else null
	if tex != null and size > 0:
		var reg := Rect2((frame % 4) * HOLE_CELL, (frame / 4) * HOLE_CELL, HOLE_CELL, HOLE_CELL)
		ci.draw_texture_rect_region(tex, Rect2(c - Vector2(size, size) / 2, Vector2(size, size)), reg,
			Color(1, 1, 1, 200.0 / 255.0 * fade))
	var n := 36
	for i in range(0, n, 2):                        # граница притяжения
		var a0 := i * TAU / n - time * 0.3          # пунктир края — тоже вдвое медленнее
		var a1 := a0 + PI / n
		ci.draw_line(c + Vector2(cos(a0), sin(a0)) * hole_r, c + Vector2(cos(a1), sin(a1)) * hole_r, HOLE_RIM, 1)


static func _ellipse_fill(ci: CanvasItem, c: Vector2, rx: float, ry: float, col: Color) -> void:
	var pts := PackedVector2Array()
	for i in 24:
		pts.append(c + Vector2(cos(TAU * i / 24.0) * rx, sin(TAU * i / 24.0) * ry))
	Fx._poly(ci, pts, col)


# Кость с тёмной обводкой.
static func _bone(ci: CanvasItem, a: Vector2, b: Vector2, w: float) -> void:
	ci.draw_line(a, b, Fx.INK, w + 3)
	ci.draw_line(a, b, BONE, w)


# Сустав руки: плечо (из земли), локоть, кисть. grab = [tx, ty, g] — тянется к магу, g 0..1.
static func _arm(x: float, y: float, k: float, grab, seed: float, time: float) -> Array:
	var rise := 30 * k
	var sway := sin(time * 2.2 + seed)
	var elbow := Vector2(x + 6 * sway, y - rise * 0.55)
	var wrist := Vector2(x + 3 * sin(time * 1.7 + seed * 2), y - rise)
	if grab != null:
		var tx: float = grab[0]
		var ty: float = grab[1]
		var g := minf(1.0, float(grab[2]))
		var foot := Vector2(tx, ty + 12)            # хватает за щиколотки
		var bend := Vector2(x + (foot.x - x) * 0.45, minf(y, foot.y) - 16)
		elbow = elbow + (bend - elbow) * g
		wrist = wrist + (foot - wrist) * g
	return [Vector2(x, y + 4), elbow, wrist]


# Четыре пальца по две фаланги и большой: curl 0 — растопырены, 1 — сжаты в кулак-захват.
static func _fingers(ci: CanvasItem, wrist: Vector2, base_ang: float, curl: float, length: float) -> void:
	for i in 4:
		var a := base_ang + (i - 1.5) * (0.42 - 0.22 * curl)
		var knuckle := wrist + Vector2(cos(a), sin(a)) * length * 0.55
		var a2 := a + curl * 1.6 * (1 if i >= 2 else -1) * 0.9 + curl * 0.6
		var tip := knuckle + Vector2(cos(a2), sin(a2)) * length * 0.5
		_bone(ci, wrist, knuckle, 2)
		_bone(ci, knuckle, tip, 2)
		ci.draw_circle(tip, 1, BONE_DARK)
	var a3 := base_ang + 1.3 - curl * 0.9
	_bone(ci, wrist, wrist + Vector2(cos(a3), sin(a3)) * length * 0.6, 2)


# Одна рука: яма в земле, кость до локтя, предплечье, кисть.
func _hand(ci: CanvasItem, x: float, y: float, k: float, grab, seed: float, time: float, fingers := true) -> void:
	_ellipse_fill(ci, Vector2(x, y + 7), 16, 5.5, Color8(30, 22, 16))
	var arm: Array = _arm(x, y, k, grab, seed, time)
	var shoulder: Vector2 = arm[0]
	var elbow: Vector2 = arm[1]
	var wrist: Vector2 = arm[2]
	_bone(ci, shoulder, elbow, 5)
	_bone(ci, elbow, wrist, 4)
	ci.draw_circle(elbow, 5, Fx.INK)
	ci.draw_circle(elbow, 3, BONE)
	if k < 0.6 or not fingers:
		return
	var ang := (wrist - elbow).angle()
	var curl := 0.25 + 0.25 * sin(time * 3 + seed)
	if grab != null:
		curl = minf(1.0, float(grab[2]) * 3)
	_fingers(ci, wrist, ang, curl, 14)


# Поле костяных рук: круг треснувшей земли и руки (схватившие рисуются поверх мага — grips).
func hands(ci: CanvasItem, f: Dictionary, time: float) -> void:
	var left := float(f["life"])
	var total := float(f.get("total", left))
	var k := minf(1.0, minf((total - left) / 0.35, maxf(0.0, left) / 0.3))
	var c := Vector2(f["x"], f["y"])
	var hands_r := float(f.get("r", fx.cfg("HANDS_R", 90)))
	ci.draw_circle(c, hands_r, Color(40.0 / 255, 30.0 / 255, 20.0 / 255, 60.0 / 255 * k))
	Fx._ring(ci, c, hands_r, Fx.with_a(BONE_DARK, 120 * k), 2)
	for i in f.get("hands", []).size():
		var h: Array = f["hands"][i]
		var grab = [h[2], h[3], float(h[4]) / 0.15] if h.size() > 2 else null
		_hand(ci, h[0], h[1], k, grab, i * 1.7, time, grab == null)


# Схватившая рука: предплечье и пальцы поверх мага — сжимают его ноги.
func grips(ci: CanvasItem, f: Dictionary, time: float) -> void:
	for i in f.get("hands", []).size():
		var h: Array = f["hands"][i]
		if h.size() <= 2:
			continue
		var grab = [h[2], h[3], float(h[4]) / 0.15]
		var arm: Array = _arm(h[0], h[1], 1.0, grab, i * 1.7, time)
		var wrist: Vector2 = arm[2]
		var curl := minf(1.0, float(grab[2]) * 3)
		for side in [-1, 1]:                        # пальцы обхватывают ноги с двух сторон
			_fingers(ci, wrist + Vector2(side * 5, 0), -PI / 2.0 + side * (1.0 - 0.6 * curl), curl, 15)


# «Откат»: куда маг вернётся — полупрозрачный круг его цвета со стрелкой-часами.
func ghost(ci: CanvasItem, p: Dictionary, color: Color, time: float) -> void:
	var c := Vector2(p["ghost"][0], p["ghost"][1])
	var r := float(p.get("r", 14))
	ci.draw_circle(c, r, Fx.with_a(color, 50))
	var n := 16
	for i in range(0, n, 2):
		var a0 := i * TAU / n + time
		var a1 := a0 + PI / n
		ci.draw_line(c + Vector2(cos(a0), sin(a0)) * r, c + Vector2(cos(a1), sin(a1)) * r,
			Fx.with_a(color, 170), 2)
	var a := -time * 2
	ci.draw_line(c, c + Vector2(cos(a), sin(a)) * r * 0.7, Fx.with_a(Color8(255, 255, 255), 170), 2)


# Превращение в зомби, k — 0..1: руны цвета хозяина на земле и зелёный туман из-под моба.
func zombie_rise(ci: CanvasItem, pos: Vector2, r: float, k: float, owner_color: Color) -> void:
	var P: Dictionary = fx.params("zombie")
	var n := int(P.get("rune_count", 6))
	var rr := r * float(P.get("rune_radius", 1.3))
	var alpha := 255.0 * minf(1.0, k * 4) * (1 - maxf(0.0, k - 0.7) / 0.3)
	Fx._ellipse_ring(ci, pos, rr, rr * 0.5, Fx.with_a(owner_color, alpha / 2), 2)
	var turn := k * 2.0
	for i in n:                                     # руны — короткие черты-закорючки по кругу
		var a := turn + i * TAU / n
		var at := pos + Vector2(cos(a) * rr, sin(a) * rr * 0.5)
		ci.draw_line(at + Vector2(-3, -3), at + Vector2(3, -3), Fx.with_a(owner_color, alpha), 2)
		ci.draw_line(at + Vector2(0, -3), at + Vector2(2 if i % 2 else -2, 3), Fx.with_a(owner_color, alpha), 2)


# Зелёный туман, поднимающийся из-под моба (поверх спрайта).
func zombie_mist(ci: CanvasItem, pos: Vector2, r: float, k: float) -> void:
	var P: Dictionary = fx.params("zombie")
	var mist: Color = fx.rgb(P.get("mist_color"), Color8(120, 220, 90))
	var n := int(P.get("mist_puffs", 10))
	for i in n:
		var q := fmod(k * 1.6 + i / float(n), 1.0)  # каждый клубок поднимается снизу вверх
		var at := pos + Vector2(sin(i * 2.1 + k * 6) * r * 0.7, r * (1.0 - 2.0 * q))
		var a := 150.0 * sin(PI * q) * (1 - k * 0.6)
		ci.draw_circle(at, maxf(2, r * 0.35 * (0.6 + q)), Fx.with_a(mist, maxf(0, a)))


# Белый флажок над успокоенным мобом: поднимается, развевается, тает.
func peace_flag(ci: CanvasItem, x: float, y: float, k: float, time: float) -> void:
	var alpha := 255.0 * minf(1.0, (1 - k) * 2.5)
	var rise := Fx.ease_out(minf(1.0, k * 4)) * 6
	var base := Vector2(x, y - 34 - rise)
	ci.draw_line(base + Vector2(0, 26), base + Vector2(0, -8), Fx.with_a(Fx.INK, alpha), 3)
	ci.draw_line(base + Vector2(0, 26), base + Vector2(0, -8), Fx.with_a(Color8(200, 170, 120), alpha), 1)
	var wave := sin(time * 9) * 2
	var pts := PackedVector2Array([base + Vector2(1, -8), base + Vector2(16, -6 + wave),
		base + Vector2(16, 3 + wave), base + Vector2(1, 1)])
	Fx._poly(ci, pts, Fx.with_a(Fx.INK, alpha))
	var inner := PackedVector2Array([base + Vector2(2, -7), base + Vector2(15, -5 + wave),
		base + Vector2(15, 2 + wave), base + Vector2(2, 0)])
	Fx._poly(ci, inner, Fx.with_a(Color8(250, 250, 245), alpha))


# «Мобы на соперника»: тёмные струйки втягиваются в моба, глаза загораются, стрелки — куда идёт.
func mobswap(ci: CanvasItem, pos: Vector2, r: float, k: float, direction, caster_color: Color, time: float) -> void:
	var P: Dictionary = fx.params("mobswap")
	var smoke: Color = fx.rgb(P.get("smoke_color"), Color8(96, 40, 150))
	var light := Color(minf(1, caster_color.r * 0.5 + 0.5), minf(1, caster_color.g * 0.5 + 0.5),
		minf(1, caster_color.b * 0.5 + 0.5))
	var n := int(P.get("wisps", 7))
	var pull := float(P.get("pull_time", 0.4))
	if k < pull + 0.15:                              # струйки тьмы скручиваются в моба
		var q := minf(1.0, k / pull)
		var a := 220.0 * (1 - maxf(0.0, k - pull) / 0.15)
		for i in n:
			var ang := i * TAU / n + q * 4.0
			for j in 4:                              # хвост струйки — несколько клубков
				var d := r * (2.6 - 1.7 * Fx.ease_out(q)) + j * 5
				var aj := ang - j * 0.22
				var at := pos + Vector2(cos(aj) * d, sin(aj) * d)
				ci.draw_circle(at, maxf(2, 7 - j), Fx.with_a(smoke, maxf(0, a - j * 45)))
				if j == 0:
					ci.draw_circle(at, 2, Fx.with_a(light, a))
	var glow := 150.0 * sin(PI * minf(1.0, k * 1.3))
	if glow > 0:
		ci.draw_circle(pos, r * 1.5, Fx.with_a(smoke, glow / 2))
		ci.draw_circle(pos, r * 1.5, Fx.with_a(light, glow))
	if direction != null and k > 0.25:              # стрелки — куда теперь идёт
		var q := (k - 0.25) / 0.75
		var dir := Vector2(cos(direction), sin(direction))
		var nrm := Vector2(-dir.y, dir.x)
		for i in 3:
			var d := r + 8 + Fx.ease_out(q) * r * 2.2 + i * 11
			var a := 255.0 * (1 - q) * (1 - i * 0.25)
			if a <= 0:
				continue
			var tip := pos + dir * d
			var pts := [tip - dir * 11 + nrm * 10, tip, tip - dir * 11 - nrm * 10]
			ci.draw_polyline(PackedVector2Array(pts), Fx.with_a(Fx.INK, a), 8)
			ci.draw_polyline(PackedVector2Array(pts), Fx.with_a(light, a), 4)
	if k > 0.2 and k < 0.95:                        # глаза загораются цветом Тьмы
		var e := sin(PI * (k - 0.2) / 0.75)
		var flick := 0.75 + 0.25 * sin(time * 30)
		for sx in [-1, 1]:
			var at := pos + Vector2(sx * r * 0.28, -r * 0.18)
			ci.draw_circle(at, maxf(4, r * 0.3), Fx.with_a(light, 150 * e * flick))
			ci.draw_circle(at, maxf(2, r * 0.13), Fx.with_a(Color8(255, 240, 255), 255 * e))
