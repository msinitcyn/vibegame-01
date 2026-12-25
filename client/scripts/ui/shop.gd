# Панель магазина — одна для партии и для роликов (duel/ui/play.py: draw_shops, draw_shop_tooltip;
# duel/ui/layout.py: shop_panels). Маг рядом с магазином и открыл его клавишей (по умолчанию E): у его верхнего угла столбик товаров — значок
# и цена (слабому герою — нужный уровень и притушенный значок); свой каст — следующий ранг (II … V, римская
# цифра у значка; цена — цена каста × ранг), каст напарника не предлагаем, касты продаёт только свой магазин. Наведение — строка подсвечена, рядом подсказка: имя,
# описание, цена. В своём магазине (база) под товарами — раздел «Sell»: свои артефакты с ценой продажи; щелчок
# продаёт (on_buy("sell:<ячейка>")). Из ячеек HUD не продаётся — щелчок по ячейке там всегда ячейка.
#
#   shop.setup(assets, on_buy)              # on_buy(kind) — партия шлёт {"type": "buy", "kind"}
#   shop.bounds = Rect2(0, 84, 1000, 640)   # где поле на экране (панель — в его верхнем углу)
#   shop.refresh(state, me, phase)          # каждый кадр
# Ролик (scene_player.gd) ставит ту же панель, а «мышь» ведёт сценарий: scripted_hover = артефакт,
# side = "blue"/"red" — у какого угла кадра.
extends Control

const Fx = preload("res://scripts/render/fx.gd")
const UI = preload("res://scripts/ui/ui.gd")
const WIDTH := 80.0          # SHOP_WIDTH
const ROW_H := 52.0          # SHOP_ROW_H
const PAD := 8.0             # SHOP_PAD

var assets
var fx: Fx
var on_buy := Callable()
var bounds := Rect2(0, 84, 1000, 640)
var side := ""               # "" — по магу (синие слева, красные справа)
var scripted := false        # ролик: наведение — scripted_hover, а не мышь
var scripted_hover := ""
var stock: Array = []        # что видно сейчас: товары, потом "sell:<ячейка>" — свои на продажу
var me: Dictionary = {}
var hover := ""
var sell_from := -1          # с какой строки stock начинается «Sell» (-1 — продажи нет)
const SELL_HEAD := 20.0      # высота заголовка «Sell»


func setup(a, buy := Callable()) -> void:
	assets = a
	fx = Fx.new(a)
	on_buy = buy
	mouse_filter = MOUSE_FILTER_STOP


const ROMAN := ["", "I", "II", "III", "IV", "V", "VI", "VII"]


# Ранг каста у мага (1 — не поднимали; 0 — каста нет).
static func rank_of(kind: String, p: Dictionary) -> int:
	var mine: Array = p.get("items") if p.get("items") is Array else []
	if not mine.has(kind):
		return 0
	var ranks: Dictionary = p.get("ranks") if p.get("ranks") is Dictionary else {}
	return int(ranks.get(kind, 1))


static func stock_for(state, p: Dictionary, items: Dictionary, rank_max := 5) -> Array:
	if p.is_empty() or not p.get("in_shop"):
		return []
	var shop = null
	for s in state.get("shops", []):
		if s.get("kind") == p.get("shop"):
			shop = s
	if shop == null:
		return []
	var team = p.get("team", p["id"])
	var owned := {}
	for k in (p.get("items") if p.get("items") is Array else []):
		if k != null and (not items.get(k, {}).get("cast", false) or rank_of(str(k), p) >= rank_max):
			owned[k] = true                   # свой каст — в продаже, пока ранг не высший
	for q in state.get("players", []):
		if q.get("team") == team and q.get("id") != p.get("id"):
			for k in (q.get("items") if q.get("items") is Array else []):
				if k != null and items.get(k, {}).get("cast", false):
					owned[k] = true
	if p.get("max_mana") and shop.get("kind") in ["blue", "red"] and shop.get("kind") != team:
		return []                             # касты продаёт только свой магазин
	var out := []
	for k in shop.get("stock", []):
		if not owned.has(k):
			out.append(k)
	return out


