# Эффекты поля — перенос duel/fx/*.py (pygame) на Godot: те же числа из assets/effects/<имя>.json пакета,
# та же геометрия. Здесь: пули, попадания, горение на чужой земле, полоски жизней и маны, монеты, пачки.
#
# ci — куда рисовать (обычный слой), glow — запись для слоя со сложением цветов (glow_layer.gd; в pygame —
# BLEND_RGB_ADD): свечение света, звёзды.
extends RefCounted

const INK := Color8(16, 12, 20)            # тёмный контур (fx.INK)

var assets
var _params := {}


func _init(a) -> void:
	assets = a


# Числа эффекта (effects/<name>.json); нет файла — пусто, берутся значения по умолчанию.
func params(name: String) -> Dictionary:
	if not _params.has(name):
		var data = null
		if assets != null:
			var raw: PackedByteArray = assets.bytes("effects/%s.json" % name)
			if raw.size() > 0:
				data = JSON.parse_string(raw.get_string_from_utf8())
		_params[name] = data if data is Dictionary else {}
	return _params[name]


func cfg(key: String, default = null):
	return assets.content.get("config", {}).get(key, default) if assets != null else default


static func rgb(value, default: Color) -> Color:
	if value is String and value.begins_with("#") and value.length() >= 7:
		return Color.html(value.substr(0, 7))
	if value is Array and value.size() >= 3:
		return Color8(int(value[0]), int(value[1]), int(value[2]))
	return default


static func with_a(c: Color, a: float) -> Color:      # a — 0..255, как в pygame
	return Color(c.r, c.g, c.b, clampf(a, 0, 255) / 255.0)


static func star(ci, c: Vector2, rays: int, length: float, inner: float, color: Color,
		turn := 0.0, width := 2.0) -> void:
	for i in rays:
		var a := turn + i * TAU / rays
		var ln := length * (1.0 if i % 2 == 0 else 0.55)
		ci.draw_line(c + Vector2(cos(a), sin(a)) * inner, c + Vector2(cos(a), sin(a)) * ln, color, width)


static func _ring(ci: CanvasItem, c: Vector2, r: float, color: Color, width: float) -> void:
	if r > 0:
		ci.draw_arc(c, r - width / 2.0, 0, TAU, maxi(12, int(r)), color, width)


static func _poly(ci: CanvasItem, pts: Array, color: Color) -> void:
	var arr := PackedVector2Array(pts)
	if Geometry2D.triangulate_polygon(arr).size() > 0:
		ci.draw_colored_polygon(arr, color)


# --- пули (fx/bullets.py) ---

const STYLES := ["fire", "frost", "nature", "dark", "light", "earth", "water"]


func _style(hero) -> Array:
	var P := params("bullets")
	var style: String = hero if hero in STYLES else "frost"
	var s: Dictionary = P.get(style, {}) if P.get(style) is Dictionary else {}
	return [style, rgb(s.get("core"), Color8(255, 255, 255)), rgb(s.get("body"), Color8(200, 220, 255)),
		rgb(s.get("edge"), Color8(80, 120, 200)), int(s.get("trail", 5))]


func bullet(ci: CanvasItem, glow, x: float, y: float, angle: float, hero, time: float, seed: int, r: float) -> void:
	var st := _style(hero)
	var style: String = st[0]
	var core: Color = st[1]
	var body: Color = st[2]
	var edge: Color = st[3]
	var trail: int = st[4]
	var d := Vector2(cos(angle), sin(angle))
	var pp := Vector2(-d.y, d.x)
	var c := Vector2(x, y)
	match style:
		"fire":
			for i in range(trail, 0, -1):
				var f := float(i) / trail
				var wob := sin(time * 40 + i * 1.7 + seed) * r * 0.5 * f
				ci.draw_circle(c - d * r * 1.3 * i + pp * wob, maxf(1, int(r * (1.1 - f * 0.8))), edge if f > 0.5 else body)
			ci.draw_circle(c, r + 2, INK)
			ci.draw_circle(c, r + 1, body)
			ci.draw_circle(c + d, maxf(1, r - 1), core)
		"frost":
			for i in range(1, trail + 1):
				if (i + int(time * 20)) % 2:
					ci.draw_circle(c - d * r * 1.6 * i + pp * sin(i * 2.1 + seed) * r, 1, core)
			var L := r * 2.6
			var W := r * 1.0
			_poly(ci, [c + d * L, c + pp * W, c - d * L * 0.6, c - pp * W], INK)
			_poly(ci, [c + d * (L - 2), c + pp * (W - 1), c - d * (L * 0.6 - 2), c - pp * (W - 1)], body)
			ci.draw_line(c - d * L * 0.3, c + d * (L - 3), core, 1)
		"water":
			for i in range(1, trail + 1):
				_ring(ci, c - d * r * 1.8 * i + pp * sin(i * 2.3 + seed) * r, maxf(1, r - i / 2), body, 1)
			ci.draw_circle(c, r + 2, INK)
			ci.draw_circle(c, r + 1, body)
			ci.draw_circle(c + d, maxf(1, r - 1), core)
		"nature":
			for i in range(1, trail + 1):
				ci.draw_circle(c - d * r * 2.2 * i + pp * sin(time * 12 + i) * r, maxf(1, r - i), edge if i % 2 else body)
			var spin := time * 18 + seed
			var s := Vector2(cos(spin), sin(spin))
			var L2 := r * 2.0
			var W2 := r * 0.9
			var leaf := [c + s * L2, c + Vector2(-s.y, s.x) * W2, c - s * L2, c + Vector2(s.y, -s.x) * W2]
			_poly(ci, leaf, INK)
			var inner := []
			for q in leaf:
				inner.append((q + c) / 2.0 + (q - c) * 0.4)
			_poly(ci, inner, body)
			ci.draw_line(c - s * L2 * 0.7, c + s * L2 * 0.7, core, 1)
		"dark":
			for i in range(1, trail + 1):
				var f := float(i) / trail
				var tw := sin(time * 25 + i * 1.3 + seed) * r * 1.2 * f
				ci.draw_circle(c - d * r * 1.4 * i + pp * tw, maxf(1, int(r * (1 - f * 0.7))), edge if i % 2 else body)
			ci.draw_circle(c, r + 2, body)
			ci.draw_circle(c, r, core)
			var a := time * 10 + seed
			ci.draw_circle(c + Vector2(cos(a), sin(a)) * r * 0.5, 1, body)
		"earth":
			for i in range(1, trail + 1):
				var f := float(i) / trail
				var dx2 := sin(time * 9 + i * 1.9 + seed) * r * 0.6 * f
				ci.draw_circle(c - d * r * 1.5 * i + pp * dx2, maxf(1, int(r * (0.9 - f * 0.5))), edge if i % 2 else body)
			var spin2 := time * 14 + seed
			var pts := []
			for k in 6:
				var a2 := spin2 + k * PI / 3
				pts.append(c + Vector2(cos(a2), sin(a2)) * r * (1.25 if k % 2 else 1.0))
			var big := []
			for q in pts:
				big.append(c + (q - c) * 1.25)
			_poly(ci, big, INK)
			_poly(ci, pts, body)
			ci.draw_line(pts[0], pts[2], core, 1)
		_:                                          # свет: звезда со свечением (сложением)
			for i in range(trail, 0, -1):
				ci.draw_circle(c - d * r * 1.5 * i, maxf(1, r - 1 - i / 2), body if i % 2 else core)
			glow.draw_circle(c, r * 2.2, body * Color(0.43, 0.43, 0.43, 1))
			star(glow, c, 4, r * 3.2, 0, core, time * 8 + seed, 2)
			ci.draw_circle(c, r + 1, edge)
			ci.draw_circle(c, r, core)


