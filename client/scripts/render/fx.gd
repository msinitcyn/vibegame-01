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


# Значение из конфига пакета (duel/config). Чисел-дублей в клиенте нет: нет ключа — ошибка в журнале, не тихая подмена.
func cfg(key: String):
	var c: Dictionary = assets.content.get("config", {}) if assets != null else {}
	if not c.has(key):
		push_error("нет в конфиге: " + key)
	return c.get(key)


static var _html := {}                 # "#rrggbb" -> Color (цвета из настроек — каждый кадр, разбирать один раз)
static var _text_w := {}               # "размер|текст" -> ширина (числа на полосках жизней)


static func rgb(value, default = Color.MAGENTA) -> Color:   # не цвет и запасного нет — малиновый, сразу видно
	if value is String and value.begins_with("#") and value.length() >= 7:
		var c = _html.get(value)
		if c == null:
			c = Color.html(value.substr(0, 7))
			_html[value] = c
		return c
	if value is Array and value.size() >= 3:
		return Color8(int(value[0]), int(value[1]), int(value[2]))
	return default


# Ширина строки шрифтом (числа на полосках — каждый кадр у каждого моба: мерить один раз).
static func text_width(font: Font, txt: String, fs: int) -> float:
	var key := str(font.get_instance_id()) + "|" + str(fs) + "|" + txt
	var w = _text_w.get(key)
	if w == null:
		w = font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		_text_w[key] = w
	return w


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


static func _poly(ci: CanvasItem, pts, color: Color) -> void:
	var arr: PackedVector2Array = pts if pts is PackedVector2Array else PackedVector2Array(pts)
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
	var k := clampf(age / float(cfg("HIT_SHOW")), 0, 1)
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
	var sw := 0                                    # щит: по доле от наибольших жизней, в пределах shield_min_w..shield_max_w
	if shield > 0:
		sw = clampi(ceili(width * shield / max_hp), int(P.get("shield_min_w", 3)), int(P.get("shield_max_w", 10)))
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
		var tw := text_width(font, txt, fs)
		var at := Vector2(x0 + width / 2.0 - tw / 2.0, top + h / 2.0 + fs * 0.36 + float(P.get("text_dy", 0)))
		ci.draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 2, INK)
		ci.draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)


# Полоска маны под полоской жизней — с числом, как у жизней (в панели сверху маны больше нет).
const MANA_H := 8


func mana_bar(ci: CanvasItem, cx: float, hp_top: float, mana: float, max_mana: float, font: Font = null) -> void:
	var P := params("hpbar")
	var width := int(P.get("width", 40))
	var x0 := int(cx - width / 2.0)
	var top := hp_top + int(P.get("height", 10)) + 2
	ci.draw_rect(Rect2(x0 - 2, top - 1, width + 4, MANA_H + 3), INK)
	ci.draw_rect(Rect2(x0, top, width, MANA_H), Color8(24, 28, 48))
	var fw := roundi(width * clampf(mana / maxf(1, max_mana), 0, 1))
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, MANA_H), Color8(70, 130, 255))
		ci.draw_line(Vector2(x0 + 1, top + 0.5), Vector2(x0 + fw - 2, top + 0.5), Color8(150, 190, 255), 1)
	if font != null:
		var txt := str(int(mana))
		var fs := 9
		var tw := text_width(font, txt, fs)
		var at := Vector2(x0 + width / 2.0 - tw / 2.0, top + MANA_H / 2.0 + fs * 0.36)
		ci.draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 2, INK)
		ci.draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)


# Уровень мага — кружок слева от полосок, по ободу — опыт до следующего уровня (share 0..1).
func level_badge(ci: CanvasItem, cx: float, hp_top: float, level: int, share: float, color: Color, font: Font) -> void:
	var P := params("hpbar")
	var width := int(P.get("width", 40))
	var span := int(P.get("height", 10)) + 2 + MANA_H          # обе полоски по высоте
	var r := 8.0
	var c := Vector2(int(cx - width / 2.0) - 3 - r, hp_top + span / 2.0)
	ci.draw_circle(c, r + 1.5, INK)
	ci.draw_circle(c, r, Color8(30, 26, 44))
	ci.draw_arc(c, r - 1, 0, TAU, 24, Color8(70, 64, 90), 2.0, true)
	if share > 0:
		ci.draw_arc(c, r - 1, -PI / 2, -PI / 2 + TAU * clampf(share, 0, 1), 24, Color8(170, 140, 255), 2.0, true)
	if font != null:
		var txt := str(level)
		var fs := 10
		var tw := text_width(font, txt, fs)
		ci.draw_string(font, c + Vector2(-tw / 2.0, fs * 0.36), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, color.lightened(0.4))


func cast_bar(ci: CanvasItem, cx: float, top: float, share: float, color: Color, fired: bool) -> void:
	var width := int(params("hpbar").get("width", 40))
	var x0 := int(cx - width / 2.0)
	ci.draw_rect(Rect2(x0 - 1, top - 1, width + 2, 6), INK)
	var fw := roundi(width * clampf(share, 0, 1))
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, 4), color.lightened(0.35) if fired else color)


# Полоска «сколько ещё действует» (касты на время: призванные, двойники, медведь, заморозка…): тонкая, под
# полосками мага или под призванным; цвет — config TIMER_COLORS по виду. Вернёт высоту с промежутком.
const TIMER_H := 3


func timer_bar(ci: CanvasItem, cx: float, top: float, share: float, kind: String, width := 0) -> float:
	if width <= 0:
		width = int(params("hpbar").get("width", 40))
	var x0 := int(cx - width / 2.0)
	var col := rgb(cfg("TIMER_COLORS").get(kind), rgb(cfg("TIMER_COLOR")))
	ci.draw_rect(Rect2(x0 - 1, top - 1, width + 2, TIMER_H + 2), INK)
	ci.draw_rect(Rect2(x0, top, width, TIMER_H), col.darkened(0.7))
	var fw := roundi(width * clampf(share, 0, 1))
	if fw > 0:
		ci.draw_rect(Rect2(x0, top, fw, TIMER_H), col)
	return TIMER_H + 3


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
	_ring(ci, c, r, rgb(cfg("MONEY_COLOR")), maxf(1, int(r / 3)))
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


func artifact(ci: CanvasItem, font: Font, a: Dictionary) -> void:
	var life = a.get("life")
	if life != null and life < 3 and int(life * 6) % 2 == 0:
		return
	var r := float(cfg("ARTIFACT_R"))
	var c := Vector2(a["x"], a["y"])
	icon(ci, str(a["kind"]), c, r)
	if life != null:
		timer(ci, font, life, c + Vector2(r + 3, r - 4))


func ammo_pack(ci: CanvasItem, font: Font, a: Dictionary) -> void:
	var life := float(a.get("life", 999))
	if life < 2 and int(life * 8) % 2 == 0:
		return
	var r := float(cfg("ARTIFACT_R"))
	var c := Vector2(a["x"], a["y"])
	var mana: bool = a.get("kind") == "mana"
	icon(ci, "mana_potion" if mana else "charges", c, r * 1.3)   # точка маны даёт банку маны
	var n := int(a.get("n", cfg("AMMO_PACK")))
	if not mana or n > 1:
		_label(ci, font, str(n), c + Vector2(0, r * 1.3 - 4), Color8(130, 190, 255) if mana else rgb(cfg("AMMO_COLOR")))
	if life < 900:
		timer(ci, font, life, c + Vector2(r + 3, r - 8))


# Сундук приключения: k — насколько открыт (0 закрыт, 1 открыт — крышка откинута, внутри пусто).
func chest(ci: CanvasItem, c: Vector2, k: float) -> void:
	var w := float(cfg("ARTIFACT_R")) * 2.4
	var h := w * 0.62
	var wood := Color8(120, 74, 38)
	var dark := Color8(70, 40, 20)
	var band := Color8(200, 170, 80)
	var box := Rect2(c.x - w / 2, c.y - h * 0.3, w, h * 0.8)
	ci.draw_rect(Rect2(box.position + Vector2(2, 3), box.size), Color(0, 0, 0, 0.35))   # тень
	if k > 0.0:                                          # открыт: тёмное нутро, крышка откинута назад
		ci.draw_rect(Rect2(box.position.x + 3, box.position.y - h * 0.18, w - 6, h * 0.22), Color8(25, 16, 10))
		var lid_h := h * 0.42 * (1.0 - 0.6 * k)
		ci.draw_rect(Rect2(box.position.x, box.position.y - h * 0.18 - lid_h, w, lid_h), dark.lerp(wood, 0.3))
		ci.draw_rect(Rect2(box.position.x, box.position.y - h * 0.18 - lid_h, w, 2), band)
	ci.draw_rect(box, wood)
	ci.draw_rect(Rect2(box.position.x, box.position.y, w, 3), band)
	ci.draw_rect(Rect2(box.position.x + w * 0.2, box.position.y, 3, box.size.y), band)
	ci.draw_rect(Rect2(box.end.x - w * 0.2 - 3, box.position.y, 3, box.size.y), band)
	if k <= 0.0:                                         # закрыт: крышка сверху, замок
		ci.draw_rect(Rect2(box.position.x, box.position.y - h * 0.32, w, h * 0.34), wood.lightened(0.08))
		ci.draw_rect(Rect2(box.position.x, box.position.y - h * 0.32, w, 3), band)
		ci.draw_rect(Rect2(c.x - 4, box.position.y - 5, 8, 9), band)
		ci.draw_rect(Rect2(c.x - 1, box.position.y - 2, 2, 4), dark)
	ci.draw_rect(box, dark, false, 2.0)


