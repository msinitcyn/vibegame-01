# Земля: «Твёрдая почва», «Кража скорости», «Толчки», терновник и трент-часовой —
# перенос duel/fx/earth.py и duel/fx/spells.py (draw_thorns, _bush), плюс часовой из duel/render.py.
extends RefCounted

const Sheets = preload("res://scripts/render/sheets.gd")
const Fx = preload("res://scripts/render/fx.gd")
const SEED := Color8(255, 220, 90)          # SEED_COLOR (плоды-точки жизни)

var fx
var assets


func _init(f, a) -> void:
	fx = f
	assets = a


static func _ellipse_fill(ci: CanvasItem, c: Vector2, rx: float, ry: float, color: Color) -> void:
	var pts := PackedVector2Array()
	for i in 24:
		pts.append(c + Vector2(cos(TAU * i / 24.0) * rx, sin(TAU * i / 24.0) * ry))
	Fx._poly(ci, pts, color)


static func _ring(ci: CanvasItem, c: Vector2, r: float, color: Color, width: float) -> void:
	if r > 0:
		ci.draw_arc(c, r - width / 2.0, 0, TAU, maxi(12, int(r)), color, width)


# «Твёрдая почва»: под магом круглая каменная плита, вокруг ходят камешки; в начале — плита поднимается.
func firmground(ci: CanvasItem, pos: Vector2, r: float, since: float, time: float) -> void:
	var P: Dictionary = fx.params("earth")
	var stone: Color = fx.rgb(P.get("stone"), Color8(150, 124, 88))
	var dark: Color = fx.rgb(P.get("stone_dark"), Color8(86, 66, 42))
	var rise := minf(1.0, since / 0.35)
	var pr := r * 1.35 * (0.6 + 0.4 * Fx.ease_out(rise))
	ci.draw_circle(pos, pr + 2, Fx.with_a(Fx.INK, 160 * rise))
	ci.draw_circle(pos, pr, Fx.with_a(dark, 200 * rise))
	_ring(ci, pos, maxf(1, pr - 3), Fx.with_a(stone, 230 * rise), 2)
	var n := int(P.get("pebbles", 5))
	for i in n:                                   # камешки кружат вокруг мага
		var a := time * 2.4 + i * TAU / n
		var c := pos + Vector2(cos(a) * r * 1.6, sin(a) * r * 1.6)
		var s := maxf(2, r * (0.16 + 0.05 * sin(i * 2.1)))
		ci.draw_circle(c, s + 1, Fx.with_a(Fx.INK, 200))
		ci.draw_circle(c, s, stone if i % 2 else dark)
	if since < 0.5:                               # пыль, пока плита поднимается
		var q := since / 0.5
		for i in 8:
			var a := i * PI / 4.0 + 0.2
			var d := r * (1.2 + 1.2 * q)
			ci.draw_circle(pos + Vector2(cos(a) * d, sin(a) * d), 3 + 4 * q, Fx.with_a(stone, 150 * (1 - q)))


# «Кража скорости» у Земли: зелёные полосы ветра позади и искры у ног.
func quickstep(ci: CanvasItem, pos: Vector2, r: float, time: float, facing: int) -> void:
	var P: Dictionary = fx.params("earth")
	var col: Color = fx.rgb(P.get("steal"), Color8(130, 220, 120))
	var back := -facing
	for i in 4:
		var q := fmod(time * 3.0 + i / 4.0, 1.0)
		var y := pos.y - r * 0.5 + i * r * 0.35
		var x0 := pos.x + back * r * (0.7 + q * 0.6)
		var ln := r * (0.9 - q * 0.5)
		ci.draw_line(Vector2(x0, y), Vector2(x0 + back * ln, y), Fx.with_a(col, 220 * (1 - q)), 2)