func refresh(state, p: Dictionary, room_phase: String, open := true) -> void:
	var items: Dictionary = assets.content.get("items", {}) if assets != null else {}
	var playing: bool = state != null and state.get("winner") == null and room_phase in ["play", "scene"]
	var rank_max: int = assets.content.get("config", {}).get("CAST_RANK_LEVELS", [1, 5, 10, 15, 20]).size()
	stock = stock_for(state, p, items, rank_max) if playing and open else []
	sell_from = -1
	if playing and open and p.get("in_shop") and p.get("shop") == p.get("team"):   # свой магазин — и продажа
		var sells: Array = p.get("item_sell") if p.get("item_sell") is Array else []
		var mine: Array = p.get("items") if p.get("items") is Array else []
		var rows := []
		for i in mini(sells.size(), mine.size()):
			if sells[i] != null and mine[i] != null:
				rows.append("sell:%d" % i)
		if not rows.is_empty():
			sell_from = stock.size()
			stock = stock + rows
	me = p
	visible = not stock.is_empty()
	if not visible:
		return
	var left := side == "blue" if side != "" else str(p.get("id", "blue")).begins_with("blue")
	position = Vector2(bounds.position.x if left else bounds.end.x - WIDTH, bounds.position.y)
	size = Vector2(WIDTH, 2 * PAD + ROW_H * stock.size() + (SELL_HEAD if sell_from >= 0 else 0.0))
	if scripted:
		hover = scripted_hover if scripted_hover in stock else ""
	else:
		var m := get_local_mouse_position()
		hover = ""
		if Rect2(Vector2.ZERO, size).has_point(m):
			var i := _row_at(m.y)
			if i >= 0 and i < stock.size():
				hover = str(stock[i])
	queue_redraw()


# Верх строки i (под строками покупки — заголовок «Sell») и строка под точкой y.
func _row_y(i: int) -> float:
	return PAD + i * ROW_H + (SELL_HEAD if sell_from >= 0 and i >= sell_from else 0.0)


func _row_at(y: float) -> int:
	for i in stock.size():
		if y >= _row_y(i) and y < _row_y(i) + ROW_H:
			return i
	return -1


# Строка продажи: что за артефакт и почём.
func _sell_kind(entry: String) -> String:
	var mine: Array = me.get("items") if me.get("items") is Array else []
	var i := int(entry.trim_prefix("sell:"))
	return str(mine[i]) if i < mine.size() and mine[i] != null else ""


func _sell_price(entry: String) -> int:
	var sells: Array = me.get("item_sell") if me.get("item_sell") is Array else []
	var i := int(entry.trim_prefix("sell:"))
	return int(sells[i]) if i < sells.size() and sells[i] != null else 0


func price(kind: String, p: Dictionary) -> int:
	var cfg: Dictionary = assets.content.get("config", {})
	var gp: Array = cfg.get("GEAR_PRICES", [])
	if kind in cfg.get("GEAR_ITEMS", []) and not gp.is_empty():
		var gear: Array = p.get("gear") if p.get("gear") is Array else []
		return int(gp[mini(gear.count(kind), gp.size() - 1)])
	var base := int(assets.content.get("items", {}).get(kind, {}).get("price", 0))
	return base * (rank_of(kind, p) + 1)     # следующий ранг каста — цена × его номер


# С какого уровня героя продаётся: снаряжение — по следующему стаку (GEAR_LEVELS), остальное — из пакета.
func need_level(kind: String, p: Dictionary) -> int:
	if scripted:
		return 1                 # ролик: магазин с ценами, без замков по уровню героя
	var cfg: Dictionary = assets.content.get("config", {})
	var gl: Array = cfg.get("GEAR_LEVELS", [])
	if kind in cfg.get("GEAR_ITEMS", []) and not gl.is_empty():
		var gear: Array = p.get("gear") if p.get("gear") is Array else []
		return int(gl[mini(gear.count(kind), gl.size() - 1)])
	var rl: Array = cfg.get("CAST_RANK_LEVELS", [])
	if assets.content.get("items", {}).get(kind, {}).get("cast", false) and not rl.is_empty():
		return int(rl[mini(rank_of(kind, p), rl.size() - 1)])     # следующий ранг каста
	return int(assets.content.get("items", {}).get(kind, {}).get("need_level", 1))