# Награда из сундука взлетает и тает: банка — иконкой, патроны/деньги — иконкой с числом, опыт — «+N XP».
func chest_loot(ci: CanvasItem, font: Font, c: Vector2, kind: String, n: int, age: float) -> void:
	var life := float(cfg("CHEST_POPUP_TIME"))
	var a := clampf((life - age) / 0.5, 0.0, 1.0)
	var at := c - Vector2(0, 24 + age / life * 34)
	var r := float(cfg("ARTIFACT_R")) * 1.2
	ci.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
	var mod := Color(1, 1, 1, a)
	match kind:
		"mana_potion", "heal_potion":
			_icon_a(ci, kind, at, r, mod)
		"ammo":
			_icon_a(ci, "charges", at, r, mod)
			_label(ci, font, "+%d" % n, at + Vector2(0, r + 6), with_a(rgb(cfg("AMMO_COLOR")), 255 * a))
		"money":
			coin(ci, at, r * 0.6)
			_label(ci, font, "+%d" % n, at + Vector2(0, r + 6), with_a(rgb(cfg("MONEY_COLOR")), 255 * a))
		_:
			_label(ci, font, "+%d XP" % n, at, with_a(Color8(170, 230, 255), 255 * a))


func _icon_a(ci: CanvasItem, kind: String, c: Vector2, r: float, mod: Color) -> void:
	var path: String = assets.content.get("items", {}).get(kind, {}).get("icon", "icons/%s.png" % kind)
	var tex = assets.texture(path)
	if tex == null:
		tex = assets.texture("icons/%s.png" % kind)
	if tex != null:
		ci.draw_texture_rect(tex, Rect2(c - Vector2(r, r), Vector2(2 * r, 2 * r)), false, mod)


# Точка снабжения: кольцо; за SUPPLY_WARN с до пачки — пульсирует. Точка у фонтана — только перед пачкой.
func supply(ci: CanvasItem, s: Dictionary, now: float) -> void:
	if s.get("ready"):
		return
	var soon := float(s.get("left", 99)) <= float(cfg("SUPPLY_WARN"))
	if s.get("team") and not soon:
		return
	var r := int(float(cfg("ARTIFACT_R")) * 1.7)
	var c := Vector2(s["x"], s["y"])
	if soon:
		var pulse := 0.5 + 0.5 * sin(now * 10)
		ci.draw_circle(c, int(r * (0.85 + 0.15 * pulse)), with_a(Color.WHITE, 30 + 50 * pulse))
		_ring(ci, c, r, with_a(Color.WHITE, 150 + 100 * pulse), 3)
	else:
		ci.draw_circle(c, r, with_a(Color.WHITE, 25))
		_ring(ci, c, r, with_a(Color.WHITE, 90), 2)


# Здесь сейчас появятся мобы: мигающий круг во всю клетку, цвет — кромки земли мобов.
func mob_cell_soon(ci: CanvasItem, c: Vector2, r: float, now: float, color: Color) -> void:
	var pulse := 0.5 + 0.5 * sin(now * 10)
	ci.draw_circle(c, r * (0.85 + 0.15 * pulse), with_a(color, 40 + 60 * pulse))
	_ring(ci, c, r, with_a(color, 150 + 100 * pulse), 4)


# Фонтан команды: светлая вода, кольцо в цвет героя, белый крест лечения (render.draw_fountain).
func fountain(ci: CanvasItem, f: Dictionary) -> void:
	var r := int(f["r"])
	var edge: Dictionary = cfg("HERO_EDGE")
	var accent := rgb(edge[f["hero"]][0], Color8(154, 160, 176)) if edge.has(str(f.get("hero"))) else Color8(154, 160, 176)
	var c := Vector2(int(f["x"]), int(f["y"]))
	_ring(ci, c, r, accent, 3)
	_ring(ci, c, r - 7, Color8(235, 245, 255, 140), 1)
	var arm := r / 3
	var w := maxi(4, r / 8)
	ci.draw_rect(Rect2(c.x - w / 2, c.y - arm, w, 2 * arm), Color8(245, 250, 255, 200))
	ci.draw_rect(Rect2(c.x - arm, c.y - w / 2, 2 * arm, w), Color8(245, 250, 255, 200))


# Вода фонтана — мерцает, поэтому отдельно от колец (они впечатаны в фон: field_bg.gd).
func fountain_water(ci: CanvasItem, f: Dictionary, now: float) -> void:
	var pulse := 0.5 + 0.5 * sin(now * 2.0)
	ci.draw_circle(Vector2(int(f["x"]), int(f["y"])), int(f["r"]), Color8(150, 210, 255, 60 + int(30 * pulse)))


# --- на маге (fx/mage.py) ---

# Сколько прошло с начала эффекта по тому, сколько осталось (render.since_start).
func since_start(effect: String, left: float) -> float:
	return float(cfg("DURATION").get(effect, left)) - left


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
func reach_ring(ci: CanvasItem, pos: Vector2, r: float, p: Dictionary, color: Color,
		extra := 0.0, alpha := -1.0) -> void:
	var k := minf(1.0, float(p["melee_flash"]) / float(cfg("MELEE_FLASH")))
	var gear: Array = p.get("gear", []) if p.get("gear") is Array else []
	var reach: float = float(p.get("reach", cfg("MELEE_RANGE"))) + extra + float(cfg("GEAR_REACH")) * gear.count("sword")
	var a: float = alpha if alpha >= 0 else float(params("sword").get("reach_ring_alpha", 90))
	_ring(ci, pos, r + reach, with_a(color, a * k), 3)


# Вспышка выстрела у навершия посоха (draw_muzzle + flash). k — 1 в миг выстрела, гаснет к 0.
func muzzle(ci: CanvasItem, pos: Vector2, r: float, k: float, aim: float, mirrored := false) -> void:
	var P := params("shot")
	var size := r * float(P.get("size", 0.9)) * (0.5 + 0.5 * k)
	var tips: Array = cfg("STAFF_TIP")
	var d := roundi(fposmod(rad_to_deg(aim), 360.0) / 90.0) % 4
	var tip_off: Array = tips[[2, 1, 0, 3][d] if mirrored else d]        # как staff_tip на сервере
	var tip := pos + Vector2(-tip_off[0] if mirrored else tip_off[0], tip_off[1]) * r
	if not bool(cfg("SHOT_FROM_STAFF")):                        # пули — из середины мага, с края по прицелу
		tip = pos + Vector2(cos(aim), sin(aim)) * r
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


# --- Огонь ---

# Случайное, но одинаковое для номера i число 0..1 (как в pygame: (sin(i·a)·b) mod 1).
static func rnd(i: int, a: float, b: float) -> float:
	return fposmod(sin(i * a) * b, 1.0)


# «Дым»: облако пепла — клубы плывут и дрожат, внутри искры; вырастает и рассеивается (fx/smoke.py).
func smoke(ci: CanvasItem, sm: Dictionary, time: float) -> void:
	var c := Vector2(sm["x"], sm["y"])
	var r := float(sm["r"])
	var age := float(sm["total"]) - float(sm["life"])
	var grow := minf(1.0, age / 0.35)
	var k := grow * minf(1.0, float(sm["life"]) / 0.8)
	ci.draw_circle(c, int(r * (0.55 + 0.45 * grow)), Color8(70, 66, 64, int(150 * k)))
	for i in 26:
		var r1 := rnd(i, 12.9898, 43758.5453)
		var r2 := rnd(i, 78.233, 9631.17)
		var a := r2 * TAU + time * (0.15 + 0.2 * r1) * (1 if i % 2 else -1)
		var d := r * (0.25 + 0.7 * sqrt(r1)) * (0.6 + 0.4 * grow)
		var p := c + Vector2(cos(a) * d + sin(time * 1.3 + i) * 5, sin(a) * d + cos(time * 1.1 + i * 1.7) * 5)
		var pr := int((18 + 22 * r2) * (0.7 + 0.3 * grow) * (1 + 0.08 * sin(time * 2 + i)))
		var sh := 85 + int(55 * r1)
		ci.draw_circle(p, pr, Color8(sh, sh - 4, sh - 8, int(120 * k)))
		ci.draw_circle(p - Vector2(pr, pr) * 0.3, maxi(1, pr / 2), Color8(sh + 30, sh + 26, sh + 20, int(50 * k)))
	for i in 10:
		var q := fmod(time * 0.4 + i / 10.0, 1.0)
		var a := i * 2.4 + time * 0.2
		ci.draw_rect(Rect2(c + Vector2(cos(a) * r * 0.6 * q, sin(a) * r * 0.6 * q - q * 20), Vector2(2, 2)),
			Color8(255, 150, 60, int(160 * k * (1 - q))))