# Капля «Брызг» (fx/water.draw_drop — упрощённо: капля остриём назад).
func drop(ci: CanvasItem, x: float, y: float, angle: float) -> void:
	var P := params("bullets")
	var body := rgb(P.get("water", {}).get("body") if P.get("water") is Dictionary else null, Color8(88, 216, 255))
	var c := Vector2(x, y)
	var d := Vector2(cos(angle), sin(angle))
	ci.draw_circle(c, 4, INK)
	ci.draw_circle(c, 3, body)
	ci.draw_line(c - d * 3, c - d * 8, body, 2)


func hit(ci: CanvasItem, glow, x: float, y: float, hero, on: String, age: float) -> void:
	var P := params("bullets")
	var st := _style(hero)
	var style: String = st[0]
	var core: Color = st[1]
	var body: Color = st[2]
	var edge: Color = st[3]
	var k := clampf(age / float(cfg("HIT_SHOW", 0.4)), 0, 1)
	var fade := 1 - k
	var size := float(P.get("hit_size", 16))
	var n := int(P.get("hit_particles", 8))
	var c := Vector2(x, y)
	var A := 255.0 * fade
	if on == "mirror":
		for i in 3:
			var q := minf(1.0, k * 1.6 - i * 0.2)
			if q > 0:
				var w := size * 0.5 * (0.4 + q)
				var h := size * 2.2 * (0.4 + q)
				_ellipse_ring(ci, c, w / 2, h / 2, with_a(body, 255 * (1 - q)), 2)
		star(ci, c, 4, size * (1.2 - k), 0, with_a(Color.WHITE, A), 0.4, 2)
	elif on == "shield" or on == "miss":
		var sh := rgb(P.get("shield_color"), Color8(170, 220, 255)) if on == "shield" else \
			rgb(P.get("water", {}).get("body") if P.get("water") is Dictionary else null, Color8(88, 216, 255))
		for i in 2:
			var q := minf(1.0, k * (1.5 if on == "shield" else 1.7) - i * (0.3 if on == "shield" else 0.25))
			if q > 0:
				var rr := size * (0.3 + 0.9 * q) if on == "shield" else size * (0.4 + 1.1 * q)
				_ring(ci, c, rr, with_a(sh, 255 * (1 - q)), 2)
	elif style == "fire":
		_ring(ci, c, size * (0.4 + 0.8 * k), with_a(edge, A), maxf(1, int(4 * fade)))
		ci.draw_circle(c, size * (0.3 + 0.4 * k) * fade + 1, with_a(body, A))
		ci.draw_circle(c, size * 0.3 * fade, with_a(core, A))
		for i in n:
			var a := i * TAU / n + 0.3
			var dd := size * (0.4 + 1.4 * k)
			ci.draw_circle(c + Vector2(cos(a) * dd, sin(a) * dd + 6 * k * k), 2, with_a(body, A))
	elif style == "frost":
		if k < 0.3:
			ci.draw_circle(c, size * 0.7, with_a(core, 255 * (1 - k / 0.3)))
		for i in n:
			var a := i * TAU / n
			var dd := size * (0.3 + 1.3 * k)
			var s := c + Vector2(cos(a), sin(a)) * dd
			var tip := s + Vector2(cos(a), sin(a)) * 5
			_poly(ci, [s + Vector2(-sin(a), cos(a)) * 2, tip, s + Vector2(sin(a), -cos(a)) * 2], with_a(body, A))
			ci.draw_line(s, tip, with_a(core, A), 1)
	elif style == "nature":
		_ring(ci, c, size * (0.3 + 0.8 * k), with_a(body, A * 0.6), 2)
		for i in n:
			var a := i * TAU / n + 0.5
			var dd := size * (0.3 + 1.5 * k)
			var l := c + Vector2(cos(a) * dd, sin(a) * dd + 8 * k * k)
			var s := a * 3 + k * 10
			_poly(ci, [l + Vector2(cos(s), sin(s)) * 4, l + Vector2(-sin(s), cos(s)) * 2,
				l - Vector2(cos(s), sin(s)) * 4, l + Vector2(sin(s), -cos(s)) * 2], with_a(body if i % 2 else edge, A))
	elif style == "dark":
		_ring(ci, c, maxf(1, size * (1.3 - 1.1 * k)), with_a(body, A), 3)
		ci.draw_circle(c, maxf(1, size * 0.5 * fade), with_a(core, A * 0.8))
		for i in n:
			var a := i * TAU / n + k * 4
			var dd := size * 1.6 * fade
			ci.draw_line(c + Vector2(cos(a), sin(a)) * dd, c + Vector2(cos(a + 0.4), sin(a + 0.4)) * dd * 0.6, with_a(edge, A), 2)
	elif style == "earth":
		ci.draw_circle(c, size * (0.4 + 0.9 * k), with_a(edge, A * 0.5))
		_ring(ci, c, size * (0.3 + 0.7 * k), with_a(body, A * 0.7), 2)
		for i in n:
			var a := i * TAU / n + 0.4
			var dd := size * (0.3 + 1.2 * k)
			var s := c + Vector2(cos(a) * dd, sin(a) * dd + 14 * k * k)
			ci.draw_circle(s, 3, with_a(INK, A))
			ci.draw_circle(s, 2, with_a(core if i % 2 else body, A))
	elif style == "water":
		ci.draw_circle(c, size * (0.4 + 0.9 * k), with_a(edge, A * 0.55))
		_ring(ci, c, size * (0.3 + 0.7 * k), with_a(body, A * 0.8), 2)
		for i in n:
			var a := i * TAU / n + 0.2
			var dd := size * (0.3 + 1.2 * k)
			ci.draw_circle(c + Vector2(cos(a) * dd, sin(a) * dd - 10 * k * k), maxf(1, int(3 * fade)), with_a(core, A))
		for i in 2:
			var q := minf(1.0, k * 1.5 - i * 0.25)
			if q > 0:
				_ring(ci, c, size * (0.5 + q), with_a(body, 180 * (1 - q)), 1)
	if (on == "mob" or on == "zombie") and k < 0.9:     # моб: брызги слизи веером вверх, потом падают
		var goo := rgb(P.get("goo_zombie" if on == "zombie" else "goo_mob"), Color8(120, 100, 160))
		for i in 5:
			var a := -PI / 2 + (i - 2) * 0.7
			var v := size * 2.6
			var g := c + Vector2(cos(a) * v * k, sin(a) * v * k + 60 * k * k)
			ci.draw_circle(g, 3, with_a(INK, A))
			ci.draw_circle(g, 2, with_a(goo, A))
	if style == "light" and on != "shield" and on != "mirror":
		var bright := 1 - k * k
		glow.draw_circle(c, maxf(1, size * 0.7 * (1 - k)), body * Color(bright, bright, bright, 1))
		star(glow, c, 8, size * (0.8 + 1.2 * k) * (1 - k * 0.5), 0, core * Color(bright, bright, bright, 1), k * 2, 2)
	if on == "mage" and k < 0.5:                        # маг: звёздочки от удара
		for i in 3:
			var a := -PI / 2 + (i - 1) * 0.8 + k * 3
			star(ci, Vector2(x + cos(a) * size * 1.2, y - size * 0.6 + sin(a) * size * 0.4), 4, 3, 0, Color8(255, 255, 200), k * 6, 1)


