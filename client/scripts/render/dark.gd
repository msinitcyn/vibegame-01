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
	var hole_r := float(h.get("r", fx.cfg("HOLE_R")))     # радиус — по рангу (из снимка)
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


# --- «Костяные руки»: спрайты рук из земли (effects/bone_hands.json, tools/hand_frames.py) ---

var _hand_sheets := {}                # номер руки -> [текстура, описание листа]


func _hand_sheet(n: int) -> Array:
	if not _hand_sheets.has(n):
		var raw: PackedByteArray = assets.bytes("sprites/bone_hand%d.json" % n)
		var meta = JSON.parse_string(raw.get_string_from_utf8()) if raw.size() > 0 else null
		_hand_sheets[n] = [assets.texture("sprites/bone_hand%d.png" % n), meta]
	return _hand_sheets[n]


# Вид руки: [какой лист 1|2, зеркальная ±1 — с сервера (looks), скорость вылезания — своя у руки].
func _hand_look(f: Dictionary, i: int) -> Array:
	var P: Dictionary = fx.params("bone_hands")
	var look: Array = f["looks"][i]
	return [int(look[0]), float(look[1]),
		_rand(f, i, 0, float(P["speed_min"]), float(P["speed_max"]))]


# Случайное число руки (своё у поля, руки и соли) от lo до hi: одинаково в каждом кадре.
static func _rand(f: Dictionary, i: int, salt: int, lo: float, hi: float) -> float:
	var q := float(absi(("%s|%d|%d" % [str(f.get("id", "")), i, salt]).hash()) % 1000) / 999.0
	return lo + (hi - lo) * q


# Кадр вылезания по времени t от начала: своя задержка старта (delay_max) и своя длительность каждого кадра
# (hold_min…hold_max от обычной). -1 — ещё не начала, 4 — вылезла.
func _rise_step(f: Dictionary, i: int, speed: float, t: float) -> int:
	var P: Dictionary = fx.params("bone_hands")
	t -= _rand(f, i, 1, 0.0, float(P["delay_max"]))
	if t < 0:
		return -1
	var step := 1.0 / (float(P["rise_fps"]) * speed)
	for j in 4:
		t -= step * _rand(f, i, 2 + j, float(P["hold_min"]), float(P["hold_max"]))
		if t < 0:
			return j
	return 4


# Кадр руки: вылезает (rise1…4), стоит растопыренная (open1/2), схватила — кулак (fist1/2); в конце уходит
# в землю теми же кадрами назад. "" — ещё не показалась.
func _hand_frame(f: Dictionary, i: int, speed: float, grab, time: float) -> String:
	var P: Dictionary = fx.params("bone_hands")
	var left := float(f["life"])
	var since := float(f.get("total", left)) - left
	if fx.cfg("HANDS_HIDDEN"):              # руки в земле: вылезает та, что хватает
		var rise := float(P["grave_rise"])
		if grab != null:
			var s := float(grab[2])
			if s < rise:
				return "rise%d" % (int(s / rise * 4) + 1)
			return "fist1" if s - rise < float(P["fist_time"]) * 0.5 else "fist2"
		var freed := float(f["freed"][i])
		var sink := float(P["grave_sink"])
		if freed >= 0 and freed < sink:      # отпустила — уходит обратно
			return "rise%d" % (4 - int(freed / sink * 4))
		return ""
	if grab != null:
		return "fist1" if float(grab[2]) < float(P["fist_time"]) * 0.5 else "fist2"
	var up := _rise_step(f, i, speed, since)
	var down := _rise_step(f, i, speed, left)
	var step := mini(up, down)
	if step < 0:
		return ""
	if step < 4:
		return "rise%d" % (step + 1)
	return "open%d" % ((int(time * float(P["idle_fps"])) + i) % 2 + 1)