# «Ракета»: куда упадёт — пунктирный круг и крест, ближе падение — ярче (fx/rocket.draw_mark).
func rocket_mark(ci: CanvasItem, rk: Dictionary, time: float) -> void:
	var k := float(rk["k"])
	var c := Vector2(int(rk["tx"]), int(rk["ty"]))
	var r := int(rk["r"])
	var alpha := int(70 + 150 * k * (0.6 + 0.4 * (0.5 + 0.5 * sin(time * (6 + 14 * k)))))
	ci.draw_circle(c, r, Color8(255, 90, 30, int(25 + 45 * k)))
	var n := 28
	for i in range(0, n, 2):
		var a0 := i * TAU / n + time * 0.8
		var a1 := (i + 1) * TAU / n + time * 0.8
		ci.draw_line(c + Vector2(cos(a0), sin(a0)) * r, c + Vector2(cos(a1), sin(a1)) * r, Color8(255, 230, 160, alpha), 3)
	var arm := 10
	ci.draw_line(c + Vector2(-arm, -arm), c + Vector2(arm, arm), Color8(255, 240, 200, alpha), 3)
	ci.draw_line(c + Vector2(-arm, arm), c + Vector2(arm, -arm), Color8(255, 240, 200, alpha), 3)


# Ракета в полёте: тень на земле, ракета над ней на высоте дуги, носом по ходу (draw_rocket).
func rocket(ci: CanvasItem, rk: Dictionary) -> void:
	var g := Vector2(rk["x"], rk["y"])
	var pts := PackedVector2Array()
	for i in 16:
		pts.append(g + Vector2(cos(TAU * i / 16) * 15, sin(TAU * i / 16) * 6))
	ci.draw_colored_polygon(pts, Color8(0, 0, 0, 90))
	var tex = assets.texture("sprites/rocket.png")
	if tex == null:
		return
	ci.draw_set_transform(g - Vector2(0, float(rk["h"])), atan2(float(rk["vy"]), float(rk["vx"])))
	ci.draw_texture_rect(tex, Rect2(-22, -11, 44, 22), false)
	ci.draw_set_transform(Vector2.ZERO)


# Взрыв ракеты: вспышка, языки огня по кругу горят, пока горит огонь (жжёт), в последние ROCKET_BLAST с опадают;
# дым кверху (draw_blast).
func blast(ci: CanvasItem, b: Dictionary, time: float) -> void:
	var c := Vector2(b["x"], b["y"])
	var r := float(b["r"])
	var age := float(b["total"]) - float(b["life"])
	var k := age / maxf(0.01, float(b["total"]))
	if age < 0.15:
		ci.draw_circle(c, int(r * (0.4 + 0.6 * age / 0.15)), Color8(255, 240, 190, int(200 * (1 - age / 0.15))))
	var fade := clampf(float(b["life"]) / float(cfg("ROCKET_BLAST")), 0.0, 1.0)
	ci.draw_circle(c, r, Color8(255, 80, 20, int(90 * fade)))
	_ring(ci, c, r, Color8(60, 20, 10, int(120 * fade)), 3)
	var ink := Color8(20, 10, 8)
	for i in 40:
		var r1 := rnd(i, 12.9898, 43758.5453)
		var r2 := rnd(i, 78.233, 12345.678)
		var d := r * sqrt(r1) * minf(1.0, 0.3 + age / 0.2)
		var f := c + Vector2(cos(r2 * TAU), sin(r2 * TAU)) * d
		var hgt := (10 + 16 * r2) * (0.6 + 0.4 * (0.5 + 0.5 * sin(time * (12 + r1 * 8) + i))) * fade
		if hgt < 2:
			continue
		var sway := sin(time * 7 + i) * 3
		var outer := [f + Vector2(-5, 2), f + Vector2(sway, -hgt), f + Vector2(5, 2)]
		_poly(ci, [outer[0] + Vector2(0, 1), outer[1] + Vector2(0, 1), outer[2] + Vector2(0, 1)], ink)
		_poly(ci, outer, Color8(230, 60, 15))
		_poly(ci, [f + Vector2(-2.5, 1), f + Vector2(sway * 0.6, -hgt * 0.55), f + Vector2(2.5, 1)], Color8(255, 190, 60))
	for i in 8:
		var q := fmod(k + i / 8.0, 1.0)
		ci.draw_circle(c + Vector2(sin(i * 2.1) * r * 0.6, -q * 50 + cos(i * 1.3) * r * 0.3), int(6 + q * 8),
			Color8(40, 34, 34, int(70 * (1 - q) * fade)))


# «Скорострельность»: ствол раскалён — жар и искры, вокруг мага крутятся огненные дуги; в начале — кольцо
# с полосами скорости (draw_rapid). since — сколько прошло с начала эффекта.
func rapid(ci: CanvasItem, pos: Vector2, r: float, facing: int, since: float, time: float, shot: float) -> void:
	var P := params("rapid")
	var hot := rgb(P.get("hot_color"), Color8(255, 150, 40))
	var core := rgb(P.get("core_color"), Color8(255, 235, 150))
	var spin := float(P.get("spin", 9.0))
	var burst := float(P.get("burst_time", 0.45))
	var px := r * 2 * 1.15 / 32.0
	var tip := pos + Vector2(facing * 14 * px, 4 * px)
	var pulse := 0.5 + 0.5 * sin(time * 22)
	var heat := minf(1.0, 0.55 + 0.45 * pulse + shot * 0.6)
	ci.draw_circle(tip, int(r * (0.32 + 0.1 * pulse)), with_a(hot, 90 * heat))
	ci.draw_circle(tip, maxi(2, int(r * 0.13)), with_a(core, 170 * heat))
	for i in int(P.get("sparks", 5)):
		var q := fmod(time * 1.9 + i / 5.0 + fmod(i * 0.37, 0.2), 1.0)
		var s := tip + Vector2(-facing * q * r * 0.5 + sin(time * 7 + i * 2.3) * 3, -q * r * 1.1)
		ci.draw_circle(s, maxi(1, int(3 * (1 - q) + 1)), with_a(core if q < 0.3 else hot, 230 * (1 - q)))
	var R := r + 9
	for i in 3:
		var a0 := time * spin + i * TAU / 3
		var pts := PackedVector2Array()
		for j in 6:
			pts.append(pos + Vector2(cos(a0 + j * 0.12) * R, sin(a0 + j * 0.12) * R * 0.85))
		ci.draw_polyline(pts, with_a(INK, 140), 5)
		ci.draw_polyline(pts, with_a(hot, 240), 3)
		ci.draw_circle(pts[5], 3, core)
	if since >= 0 and since < burst:
		var k := since / burst
		var rr := int(r + 6 + ease_out(k) * r * 1.6)
		var a := 255 * (1 - k)
		_ring(ci, pos, rr, with_a(hot, a), maxi(1, int(5 * (1 - k)) + 1))
		for i in 10:
			var ang := i * TAU / 10 + 0.3
			var d := Vector2(cos(ang), sin(ang))
			ci.draw_line(pos + d * rr * 0.75, pos + d * (rr * 0.75 + r * 0.7 * (1 - k)), with_a(core, a), 2)