static func _ellipse_ring(ci: CanvasItem, c: Vector2, rx: float, ry: float, color: Color, width: float) -> void:
	var pts := PackedVector2Array()
	for i in 25:
		var a := TAU * i / 24.0
		pts.append(c + Vector2(cos(a) * rx, sin(a) * ry))
	ci.draw_polyline(pts, color, width)


# Маг горит на чужой земле: языки «пламени» стихии хозяина земли (fx/bullets.draw_burn).
func burn(ci: CanvasItem, pos: Vector2, r: float, land_hero, time: float) -> void:
	var B: Dictionary = params("bullets").get("burn", {}) if params("bullets").get("burn") is Dictionary else {}
	var st = B.get(str(land_hero), B.get("fire", {}))
	if not st is Dictionary:
		st = {}
	var outer := rgb(st.get("outer"), Color8(232, 64, 28))
	var inner := rgb(st.get("inner"), Color8(255, 200, 64))
	var spark := rgb(st.get("spark"), Color8(255, 240, 160))
	var n := int(B.get("tongues", 7))
	var hgt := r * float(B.get("height", 1.5))
	var alpha := float(B.get("alpha", 200))
	var base := pos.y + r * float(B.get("base", 1.45))
	for i in n:
		var f := (i + 0.5) / n
		var bx := pos.x - r + 2 * r * f
		var flick := 0.55 + 0.45 * sin(time * 17 + i * 2.3) * sin(time * 7 + i)
		var h := hgt * (0.5 + 0.5 * sin(PI * f)) * (0.6 + 0.4 * flick)
		var sway := sin(time * 9 + i) * r * 0.15
		_poly(ci, [Vector2(bx - r * 0.28, base), Vector2(bx + sway, base - h), Vector2(bx + r * 0.28, base)], with_a(outer, alpha))
		_poly(ci, [Vector2(bx - r * 0.14, base), Vector2(bx + sway * 0.7, base - h * 0.6), Vector2(bx + r * 0.14, base)], with_a(inner, alpha))
	for i in 4:
		var q := fmod(time * 1.5 + i / 4.0, 1.0)
		ci.draw_circle(Vector2(pos.x + sin(i * 2.7 + time * 3) * r * 0.8, base - q * hgt * 1.4), 1 if i % 2 else 2, with_a(spark, 255 * (1 - q)))
	if str(land_hero) == "frost":
		for i in 3:
			if int(time * 5 + i) % 2:
				star(ci, pos + Vector2(-r * 0.6 + i * r * 0.6, -r * 0.2 + (i % 2) * r * 0.5), 4, 3, 0, with_a(spark, 230), 0, 1)