# Нарисовать руку: низ — как стоит, верх (выше сгиба) — повёрнут на bend вокруг сгиба. part: 0 — всю, 1 — только верх.
func _draw_hand(ci: CanvasItem, f: Dictionary, i: int, grab, time: float, part := 0) -> void:
	var h: Array = f["hands"][i]
	var look := _hand_look(f, i)
	var sh := _hand_sheet(look[0])
	var tex: Texture2D = sh[0]
	var meta = sh[1]
	if tex == null or not (meta is Dictionary):
		return
	var P: Dictionary = fx.params("bone_hands")
	var cell := float(meta["size"])
	var k := float(fx.cfg("HANDS_SIZE")) / cell
	var m: float = look[1]
	var pivot := Vector2(meta["pivot"][0], meta["pivot"][1])
	var base := Vector2(meta["base"][0], meta["base"][1])
	var fr := _hand_frame(f, i, look[2], grab, time)
	if fr == "":
		return
	var col: int = meta["frames"][fr][0]
	var at := Vector2(h[0], h[1])
	var pw := at + Vector2((pivot.x - base.x) * k * m, (pivot.y - base.y) * k)
	var bend := 0.0
	if grab != null:                      # кулак — на схваченного: верх поворачивается вокруг сустава к нему
		var rest := Vector2((float(meta["fist"][0]) - pivot.x) * m, float(meta["fist"][1]) - pivot.y)
		var late := float(P["grave_rise"]) if fx.cfg("HANDS_HIDDEN") else 0.0   # из земли — гнётся, когда вылезла
		var g := clampf((float(grab[2]) - late) / float(P["fist_time"]), 0.0, 1.0)
		bend = wrapf((Vector2(grab[0], grab[1]) - pw).angle() - rest.angle(), -PI, PI) * g
	if part == 0:
		ci.draw_set_transform(at, 0.0, Vector2(k * m, k))
		ci.draw_texture_rect_region(tex, Rect2(-base.x, pivot.y - base.y, cell, cell - pivot.y),
			Rect2(col * cell, pivot.y, cell, cell - pivot.y))
	ci.draw_set_transform(pw, bend, Vector2(k * m, k))
	ci.draw_texture_rect_region(tex, Rect2(-pivot.x, -pivot.y, cell, pivot.y), Rect2(col * cell, 0, cell, pivot.y))
	ci.draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)


# Кладбище: надгробия и кресты в случайных местах поля (своё у каждого поля), дальние — раньше.
func _graveyard(ci: CanvasItem, f: Dictionary, R: float, k: float) -> void:
	if not _hand_sheets.has(0):
		var raw: PackedByteArray = assets.bytes("sprites/graveyard.json")
		_hand_sheets[0] = [assets.texture("sprites/graveyard.png"),
			JSON.parse_string(raw.get_string_from_utf8()) if raw.size() > 0 else null]
	var tex: Texture2D = _hand_sheets[0][0]
	var meta = _hand_sheets[0][1]
	if tex == null or not (meta is Dictionary):
		return
	var P: Dictionary = fx.params("bone_hands")
	var n := int(round(PI * R * R / 10000.0 * float(P["props_per_10k"])))
	var gap := float(P["props_gap"])
	var kinds: Array = meta["frames"].keys()
	var spots := []
	for t in n * 6:                          # случайные места, не теснее props_gap
		if spots.size() >= n:
			break
		var a := _rand(f, 1000 + t, 0, 0.0, TAU)
		var d := sqrt(_rand(f, 1000 + t, 1, 0.0, 1.0)) * R * 0.92
		var at := Vector2(f["x"], f["y"]) + Vector2(cos(a), sin(a)) * d
		if spots.all(func(s): return s[0].distance_to(at) >= gap):
			spots.append([at, kinds[int(_rand(f, 1000 + t, 2, 0.0, kinds.size() - 0.001))],
				-1.0 if _rand(f, 1000 + t, 3, 0.0, 1.0) < 0.5 else 1.0])
	spots.sort_custom(func(a, b): return a[0].y < b[0].y)
	var cell := float(meta["size"])
	var s := float(P["props_size"]) / cell
	var base := Vector2(meta["base"][0], meta["base"][1])
	for sp in spots:
		ci.draw_set_transform(sp[0], 0.0, Vector2(s * sp[2], s))
		ci.draw_texture_rect_region(tex, Rect2(-base, Vector2(cell, cell)),
			Rect2(float(meta["frames"][sp[1]][0]) * cell, 0, cell, cell), Color(1, 1, 1, k))
	ci.draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)


static func _grab_of(h: Array):
	return [h[2], h[3], float(h[4])] if h.size() > 2 else null


# Поле костяных рук: круг земли и руки (верх схвативших ещё раз поверх мага — grips).
func hands(ci: CanvasItem, f: Dictionary, time: float) -> void:
	var P: Dictionary = fx.params("bone_hands")
	var left := float(f["life"])
	var total := float(f.get("total", left))
	var k := minf(1.0, minf((total - left) / 0.35, maxf(0.0, left) / 0.3))
	var c := Vector2(f["x"], f["y"])
	var hands_r := float(f.get("r", fx.cfg("HANDS_R")))
	ci.draw_circle(c, hands_r, Color8(40, 30, 20, int(float(P["ground_alpha"]) * k)))
	Fx._ring(ci, c, hands_r, Fx.with_a(BONE_DARK, float(P["ring_alpha"]) * k), 2)
	_graveyard(ci, f, hands_r, k)
	var order := range(f.get("hands", []).size())
	order.sort_custom(func(a, b): return float(f["hands"][a][1]) < float(f["hands"][b][1]))   # дальние — раньше
	for i in order:
		_draw_hand(ci, f, i, _grab_of(f["hands"][i]), time)


# Схватившие руки: кулак поверх мага.
func grips(ci: CanvasItem, f: Dictionary, time: float) -> void:
	for i in f.get("hands", []).size():
		var grab = _grab_of(f["hands"][i])
		if grab != null:
			_draw_hand(ci, f, i, grab, time, 1)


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