# «Огненный круг»: обугленное кольцо, рваные языки пламени вспыхивают от одной точки и обегают круг, искры, дым;
# перед концом пламя опадает (fx/spells.draw_fire_ring).
func fire_ring(ci: CanvasItem, ring: Dictionary, time: float) -> void:
	var P := params("firering")
	var c := Vector2(ring["x"], ring["y"])
	var R := float(ring.get("r", cfg("FIRE_RING_R")))      # радиус и время — по рангу (из снимка)
	var heat := int(cfg("FIRE_RING_HEAT"))
	var life := float(ring["life"])
	var since := float(ring.get("total", cfg("FIRE_RING_TIME"))) - life
	var ignite := minf(1.0, since / maxf(0.01, float(P.get("ignite_time", 0.45))))
	var fade := minf(1.0, life)
	var char_c := rgb(P.get("char_color"), Color8(42, 12, 6))
	var deep := rgb(P.get("deep_color"), Color8(160, 24, 8))
	var flame := rgb(P.get("flame_color"), Color8(255, 90, 20))
	var core := rgb(P.get("core_color"), Color8(255, 210, 74))
	var tip := rgb(P.get("tip_color"), Color8(255, 244, 180))
	_ring(ci, c, R + heat / 2.0 + heat / 2.0, with_a(flame, 40 * fade), maxi(1, heat))
	for i in 12:
		var a := i * TAU / 12 + time * 0.3
		var q := fmod(time * 0.6 + i / 12.0, 1.0)
		ci.draw_circle(c + Vector2(cos(a) * R, sin(a) * R - 10 - q * 40), int(6 + q * 10),
			Color8(30, 24, 24, int(float(P.get("smoke_alpha", 60)) * (1 - q) * ignite)))
	_ring(ci, c, R, INK, 10)
	_ring(ci, c, R, char_c, 7)
	_ring(ci, c, R, deep, 3)
	var n := int(P.get("tongues", 44))
	var hmin := float(P.get("height_min", 12))
	var hmax := float(P.get("height_max", 30))
	var order := range(n)
	order.sort_custom(func(x, y): return sin(x * TAU / n) < sin(y * TAU / n))      # дальние (верх) — раньше
	for i in order:
		var a: float = i * TAU / n
		var around := absf(fposmod(a - PI / 2 + PI, TAU) - PI) / PI
		if around > ignite:
			continue
		var r1 := rnd(i, 12.9898, 43758.5453)
		var flick := 0.5 + 0.5 * sin(time * (13 + r1 * 9) + i * 2.1)
		var hgt := (hmin + (hmax - hmin) * (0.35 + 0.65 * r1) * (0.6 + 0.4 * flick)) * fade
		var f := c + Vector2(cos(a), sin(a)) * R
		var sway := sin(time * 7 + i) * 4
		var w := 6.0
		var outer := [f + Vector2(-w, 3), f + Vector2(-w * 0.4, -hgt * 0.45), f + Vector2(-w * 0.6 + sway * 0.5, -hgt * 0.7),
			f + Vector2(sway, -hgt), f + Vector2(w * 0.3 + sway * 0.6, -hgt * 0.6), f + Vector2(w * 0.8, -hgt * 0.75 + 4),
			f + Vector2(w, 3)]
		_poly(ci, outer, INK)
		var shrunk := []
		for p in outer:
			shrunk.append(Vector2(p.x + (f.x - p.x) * 0.15, p.y + (f.y - p.y) * 0.08))
		_poly(ci, shrunk, deep)
		_poly(ci, [f + Vector2(-w * 0.7, 2), f + Vector2(-w * 0.2 + sway * 0.3, -hgt * 0.55),
			f + Vector2(sway * 0.8, -hgt * 0.8), f + Vector2(w * 0.7, 2)], flame)
		_poly(ci, [f + Vector2(-w * 0.4, 2), f + Vector2(sway * 0.5, -hgt * 0.45), f + Vector2(w * 0.4, 2)], core)
		ci.draw_line(f + Vector2(0, 1), f + Vector2(sway * 0.3, -hgt * 0.25), tip, 1)
	for i in int(P.get("embers", 18)):
		var a := i * 2.39996
		var q := fmod(time * 0.9 + i / 18.0, 1.0)
		if ignite >= 1 and q < 0.9:
			ci.draw_rect(Rect2(c.x + cos(a) * R + sin(time * 3 + i) * 6, c.y + sin(a) * R - q * 50, 2, 2), tip if i % 3 == 0 else core)


# Верёвка лассо от a к b: провис дугой вниз и бегущие волны (fx/spells.lasso_points).
static func lasso_points(a: Vector2, b: Vector2, slack: float, amp: float, waves: float, phase: float, n := 24) -> PackedVector2Array:
	var d := b - a
	var length := maxf(d.length(), 1.0)
	var nrm := Vector2(-d.y, d.x) / length
	if nrm.y < 0:
		nrm = -nrm
	var pts := PackedVector2Array()
	for i in n + 1:
		var s := float(i) / n
		var env := sin(s * PI)
		pts.append(a + d * s + nrm * (slack * env + amp * sin(s * PI * 2 * waves + phase) * env))
	return pts


# «Огненное лассо»: бросок петли, захват, натянутая горящая верёвка с волнами и искрами, горящая петля на
# жертве; в конце гаснет (fx/spells.draw_lasso). color — цвет стороны того, кто тянет.
func lasso(ci: CanvasItem, victim: Dictionary, puller: Dictionary, color: Color, time: float) -> void:
	var P := params("lasso")
	var total := float(cfg("DURATION").get("lassoed", 1.0))
	var left := float(victim.get("effects", {}).get("lassoed", 0))
	var elapsed := maxf(0.0, total - left)
	var throw_t := float(P.get("throw_time", 0.25))
	var catch_t := float(P.get("catch_time", 0.18))
	var fade_t := float(P.get("fade_time", 0.3))
	var ak := clampf(left / fade_t, 0, 1) if fade_t > 0 else 1.0
	var facing := 1 if victim["x"] >= puller["x"] else -1
	var hand := Vector2(puller["x"] + facing * puller["r"] * 0.7, puller["y"] - puller["r"] * 0.15)
	var v := Vector2(victim["x"], victim["y"])
	var vr := float(victim["r"])
	var throw_k := minf(1.0, elapsed / throw_t) if throw_t > 0 else 1.0
	var t := hand + (v - hand) * ease_out(throw_k)
	var tense := clampf((elapsed - throw_t) / maxf(catch_t, 0.01), 0, 1)
	var slack := float(P.get("slack", 34)) * (1 - tense) * (0.4 + 0.6 * throw_k)
	var amp := float(P.get("wave_amp", 5)) * (0.3 + 0.7 * tense)
	var pts := lasso_points(hand, t, slack, amp, float(P.get("waves", 3)), time * float(P.get("wave_speed", 9)))
	var a := 255 * ak
	var glow := rgb(P.get("glow_color"), Color8(255, 106, 26))
	var flame := rgb(P.get("flame_color"), Color8(255, 138, 42))
	var core := rgb(P.get("core_color"), Color8(255, 240, 160))
	var outline := rgb(P.get("outline_color"), Color8(26, 14, 16))
	var fw := int(P.get("flame_width", 6))
	ci.draw_polyline(pts, with_a(glow, float(P.get("glow_alpha", 70)) * ak), int(P.get("glow_width", 14)))
	ci.draw_polyline(pts, with_a(outline, a), fw + 3)
	ci.draw_polyline(pts, with_a(flame, a), fw)
	ci.draw_polyline(pts, with_a(color, a * 0.6), maxi(1, fw - 3))
	ci.draw_polyline(pts, with_a(core, a * (0.75 + 0.25 * sin(time * 31))), int(P.get("core_width", 2)))
	var colors := []
	for c in P.get("ember_colors", ["#fff4b0", "#ffb040", "#ff5a20"]):
		colors.append(rgb(c, Color8(255, 200, 80)))
	var embers := int(P.get("embers", 16))
	var n := embers if throw_k >= 1 else int(embers * throw_k / 2)
	for i in n:
		var life := fposmod(i * 0.618 + time * float(P.get("ember_speed", 0.9)), 1.0)
		var s := 1 - life
		var j := mini(pts.size() - 2, int(s * (pts.size() - 1)))
		var f := s * (pts.size() - 1) - j
		var e := pts[j] + (pts[j + 1] - pts[j]) * f
		e += Vector2(3 * sin(i * 2.3 + time * 5), -(life * float(P.get("ember_rise", 12)) + 2 * sin(i * 1.7 + time * 6)))
		ci.draw_circle(e, 2 if life < 0.5 else 1, with_a(colors[mini(colors.size() - 1, int(life * colors.size()))], a * (1 - life)))
	var size := float(P.get("loop_size", 1.35))
	var catch_size := float(P.get("loop_catch_size", 2.6))
	var rr := vr * catch_size * 0.6 if throw_k < 1 else vr * (size + (catch_size - size) * (1 - tense))
	var spin := time * float(P.get("loop_spin", 4.0))
	_ring(ci, t, int(rr) + 5 + 3, with_a(glow, 80 * ak), 6)
	_ring(ci, t, int(rr) + 2, with_a(outline, a), 5)
	_ring(ci, t, int(rr) + 1, with_a(flame, a), 3)
	var ticks := int(P.get("loop_ticks", 10))
	for k in ticks:
		var ang := spin + k * TAU / ticks
		var h := 4 + 3 * sin(time * 13 + k * 1.9)
		var b := t + Vector2(cos(ang), sin(ang)) * rr
		var w := Vector2(cos(ang + PI / 2), sin(ang + PI / 2)) * 2.2
		_poly(ci, [b + w, b + Vector2(cos(ang) * h, sin(ang) * h - h * 0.6), b - w], with_a(flame, a))
		ci.draw_circle(b, 1, with_a(core, a))
	var hand_t := float(P.get("hand_flash", 0.2))
	if elapsed < hand_t:
		var k := 1 - elapsed / hand_t
		_ring(ci, hand, int(6 + 14 * (1 - k)), with_a(core, 220 * k), 3)
	var catch_flash := float(P.get("catch_flash", 0.22))
	var since := elapsed - throw_t
	if since >= 0 and since < catch_flash:
		var k := 1 - since / catch_flash
		_ring(ci, t, int(rr + 4 + 16 * (1 - k)), with_a(core, 200 * k), 3)


# «Огненные крылья» (fx/wings.py): в полёте — крылья назад по ходу, шлейф пламени, искры; на земле — горящий след.
const W_INK := Color8(30, 10, 6)
const W_DEEP := Color8(200, 50, 10)
const W_FLAME := Color8(255, 120, 30)
const W_CORE := Color8(255, 210, 90)
const W_TIP := Color8(255, 245, 200)