# --- полоски над головой (fx/mage.py) ---

func hp_bar_top(y: float, r: float) -> float:
	var P := params("hpbar")
	return int(y - r * 1.2 - float(P.get("lift", 6)) - int(P.get("height", 5)))


func hp_bar(ci: CanvasItem, cx: float, top: float, hp: float, max_hp: float, shield: int, color: Color,
		flash: bool, font: Font) -> void:
	var P := params("hpbar")
	max_hp = maxf(1, int(max_hp))
	var width := int(P.get("width", 40))
	var h := int(P.get("height", 10))
	var sw := int(P.get("shield_w", 5)) * maxi(0, shield)
	var total := width + (sw + 1 if sw else 0)
	var x0 := int(cx - total / 2.0)
	ci.draw_rect(Rect2(x0 - 2, top - 2, total + 4, h + 4), INK)
	ci.draw_rect(Rect2(x0, top, width, h), rgb(P.get("empty_color"), Color8(42, 36, 50)))
	var low := hp <= int(P.get("low_at", 3)) and max_hp > 3
	var fill := rgb(P.get("low_color"), Color8(255, 90, 80)) if low else color
	var fw := roundi(width * clampf(hp / max_hp, 0, 1))
	if flash and hp < max_hp:
		ci.draw_rect(Rect2(x0, top, roundi(width * minf(1.0, (hp + 1) / max_hp)), h), Color.WHITE)
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, h), fill)
		ci.draw_line(Vector2(x0 + 1, top + 0.5), Vector2(x0 + fw - 2, top + 0.5), fill.lightened(0.27), 1)
	if sw:
		ci.draw_rect(Rect2(x0 + width + 1, top, sw, h), rgb(P.get("shield_color"), Color8(60, 156, 255)))
		ci.draw_line(Vector2(x0 + width + 2, top + 0.5), Vector2(x0 + width + sw - 2, top + 0.5), Color8(220, 240, 255), 1)
	if font != null:
		var txt := str(int(ceil(hp - 1e-6)))
		var fs := 11
		var tw := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		var at := Vector2(x0 + width / 2.0 - tw / 2.0, top + h / 2.0 + fs * 0.36 + float(P.get("text_dy", 0)))
		ci.draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 2, INK)
		ci.draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)


func mana_bar(ci: CanvasItem, cx: float, hp_top: float, mana: float, max_mana: float) -> void:
	var P := params("hpbar")
	var width := int(P.get("width", 40))
	var x0 := int(cx - width / 2.0)
	var top := hp_top + int(P.get("height", 10)) + 2
	ci.draw_rect(Rect2(x0 - 1, top - 1, width + 2, 5), INK)
	ci.draw_rect(Rect2(x0, top, width, 3), Color8(24, 28, 48))
	var fw := roundi(width * clampf(mana / maxf(1, max_mana), 0, 1))
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, 3), Color8(90, 150, 255))


func cast_bar(ci: CanvasItem, cx: float, top: float, share: float, color: Color, fired: bool) -> void:
	var width := int(params("hpbar").get("width", 40))
	var x0 := int(cx - width / 2.0)
	ci.draw_rect(Rect2(x0 - 1, top - 1, width + 2, 6), INK)
	var fw := roundi(width * clampf(share, 0, 1))
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, 4), color.lightened(0.35) if fired else color)


# --- предметы на земле (render.py, icons.py) ---

func icon(ci: CanvasItem, kind: String, c: Vector2, r: float) -> void:
	var path: String = assets.content.get("items", {}).get(kind, {}).get("icon", "icons/%s.png" % kind)
	var tex = assets.texture(path)
	if tex == null:
		tex = assets.texture("icons/%s.png" % kind)
	var size := maxf(2, roundf(r * 2))
	if tex != null:
		ci.draw_texture_rect(tex, Rect2(c - Vector2(size, size) / 2, Vector2(size, size)), false)
	else:
		ci.draw_circle(c, r, Color8(40, 36, 50))


func coin(ci: CanvasItem, c: Vector2, r: float) -> void:
	ci.draw_circle(c, r, Color8(120, 82, 20))
	_ring(ci, c, r, rgb(cfg("MONEY_COLOR"), Color8(255, 210, 80)), maxf(1, int(r / 3)))
	ci.draw_circle(c - Vector2(r, r) * 0.3, maxf(1, int(r / 4)), Color8(255, 245, 190))


# Сколько секунд ещё лежит: число на тёмной плашке, последние 5 с — красное (render.draw_timer).
func timer(ci: CanvasItem, font: Font, life: float, midleft: Vector2) -> void:
	var txt := str(maxi(1, ceili(life)))
	var fs := 11
	var sz := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs)
	ci.draw_rect(Rect2(midleft.x, midleft.y - sz.y / 2, sz.x + 4, sz.y), INK)
	ci.draw_string(font, Vector2(midleft.x + 2, midleft.y + fs * 0.36), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs,
		Color8(255, 120, 100) if life < 5 else Color8(235, 235, 240))


