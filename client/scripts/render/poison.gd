# Тьма: «Склянка с ядом» — склянка летит навесом и крутится, разбивается: осколки и мгновенное ядовитое облако;
# тик яда — на отравленном вспыхивает полупрозрачное зелёное пламя (лист poison_flame, 16 кадров, RD).
# Всё — статические функции: рисуют на любом CanvasItem (поле партии, сценки, превью).
extends RefCounted

const FLAME_CELL := 64
const FLAME_FRAMES := 16
const FLAME_FPS := 18.0
const GLASS := Color8(70, 110, 80)
const LIQUID := Color8(150, 235, 60)
const LIQUID_DARK := Color8(60, 140, 40)
const CORK := Color8(150, 105, 60)
const INK := Color8(12, 14, 20)
const SHARD := Color8(200, 240, 210)
const PUFF := Color8(120, 220, 70)
const PUFF_DARK := Color8(50, 120, 40)


# Где склянка на дуге: k 0..1 от a до b, высота дуги h (вверх).
static func arc_pos(a: Vector2, b: Vector2, k: float, h: float) -> Vector2:
	return a.lerp(b, k) - Vector2(0, h * 4.0 * k * (1.0 - k))


# Летящая склянка: тень на земле (меньше и бледнее, чем выше склянка), сама склянка крутится.
static func flask(ci: CanvasItem, a: Vector2, b: Vector2, k: float, h: float, size: float) -> void:
	var ground := a.lerp(b, k)
	var lift := h * 4.0 * k * (1.0 - k)
	var sh := 1.0 - 0.5 * lift / maxf(1.0, h)
	ci.draw_set_transform(ground + Vector2(0, size * 0.6), 0, Vector2(1, 0.4))
	ci.draw_circle(Vector2.ZERO, size * 0.7 * sh, Color(0, 0, 0, 0.35 * sh))
	ci.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
	var at := ground - Vector2(0, lift)
	ci.draw_set_transform(at, k * TAU * 1.5, Vector2.ONE)      # полтора оборота за полёт
	_bottle(ci, size)
	ci.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)


# Склянка в нуле координат: круглое брюшко с ядом, горлышко, пробка, блик.
static func _bottle(ci: CanvasItem, s: float) -> void:
	var body := Vector2(0, s * 0.15)
	var r := s * 0.45
	ci.draw_rect(Rect2(-s * 0.16 - 1, -s * 0.55 - 1, s * 0.32 + 2, s * 0.45 + 2), INK)      # горлышко
	ci.draw_circle(body, r + 1.5, INK)
	ci.draw_rect(Rect2(-s * 0.16, -s * 0.55, s * 0.32, s * 0.45), GLASS)
	ci.draw_circle(body, r, GLASS)
	ci.draw_circle(body + Vector2(0, r * 0.18), r * 0.8, LIQUID_DARK)                       # яд
	ci.draw_circle(body + Vector2(0, r * 0.12), r * 0.68, LIQUID)
	ci.draw_rect(Rect2(-s * 0.2 - 1, -s * 0.72 - 1, s * 0.4 + 2, s * 0.2 + 2), INK)          # пробка
	ci.draw_rect(Rect2(-s * 0.2, -s * 0.72, s * 0.4, s * 0.2), CORK)
	ci.draw_circle(body + Vector2(-r * 0.4, -r * 0.35), r * 0.18, Color(1, 1, 1, 0.8))    # блик


# Разбилась: k 0..1 за время вспышки. Осколки веером с падением, зелёный клуб — сразу во весь радиус и тает.
static func burst(ci: CanvasItem, c: Vector2, radius: float, k: float, seed := 0) -> void:
	if k < 0 or k >= 1:
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = 7919 + seed
	var grow := 1.0 - pow(1.0 - minf(1.0, k / 0.35), 3)          # клуб распахивается за первую треть
	var fade := 1.0 - maxf(0.0, (k - 0.3) / 0.7)
	for i in 9:                                                   # облако — комья разного размера
		var ang := TAU * i / 9.0 + rng.randf_range(-0.3, 0.3)
		var d := radius * rng.randf_range(0.25, 0.6) * grow
		var rr := radius * rng.randf_range(0.35, 0.55) * (0.6 + 0.4 * grow)
		var p := c + Vector2(cos(ang) * d, sin(ang) * d * 0.7) - Vector2(0, radius * 0.25 * k)
		ci.draw_circle(p, rr, Color(PUFF_DARK, 0.35 * fade))
	for i in 7:
		var ang := TAU * i / 7.0 + rng.randf_range(-0.4, 0.4)
		var d := radius * rng.randf_range(0.1, 0.45) * grow
		var p := c + Vector2(cos(ang) * d, sin(ang) * d * 0.7) - Vector2(0, radius * 0.3 * k)
		ci.draw_circle(p, radius * rng.randf_range(0.2, 0.35) * (0.6 + 0.4 * grow), Color(PUFF, 0.45 * fade))
	if k < 0.25:                                                  # белая вспышка удара
		ci.draw_circle(c, radius * 0.35 * (1.0 - k / 0.25), Color(0.9, 1, 0.8, 0.8 * (1.0 - k / 0.25)))
	for i in 10:                                                  # осколки стекла
		var ang := rng.randf_range(-PI, 0.0) if i < 7 else rng.randf_range(0.0, PI)
		var sp := radius * rng.randf_range(0.7, 1.2)
		var p := c + Vector2(cos(ang), sin(ang) * 0.7) * sp * k + Vector2(0, radius * 0.9 * k * k)   # падают
		var spin := rng.randf() * TAU + k * 12.0
		var l := rng.randf_range(2.5, 4.5)
		var pts := PackedVector2Array([p + Vector2(cos(spin), sin(spin)) * l, p + Vector2(cos(spin + 2.3), sin(spin + 2.3)) * l * 0.6,
			p + Vector2(cos(spin + 4.0), sin(spin + 4.0)) * l * 0.7])
		ci.draw_colored_polygon(pts, Color(SHARD, fade))


# Тик яда: полупрозрачное пламя на юните — встаёт от ног, держится и гаснет; k 0..1 за время вспышки,
# t — часы (кадр листа). r — радиус юнита: пламя чуть выше его роста.
static func flame(ci: CanvasItem, tex: Texture2D, feet: Vector2, r: float, k: float, t: float, alpha := 0.8) -> void:
	if tex == null or k < 0 or k >= 1:
		return
	var up := minf(1.0, k / 0.25)
	var a := alpha * (1.0 if k < 0.55 else 1.0 - (k - 0.55) / 0.45)
	var h := r * 3.8 * (0.55 + 0.45 * up)
	var w := h
	var frame := int(t * FLAME_FPS) % FLAME_FRAMES
	ci.draw_texture_rect_region(tex, Rect2(feet.x - w / 2, feet.y - h, w, h),
		Rect2(frame * FLAME_CELL, 0, FLAME_CELL, FLAME_CELL), Color(1, 1, 1, a))


# Между тиками: тлеет у ног — маленький бледный язычок (видно, что яд ещё действует).
static func smoulder(ci: CanvasItem, tex: Texture2D, feet: Vector2, r: float, t: float) -> void:
	if tex == null:
		return
	var h := r * 1.6
	var frame := int(t * FLAME_FPS * 0.7) % FLAME_FRAMES
	ci.draw_texture_rect_region(tex, Rect2(feet.x - h / 2, feet.y - h, h, h),
		Rect2(frame * FLAME_CELL, 0, FLAME_CELL, FLAME_CELL), Color(1, 1, 1, 0.3))