func wings_flight(ci: CanvasItem, pos: Vector2, r: float, angle: float, time: float) -> void:
	r = maxf(r, 16)
	var back := angle + PI
	var bd := Vector2(cos(back), sin(back))
	var side_d := Vector2(cos(back + PI / 2), sin(back + PI / 2))
	for i in 14:
		var q := i / 14.0
		var p := pos + bd * (r * 0.6 + q * r * 3.2) + side_d * sin(time * 30 + i * 1.7) * 4 * q
		var col := W_CORE if q < 0.3 else (W_FLAME if q < 0.65 else W_DEEP)
		ci.draw_circle(p, maxi(2, int(r * (0.75 - 0.6 * q))), with_a(col, 230 * (1 - q)))
	var flap := sin(time * 22) * 0.18
	for side in [-1, 1]:
		var root := pos + Vector2(-r * 0.1, side * r * 0.5).rotated(angle)
		var pts := [root]
		for j in 5:
			var a: float = back - side * (0.35 + 0.24 * j + flap)
			pts.append(root + Vector2(cos(a), sin(a)) * r * (3.4 - 0.35 * j))
		pts.append(root + bd * r * 0.6)
		var shadow := []
		for p in pts:
			shadow.append(p + Vector2.ONE)
		_poly(ci, shadow, W_INK)
		_poly(ci, pts, W_DEEP)
		for pair in [[0.7, W_FLAME], [0.4, W_CORE]]:
			var inner := [root]
			for p in pts.slice(1, pts.size() - 1):
				inner.append(root + (p - root) * pair[0])
			inner.append(pts[-1])
			_poly(ci, inner, pair[1])
		for p in pts.slice(1, pts.size() - 1):
			ci.draw_circle(p, 2, W_TIP)
	for i in 10:
		var q := fmod(time * 3 + i / 10.0, 1.0)
		var a := back + sin(i * 2.3) * 0.7
		ci.draw_rect(Rect2(pos + Vector2(cos(a), sin(a)) * r * (0.8 + 3 * q), Vector2(2, 2)), W_TIP if i % 2 else W_CORE)


func wings_trail(ci: CanvasItem, t: Dictionary, time: float) -> void:
	var c := Vector2(t["x"], t["y"])
	var r := float(t["r"])
	var k := minf(1.0, float(t["life"]))
	var seed := int(t.get("id") if t.get("id") != null else 0)
	ci.draw_circle(c, int(r * 0.8), Color8(40, 14, 8, int(70 * maxf(0.3, k))))
	ci.draw_circle(c, int(r * 0.6), Color8(255, 100, 20, int(60 * k)))
	for i in 4:
		var r1 := rnd(seed + i, 12.9898, 43758.5453)
		var f := c + Vector2((r1 - 0.5) * r * 1.2, (fmod(r1 * 7.3, 1.0) - 0.5) * r * 0.8)
		var hgt := (8 + 10 * r1) * (0.6 + 0.4 * (0.5 + 0.5 * sin(time * (11 + r1 * 7) + i * 2))) * k
		if hgt < 2:
			ci.draw_rect(Rect2(f, Vector2(2, 2)), W_FLAME)
			continue
		var sway := sin(time * 6 + i + seed) * 2
		_poly(ci, [f + Vector2(-4, 2), f + Vector2(sway, -hgt - 1), f + Vector2(4, 2)], W_INK)
		_poly(ci, [f + Vector2(-3, 1), f + Vector2(sway, -hgt), f + Vector2(3, 1)], W_FLAME)
		_poly(ci, [f + Vector2(-1.5, 1), f + Vector2(sway * 0.6, -hgt * 0.5), f + Vector2(1.5, 1)], W_CORE)


# «Из пепла»: ореол открытого окна — поверх мага (fx/ash.draw_ward), вспышка выхода из огня (draw_flash).
func ash_ward(ci: CanvasItem, pos: Vector2, r: float, left: float, total: float, time: float) -> void:
	var pulse := 0.5 + 0.5 * sin(time * 7)
	var R := int(r * 1.7)
	_ring(ci, pos, R + 1, with_a(A_DEEP, 230), 4)
	_ring(ci, pos, R, with_a(A_GOLD, 190 + 60 * pulse), 2)
	for i in 10:                                       # языки огня бегут по ободу вверх
		var a := time * 2.2 + i * TAU / 10.0
		var f := pos + Vector2(cos(a), sin(a)) * R
		var h := 4.0 + 4.0 * (0.5 + 0.5 * sin(time * 13 + i * 1.9))
		ci.draw_circle(f, int(h * 0.7), with_a(A_FLAME, 220))
		ci.draw_circle(f + Vector2(0, -h * 0.4), maxi(1, int(h * 0.3)), with_a(A_WHITE, 220))
	for i in 8:                                        # угли поднимаются
		var ph := fmod(time * 0.8 + i / 8.0, 1.0)
		var e := pos + Vector2(sin(i * 2.7 + ph * 5) * r * 1.2, r * 0.9 - ph * r * 3.0)
		ci.draw_rect(Rect2(e, Vector2(2, 2)), A_GOLD if i % 2 != 0 else A_FLAME)
	# сколько окна осталось — полоской под магом (timer_bar, field_view.gd), как у остальных кастов на время


func ash_flash(ci: CanvasItem, pos: Vector2, r: float, since: float) -> void:
	var k := (since - ASH_APPEAR) / 0.25
	if k < 0 or k >= 1:
		return
	_ring(ci, pos, int(r * (1.0 + 2.5 * k)), with_a(A_GOLD, 220 * (1 - k)), maxf(2, int(r * 0.6)))


# --- невидимость (render.draw_invisible, fx/mage.haze_blit, invis_sparks, invis_ring) ---

func invis_sparks(ci: CanvasItem, pos: Vector2, r: float, k: float, rising: bool) -> void:
	var P := params("invisible")
	var col := rgb(P.get("spark_color"), Color8(255, 240, 160))
	var n := int(P.get("sparkles", 14))
	for i in n:
		var a := i * 2.39996
		var q := k if rising else 1.0 - k
		var d := r * (0.4 + 1.2 * q)
		var p := pos + Vector2(cos(a) * d, sin(a) * d * 0.6 - (r * 1.4 * q if rising else 0.0))
		var s := 2.0 if i % 3 else 3.0
		if (i + int(k * 20)) % 4:
			ci.draw_line(p - Vector2(s, 0), p + Vector2(s, 0), col, 1)
			ci.draw_line(p - Vector2(0, s), p + Vector2(0, s), col, 1)


func invis_ring(ci: CanvasItem, pos: Vector2, r: float, k: float) -> void:
	var P := params("invisible")
	var col := rgb(P.get("ring_color"), Color8(255, 251, 224))
	var rr := int(r * (2.2 - 1.6 * k))
	if rr > 2:
		_ring(ci, pos, rr, with_a(col, 230 * (1 - k)), 2)


# --- состояние мага, draw_effects (fx/mage.py, fx/spells.py) ---