# «Кража скорости» у соперника: маг вязнет — круг бурой грязи и капли, тянущиеся вниз.
func sapped(ci: CanvasItem, pos: Vector2, r: float, time: float) -> void:
	var P: Dictionary = fx.params("earth")
	var mud: Color = fx.rgb(P.get("mud"), Color8(118, 86, 50))
	var rr := r * 1.3
	ci.draw_circle(pos, rr, Fx.with_a(mud, 130))
	_ring(ci, pos, rr, Fx.with_a(Fx.INK, 160), 2)
	for i in 6:                                   # грязь налипает и тянется вниз
		var q := fmod(time * 1.2 + i / 6.0, 1.0)
		var a := i * PI / 3.0 + 0.5
		var b := pos + Vector2(cos(a) * rr, sin(a) * rr)
		ci.draw_line(b, b + Vector2(0, q * r * 0.5), Fx.with_a(mud, 220 * (1 - q)), 3)


# В момент «Кражи скорости» искорки летят от соперника к Земле; k — 0..1.
func steal_stream(ci: CanvasItem, src: Vector2, dst: Vector2, k: float, color: Color) -> void:
	for i in 10:
		var q := k * 1.6 - i * 0.06
		if q <= 0 or q >= 1:
			continue
		var e := Fx.ease_out(q)
		var bend := sin(PI * e) * 30 * (1 if i % 2 else -1)
		var dv := dst - src
		var d := maxf(1.0, dv.length())
		var at := src + dv * e + Vector2(-dv.y, dv.x) / d * bend
		ci.draw_circle(at, 4, Fx.INK)
		ci.draw_circle(at, 3, color)


# «Толчки»: (номер толчка, сколько прошло с его начала) по оставшемуся времени эффекта.
func quake_phase(left: float) -> Array:
	var duration := float(fx.cfg("DURATION", {}).get("quake", 3.0))
	var every := float(fx.cfg("QUAKE_EVERY", 0.9))
	var pulses := int(fx.cfg("QUAKE_PULSES", 3))
	var since := maxf(0.0, duration - left)
	var n := mini(pulses - 1, int(since / every))
	return [n, since - n * every]


# Сдвиг мага по x во время толчка — его трясёт.
func shake(left: float, time: float) -> int:
	var ph: Array = quake_phase(left)
	var t: float = ph[1]
	var stun := float(fx.cfg("QUAKE_STUN", 0.35))
	if t >= stun:
		return 0
	return int(3 * sin(time * 70) * (1 - t / stun))


# «Толчки» на сопернике: круг трещин, ударная волна, камни и звёздочки оглушения.
func quake(ci: CanvasItem, pos: Vector2, r: float, left: float, time: float) -> void:
	var P: Dictionary = fx.params("earth")
	var crack: Color = fx.rgb(P.get("crack"), Color8(236, 176, 90))
	var stone: Color = fx.rgb(P.get("stone"), Color8(150, 124, 88))
	var ph: Array = quake_phase(left)
	var n: int = ph[0]
	var t: float = ph[1]
	var pulses := int(fx.cfg("QUAKE_PULSES", 3))
	var rr := r * 1.6
	_ring(ci, pos, rr, Fx.with_a(crack, 90), 2)
	for i in pulses:                              # сколько толчков осталось — точки на круге
		var a := PI * (1.25 + 0.25 * i)
		var on: bool = i > n or (i == n and t < float(fx.cfg("QUAKE_STUN", 0.35)))
		ci.draw_circle(pos + Vector2(cos(a) * rr, sin(a) * rr), 3, Fx.with_a(crack if on else Color8(90, 70, 50), 230))
	var stun := float(fx.cfg("QUAKE_STUN", 0.35))
	if t < stun + 0.35:                           # толчок: волна, трещины, камни
		var q := minf(1.0, t / (stun + 0.35))
		var w := rr * (0.5 + 1.4 * Fx.ease_out(q))
		_ring(ci, pos, w, Fx.with_a(crack, 255 * (1 - q)), maxf(1, 5 * (1 - q)))
		for i in 6:                               # трещины от мага во все стороны
			var a := i * PI / 3.0 + n
			var pts := PackedVector2Array()
			pts.append(pos + Vector2(cos(a) * r * 0.8, sin(a) * r * 0.8))
			for j in range(1, 4):
				var d := r * 0.8 + rr * j / 3.0 * minf(1.0, q * 2.5)
				var aj := a + 0.25 * (-1 if j % 2 else 1)
				pts.append(pos + Vector2(cos(aj) * d, sin(aj) * d))
			ci.draw_polyline(pts, Fx.with_a(Fx.INK, 230 * (1 - q)), 4)
			ci.draw_polyline(pts, Fx.with_a(crack, 255 * (1 - q)), 2)
		for i in 5:                               # камни разлетаются и падают
			var a := i * TAU / 5.0 + n
			var d := r * (1.1 + 0.6 * minf(1.0, q * 1.4))
			var h := sin(PI * minf(1.0, q * 1.4)) * r * 0.6
			var c := pos + Vector2(cos(a) * d, sin(a) * d - h)
			ci.draw_circle(c, 4, Fx.with_a(Fx.INK, 220))
			ci.draw_circle(c, 3, stone)
	if t < stun:                                  # оглушён — звёздочки над головой
		for i in 3:
			var a := time * 6 + i * TAU / 3.0
			fx.star(ci, pos + Vector2(cos(a) * r * 0.7, -r * 1.25 + sin(a) * r * 0.2), 4, 4, 0,
				Color8(255, 236, 150), time * 4, 1)