func _label(ci: CanvasItem, font: Font, txt: String, midtop: Vector2, color: Color) -> void:
	var fs := 12
	var w := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	ci.draw_string_outline(font, midtop + Vector2(-w / 2, fs), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 2, INK)
	ci.draw_string(font, midtop + Vector2(-w / 2, fs), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, color)


func money(ci: CanvasItem, font: Font, m: Dictionary) -> void:
	var life = m.get("life")
	if life != null and life < 3 and int(life * 6) % 2 == 0:
		return
	var r := float(cfg("MONEY_RADIUS", 9))
	var c := Vector2(m["x"], m["y"])
	coin(ci, c, r)
	_label(ci, font, str(int(m.get("amount", 0))), c + Vector2(0, r + 1), rgb(cfg("MONEY_COLOR"), Color8(255, 210, 80)))
	if life != null:
		timer(ci, font, life, c + Vector2(r + 3, r - 4))


func artifact(ci: CanvasItem, font: Font, a: Dictionary) -> void:
	var life = a.get("life")
	if life != null and life < 3 and int(life * 6) % 2 == 0:
		return
	var r := float(cfg("ARTIFACT_R", 12))
	var c := Vector2(a["x"], a["y"])
	icon(ci, str(a["kind"]), c, r)
	if life != null:
		timer(ci, font, life, c + Vector2(r + 3, r - 4))


func ammo_pack(ci: CanvasItem, font: Font, a: Dictionary) -> void:
	var life := float(a.get("life", 999))
	if life < 2 and int(life * 8) % 2 == 0:
		return
	var r := float(cfg("ARTIFACT_R", 12))
	var c := Vector2(a["x"], a["y"])
	var mana: bool = a.get("kind") == "mana"
	icon(ci, "mana" if mana else "charges", c, r * 1.3)
	_label(ci, font, str(int(a.get("n", cfg("AMMO_PACK", 20)))), c + Vector2(0, r * 1.3 - 4),
		Color8(130, 190, 255) if mana else rgb(cfg("AMMO_COLOR"), Color8(190, 175, 255)))
	if life < 900:
		timer(ci, font, life, c + Vector2(r + 3, r - 8))


# Точка снабжения: кольцо; за SUPPLY_WARN с до пачки — пульсирует. Точка у фонтана — только перед пачкой.
func supply(ci: CanvasItem, s: Dictionary, now: float) -> void:
	if s.get("ready"):
		return
	var soon := float(s.get("left", 99)) <= float(cfg("SUPPLY_WARN", 3.0))
	if s.get("team") and not soon:
		return
	var r := int(float(cfg("ARTIFACT_R", 12)) * 1.7)
	var c := Vector2(s["x"], s["y"])
	if soon:
		var pulse := 0.5 + 0.5 * sin(now * 10)
		ci.draw_circle(c, int(r * (0.85 + 0.15 * pulse)), with_a(Color.WHITE, 30 + 50 * pulse))
		_ring(ci, c, r, with_a(Color.WHITE, 150 + 100 * pulse), 3)
	else:
		ci.draw_circle(c, r, with_a(Color.WHITE, 25))
		_ring(ci, c, r, with_a(Color.WHITE, 90), 2)


# Фонтан команды: светлая вода, кольцо в цвет героя, белый крест лечения (render.draw_fountain).
func fountain(ci: CanvasItem, f: Dictionary, now: float) -> void:
	var r := int(f["r"])
	var edge: Dictionary = cfg("HERO_EDGE", {})
	var accent := rgb(edge[f["hero"]][0], Color8(154, 160, 176)) if edge.has(str(f.get("hero"))) else Color8(154, 160, 176)
	var c := Vector2(int(f["x"]), int(f["y"]))
	var pulse := 0.5 + 0.5 * sin(now * 2.0)
	ci.draw_circle(c, r, Color8(150, 210, 255, 60 + int(30 * pulse)))
	_ring(ci, c, r, accent, 3)
	_ring(ci, c, r - 7, Color8(235, 245, 255, 140), 1)
	var arm := r / 3
	var w := maxi(4, r / 8)
	ci.draw_rect(Rect2(c.x - w / 2, c.y - arm, w, 2 * arm), Color8(245, 250, 255, 200))
	ci.draw_rect(Rect2(c.x - arm, c.y - w / 2, 2 * arm, w), Color8(245, 250, 255, 200))


# --- на маге (fx/mage.py) ---

# Сколько прошло с начала эффекта по тому, сколько осталось (render.since_start).
func since_start(effect: String, left: float) -> float:
	return float(cfg("DURATION", {}).get(effect, left)) - left


static func ease_out(k: float) -> float:
	return 1 - pow(1 - k, 3)


# Светящееся пятно (fx.halo): круги, цвет прибавляется к тому, что под ним — пишется в слой свечения.
static func halo(glow, pos: Vector2, r: float, color: Color, strength: float, rings := 4) -> void:
	if strength <= 0:
		return
	for i in range(rings, 0, -1):
		var w := minf(1.0, strength * (0.3 + 0.17 * (rings - i)))
		glow.draw_circle(pos, r * (0.8 + 0.3 * i), Color(color.r * w, color.g * w, color.b * w))