# «Заморозка»: лёд нарастает снизу, держит глыбой, в конце трескается и разлетается осколками.
func freeze(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var P := params("ice")
	var ice := rgb(P.get("ice_color"), Color8(168, 220, 255))
	var light := rgb(P.get("ice_light"), Color8(234, 248, 255))
	var dark := rgb(P.get("ice_dark"), Color8(90, 156, 210))
	var crack := rgb(P.get("crack_color"), Color8(255, 255, 255))
	var grow := clampf(since / maxf(0.01, float(P.get("freeze_grow", 0.35))), 0, 1)
	var shatter_t := float(P.get("freeze_shatter", 0.35))
	var w := r * 2.4
	var h := r * 2.6
	if left > shatter_t:                               # глыба растёт снизу вверх
		var bottom := h / 2.0
		var top := bottom - h * grow
		var block := PackedVector2Array([pos + Vector2(-w / 2, bottom), pos + Vector2(-w / 2 + 3, top + 4),
			pos + Vector2(-w / 4, top), pos + Vector2(w / 3, top + 2), pos + Vector2(w / 2, top + 6),
			pos + Vector2(w / 2 - 2, bottom)])
		_poly(ci, block, with_a(ice, float(P.get("block_alpha", 120))))
		ci.draw_polyline(block + PackedVector2Array([block[0]]), with_a(light, 230), 2)
		ci.draw_line(pos + Vector2(-w / 2 + 5, bottom - 4), pos + Vector2(-w / 2 + 7, top + 8), with_a(light, 200), 2)
		ci.draw_line(pos + Vector2(-w / 2 + 10, bottom - 8), pos + Vector2(-w / 2 + 11, top + 14), with_a(light, 140), 1)
		for i in 3:                                    # иней сверху мерцает
			var x := -w / 3 + i * w / 3
			if int(time * 6 + i) % 3 == 0:
				star(ci, pos + Vector2(x, top + 3), 4, 3, 0, with_a(crack, 230), 0, 1)
		if grow < 1:                                   # растущий край — острые кристаллы
			for i in 5:
				var x := -w / 2 + (i + 0.5) * w / 5
				_poly(ci, [pos + Vector2(x - 3, top + 3), pos + Vector2(x, top - 5), pos + Vector2(x + 3, top + 3)],
					with_a(light, 230))
		if left < shatter_t + 0.4:                     # вот-вот треснет
			ci.draw_polyline(PackedVector2Array([pos + Vector2(-2, top + 6), pos + Vector2(3, -4),
				pos + Vector2(-3, 4), pos + Vector2(4, bottom - 4)]), with_a(crack, 255), 1)
			ci.draw_line(pos + Vector2(3, -4), pos + Vector2(w / 3, -2), with_a(dark, 255), 1)
	else:                                              # раскол: осколки летят во все стороны
		var q := 1 - left / maxf(0.01, shatter_t)
		var n := int(P.get("shards", 10))
		for i in n:
			var a := i * TAU / n + 0.4
			var d := r * (0.6 + 2.0 * q)
			var p := pos + Vector2(cos(a) * d, sin(a) * d + 10 * q * q)
			var s := 4 * (1 - q) + 2
			var sh := PackedVector2Array([p + Vector2(-s, s * 0.4), p + Vector2(cos(a * 3) * s, -s),
				p + Vector2(s, s * 0.6)])
			_poly(ci, sh, with_a(ice, 230 * (1 - q)))
			ci.draw_polyline(sh + PackedVector2Array([sh[0]]), with_a(light, 255 * (1 - q)), 1)


# «Дубовая кора»: пластины коры встают вокруг мага, дышат, в конце опадают.
func oak(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var P := params("oak")
	var bark := rgb(P.get("bark"), Color8(122, 82, 48))
	var dark := rgb(P.get("dark"), Color8(59, 36, 20))
	var light := rgb(P.get("light"), Color8(176, 132, 79))
	var leaf := rgb(P.get("leaf"), Color8(127, 207, 90))
	var n := int(P.get("plates", 11))
	var grow := float(P.get("grow", 0.55))
	var fall := float(P.get("fall", 0.6))
	var ring := r + float(P.get("gap", 12))
	var end := maxf(0.0, 1.0 - left / fall) if left < fall else 0.0
	for i in n:
		var a := PI / 2.0 + (i - (n - 1) / 2.0) * TAU / n
		var order := absf(i - (n - 1) / 2.0) / ((n - 1) / 2.0)
		var g := clampf((since / grow) * 1.6 - order * 0.6, 0, 1)      # снизу раньше
		if g <= 0:
			continue
		var breathe := 1.0 + 0.04 * sin(time * 2.2 + i)
		var drop := end * r * (1.4 + 0.3 * (i % 3))
		var rad := ring * breathe * (0.6 + 0.4 * ease_out(g))
		var c := pos + Vector2(cos(a) * rad, sin(a) * rad + drop)
		var alpha := 255.0 * minf(1.0, g * 1.5) * (1 - end)
		if alpha <= 0:
			continue
		var tan := Vector2(-sin(a), cos(a))
		var nor := Vector2(cos(a), sin(a))
		var hw := ring * PI / n * 0.92 * ease_out(g)
		var hh := r * 0.32 * ease_out(g) + 1
		var tilt := end * (0.6 if i % 2 else -0.6)
		tan = tan.rotated(tilt)
		var pts := PackedVector2Array()
		for k2 in [[-1, -0.7], [-0.8, 1], [0.8, 1], [1, -0.7], [0.6, -1], [-0.6, -1]]:
			pts.append(c + tan * hw * k2[0] + nor * hh * k2[1])
		_poly(ci, pts, with_a(dark, alpha))
		var inner := PackedVector2Array()
		for p in pts:
			inner.append(c + (p - c) * 0.78)
		_poly(ci, inner, with_a(bark, alpha))
		for k2 in [-0.4, 0.15]:                        # прожилки вдоль пластины
			ci.draw_line(c + tan * hw * -0.6 + nor * hh * k2, c + tan * hw * 0.5 + nor * hh * (k2 + 0.15),
				with_a(light, alpha * 0.8), 1)
		if g >= 1 and end == 0 and (i * 7 + int(time * 1.5)) % 5 == 0:   # пробился листочек
			ci.draw_colored_polygon(_leaf_poly(c + nor * hh, 0, 3.5, 2.0), with_a(leaf, 230))
	var nl := int(P.get("leaves", 8))
	var q := since / 0.9
	if q > 0 and q < 1:                                # при появлении листья разлетаются и падают
		for j in nl:
			var a := j * TAU / nl + 0.5
			var d := ring * (0.8 + 1.4 * ease_out(q))
			var p := pos + Vector2(cos(a) * d, sin(a) * d + q * q * r * 1.2)
			ci.draw_colored_polygon(_leaf_poly(p, 0, 4.0, 2.4), with_a(leaf, 240 * (1 - q)))


# «Мир с мобами»: светлая волна при применении, потом сияние и оливковые листочки.
func mob_peace(ci: CanvasItem, glow, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var P := params("peace")
	var light := rgb(P.get("light"), Color8(255, 242, 200))
	var leaf := rgb(P.get("leaf"), Color8(156, 207, 110))
	var fade := minf(1.0, minf(since / 0.3, maxf(0.0, left) / 0.6))
	halo(glow, pos, r, light, float(P.get("glow_alpha", 70)) / 255.0 * fade * (0.8 + 0.2 * sin(time * 3)))
	var wave_r := float(P.get("wave", 190))
	var wt := float(P.get("wave_time", 0.8))
	var q := since / wt
	if q >= 0 and q < 1:                               # волна расходится
		for lag in [[0.0, 3.0], [0.18, 2.0]]:
			var k: float = q - lag[0]
			if k > 0 and k < 1:
				_ring(ci, pos, r + (wave_r - r) * ease_out(k), with_a(light, 220 * (1 - k)), lag[1])
	var n := int(P.get("leaves", 4))
	for i in n:                                        # листочки кружат вокруг
		var a := time * 1.3 + i * TAU / n
		var d := r + 10 + 3 * sin(time * 2 + i)
		var c := pos + Vector2(cos(a) * d, sin(a) * d * 0.8)
		ci.draw_colored_polygon(_leaf_poly(c, a + PI / 2, 5, 3), with_a(leaf, 230 * fade))
		ci.draw_line(c - Vector2(4, 0), c + Vector2(4, 0), with_a(INK, 120 * fade), 1)


static func _leaf_poly(c: Vector2, a: float, w: float, h: float) -> PackedVector2Array:
	var pts := PackedVector2Array()
	for i in 8:
		pts.append(c + Vector2(cos(TAU * i / 8.0) * w, sin(TAU * i / 8.0) * h).rotated(a))
	return pts


# «Соперник не стреляет»: облачко с перечёркнутым автоматом над магом.
func nofire(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	var P := params("nofire")
	var pop := minf(1.0, since / 0.25)
	var scale := 0.6 + 0.4 * ease_out(pop) + 0.08 * sin(minf(1.0, since / 0.35) * PI)
	var alpha := 255.0 * minf(1.0, maxf(0.0, left) / 0.4)
	if alpha <= 0:
		return
	var w := 46.0 * scale
	var h := 30.0 * scale
	var c := pos + Vector2(r * 2.1, -r * 2.5 + sin(time * 2.4) * 1.5)
	var puffs := [[-0.32, 0.1, 0.3], [0.0, -0.12, 0.36], [0.32, 0.08, 0.3], [0.0, 0.22, 0.32]]
	for outline in [true, false]:
		for pf in puffs:
			var rr: float = float(pf[2]) * w + (2.0 if outline else 0.0)
			ci.draw_circle(c + Vector2(pf[0] * w, pf[1] * h), int(rr), with_a(INK if outline else Color8(245, 245, 250), alpha))
	var g := scale
	var gun := PackedVector2Array([c + Vector2(-11, -2) * g, c + Vector2(9, -2) * g, c + Vector2(9, 1) * g,
		c + Vector2(-3, 1) * g, c + Vector2(-5, 6) * g, c + Vector2(-9, 6) * g, c + Vector2(-7, 1) * g,
		c + Vector2(-11, 1) * g])
	_poly(ci, gun, with_a(Color8(70, 74, 86), alpha))
	var red := with_a(Color8(215, 50, 50), alpha)
	var rr2 := 10.0 * g
	_ring(ci, c + Vector2(0, 1), rr2, red, maxf(2, 2.5 * g))
	var off := rr2 * 0.7
	ci.draw_line(c + Vector2(-off, 1 + off), c + Vector2(off, 1 - off), red, maxf(2, 2.5 * g))


# «Остановка пуль»: медленные кольца и крошечные часы у соперника.
func slowfoe(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	if left <= 0:
		return
	var P := params("slowfoe")
	var ring := rgb(P.get("ring_color"), Color8(120, 210, 170))
	var spark := rgb(P.get("spark_color"), Color8(216, 255, 240))
	var clock := rgb(P.get("clock_color"), Color8(190, 238, 216))
	var cast := maxf(0.01, float(P.get("cast_time", 0.38)))
	if since < cast:                                   # каст: кольцо разлетается и гаснет
		var k := clampf(since / cast, 0, 1)
		var radius := int(r * (0.7 + 2.4 * k))
		_ring(ci, pos, radius, with_a(ring, 210 * (1 - k)), 3)
		_ring(ci, pos, maxf(2, radius - 7), with_a(spark, 130 * (1 - k)), 1)
		for i in 8:
			var a := time * 2 + i * PI / 4
			var d := r * (0.7 + 2.7 * k)
			ci.draw_line(pos + Vector2(cos(a), sin(a)) * (d - 6), pos + Vector2(cos(a), sin(a)) * d,
				with_a(spark, 180 * (1 - k)), 2)
	var phase := fmod(time * float(P.get("pulse", 1.8)), 1.0)
	var rings := int(P.get("rings", 2))
	for i in rings:                                    # медленные кольца у ног
		var k := fmod(phase + i / float(maxi(1, rings)), 1.0)
		_ring(ci, pos, r * (1.0 + 0.9 * k), with_a(ring, float(P.get("ring_alpha", 90)) * (1 - k)), 2)
	var gy := pos.y - r - int(P.get("clock_gap", 15))   # часы над головой
	var cr := maxi(5, int(r / 3.0))
	ci.draw_circle(Vector2(pos.x, gy), cr + 2, INK)
	_ring(ci, Vector2(pos.x, gy), cr, with_a(clock, 220), 2)
	var hand := -PI / 2 + sin(time * 0.9) * 1.1
	ci.draw_line(Vector2(pos.x, gy), Vector2(pos.x + cos(hand) * (cr - 2), gy + sin(hand) * (cr - 2)), spark, 2)
	ci.draw_circle(Vector2(pos.x, gy), 2, spark)


# «Уменьшение»: кольца сжимаются к магу, искры летят внутрь; потом — лёгкая пульсация.
func shrink(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	if left <= 0:
		return
	var P := params("shrink")
	var ring := rgb(P.get("ring_color"), Color8(114, 230, 230))
	var spark := rgb(P.get("spark_color"), Color8(216, 255, 255))
	var cast := maxf(0.01, float(P.get("cast_time", 0.45)))
	if since < cast:
		var k := clampf(since / cast, 0, 1)
		for i in 3:
			var q := clampf(k - i * 0.12, 0, 1)
			_ring(ci, pos, r * (2.3 - 1.25 * q), with_a(ring, 190 * (1 - q) + 35), 3)
		for i in 10:
			var a := i * PI / 5 + time * 0.8
			var d := r * (2.2 - 1.5 * k) + 4
			ci.draw_line(pos + Vector2(cos(a), sin(a)) * d, pos + Vector2(cos(a), sin(a)) * (d - 6),
				with_a(spark, 220 * (1 - k)), 2)
		return
	var phase := fmod(time * float(P.get("pulse", 2.2)), 1.0)
	_ring(ci, pos, r * (1.15 + 0.12 * sin(phase * TAU)), with_a(ring, 80), 1)


# «Перевод стрелок»: вокруг соперника вращаются две стрелки в противоположные стороны.
func invert(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	if left <= 0:
		return
	var P := params("invert")
	var ring := rgb(P.get("ring_color"), Color8(192, 120, 255))
	var arrow := rgb(P.get("arrow_color"), Color8(255, 224, 138))
	var cast := maxf(0.01, float(P.get("cast_time", 0.4)))
	if since < cast:
		var k := clampf(since / cast, 0, 1)
		_ring(ci, pos, r * (1.1 + 1.8 * k), with_a(ring, 220 * (1 - k)), 3)
	var spin := time * float(P.get("turn", 1.6))
	var rad := r + 10
	for i in int(P.get("arrows", 2)):
		var direction := 1.0 if i == 0 else -1.0
		var a0 := spin * direction + i * PI
		var span := 1.5
		if direction > 0:
			ci.draw_arc(pos, rad, a0, a0 + span, 20, with_a(arrow, 230), 3)
		else:
			ci.draw_arc(pos, rad, a0 - span, a0, 20, with_a(arrow, 230), 3)
		var tip := a0 + span * direction
		var tp := pos + Vector2(cos(tip), sin(tip)) * rad
		var dx := Vector2(cos(tip + direction * 0.35), sin(tip + direction * 0.35))
		var nx := Vector2(-dx.y, dx.x)
		_poly(ci, [tp, tp - dx * 8 + nx * 4, tp - dx * 8 - nx * 4], arrow)


# «Без артефактов»: над соперником висит перечёркнутая сумка, у ног — красное кольцо.
func noitems(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	if left <= 0:
		return
	var P := params("noitems")
	var ring := rgb(P.get("ring_color"), Color8(255, 130, 170))
	var box := rgb(P.get("box_color"), Color8(255, 208, 221))
	var slash := rgb(P.get("slash_color"), Color8(255, 68, 102))
	var cast := maxf(0.01, float(P.get("cast_time", 0.42)))
	if since < cast:
		var k := clampf(since / cast, 0, 1)
		_ring(ci, pos, r * (1.1 + 1.6 * k), with_a(ring, 220 * (1 - k)), 3)
	var bob := sin(time * 2.2) * float(P.get("bob", 3))
	var by := pos.y - r - 18 + bob
	var w := maxf(12, r + 4)
	var h := maxf(9, int(r * 0.75))
	var rect := Rect2(pos.x - w / 2, by - h / 2, w, h)
	ci.draw_rect(rect.grow(2), INK)
	ci.draw_rect(rect, with_a(box, 220), false, 2)
	ci.draw_line(rect.position + Vector2(0, rect.size.y), rect.position + Vector2(rect.size.x, 0), with_a(slash, 240), 3)
	ci.draw_line(rect.position + Vector2(3, rect.size.y / 2), rect.position + Vector2(rect.size.x - 3, rect.size.y / 2),
		with_a(ring, 120), 1)


# «Соперник ×2»: от мага разлетается фиолетово-золотое кольцо, потом — пульс большого тела.
func grow(ci: CanvasItem, pos: Vector2, r: float, since: float, left: float, time: float) -> void:
	if left <= 0:
		return
	var P := params("grow")
	var ring := rgb(P.get("ring_color"), Color8(192, 120, 255))
	var spark := rgb(P.get("spark_color"), Color8(255, 224, 138))
	var cast := maxf(0.01, float(P.get("cast_time", 0.5)))
	if since < cast:
		var k := clampf(since / cast, 0, 1)
		var radius := r * (1.0 + float(P.get("expand", 2.2)) * k)
		_ring(ci, pos, radius, with_a(ring, 220 * (1 - k)), 4)
		for i in 10:
			var a := i * TAU / 10.0 + k * 1.4
			var d := radius * (0.75 + 0.25 * k)
			ci.draw_line(pos + Vector2(cos(a), sin(a)) * (d - 8), pos + Vector2(cos(a), sin(a)) * d,
				with_a(spark, 220 * (1 - k)), 2)
	var phase := fmod(time * 1.7, 1.0)
	_ring(ci, pos, r * (1.02 + 0.12 * phase), with_a(ring, 90 * (1 - phase)), 2)


# «Из пепла» (fx/ash.py): пока окно открыто — за магом жаркое свечение; смерть и возрождение — взрыв, костёр,
# маг выходит из огня (APPEAR), за ним раскрываются огненные крылья.
const A_DEEP := Color8(210, 70, 20)
const A_FLAME := Color8(255, 140, 40)
const A_GOLD := Color8(255, 205, 80)
const A_WHITE := Color8(255, 248, 220)
const ASH_RISE_TIME := 2.0
const ASH_APPEAR := 1.0


func ash_ward_back(ci: CanvasItem, pos: Vector2, r: float, time: float) -> void:
	var pulse := 0.5 + 0.5 * sin(time * 7)
	var R := int(r * 1.7)
	var cols := [A_DEEP, A_FLAME, A_GOLD]
	var alphas := [60, 90, 130]
	for i in 3:
		ci.draw_circle(pos, int(R * (1 - 0.25 * i)), with_a(cols[i], alphas[i] * (0.7 + 0.3 * pulse)))
	_ellipse_ring(ci, pos + Vector2(0, int(r * 0.6) + int(r) / 2.0), R, int(r) / 2.0, with_a(A_GOLD, 220), 3)


func ash_rise(ci: CanvasItem, pos: Vector2, r: float, since: float) -> void:
	if since < 0 or since >= ASH_RISE_TIME:
		return
	if since < 0.5:                                    # взрыв
		var k := since / 0.5
		var ek := 1 - pow(1 - k, 3)
		var R := int(r * (1.5 + 5.5 * ek))
		var a := 255 * (1 - k)
		ci.draw_circle(pos, R, with_a(A_DEEP, a * 0.6))
		ci.draw_circle(pos, int(R * 0.75), with_a(A_FLAME, a * 0.8))
		ci.draw_circle(pos, int(R * 0.5), with_a(A_GOLD, a))
		if k < 0.4:
			ci.draw_circle(pos, int(R * 0.35), with_a(A_WHITE, 255 * (1 - k / 0.4)))
		_ring(ci, pos, R, with_a(A_GOLD, a), 3)
		for i in 16:
			var ang := i * TAU / 16 + 0.3 * sin(i * 3.1)
			var d := r * (1 + 7 * ek) * (0.8 + 0.3 * sin(i * 1.7))
			ci.draw_circle(pos + Vector2(cos(ang), sin(ang)) * d, 3, with_a(A_WHITE if i % 2 else A_GOLD, a))
	if since < ASH_APPEAR + 0.3:                       # костёр на месте мага
		var fade := 1.0 if since < ASH_APPEAR else (ASH_APPEAR + 0.3 - since) / 0.3
		var grow := minf(1.0, since / 0.25)
		var pts := PackedVector2Array()
		for i in 20:
			pts.append(pos + Vector2(0, r * 0.85) + Vector2(cos(TAU * i / 20) * r * 1.6, sin(TAU * i / 20) * r * 0.55))
		ci.draw_colored_polygon(pts, with_a(A_DEEP, 200 * fade))
		for tongue in [[-0.75, 0.6, 1.3], [0.75, 0.65, 2.1], [0.0, 1.0, 0.0]]:
			for i in 16:
				var q := i / 16.0
				var rad := maxi(2, int(r * (1.0 - 0.75 * q) * grow * (0.75 + 0.25 * sin(since * 25 + i + tongue[2]))))
				var col: Color = A_WHITE if q < 0.12 and tongue[0] == 0.0 else (A_GOLD if q < 0.45 else (A_FLAME if q < 0.8 else A_DEEP))
				var p := pos + Vector2(tongue[0] * r * (1 - 0.6 * q) + sin(since * 9 + q * 6 + tongue[2]) * r * 0.3 * q,
					r * 0.7 - r * 4.5 * tongue[1] * grow * q)
				ci.draw_circle(p, rad, with_a(col, 255 * fade))
	if since >= ASH_APPEAR:                            # крылья за вышедшим из огня
		var k := (since - ASH_APPEAR) / (ASH_RISE_TIME - ASH_APPEAR)
		var fade := 1.0 if k < 0.6 else (1 - k) / 0.4
		var spread := minf(1.0, k * 2.5)
		for side in [-1, 1]:
			for j in 6:
				var a: float = -PI / 2 + side * (0.3 + 0.24 * j) * (0.4 + 0.6 * spread)
				var ln := r * (4.4 - 0.5 * j) * (0.3 + 0.7 * spread)
				var s := pos + Vector2(side * r * 0.3, -r * 0.4)
				for n in 18:
					var q := n / 17.0
					ci.draw_circle(s + Vector2(cos(a), sin(a)) * ln * q, maxi(1, int(r * 0.5 * (1 - 0.7 * q))),
						with_a(A_GOLD if q < 0.35 else (A_FLAME if q < 0.75 else A_DEEP), 255 * fade))
				ci.draw_circle(s + Vector2(cos(a), sin(a)) * ln, 2, with_a(A_WHITE, 255 * fade))


# --- Свет (duel/fx/light.py): «Статика», «Испытание», «Обнуление», «Мираж» ---

const ZAP_TIME := 0.3
const STATIC_COL := Color8(200, 230, 255)
const TRIAL_COL := Color8(255, 214, 110)
const NULL_COL := Color8(255, 130, 170)
const MIRAGE_COL := Color8(255, 236, 170)


# Ломаная молния из a в b: тёмная обводка, цветная середина, белая сердцевина (light._bolt).
func _bolt(ci: CanvasItem, a: Vector2, b: Vector2, col: Color, seed: float, n := 7, amp := 9.0, width := 3.0) -> void:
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
	ci.draw_polyline(pts, INK, width + 3)
	ci.draw_polyline(pts, col, width + 1)
	ci.draw_polyline(pts, Color8(250, 250, 240), maxf(1, width - 2))


# «Статика»: выстрелил — молния от Света в стрелка и искры вокруг него (p["zap"] = [возраст, x, y]).
func zap(ci: CanvasItem, glow, p: Dictionary, time: float) -> void:
	var z = p.get("zap")
	if not z is Array or z.size() < 3:
		return
	var k := clampf(float(z[0]) / ZAP_TIME, 0.0, 1.0)
	var pos := Vector2(p["x"], p["y"])
	var from := Vector2(z[1], z[2])
	var seed := int(time * 30)
	var r: float = p.get("r", 12)
	if k < 0.6:
		_bolt(ci, from, pos, STATIC_COL, seed, 8, 10, 3)
	halo(glow, pos, r * (0.9 + 0.5 * k), STATIC_COL, 0.28 * (1 - k), 2)
	for i in 5:                                       # искры разлетаются от стрелка
		var a := i * TAU / 5.0 + seed * 0.7
		var e := pos + Vector2(cos(a), sin(a)) * r * (0.6 + 1.2 * ease_out(k))
		ci.draw_line(e, e + Vector2(cos(a), sin(a)) * 6 * (1 - k), STATIC_COL, 2)


# «Испытание»: золотой след рывка (тени мага по пути) и дуга удара мечом у цели.
func release_trial(ci: CanvasItem, glow, k: float, origin: Vector2, me: Vector2, r: float) -> void:
	if k < 0.55:
		var a := 1 - k / 0.55
		ci.draw_line(origin, me, with_a(TRIAL_COL, 200 * a), r * 0.9)
		ci.draw_line(origin, me, with_a(Color8(255, 255, 235), 230 * a), 3)
		for i in range(1, 4):                         # тени по пути
			var t := i / 4.0
			var c := origin + (me - origin) * t
			if r * 0.8 > 0:
				_ring(ci, c, r * 0.8, with_a(TRIAL_COL, 110 * a * t), 2)
	if k < 0.7:                                       # дуга меча — по направлению рывка
		var ang := (me - origin).angle()
		var s := 1 - k / 0.7
		var sweep := 1.8 * ease_out(minf(1.0, k / 0.35))
		ci.draw_arc(me, r * 2.0, ang + 0.9 - sweep, ang + 0.9, 24, INK, 7)
		ci.draw_arc(me, r * 2.0, ang + 0.9 - sweep, ang + 0.9, 24, TRIAL_COL, 4)
		halo(glow, me + Vector2(cos(ang), sin(ang)) * r * 1.4, r * 0.8 * s,
			Color8(250, 250, 240), 0.6 * s, 3)


# Каст «Миража»: из точки каста расходятся два золотых кольца — маг «раздваивается».
func release_mirage(ci: CanvasItem, glow, k: float, origin: Vector2) -> void:
	for j in 2:
		var t := clampf(k * 1.5 - j * 0.25, 0.0, 1.0)
		if t > 0 and t < 1:
			var rad := 12 + 50 * ease_out(t)
			_ring(ci, origin, rad, MIRAGE_COL, maxf(1, 4 * (1 - t)))
	halo(glow, origin, 16, MIRAGE_COL, 0.3 * (1 - k), 2)


# Каст под «Обнулением»: иконка всплывает, сереет, её перечёркивает, вокруг — серый дымок.
func fizzle(ci: CanvasItem, k: float, origin: Vector2, item: String) -> void:
	if k < 0.85 and item != "" and assets != null:
		var it: Dictionary = assets.content.get("items", {}).get(item, {})
		var path := str(it.get("icon", ""))
		if path != "":
			var tex = assets.texture(path)
			if tex != null:
				var t := k / 0.85
				var cy := origin.y - 52 - 18 * ease_out(t)
				var s := 28.0 * (1 - 0.3 * t)
				ci.draw_texture_rect(tex, Rect2(Vector2(origin.x - s / 2, cy - s / 2), Vector2(s, s)), false)
				if t > 0.25:
					var d := 13 * minf(1.0, (t - 0.25) / 0.2)
					ci.draw_line(Vector2(origin.x - d, cy + d), Vector2(origin.x + d, cy - d), INK, 6)
					ci.draw_line(Vector2(origin.x - d, cy + d), Vector2(origin.x + d, cy - d), NULL_COL, 3)
	for i in 7:                                       # серый дымок вокруг мага
		var a := i * TAU / 7.0 + 0.4
		var d := 10 + 26 * ease_out(k)
		ci.draw_circle(origin + Vector2(cos(a), sin(a)) * d, maxf(1, 6 * (1 - k)), Color8(120, 115, 125))


# Себе: тонкая пунктирная нить от мага к копии (где сопернику виден маг).
func mirage_link(ci: CanvasItem, a: Vector2, b: Vector2, time: float) -> void:
	var d := a.distance_to(b)
	if d < 8:
		return
	var n := int(d / 12)
	var shift := fmod(time * 30, 12)
	for i in n:
		var t0 := (i * 12 + shift) / d
		var t1 := minf(1.0, t0 + 5 / d)
		if t0 >= 1:
			break
		ci.draw_line(a + (b - a) * t0, a + (b - a) * t1, MIRAGE_COL, 1)



# Магический шум, пока появляются двойники: тёмная дымка и мерцающие пиксели вокруг мага (draw_clone_noise).
func clone_noise(ci: CanvasItem, pos: Vector2, r: float, k: float, time: float, seed: int) -> void:
	var P := params("clones")
	var colors: Array = P.get("noise_colors", ["#c878ff"])
	if colors.is_empty():
		colors = ["#c878ff"]
	var fade := 1 - k
	ci.draw_circle(pos, r * (1.6 - 0.6 * k), Color(20.0 / 255, 12.0 / 255, 28.0 / 255, 170.0 / 255 * fade))
	var tick := int(time * 30)
	var n := int(P.get("noise_pixels", 60))
	for i in n:
		var h := (i * 7919 + tick * 104729 + seed * 31) % 10007
		var px := (h % 97) / 97.0 * 2 - 1
		var py := (h / 97 % 89) / 89.0 * 2 - 1
		if px * px + py * py > 1:
			continue
		var s := 2.0 if h % 3 else 3.0
		var at := pos + Vector2(px * r * 1.7, py * r * 1.7)
		ci.draw_rect(Rect2(at, Vector2(s, s)), with_a(rgb(colors[h % colors.size()], Color8(200, 120, 255)), 255 * fade))