# Один куст терновника: кривые ветки с шипами, редкие листья и ягоды (spells._bush). base — низ по центру.
func _bush(ci: CanvasItem, seed: int, size: float, colors: Array, base: Vector2, scale: float) -> void:
	var branch: Color = colors[0]
	var light: Color = colors[1]
	var thorn: Color = colors[2]
	var leaf: Color = colors[3]
	var berry: Color = colors[4]
	var rnd := func(k: int) -> float:
		return ((seed * 9301 + k * 49297) % 233280) / 233280.0
	var tips := []
	var n := 5 + int(rnd.call(1) * 3)
	for i in n:
		var ang: float = -PI / 2.0 + (i - (n - 1) / 2.0) * 0.42 + (rnd.call(i + 10) - 0.5) * 0.5
		var x: float = (rnd.call(i + 20) - 0.5) * size * 0.3
		var length: float = size * (0.55 + 0.6 * rnd.call(i + 30))
		var pts := PackedVector2Array()
		var y := 0.0
		pts.append(base + Vector2(x, y) * scale)
		for seg in 3:                             # кривая ветка из трёх отрезков
			ang += (rnd.call(i * 7 + seg + 40) - 0.5) * 0.9
			x += cos(ang) * length / 3
			y += sin(ang) * length / 3
			pts.append(base + Vector2(x, y) * scale)
		ci.draw_polyline(pts, Fx.INK, 5)
		ci.draw_polyline(pts, branch, 3)
		var hi := PackedVector2Array()
		for k in range(1, pts.size()):
			hi.append(pts[k] - Vector2(1, 0))
		ci.draw_polyline(hi, light, 1)
		for j in range(1, 4):                     # шипы поперёк ветки
			var a0 := pts[j - 1]
			var a1 := pts[j]
			var mid := (a0 + a1) / 2.0
			var dv := a1 - a0
			var d := maxf(1.0, dv.length())
			var side := 1.0 if (i + j) % 2 else -1.0
			var nrm := Vector2(-dv.y / d, dv.x / d) * side
			ci.draw_line(mid, mid + nrm * 4 * scale + dv / d * 2 * scale, thorn, 1)
		tips.append(pts[pts.size() - 1])
		if rnd.call(i + 60) < 0.5:                # шип на конце
			ci.draw_line(pts[pts.size() - 1],
				pts[pts.size() - 1] + Vector2(cos(ang), sin(ang)) * 4 * scale, thorn, 1)
	for k in tips.size():
		var at: Vector2 = tips[k]
		if rnd.call(k + 80) < 0.45:               # редкие тёмные листья
			ci.draw_circle(at, 3, Fx.INK)
			ci.draw_circle(at, 2, leaf)
		elif rnd.call(k + 90) < 0.35:             # кроваво-красные ягоды
			ci.draw_circle(at, 3, Fx.INK)
			ci.draw_circle(at, 2, berry)


