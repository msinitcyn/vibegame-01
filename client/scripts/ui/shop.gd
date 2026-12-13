# Панель магазина (задача 3.5) — как duel/ui/play.py: draw_shops и duel/ui/layout.py: shop_panels.
# Пока свой маг стоит на магазине: столбик товаров у своего верхнего угла (значок и цена; слабому герою —
# нужный уровень). Щелчок — {"type": "buy", "kind"}. Купленное (и напарником, для кастов) не предлагаем;
# касты продаёт только свой магазин. Подсказка — имя и описание артефакта.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const WIDTH := 80
const ROW_H := 52
const PAD := 8
const TOP := 84

var app
var _shown_key := ""


func setup(a) -> void:
	app = a
	mouse_filter = MOUSE_FILTER_IGNORE


func refresh(state, me: Dictionary, room_phase: String) -> void:
	var stock := stock_for(state, me, app.assets.content.get("items", {})) if room_phase == "play" and state != null and state.get("winner") == null else []
	var key := "%s|%s|%s|%s|%s" % [stock, me.get("level"), me.get("gear"), me.get("id"), me.get("items")]
	if key == _shown_key:
		return
	_shown_key = key
	UI.clear(self)
	if stock.is_empty():
		return
	var items: Dictionary = app.assets.content.get("items", {})
	var left: bool = str(me.get("id", "blue")).begins_with("blue")
	var x0 := 0 if left else 1000 - WIDTH
	var bg := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color8(8, 9, 15)
	sb.border_color = UI.TEAM.get(me.get("team", "blue"), Color.WHITE)
	sb.set_border_width_all(2)
	bg.add_theme_stylebox_override("panel", sb)
	bg.position = Vector2(x0, TOP)
	var mine: Array = []
	var slots: Array = me.get("items") if me.get("items") is Array else []   # в GDScript «x or []» — это bool
	for si in slots.size():
		if slots[si] != null:
			mine.append(si)
	bg.size = Vector2(WIDTH, 2 * PAD + ROW_H * (stock.size() + mine.size()))
	bg.mouse_filter = MOUSE_FILTER_STOP
	add_child(bg)
	for i in stock.size():
		var kind: String = stock[i]
		var info: Dictionary = items.get(kind, {})
		var b := Button.new()
		b.flat = true
		b.position = Vector2(x0 + 1, TOP + PAD + i * ROW_H)
		b.size = Vector2(WIDTH - 2, ROW_H)
		b.icon = app.assets.texture(info.get("icon", "icons/%s.png" % kind))
		b.expand_icon = true
		b.add_theme_constant_override("icon_max_width", 36)
		var need: int = int(info.get("need_level", 1))
		if int(me.get("level", 1)) < need:
			b.text = "Lv%d" % need
			b.modulate = Color(1, 1, 1, 0.5)
		else:
			b.text = str(price(kind, me))
			b.add_theme_color_override("font_color", app.hud.col("MONEY_COLOR"))
		b.tooltip_text = "%s\n%s" % [app.assets.item_name(kind), app.assets.item_help(kind)]
		b.pressed.connect(func(): app.send({"type": "buy", "kind": kind}))
		add_child(b)
	for j in mine.size():
		var slot: int = mine[j]
		var k := str(me["items"][slot])
		var info2: Dictionary = items.get(k, {})
		var sb2 := Button.new()
		sb2.flat = true
		sb2.position = Vector2(x0 + 1, TOP + PAD + (stock.size() + j) * ROW_H)
		sb2.size = Vector2(WIDTH - 2, ROW_H)
		sb2.icon = app.assets.texture(info2.get("icon", "icons/%s.png" % k))
		sb2.expand_icon = true
		sb2.add_theme_constant_override("icon_max_width", 30)
		sb2.text = "sell"
		sb2.tooltip_text = "Sell " + app.assets.item_name(k)
		sb2.pressed.connect(func(): app.send({"type": "buy", "kind": "sell:%d" % slot}))
		add_child(sb2)


func price(kind: String, me: Dictionary) -> int:
	var cfg: Dictionary = app.assets.content.get("config", {})
	var gp: Array = cfg.get("GEAR_PRICES", [])
	if kind in cfg.get("GEAR_ITEMS", []) and not gp.is_empty():
		return int(gp[mini(me.get("gear", []).count(kind), gp.size() - 1)])
	return int(app.assets.content.get("items", {}).get(kind, {}).get("price", 0))


static func stock_for(state: Dictionary, me: Dictionary, items: Dictionary) -> Array:
	if me.is_empty() or not me.get("in_shop"):
		return []
	var shop = null
	for s in state.get("shops", []):
		if s.get("kind") == me.get("shop"):
			shop = s
	if shop == null:
		return []
	var team = me.get("team", me["id"])
	var owned := {}
	for k in me.get("items", []):
		if k != null:
			owned[k] = true
	for q in state.get("players", []):
		if q.get("team") == team:
			for k in q.get("items", []):
				if k != null and items.get(k, {}).get("cast", false):
					owned[k] = true
	if me.get("max_mana") and shop.get("kind") in ["blue", "red"] and shop.get("kind") != team:
		return []                             # касты продаёт только свой магазин
	var out := []
	for k in shop.get("stock", []):
		if not owned.has(k):
			out.append(k)
	return out