func _font(bold := false) -> Font:
	var f: Font = assets.font("fonts/DejaVuSansCondensed%s.ttf" % ("-Bold" if bold else "")) if assets != null else null
	return f if f != null else get_theme_default_font()


func _draw() -> void:
	if stock.is_empty():
		return
	var accent: Color = UI.TEAM.get(str(me.get("team", me.get("id", "blue"))), Color.WHITE)
	var panel := Rect2(Vector2.ZERO, size)
	draw_rect(panel, Color8(8, 9, 15))
	draw_rect(panel.grow(-1), accent, false, 2)
	for i in range(1, stock.size()):
		if i != sell_from:
			var y := _row_y(i) - 1
			draw_line(Vector2(3, y), Vector2(WIDTH - 4, y), Color8(34, 32, 44), 1)
	var money := Fx.rgb(assets.content.get("config", {}).get("MONEY_COLOR"), Color8(255, 210, 80))
	if sell_from >= 0:                        # заголовок раздела продажи
		var hy := _row_y(sell_from) - SELL_HEAD
		draw_line(Vector2(3, hy + 2), Vector2(WIDTH - 4, hy + 2), accent, 1)
		var t := "Sell"
		var tw := _font(true).get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
		draw_string(_font(true), Vector2((WIDTH - tw) / 2, hy + 15), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color8(200, 200, 210))
	var hover_y := 0.0
	for i in stock.size():
		var kind := str(stock[i])
		var row := Rect2(1, _row_y(i), WIDTH - 2, ROW_H)
		if kind.begins_with("sell:"):         # свой артефакт на продажу: значок и «+цена»
			var cy2 := row.get_center().y
			if kind == hover:
				var sb2 := StyleBoxFlat.new()
				sb2.bg_color = Color8(42, 48, 68)
				sb2.border_color = accent
				sb2.set_border_width_all(1)
				sb2.set_corner_radius_all(3)
				draw_style_box(sb2, row)
				hover_y = cy2
			fx.icon(self, _sell_kind(kind), Vector2(26, cy2), 18)
			draw_string(_font(), Vector2(48, cy2 + 5), "+%d" % _sell_price(kind), HORIZONTAL_ALIGNMENT_LEFT, -1, 14,
				Color8(235, 235, 235) if kind == hover else money)
			continue
		var cy := row.get_center().y
		var on := kind == hover
		if on:
			var sb := StyleBoxFlat.new()
			sb.bg_color = Color8(42, 48, 68)
			sb.border_color = accent
			sb.set_border_width_all(1)
			sb.set_corner_radius_all(3)
			draw_style_box(sb, row)
			hover_y = cy
		var need := need_level(kind, me)
		var txt := ""
		var col := money
		if int(me.get("level", 1)) < need:     # герой ещё слаб: вместо цены — нужный уровень, значок притушен
			fx.icon(self, kind, Vector2(26, cy), 18)
			draw_circle(Vector2(26, cy), 20, Color8(8, 9, 15))
			fx.icon(self, kind, Vector2(26, cy), 14)
			txt = "Lv%d" % need
			col = Color8(120, 120, 130)
		else:
			var cost := price(kind, me)
			txt = str(cost)
			col = Color8(235, 235, 235) if on else money
			if int(me.get("money", 0)) < cost:     # не хватает денег: значок притушен, цена серая и зачёркнута
				draw_circle(Vector2(26, cy), 20, Color8(8, 9, 15))
				fx.icon(self, kind, Vector2(26, cy), 14)
				col = Color8(120, 120, 130)
				var w := _font().get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
				draw_line(Vector2(46, cy), Vector2(50 + w, cy), col, 2)
			else:
				fx.icon(self, kind, Vector2(26, cy), 18)
		draw_string(_font(), Vector2(48, cy + 5), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, col)
		var next := rank_of(kind, me) + 1
		if next > 1:                          # подъём ранга: римская цифра нового ранга у значка
			_rank_badge(Vector2(26, cy), next)
	if hover != "":
		var cursor := get_local_mouse_position() if not scripted else Vector2(WIDTH - 10, hover_y)
		_tooltip(cursor, hover)
		if scripted:
			_arrow(cursor)