# Стена деревьев: терновник вдоль отрезка; кусты вырастают из земли и вянут от мага к концу.
func thorns(ci: CanvasItem, t: Dictionary, time: float, bodies: Array = []) -> void:
	var P: Dictionary = fx.params("thorns")
	var colors := [fx.rgb(P.get("branch_color"), Color8(42, 26, 20)),
		fx.rgb(P.get("branch_light"), Color8(74, 48, 34)),
		fx.rgb(P.get("thorn_color"), Color8(210, 195, 165)),
		fx.rgb(P.get("leaf_color"), Color8(44, 58, 30)),
		fx.rgb(P.get("berry_color"), Color8(154, 20, 32))]
	var dirt: Color = fx.rgb(P.get("dirt_color"), Color8(58, 42, 28))
	var a := float(t["angle"])
	var tree_w := float(fx.cfg("TREE_W", 26))
	var speed := float(fx.cfg("TREE_SPEED", 2000))
	var tree_time := float(fx.cfg("TREE_TIME", 8))
	var length := float(t["len"])
	var start := float(t.get("start", 0))
	var life = t.get("life")
	var elapsed := tree_time - float(life) if life != null else tree_time
	var grow_t := maxf(0.01, float(P.get("grow_time", 0.3)))
	var bush_tex: Texture2D = assets.texture("sprites/thorn_bush.png") if assets != null else null
	if bush_tex != null:
		_thorns_sprites(ci, t, time, bush_tex, dirt, tree_w, speed, tree_time, grow_t, bodies)
		return
	var step := tree_w * float(P.get("spacing", 0.8))
	var i := 0
	var d := 0.0
	while d <= length:
		var age := maxf(0.0, elapsed - d / speed) if life != null else grow_t
		var g := minf(1.0, age / grow_t)
		if d < start:
			g = 0.0                               # уже исчез
		elif start > 0 and d < start + tree_w:
			g = minf(g, (d - start) / tree_w)     # вянет
		if g > 0.05:
			var at := Vector2(t["x"] + cos(a) * d, t["y"] + sin(a) * d)
			var seed := (int(t.get("id") or 0) * 31 + i) % 6
			var size := tree_w * 1.1
			var k := 0.3 + 0.7 * g + 0.15 * sin(minf(1.0, g) * PI)
			_ellipse_fill(ci, at + Vector2(0, tree_w * 0.25), size * 0.6, size * 0.175, dirt)
			_bush(ci, seed, size, colors, at + Vector2(0, tree_w * 0.45), k)
			if g < 1:                             # комья земли летят из-под куста
				for j in 3:
					var ang := -PI / 2.0 + (j - 1) * 0.9
					var p := at + Vector2(cos(ang) * 12 * g, tree_w * 0.3 + sin(ang) * 14 * g + 20 * g * g)
					ci.draw_circle(p, 2, dirt)
		d += step
		i += 1


# Терновник на спрайтах (sprites/thorn_bush.png — 8 кадров 64×64: 0 — куст целиком, 7 — кучка земли; RD:
# куст засыхает и уходит в землю). Рост — кадры задом наперёд, увядание — по порядку. Кусты в два ряда
# в один ряд (клетка — один к одному, рисунок не мылится), ближние перекрывают дальние; чуть качаются. Кто проходит
# сквозь стену (bodies из field_view) — кусты рядом раздвигаются вдоль стены и отклоняются; враг ещё и колется:
# летят листья и щепки, на нём мелькают уколы.
const BUSH_FRAMES := 8
const BUSH_CELL := 64.0
const BUSH_FOOT := 53.0                   # нижний ряд куста в клетке (assets/art_src/thorns/bush_v1_pad.png)
const BUSH_PART := 12.0                   # насколько кусты раздвигаются перед тем, кто проходит, пикс