# Удар оружием: после замаха — белая дуга перед героем и лучи вспышки (draw_bash). k — доля удара 0..1.
func bash(ci: CanvasItem, pos: Vector2, r: float, aim, k: float) -> void:
	if k < 0.3:
		return
	var t := (k - 0.3) / 0.7
	var base: float = aim if aim != null else 0.0
	var alpha := 230.0 * (1 - t)
	var dist := r * (1.3 + 0.5 * t)
	for i in 7:
		var a := base - deg_to_rad(55) + deg_to_rad(55) * (i / 6.0) * minf(1.0, t * 2.5)
		ci.draw_circle(pos + Vector2(cos(a), sin(a)) * dist, maxf(2, int(r * 0.16 * (1 - i / 9.0))), with_a(Color.WHITE, alpha))
	var hit_at := pos + Vector2(cos(base), sin(base)) * dist
	for j in 6:
		var a := j * PI / 3 + t
		ci.draw_line(hit_at, hit_at + Vector2(cos(a), sin(a)) * r * 0.45 * (0.5 + t), Color8(255, 240, 200, int(alpha)), 2)


# Докуда достаёт удар — бледное кольцо цвета стороны (render.draw_player).
func reach_ring(ci: CanvasItem, pos: Vector2, r: float, p: Dictionary, color: Color) -> void:
	var k := minf(1.0, float(p["melee_flash"]) / float(cfg("MELEE_FLASH", 0.25)))
	var gear: Array = p.get("gear", []) if p.get("gear") is Array else []
	var reach := float(p.get("reach", cfg("MELEE_RANGE", 30))) + float(cfg("GEAR_REACH", 0)) * gear.count("sword")
	var a := float(params("sword").get("reach_ring_alpha", 90))
	_ring(ci, pos, r + reach, with_a(color, a * k), 3)


# Вспышка выстрела у навершия посоха (draw_muzzle + flash). k — 1 в миг выстрела, гаснет к 0.
func muzzle(ci: CanvasItem, pos: Vector2, r: float, k: float, aim: float) -> void:
	var P := params("shot")
	var size := r * float(P.get("size", 0.9)) * (0.5 + 0.5 * k)
	var tips: Array = cfg("STAFF_TIP", [[1, 0], [0, 1], [-1, 0], [0, -1]])
	var tip_off: Array = tips[roundi(fposmod(rad_to_deg(aim), 360.0) / 90.0) % 4]
	var tip := pos + Vector2(tip_off[0], tip_off[1]) * r
	var rays := int(P.get("rays", 5))
	var outer := rgb(P.get("outer_color"), Color8(255, 154, 48))
	for i in rays:
		var a := (i - (rays - 1) / 2.0) * 0.45 + aim
		var ln := size * (1.0 if i == (rays - 1) / 2 else 0.6)
		ci.draw_line(tip, tip + Vector2(cos(a), sin(a)) * ln, outer, 3)
	ci.draw_circle(tip, maxf(2, int(size * 0.45)), rgb(P.get("flash_color"), Color8(255, 242, 160)))
	ci.draw_circle(tip, maxf(1, int(size * 0.22)), rgb(P.get("core_color"), Color.WHITE))


# Пузырь щита: соты, блик, заряды по ободу, рябь от погашенного удара (draw_shield).
func shield(ci: CanvasItem, pos: Vector2, r: float, gap: float, left: float, since: float, hits: int,
		flash: float, time: float) -> void:
	var P := params("shield")
	var col := rgb(P.get("color"), Color8(170, 220, 255))
	var rim := rgb(P.get("rim_color"), Color8(234, 248, 255))
	var grow := clampf(since / maxf(0.01, float(P.get("grow_time", 0.3))), 0, 1)
	var R := (r + gap) * (0.6 + 0.4 * grow)
	if left < 1.5 and int(left * 8) % 2 == 0:
		return
	ci.draw_circle(pos, R, with_a(col, float(P.get("fill_alpha", 45)) + 80 * flash))
	var ha := float(P.get("hex_alpha", 70))
	var step := maxf(6.0, R / 2.5)
	for i in range(-3, 4):
		for j in range(-3, 4):
			var h := pos + Vector2(i * step * 1.5, j * step * sqrt(3) + (posmod(i, 2)) * step * sqrt(3) / 2)
			if h.distance_to(pos) < R - step * 0.6:
				var pts := PackedVector2Array()
				for q in 7:
					pts.append(h + Vector2(cos(q * PI / 3), sin(q * PI / 3)) * step * 0.55)
				ci.draw_polyline(pts, with_a(rim, ha), 1)
	_ring(ci, pos, R, with_a(rim, 230), 2)
	var a0 := -time * 2.5                      # бегущий блик (pygame считает дугу против часовой)
	ci.draw_arc(pos, R - 3, a0 - 0.9, a0, 10, with_a(Color.WHITE, 220), 2)
	if flash > 0:
		_ring(ci, pos, R, with_a(Color.WHITE, 255 * flash), 3)
		_ring(ci, pos, R + (1 - flash) * 8, with_a(rim, 200 * flash), 2)
	if grow < 1:
		_ring(ci, pos, R, with_a(Color.WHITE, 255 * (1 - grow)), 4)
	for k in maxi(0, hits):
		var a := -PI / 2 + time * 1.2 + k * TAU / maxi(1, hits)
		var d := pos + Vector2(cos(a), sin(a)) * R
		ci.draw_circle(d, 3, INK)
		ci.draw_circle(d, 2, rim)


func shield_break(ci: CanvasItem, pos: Vector2, r: float, gap: float, k: float) -> void:
	var P := params("shield")
	var col := rgb(P.get("color"), Color8(170, 220, 255))
	var rim := rgb(P.get("rim_color"), Color8(234, 248, 255))
	var n := int(P.get("shards", 12))
	for i in n:
		var a := i * TAU / n + 0.2
		var c := pos + Vector2(cos(a), sin(a)) * (r + gap) * (1 + 1.2 * k)
		var s := 5 * (1 - k) + 1
		var pts := [c + Vector2(cos(a + 1.6), sin(a + 1.6)) * s, c + Vector2(cos(a), sin(a)) * s * 1.6,
			c + Vector2(cos(a - 1.6), sin(a - 1.6)) * s]
		_poly(ci, pts, col)
		ci.draw_polyline(PackedVector2Array(pts + [pts[0]]), rim, 1)