# Подсказка к товару у курсора: имя, описание (до 5 строк), цена; рамка — цветом артефакта. Не вылезает
# за поле (bounds), справа нет места — слева от панели.
func _tooltip(cursor: Vector2, kind: String) -> void:
	var title_font := _font()
	var body_font := _font()
	var selling := kind.begins_with("sell:")
	var entry := kind
	if selling:
		kind = _sell_kind(entry)
	var lines := _wrap(body_font, assets.item_help(kind), 260, 12).slice(0, 5)
	var w := 280.0
	var h := 12 + 17 + 6 + lines.size() * 15 + 8 + 14 + 10
	var screen_cursor := position + cursor
	var x := minf(bounds.end.x - w - 6, maxf(bounds.position.x + 6, screen_cursor.x + 16))
	var y := minf(bounds.end.y - h - 6, maxf(bounds.position.y + 4, screen_cursor.y + 14))
	var box := Rect2(Vector2(x, y) - position, Vector2(w, h))
	if box.intersects(Rect2(Vector2.ZERO, size)):         # налезла на панель — по другую сторону
		box.position.x = -w - 6 if position.x > bounds.get_center().x else WIDTH + 6
	draw_rect(box, Color8(8, 10, 17, 245))
	var c = assets.content.get("items", {}).get(kind, {}).get("color", [255, 222, 140])
	var edge := Color8(int(c[0]), int(c[1]), int(c[2])) if c is Array and c.size() >= 3 else Color8(255, 222, 140)
	var sb := StyleBoxFlat.new()
	sb.draw_center = false
	sb.border_color = edge
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(6)
	draw_style_box(sb, box)
	var yy := box.position.y + 8 + 14
	draw_string(title_font, Vector2(box.position.x + 10, yy), assets.item_name(kind), HORIZONTAL_ALIGNMENT_LEFT, -1, 14,
		Color8(255, 222, 140))
	yy += 10
	for line in lines:
		yy += 15
		draw_string(body_font, Vector2(box.position.x + 10, yy - 3), str(line), HORIZONTAL_ALIGNMENT_LEFT, -1, 12,
			Color8(235, 235, 235))
	var cost_line := ("Sell for %d" % _sell_price(entry)) if selling else str(price(kind, me))
	draw_string(body_font, Vector2(box.position.x + 10, yy + 15), cost_line, HORIZONTAL_ALIGNMENT_LEFT, -1, 12,
		Fx.rgb(assets.content.get("config", {}).get("MONEY_COLOR"), Color8(255, 210, 80)))


# Римская цифра ранга каста у значка (снизу справа): тёмная плашка, золотые буквы.
func _rank_badge(center: Vector2, rank: int) -> void:
	var t: String = ROMAN[clampi(rank, 0, ROMAN.size() - 1)]
	var f := _font(true)
	var w := f.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x + 6
	var r := Rect2(center + Vector2(17 - w, 6), Vector2(w, 14))
	draw_rect(r, Color8(8, 9, 15, 230))
	draw_rect(r, Color8(255, 210, 80), false, 1)
	draw_string(f, r.position + Vector2(3, 11), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color8(255, 222, 140))


# Стрелка мыши поверх магазина (draw_shop_cursor): в партии системный курсор спрятан, в ролике — «рука» сценария.
func _arrow(p: Vector2) -> void:
	var pts := PackedVector2Array([p, p + Vector2(0, 17), p + Vector2(5, 13), p + Vector2(9, 21),
		p + Vector2(12, 19), p + Vector2(8, 12), p + Vector2(14, 11)])
	draw_colored_polygon(pts, Color8(16, 12, 20))
	pts.append(p)
	draw_polyline(pts, Color8(245, 245, 245), 2)


static func _wrap(font: Font, text: String, width: float, fs: int) -> Array:
	var out := []
	var line := ""
	for word in text.split(" "):
		var test := word if line == "" else line + " " + word
		if font.get_string_size(test, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width and line != "":
			out.append(line)
			line = word
		else:
			line = test
	if line != "":
		out.append(line)
	return out


func _gui_input(e: InputEvent) -> void:
	if scripted or not (e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT):
		return
	var i := _row_at(e.position.y)
	if i >= 0 and i < stock.size() and on_buy.is_valid():
		on_buy.call(str(stock[i]))
	accept_event()