func _thorns_sprites(ci: CanvasItem, t: Dictionary, time: float, tex: Texture2D, dirt: Color, tree_w: float,
		speed: float, tree_time: float, grow_t: float, bodies: Array = []) -> void:
	var a := float(t["angle"])
	var dir := Vector2(cos(a), sin(a))
	var side := Vector2(-dir.y, dir.x)
	var length := float(t["len"])
	var start := float(t.get("start", 0))
	var life = t.get("life")
	var elapsed := tree_time - float(life) if life != null else tree_time
	var id := int(t.get("id") or 0)
	var step := tree_w * 0.7
	var origin := Vector2(t["x"], t["y"])
	var inside := []                                  # кто в стене: [где, радиус, враг, идёт]
	for b in bodies:
		var q: Vector2 = b[0] - origin
		var along := q.dot(dir)
		if along > -b[1] and along < length + b[1] and absf(q.dot(side)) < tree_w / 2.0 + float(b[1]):
			inside.append(b)
	var bushes := []
	var i := 0
	var d := 0.0
	while d <= length:
		var age := maxf(0.0, elapsed - d / speed) if life != null else grow_t
		var g := minf(1.0, age / grow_t)
		if d < start:
			g = 0.0                                   # уже ушёл в землю
		elif start > 0 and d < start + tree_w * 2.0:
			g = minf(g, (d - start) / (tree_w * 2.0))  # вянет
		if life != null and float(life) < 0.6:
			g = minf(g, float(life) / 0.6)             # конец — все уходят в землю
		if g > 0.0:
			var h := absf(sin(float(id * 131 + i * 17) * 12.9898)) # 0..1 на куст
			var off := (h - 0.5) * 4.0
			var at := Vector2(t["x"], t["y"]) + dir * d + side * off
			bushes.append([at.y, at, g, h, i])
		d += step
		i += 1
	bushes.sort_custom(func(p, q): return p[0] < q[0])
	# низ куста — на линии ног мага (units.gd waterline: 0.42 размера спрайта ниже центра), а не на его центре
	var foot := 0.42 * roundf(float(fx.cfg("BASE_RADIUS", 14)) * 2.0 * 1.15)
	for b in bushes:                                  # земля — под всеми кустами
		_ellipse_fill(ci, b[1] + Vector2(0, foot - 1.0), tree_w * 0.75, tree_w * 0.22, dirt)
	for b in bushes:
		var at: Vector2 = b[1]
		var g: float = b[2]
		var h: float = b[3]
		var frame := clampi(int(round((1.0 - g) * (BUSH_FRAMES - 1))), 0, BUSH_FRAMES - 1)
		var size := BUSH_CELL
		var sway := sin(time * 1.7 + float(b[4]) * 0.9) * 0.04 * g
		var base := at + Vector2(0, foot)                         # куст стоит на земле: его низ — здесь
		for body in inside:                                       # кто-то продирается рядом
			var dv: Vector2 = at - body[0]
			var reach := float(body[1]) + tree_w * 0.8
			if dv.length() > reach:
				continue
			var k := 1.0 - dv.length() / reach
			var away := 1.0 if dv.dot(dir) >= 0.0 else -1.0       # по какую сторону вдоль стены
			base += dir * away * BUSH_PART * k                    # раздвигаются, пропуская
			sway += away * signf(dir.x if absf(dir.x) > 0.2 else 1.0) * 0.3 * k
			if body[2] and body[3]:                               # враг продирается — куст ещё и дёргается
				sway += sin(time * 38.0 + float(b[4]) * 2.1) * 0.08 * k
		ci.draw_set_transform(base, sway, Vector2(-1.0 if h > 0.5 else 1.0, 1.0))
		ci.draw_texture_rect_region(tex, Rect2(-size / 2.0, -BUSH_FOOT * size / BUSH_CELL, size, size),
			Rect2(frame * BUSH_CELL, 0, BUSH_CELL, BUSH_CELL))
	ci.draw_set_transform(Vector2.ZERO)
	var leaf := Color8(52, 74, 36)
	var chip := Color8(120, 86, 58)
	for body in inside:                               # враг в кустах: летят листья и щепки, мелькают уколы
		if not body[2]:
			continue
		var pos: Vector2 = body[0]
		var r := float(body[1])
		for n in (7 if body[3] else 3):
			var ph := fposmod(time * 1.4 + n * 0.37, 1.0)
			var ang := float(n) * 2.4 + floorf(time * 1.4 + n * 0.37) * 1.3
			var p := pos + Vector2(cos(ang), -0.6) * r * (0.6 + ph) + Vector2(0, ph * ph * 18.0 - r * 0.4)
			ci.draw_rect(Rect2(p.round(), Vector2(3, 2)), Color(leaf if n % 3 else chip, 1.0 - ph))
		var tick := int(time * 10.0)
		for n in 2:                                   # уколы: короткие светлые черточки с красным
			var h := absf(sin(float(tick * 7 + n * 13) * 12.9898))
			var ang := h * TAU
			var p := pos + Vector2(cos(ang), sin(ang)) * r * 0.7
			var e := Vector2(cos(ang + 0.8), sin(ang + 0.8)) * 5.0
			ci.draw_line(p - e, p + e, Color8(235, 225, 200), 1.0)
			ci.draw_rect(Rect2((p + e).round(), Vector2(2, 2)), Color8(170, 24, 36))