# Лечение: под магом — сияние и расходящееся кольцо; поверх — всплывающие плюсы и искры (draw_heal_back/front).
func heal_back(ci: CanvasItem, glow, pos: Vector2, r: float, k: float) -> void:
	var P := params("heal")
	var col := rgb(P.get("color"), Color8(255, 90, 120))
	var light := rgb(P.get("light"), Color8(255, 210, 220))
	halo(glow, pos, r, col, float(P.get("glow_alpha", 120)) / 255.0 * minf(1.0, k / 0.2) * (1 - k))
	_ring(ci, pos, r * (1.0 + (float(P.get("ring_to", 2.4)) - 1.0) * ease_out(k)), with_a(light, 230 * (1 - k)), maxf(1, int(4 * (1 - k))))


func heal_front(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float) -> void:
	var P := params("heal")
	var col := rgb(P.get("color"), Color8(255, 90, 120))
	var light := rgb(P.get("light"), Color8(255, 210, 220))
	var n := int(P.get("crosses", 6))
	var rise := float(P.get("rise", 2.4))
	for i in n:
		var q := k * 1.25 - i * 0.05
		if q <= 0 or q >= 1:
			continue
		var x := pos.x + cos(i * TAU / n + 0.4) * r * (0.7 + 0.3 * (i % 2))
		var y := pos.y + r * 0.6 - ease_out(q) * r * rise * (0.8 + 0.2 * (i % 3))
		var s := r * float(P.get("cross_size", 0.42)) * (0.7 + 0.6 * sin(PI * minf(1.0, q * 1.5)))
		cross(ci, x, y, s, col if i % 2 else light, 255 * pow(1 - q, 0.7))
	for i in 8:
		var a := i * PI / 4 + time * 3
		if (i + int(time * 12)) % 3:
			ci.draw_circle(pos + Vector2(cos(a), sin(a)) * r * (1.1 + 0.6 * k), 2, with_a(light, 220 * (1 - k)))


static func cross(ci: CanvasItem, x: float, y: float, s: float, col: Color, alpha: float) -> void:
	var w := maxi(2, int(s * 0.38))
	for pair in [[INK, 2], [col, 0]]:
		var c: Color = with_a(pair[0], alpha)
		var g: int = pair[1]
		ci.draw_rect(Rect2(int(x - s / 2 - g), int(y - w / 2.0 - g), int(s + 2 * g), w + 2 * g), c)
		ci.draw_rect(Rect2(int(x - w / 2.0 - g), int(y - s / 2 - g), w + 2 * g, int(s + 2 * g)), c)


# Гибель: вспышка и кольцо в миг смерти, дух поднимается, покачиваясь и тая, за ним искры (draw_death).
# Тело и сам дух рисует поле (спрайтом), здесь — время и место духа: вернёт [k, где дух] или [] — дух улетел.
func death(ci: CanvasItem, glow, pos: Vector2, r: float, since: float) -> Array:
	var P := params("spirit")
	var T := float(P.get("time", 1.6))
	var col := rgb(P.get("color"), Color8(180, 220, 255))
	var spark := rgb(P.get("spark"), Color.WHITE)
	var k := minf(1.0, since / T)
	if since < 0.35:
		var q := since / 0.35
		halo(glow, pos, r, col, (1 - q) * 0.9)
		_ring(ci, pos, r * (1 + 2 * q), with_a(spark, 220 * (1 - q)), 3)
	if k >= 1:
		return []
	var g := Vector2(pos.x + sin(since * 5) * float(P.get("sway", 10)) * k, pos.y - ease_out(k) * float(P.get("rise", 110)))
	halo(glow, g, r * 0.8, col, 0.5 * (1 - k))
	for i in 7:
		var q := fmod(since * 1.8 + i / 7.0, 1.0)
		var a := 230 * (1 - q) * (1 - k)
		if a > 10:
			ci.draw_circle(Vector2(g.x + sin(i * 2.3 + since * 3) * r * 0.6, g.y + r * 0.6 + q * r * 1.6), 2, with_a(spark, a))
	return [k, g, col]


# Очищение: под магом — мятное сияние; поверх — волна сверху вниз, тёмные хлопья, сжимающееся кольцо, искры.
func cleanse_back(glow, pos: Vector2, r: float, k: float) -> void:
	var P := params("cleanse")
	halo(glow, pos, r, rgb(P.get("color"), Color8(180, 255, 216)),
		float(P.get("glow_alpha", 140)) / 255.0 * minf(1.0, k / 0.15) * pow(1 - k, 1.3))