# Лесной страж — трент, вросший корнями: кольцо хозяина, дыхание кроны, точки жизни, мигание перед концом.
const THROW_CELL := 64
# Кадр броска (лист treant_throw — 6 кадров цикла броска; камень вылетает на кадре THROW_RELEASE). Пока цель на
# дальности (снимок armed) — цикл целиком за паузу между бросками, привязан к броску (since — с прошлого);
# цели нет — стоит (кадр 0).
const THROW_FRAMES := 6
const THROW_RELEASE := 2
func throw_frame(st: Dictionary) -> int:
	var every := float(fx.cfg("SENTRY_EVERY", 0.8))
	var since := float(st.get("since", 1.0))
	if not st.get("armed") and since >= every:
		return 0
	var d := every / THROW_FRAMES
	return (THROW_RELEASE + int(fposmod(since, every) / d)) % THROW_FRAMES


# Камень трента в полёте: крутится, с тенью.
func rock(ci: CanvasItem, pos: Vector2, id: int, time: float) -> void:
	var tex = Sheets.of(assets).texture("treant_rock") if assets != null else null
	if tex == null:
		ci.draw_circle(pos, 4, SEED)
		return
	var s := Vector2(tex.get_width(), tex.get_height())
	ci.draw_set_transform(pos, time * 14.0 + id, Vector2.ONE)
	ci.draw_texture_rect(tex, Rect2(-s / 2, s), false)
	ci.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)


func sentry(ci: CanvasItem, st: Dictionary, color: Color, time: float) -> void:
	var life := float(st.get("life", 1))
	if life < 1 and int(life * 8) % 2 == 0:
		return
	var c := Vector2(st["x"], st["y"])
	var r := float(fx.cfg("SENTRY_R", 15))
	var white: bool = float(st.get("flash", 0)) > 0
	_ellipse_fill(ci, c + Vector2(0, r * 0.5), r, r * 0.35, Color8(16, 12, 20))
	Fx._ellipse_ring(ci, c + Vector2(0, r * 0.5), r + 2, r * 0.35 + 2, color, 3)
	var h := r * 3.0 * (1 + 0.03 * sin(time * 2.5 + c.x))
	var w := r * 3.0
	var tex = Sheets.of(assets).texture("treant_throw_white" if white else "treant_throw") if assets != null else null
	if tex != null:                         # бросок камня: кадры листа treant_throw (смотрит влево — зеркалим на цель)
		var frame := throw_frame(st)
		var flip := 1.0 if int(st.get("face", 1)) < 0 else -1.0          # в листе смотрит влево: враг справа — отражён
		ci.draw_set_transform(Vector2(c.x, 0), 0, Vector2(flip, 1))
		ci.draw_texture_rect_region(tex, Rect2(-w / 2, c.y + r * 0.95 - h, w, h),
			Rect2(frame * THROW_CELL, 0, THROW_CELL, THROW_CELL))
		ci.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
	for i in int(st.get("hp", 0)):
		ci.draw_circle(Vector2(c.x - 8 + i * 8, c.y - r * 2.1 - 6), 3, SEED)