func cleanse_front(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float) -> void:
	var P := params("cleanse")
	var col := rgb(P.get("color"), Color8(180, 255, 216))
	var light := rgb(P.get("light"), Color.WHITE)
	var soot := rgb(P.get("soot"), Color8(58, 42, 74))
	var q := minf(1.0, k / 0.55)
	if q < 1:
		var y := pos.y - r * 1.4 + q * r * 2.6
		var half := r * 1.05 * sin(PI * (0.15 + 0.7 * q))
		for pair in [[0, 255], [-3, 120], [3, 120], [-6, 50]]:
			ci.draw_line(Vector2(pos.x - half, y + pair[0]), Vector2(pos.x + half, y + pair[0]),
				with_a(light if pair[0] == 0 else col, pair[1] * (1 - q * 0.6)), 2 if pair[0] == 0 else 1)
	var n := int(P.get("flakes", 10))
	for i in n:
		var f := k * 1.3 - (i % 4) * 0.06
		if f <= 0 or f >= 1:
			continue
		var a := i * TAU / n + 0.3
		var d := r * (0.5 + 1.8 * ease_out(f))
		var c := pos + Vector2(cos(a) * d, sin(a) * d - f * r * 0.6)
		var s := maxi(1, int(r * float(P.get("flake_size", 0.22)) * (1 - f * 0.5)))
		ci.draw_circle(c, s + 1, with_a(soot, 230 * (1 - f)))
		ci.draw_circle(c, maxi(1, s - 1), with_a(col, 120 * (1 - f)))
	var from := float(P.get("ring_from", 2.6))
	var rr := r * (from - (from - 1.0) * ease_out(k))
	_ring(ci, pos, int(rr) + 2, with_a(col, 150 * (1 - k)), maxi(1, int(4 * (1 - k)) + 1))
	_ring(ci, pos, int(rr), with_a(light, 220 * (1 - k)), maxi(1, int(3 * (1 - k)) + 1))
	for i in 6:
		var a := i * PI / 3 + time * 2.5
		if (i + int(time * 14)) % 2:
			ci.draw_circle(pos + Vector2(cos(a), sin(a)) * r * (1.2 + 0.3 * sin(time * 7 + i)), 2, with_a(light, 230 * (1 - k)))


# «Убрать пули соперника»: волна от мага, осколки пуль летят наружу (draw_clearfoe; в pygame рисуется без
# прозрачности — так и здесь).
func clearfoe(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float) -> void:
	var P := params("clearfoe")
	k = clampf(k, 0, 1)
	var radius := int(r * (1.0 + float(P.get("wave", 3.2)) * k))
	_ring(ci, pos, radius, rgb(P.get("ring_color"), Color8(150, 255, 196)), maxi(1, int(5 * (1 - k)) + 1))
	_ring(ci, pos, maxi(1, radius - 5), rgb(P.get("core_color"), Color8(232, 255, 240)), 1)
	var n := maxi(1, int(P.get("shards", 12)))
	var shard := rgb(P.get("shard_color"), Color8(185, 255, 208))
	for i in n:
		var a := i * TAU / n + time * 0.7
		var c := pos + Vector2(cos(a), sin(a)) * radius * 0.75
		ci.draw_line(c, c + Vector2(cos(a), sin(a)) * 5, shard, 2)


# «Скорость»: кольцо и штрихи ветра вокруг мага (draw_speed).
func speed(ci: CanvasItem, pos: Vector2, r: float, time: float) -> void:
	var P := params("speed")
	_ring(ci, pos, int(r) + 8, rgb(P.get("ring_color"), Color8(120, 255, 120)), 1)
	var streak := rgb(P.get("streak_color"), Color8(216, 255, 216))
	var n := int(P.get("streaks", 4))
	for i in n:
		var a := time * 2.4 + i * TAU / n
		var d := Vector2(cos(a), sin(a))
		ci.draw_line(pos + d * (int(r) + 10), pos + d * (int(r) + 22), streak, 2)


# Надето снаряжение: кольцо и искры цвета предмета (draw_gear).
func gear(ci: CanvasItem, pos: Vector2, r: float, k: float, color: Color, time: float) -> void:
	if k <= 0:
		return
	var P := params("gear")
	k = clampf(k, 0, 1)
	var radius := int(r) * (1.2 + 1.6 * k)
	_ring(ci, pos, int(radius), color, 3)
	var spark := rgb(P.get("spark_color"), Color8(255, 244, 200))
	for i in 8:
		var a := i * TAU / 8 + time * 2
		var d := radius * (0.8 + 0.2 * k)
		ci.draw_line(pos + Vector2(cos(a), sin(a)) * (d - 7), pos + Vector2(cos(a), sin(a)) * d, spark, 2)


const CHARGE_COLOR := Color8(170, 150, 255)
const CHARGE_LIGHT := Color8(245, 240, 255)


# Посох зарядился (старт партии): звезда на навершии, сияние, кольцо, искры вверх (draw_charge).
func charge(ci: CanvasItem, glow, pos: Vector2, r: float, k: float, time: float, facing: int) -> void:
	var g := minf(1.0, k / 0.15) * (1 - k)
	halo(glow, pos, r, CHARGE_COLOR, 0.55 * g)
	var tip := pos + Vector2(facing * r * 0.75, -r * 1.05)
	var st := r * (0.5 + 0.9 * ease_out(minf(1.0, k / 0.35))) * (1 - 0.5 * k)
	var a := 255 * g
	for i in 8:
		var ang := i * PI / 4 + time * 1.5
		var e := tip + Vector2(cos(ang), sin(ang)) * st * (1.0 if i % 2 == 0 else 0.55)
		ci.draw_line(tip, e, with_a(CHARGE_COLOR, a), 3)
		ci.draw_line(tip, e, with_a(CHARGE_LIGHT, a), 1)
	ci.draw_circle(tip, maxf(2, int(st * 0.35)), with_a(CHARGE_COLOR, a))
	ci.draw_circle(tip, maxf(1, int(st * 0.2)), with_a(CHARGE_LIGHT, a))
	_ring(ci, tip, int(r * (0.4 + 1.8 * ease_out(k))), with_a(CHARGE_LIGHT, 200 * (1 - k)), maxi(1, int(3 * (1 - k))))
	for i in 6:
		var ph := fmod(i / 6.0 + k * 1.3, 1.0)
		ci.draw_circle(tip + Vector2(sin(i * 2.1 + time * 3) * r * 0.6, -ph * r * 1.6), maxi(1, int(3 * (1 - ph))), CHARGE_LIGHT)
