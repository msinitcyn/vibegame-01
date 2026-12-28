# Полоса сверху, одна строка: у каждой стороны — «Жжение земли», ячейки, имя, деньги, патроны, эффекты.
# Уровень, жизни и мана — у модели на поле (field_view.gd), таймера волн нет. 2×2 — двое в половине.
#
#   hud.assets = assets; hud.state = снимок; hud.me = своё место; hud.names = {место: имя}; hud.armed = выбор
extends Node2D

var W := 1200.0                  # ширина полосы — ширина поля на экране (play_screen._fit)
const Perf = preload("res://scripts/app/perf.gd")
const HUD_H := 42                 # полоса в одну строку; поле — сразу под ней
const CELL_1V1 := 32              # ячейка инвентаря (и «Жжения») в 1×1
const CELL_2V2 := 28              # …в 2×2, если двоим в половине тесно
const CELL_GAP := 3
const POTION_GAP := 8                        # зазор между ячейками артефактов и ячейками банок
const CENTER_GAP := 8             # от середины полосы до «Жжения»
const EDGE := 8                   # от края полосы
const INFO_GAP := 10              # ячейки → имя и значки
const SLOT_GAP := 18              # 2×2: от черты между магами до имени
const MIN_SQUEEZE := 0.9          # строку значков сжимаем не сильнее — дальше прячем значки
const CHIP_R := 9
const CHIP_GAP := 10
const BG := Color8(30, 33, 45)
const CELL := Color8(22, 24, 34)
const GREY := Color8(120, 120, 130)
const POTION_CELL := Color8(86, 64, 40)     # ячейка с расходником (банки, POTIONS): «кожаный» светлее и теплее каста
const POTION_EDGE := Color8(205, 170, 110)  # …и двойная светлая рамка: видно и без различения цветов
const WHITE := Color(1, 1, 1)
const GOLD_TEXT := Color8(255, 235, 140)
const TEAM := {"blue": Color(0.51, 0.78, 1.0), "red": Color(1.0, 0.31, 0.31)}

var assets
var state = null
var me = null
var names := {}
var armed = null
var keys := ["1", "2", "3", "4", "5", "6"]
var banner := ""                 # крупная надпись посреди поля: отсчёт, «вы смотрите»
var extend := 0.0                # окно шире сцены: фон полосы тянется на столько влево и вправо
var burn_key := "Q"
var _tips := []                  # [Rect2, что под ним] — собирается каждой отрисовкой: ячейки, «Жжение», значки
var _hover := {"key": null, "since": 0}
var selling := false                          # открыт свой магазин: на своих ячейках — монета и цена продажи
var hover_kind = null                         # артефакт в ячейке под мышью (сразу, без задержки) — поле рисует его подсказку
const TIP_DELAY := 420           # мс: подсказка к ячейке — когда мышь задержалась (как в старом клиенте)


func cfg(key: String, default = null):
	return assets.content.get("config", {}).get(key, default) if assets else default


func col(key: String, default := WHITE) -> Color:
	var c = cfg(key)
	return Color8(int(c[0]), int(c[1]), int(c[2])) if c is Array else default


func font(bold := false) -> Font:
	if assets == null:
		return ThemeDB.fallback_font
	var f = assets.font("fonts/DejaVuSansCondensed-Bold.ttf" if bold else "fonts/DejaVuSansCondensed.ttf")
	return f if f else ThemeDB.fallback_font


# Число из JSON (там все числа — float) целым: 40.0 -> "40".
static func n(x) -> String:
	return str(int(x)) if x != null else "0"


func label(pid: String) -> String:
	var n = names.get(pid)
	if n == "bot":
		return assets.text("name.bot") if assets else "Bot"
	return n if n else pid


func side_color(p: Dictionary) -> Color:
	return TEAM.get(p.get("team", p["id"]), WHITE)


func _draw() -> void:
	var t0 := Time.get_ticks_usec()
	_draw_all()
	Perf.add("hud", Time.get_ticks_usec() - t0)


func _draw_all() -> void:
	draw_rect(Rect2(-extend, 0, W + 2 * extend, HUD_H), BG)       # полоса во всю ширину окна
	draw_line(Vector2(-extend, HUD_H), Vector2(W + extend, HUD_H), GREY, 1)
	_tips = []
	if state == null or assets == null:
		return
	if banner != "":
		_text_c(banner, Vector2(W / 2, 300), 48 if banner.length() < 4 else 22, Color(1, 1, 1, 0.9), true)
	if state.get("winner") != null:                      # итог партии — поверх поля, по центру ширины W
		var wid := str(state.get("winner"))
		var wname := ""
		for p in state.get("players", []):
			if str(p.get("team", p.get("id"))) == wid:
				var nm: Dictionary = names if names is Dictionary else {}
				wname = str(nm.get(str(p.get("id")), ""))
				if wname == "":
					wname = str(p.get("name", p.get("id")))
				break
		var line := ("%s wins" % wname) if wname != "" else ("%s wins" % wid.capitalize())
		var tw := font(true).get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, 32).x
		var bw := tw + 64.0                               # плашка — по надписи, с полями по 32
		draw_rect(Rect2(W / 2 - bw / 2, 372, bw, 56), Color(0, 0, 0, 0.7))
		_text_c(line, Vector2(W / 2, 410), 32, TEAM.get(wid, WHITE), true)
	for sl in _slots():
		if sl["edge"] != null:                        # 2×2: черта между двумя магами одной стороны
			draw_line(Vector2(sl["edge"], 6), Vector2(sl["edge"], HUD_H - 6), GREY.darkened(0.3), 1)
		_cells(sl["p"], sl["cells"], sl["cell"])
		_burn_cell(sl["p"], sl["burn"])
		_tips.append([sl["burn"], {"burn": sl["p"]}])
		_info(sl)
	if drag_from >= 0:                       # тащим артефакт: значок под курсором
		var items: Array = drag_items
		if drag_from < items.size() and items[drag_from] != null:
			_icon(str(items[drag_from]), get_local_mouse_position(), 16, 0.85)
	_tooltip()


# ------------------------------------------------------------------ подсказки (duel/ui/play.py draw_hud_tooltips)

# Под мышью ячейка с артефактом (после задержки), «Жжение» или значок эффекта — карточка под полосой:
# имя и описание (до 5 строк), рамка — цветом артефакта.
func _tooltip() -> void:
	var pos := get_local_mouse_position()
	var hit = null
	for t in _tips:
		if t[0].has_point(pos):
			hit = t
			break
	hover_kind = null
	if hit == null:
		_hover = {"key": null, "since": 0}
		return
	var what = hit[1]
	if what is Array:
		hover_kind = what[2]
	var now := Time.get_ticks_msec()
	if what is Array:                                  # ячейка: [место, номер, артефакт] — с задержкой
		var key := str(what)
		if _hover["key"] != key:
			_hover = {"key": key, "since": now}
		if now - int(_hover["since"]) < TIP_DELAY:
			return
		_card(hit[0], assets.item_name(what[2]), _item_color(what[2]), assets.item_help(what[2]))
	elif what is Dictionary:                           # «Жжение»: сейчас горит / перезарядка / готово + что делает
		var p: Dictionary = what["burn"]
		var on := float(p.get("land_burn", 0) if p.get("land_burn") != null else 0)
		var cd := float(p.get("land_burn_cd", 0) if p.get("land_burn_cd") != null else 0)
		var st: String = assets.text("burn.on").format({"s": "%d" % ceili(on)}) if on > 0 else \
			assets.text("burn.cd").format({"s": "%d" % ceili(cd)}) if cd > 0 else assets.text("burn.ready")
		var help: String = assets.text("burn.help").format({"time": String.num(float(cfg("LAND_BURN_TIME", 8.0))),
			"cd": String.num(float(cfg("LAND_BURN_COOLDOWN", 30.0)))})
		_card(hit[0], assets.text("keys.burn"), Color8(255, 140, 50), st + " " + help)
	else:                                              # значок эффекта или снаряжения
		var kind := str(what)
		if assets.content.get("items", {}).has(kind):
			_card(hit[0], assets.item_name(kind), _item_color(kind), assets.item_help(kind))


func _card(anchor: Rect2, title: String, color: Color, body: String) -> void:
	var f := font()
	var fb := font(true)
	var lines := _wrap(f, body, 260, 12).slice(0, 5)
	var w := 280.0
	var h := 12 + 16 + 6 + lines.size() * 15 + 6
	var x := clampf(anchor.position.x, -extend + 6, W + extend - w - 6)
	var box := Rect2(x, HUD_H + 4, w, h)
	draw_rect(box, Color8(8, 10, 17, 245))
	var sb := StyleBoxFlat.new()
	sb.draw_center = false
	sb.border_color = color
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(6)
	draw_style_box(sb, box)
	var yy := box.position.y + 8 + 14
	draw_string(fb, Vector2(box.position.x + 10, yy), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, color)
	yy += 6
	for line in lines:
		yy += 15
		draw_string(f, Vector2(box.position.x + 10, yy), str(line), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, WHITE)


static func _wrap(f: Font, text: String, width: float, fs: int) -> Array:
	var out := []
	var line := ""
	for word in text.split(" ", false):
		var next := word if line == "" else line + " " + word
		if line != "" and f.get_string_size(next, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width:
			out.append(line)
			line = word
		else:
			line = next
	if line != "":
		out.append(line)
	return out


# Места в полосе: у каждой стороны своя половина (синие слева, красные справа, зеркально); в 2×2 половина
# делится на двоих. В месте мага от центра наружу: «Жжение», ячейки 1–4, потом имя, деньги, патроны, эффекты.
#   {p, left, cell, cells: [Rect2 ×4], burn: Rect2, info: [x0, x1]}
func _slots() -> Array:
	var out := []
	if state == null:
		return out
	var by_side := {"blue": [], "red": []}
	for p in state.get("players", []):
		by_side["blue" if str(p.get("team", p["id"])) == "blue" else "red"].append(p)
	for side in by_side:
		var list: Array = by_side[side]
		list.sort_custom(func(a, b): return str(a["id"]) < str(b["id"]))   # капитан (blue) ближе к центру
		var left: bool = side == "blue"
		var n := list.size()
		if n == 0:
			continue
		var half: float = W / 2.0 + extend - CENTER_GAP - EDGE     # до края окна, а не сцены
		var sw: float = half / n
		var cs: int = CELL_1V1 if n == 1 or sw >= 340 else CELL_2V2
		var inv_n: int = cfg("INVENTORY_SIZE", 4)
		var y := (HUD_H - cs) / 2.0
		for i in n:
			var edge_in: float = W / 2.0 - CENTER_GAP - i * sw if left else W / 2.0 + CENTER_GAP + i * sw
			var outer: float = edge_in - sw if left else edge_in + sw
			var shift := 6.0 if i > 0 else 0.0           # от черты до «Жжения» соседа
			var inner: float = edge_in - shift if left else edge_in + shift
			var burn := Rect2(inner - cs if left else inner, y, cs, cs)
			var cells := []
			for k in inv_n:
				# слева ячейки 1..4 идут слева направо и упираются в «Жжение»; справа — от «Жжения» вправо
				var x: float = inner - cs - (inv_n - k) * (cs + CELL_GAP) if left else inner + (k + 1) * (cs + CELL_GAP)
				cells.append(Rect2(x, y, cs, cs))
			for j in 2:                        # банки лечения и маны — снаружи от ячеек, через зазор
				var first: Rect2 = cells[0] if left else cells[inv_n - 1]
				var x: float = first.position.x - POTION_GAP - (2 - j) * (cs + CELL_GAP) + CELL_GAP if left \
					else first.end.x + POTION_GAP + j * (cs + CELL_GAP)
				cells.append(Rect2(x, y, cs, cs))
			var block := (inv_n + 1) * (cs + CELL_GAP) + POTION_GAP + 2 * (cs + CELL_GAP)
			var pad: float = SLOT_GAP if i < n - 1 else 0.0     # за внешним краем — «Жжение» соседа по команде
			var info := [outer + pad, inner - block - INFO_GAP] if left else [inner + block + INFO_GAP, outer - pad]
			out.append({"p": list[i], "left": left, "cell": cs, "cells": cells, "burn": burn, "info": info,
				"edge": outer if i < n - 1 else null})
	return out


# Ячейка своего мага под точкой панели (номер) или -1.
var drag_from := -1                     # перетаскивание артефакта между ячейками: откуда (-1 — нет)
var drag_items: Array = []


func cell_at(pos: Vector2, pid) -> int:
	for sl in _slots():
		if str(sl["p"]["id"]) == str(pid):
			for i in sl["cells"].size():
				if sl["cells"][i].has_point(pos):
					return i
	return -1


# Чья кнопка «Жжения» под точкой панели (место) или null.
func burn_at(pos: Vector2):
	for sl in _slots():
		if sl["burn"].has_point(pos):
			return sl["p"]["id"]
	return null


# ------------------------------------------------------------------ ячейки

# Расходник (банка): в пакете содержимого не каст и не снаряжение — тратится по штуке.
func _is_potion(kind: String) -> bool:
	var pots = assets.content.get("config", {}).get("POTIONS", []) if assets else []
	return pots is Array and kind in pots

func _cells(p: Dictionary, cells: Array, size: int) -> void:
	var color := side_color(p)
	var mine: bool = p["id"] == me
	var items: Array = p.get("items", [])
	var charges: Array = p.get("charges", [])
	var counts: Array = p.get("counts", [])
	var cds: Array = p.get("item_cd", [])
	var costs: Array = p.get("item_mana", [])
	var pots: Array = p.get("potions", [0, 0]) if p.get("potions") is Array else [0, 0]
	var pot_kinds: Array = cfg("POTIONS", ["heal_potion", "mana_potion"])
	for i in cells.size():
		var rect: Rect2 = cells[i]
		if i >= 4:                               # ячейки банок: значок всегда (пустая — бледный), число — сколько
			var pk := str(pot_kinds[i - 4])
			var cnt := int(pots[i - 4]) if i - 4 < pots.size() else 0
			draw_rect(rect, POTION_CELL)
			draw_rect(rect, color if cnt > 0 else GREY, false, 1)
			_icon(pk, rect.get_center(), size / 2.0 - 4, 1.0 if cnt > 0 else 0.3)
			_tips.append([rect, [str(p["id"]), i, pk]])
			if cnt > 0:
				_text_r("×" + n(cnt), Vector2(rect.end.x - 2, rect.position.y + 11), 11, GOLD_TEXT, true)
			if p.get("effects", {}).has(pk):     # пьёт — подсветка, пока действует (попадание собьёт)
				draw_rect(rect.grow(1), Color8(120, 255, 160), false, 2)
			if mine:
				_text_r(keys[i], Vector2(rect.end.x - 3, rect.end.y - 2), 11, WHITE, true)
			continue
		var kind = items[i] if i < items.size() else null
		var potion := kind != null and _is_potion(str(kind))
		draw_rect(rect, POTION_CELL if potion else CELL)
		draw_rect(rect, color if kind else GREY, false, 1)
		if potion:
			draw_rect(rect.grow(-3), POTION_EDGE, false, 1)
		if mine and armed != null and armed[0] == i:
			var k := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 120.0)
			draw_rect(rect.grow(2), Color8(255, int(200 + 40 * k), 80), false, 3)
		if kind:
			_tips.append([rect, [str(p["id"]), i, str(kind)]])
			_icon(kind, rect.get_center(), size / 2.0 - 4)
			if i < charges.size() and charges[i]:
				_text(n(charges[i]), rect.position + Vector2(2, 11), 11, GOLD_TEXT, true)
			var rank := int((p.get("ranks") if p.get("ranks") is Dictionary else {}).get(str(kind), 1))
			if rank > 1:                                        # ранг каста (II … V) — снизу слева
				_text(["", "I", "II", "III", "IV", "V", "VI", "VII"][mini(rank, 7)],
					Vector2(rect.position.x + 2, rect.end.y - 2), 11, GOLD_TEXT, true)
			if i < counts.size() and (counts[i] > 1 or potion):     # у банок число — всегда: расходуются
				_text_r("×" + n(counts[i]), Vector2(rect.end.x - 2, rect.position.y + 11), 11, GOLD_TEXT, true)
			var act := _slot_effect(p, str(kind))
			if act >= 0:                                        # свой бафф этой ячейки ещё действует — полоска сверху
				draw_rect(Rect2(rect.position.x + 2, rect.position.y + 2, rect.size.x - 4, 4), Color(0, 0, 0, 0.7))
				draw_rect(Rect2(rect.position.x + 2, rect.position.y + 2, roundf((rect.size.x - 4) * act), 4), color.lightened(0.3))
			if i < cds.size() and cds[i]:                       # кулдаун — тёмная шторка снизу на оставшуюся долю
				var h := roundf(rect.size.y * minf(1.0, cds[i]))
				draw_rect(Rect2(rect.position.x, rect.end.y - h, rect.size.x, h), Color(0, 0, 0, 0.59))
			if i < costs.size() and costs[i] and p.get("mana", 0) < costs[i]:     # не хватает маны
				draw_rect(rect, Color8(10, 20, 60, 150))
				_text_c(n(costs[i]), rect.get_center() + Vector2(0, 4), 11, Color8(140, 180, 255), true)
			var sells: Array = p.get("item_sell", [])
			if mine and selling and i < sells.size() and sells[i] != null:     # щелчок по ячейке продаст
				draw_rect(rect, Color(0, 0, 0, 0.45))
				var cc := rect.position + Vector2(8, 8)
				draw_circle(cc, 6, Color8(120, 82, 20))
				draw_arc(cc, 6, 0, TAU, 20, GOLD_TEXT, 2)
				_text_c(n(sells[i]), rect.get_center() + Vector2(0, 5), 12, GOLD_TEXT, true)
			if p.get("effects", {}).has("noitems") and kind != "cleanse":
				draw_line(Vector2(rect.position.x, rect.end.y), Vector2(rect.end.x, rect.position.y), Color8(200, 90, 200), 2)
		if mine:
			_text_r(keys[i], Vector2(rect.end.x - 3, rect.end.y - 2), 11, WHITE, true)


func _icon(kind: String, center: Vector2, r: float, alpha := 1.0) -> void:
	var path: String = assets.content.get("items", {}).get(kind, {}).get("icon", "icons/%s.png" % kind)
	var tex = assets.texture(path)
	if tex == null:
		tex = assets.texture("icons/%s.png" % kind)
	if tex == null:
		draw_circle(center, r, Color(0.6, 0.6, 0.6, alpha))
		return
	draw_texture_rect(tex, Rect2(center - Vector2(r, r), Vector2(2 * r, 2 * r)), false, Color(1, 1, 1, alpha))


# «Жжение земли» (кнопка Q): готово — рамка цвета игрока; жжёт — пылает и тает по времени;
# перезарядка — шторка снизу и секунды (как draw_burn_button старого клиента).
func _burn_cell(p: Dictionary, r: Rect2) -> void:
	var on: float = float(p.get("land_burn", 0) if p.get("land_burn") != null else 0)
	var cd: float = float(p.get("land_burn_cd", 0) if p.get("land_burn_cd") != null else 0)
	if on > 0:
		var k := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 90.0)
		draw_rect(r, Color8(120 + int(60 * k), 40, 10))
		var h: float = r.size.y * minf(1.0, on / float(cfg("LAND_BURN_TIME", 8.0)))
		draw_rect(Rect2(r.position.x, r.end.y - h, r.size.x, h), Color8(255, 150, 40))
		draw_rect(r.grow(2), Color8(255, 220, 120), false, 2)
	else:
		draw_rect(r, CELL)
		draw_rect(r, GREY if cd > 0 else side_color(p), false, 1)
	var c := r.get_center() + Vector2(0, 1)
	var rr := r.size.x / 2.0 - 6
	var flame := PackedVector2Array([c + Vector2(0, -rr - 3), c + Vector2(rr * 0.75, 0), c + Vector2(rr * 0.45, rr * 0.7),
		c + Vector2(0, rr * 0.85), c + Vector2(-rr * 0.45, rr * 0.7), c + Vector2(-rr * 0.75, 0)])
	draw_colored_polygon(flame, Color8(90, 80, 70) if cd > 0 else Color8(255, 120, 30))
	var inner := PackedVector2Array()
	for v in flame:
		inner.append(v * 0.55 + (c + Vector2(0, rr * 0.4)) * 0.45)
	draw_colored_polygon(inner, Color8(120, 110, 100) if cd > 0 else Color8(255, 220, 90))
	if cd > 0:
		var share := minf(1.0, cd / float(cfg("LAND_BURN_COOLDOWN", 30.0)))
		var h := roundf(r.size.y * share)
		draw_rect(Rect2(r.position.x, r.end.y - h, r.size.x, h), Color(0, 0, 0, 0.59))
		_text_c(str(ceili(cd)), r.get_center() + Vector2(0, 5), 13, WHITE, true)
	if p["id"] == me:                    # клавиша — только у своего
		_text_r(burn_key, Vector2(r.end.x - 3, r.end.y - 2), 10, WHITE, true)


# Имя (с жизнями команды), снаряжение и значки: деньги, патроны, эффекты с таймерами — в одну строку;
# не влезает — строка сжимается по ширине.
func _info(sl: Dictionary) -> void:
	var p: Dictionary = sl["p"]
	var left: bool = sl["left"]
	var x0: float = sl["info"][0]
	var x1: float = sl["info"][1]
	var avail := x1 - x0
	if avail <= 10:
		return
	var two: bool = sl["cell"] < CELL_1V1
	var name := label(p["id"])
	var lives = state.get("team_lives")
	var team := str(p.get("team", p["id"]))
	if lives is Dictionary and lives.has(team) and not str(p["id"]).ends_with("2"):
		name += " ♥%d" % lives[team]
	if p.get("out"):
		name += " ✕"
	var fs := 13 if two else 15
	var f := font(true)
	var name_w := f.get_string_size(name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var gear: Array = cfg("GEAR_ITEMS", [])
	var have: Array = p.get("gear", [])
	var shown_gear := []
	for g in gear:
		if have.has(g):
			shown_gear.append(g)
	var chips := chips_for(p)
	var sf := font()
	var fixed := name_w + 10 + shown_gear.size() * 22 + 6
	# не влезает — сначала прячем последние значки эффектов (деньги и патроны остаются), сжимаем чуть-чуть
	var keep := 0                            # жизни, деньги, патроны — всегда
	while keep < chips.size() and chips[keep][0] in ["+", "money", "ammo"]:
		keep += 1
	while chips.size() > keep and (fixed + _chips_w(chips, sf)) * MIN_SQUEEZE > avail:
		chips.pop_back()
	var width := fixed + _chips_w(chips, sf)
	var k := minf(1.0, avail / width)        # значки уже спрятаны — дальше только сжать, но не налезть на ячейки
	var start: float = x0 if left else x1 - width * k
	var cy := HUD_H / 2.0
	draw_set_transform(Vector2(start, cy), 0, Vector2(k, 1))
	draw_string(f, Vector2(0, fs * 0.36), name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, side_color(p))
	var gx := name_w + 10
	for g in shown_gear:
		_icon(g, Vector2(gx + 10, 0), 9)
		_tips.append([Rect2(start + gx * k, cy - 10, 20 * k, 20), g])
		var cnt := have.count(g)
		if cnt > 1:
			_text(str(cnt), Vector2(gx + 13, 10), 10, GOLD_TEXT, true)
		gx += 22
	draw_set_transform(Vector2(start + (gx + 6) * k, cy), 0, Vector2(k, 1))
	_draw_chips(chips, sf)
	var cx := 0.0                            # значки эффектов — тоже с подсказками (в экранных координатах полосы)
	for c in chips:
		var cw := _chip_w(c, sf)
		_tips.append([Rect2(start + (gx + 6 + cx) * k, cy - CHIP_R, cw * k, 2 * CHIP_R), c[0]])
		cx += cw + CHIP_GAP
	draw_set_transform(Vector2.ZERO)


func chips_for(p: Dictionary) -> Array:
	var out := []                       # уровень и мана — у модели на поле (field_view.gd)
	if p.get("lives_total", 1) > 1:
		out.append(["+", "x%d" % p.get("lives", 1), col("BAD_TEXT")])
	out.append(["money", n(p.get("money", 0)), col("MONEY_COLOR")])
	var ammo: int = p.get("ammo", 0)
	out.append(["ammo", n(ammo), col("AMMO_COLOR") if ammo > 0 else col("BAD_TEXT")])
	var weapons: Array = cfg("WEAPON_ITEMS", [])
	var effects: Dictionary = p.get("effects", {})
	var names_ := effects.keys()
	names_.sort_custom(func(a, b):
		var wa: bool = a in weapons
		var wb: bool = b in weapons
		if wa != wb:
			return wa
		return effects[a] > effects[b])
	var icons: Dictionary = assets.content.get("effects", {}).get("icon", {})
	for e in names_:
		var kind: String = icons.get(e, e)
		var t: float = effects[e]
		var text := ("%d×%d" % [p.get("shield_hits", 0), roundi(t)]) if e == "shield" else "%d" % roundi(t)
		out.append([kind, text, _item_color(kind)])
	var walls := []
	for w in state.get("walls", []):
		if w.get("owner") == p["id"]:
			walls.append(w.get("life", 0.0))
	if not walls.is_empty():
		var mx: float = walls.max()
		out.append(["wall", ("%d" % roundi(mx)) if walls.size() == 1 else "%d×%d" % [walls.size(), roundi(mx)], _item_color("wall")])
	var clones := 0
	for c in state.get("clones", []):
		if c.get("owner") == p["id"]:
			clones += 1
	if clones:
		out.append(["clones", "×%d" % clones, _item_color("clones")])
	return out


# Сколько ещё (доля 0..1) действует на маге эффект, который дала ячейка kind (сам kind или эффект с его значком,
# config EFFECT_ICON); -1 — не действует. Полное время — effects_full снимка.
func _slot_effect(p: Dictionary, kind: String) -> float:
	var effects = p.get("effects", {})
	var full = p.get("effects_full", {})
	if not effects is Dictionary or not full is Dictionary:
		return -1.0
	var icons: Dictionary = assets.content.get("effects", {}).get("icon", {})
	var best := -1.0
	for name in effects:
		if (name == kind or icons.get(name) == kind) and float(full.get(name, 0)) > 0:
			best = maxf(best, clampf(float(effects[name]) / float(full[name]), 0, 1))
	return best


func _item_color(kind: String) -> Color:
	var c = assets.content.get("items", {}).get(kind, {}).get("color")
	return Color8(int(c[0]), int(c[1]), int(c[2])) if c is Array else WHITE


func _chips_w(chips: Array, f: Font) -> float:
	var w := 0.0
	for c in chips:
		w += _chip_w(c, f) + CHIP_GAP
	return w


func _chip_w(c: Array, f: Font) -> float:
	var tw := f.get_string_size(c[1], HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
	if c[0] == "+":
		return tw
	return 2 * CHIP_R + 3 + tw


func _draw_chips(chips: Array, f: Font) -> void:
	var x := 0.0
	for c in chips:
		var kind: String = c[0]
		var ctr := Vector2(x + CHIP_R, 0)
		if kind == "money":
			draw_circle(ctr, CHIP_R, col("MONEY_COLOR"))
			draw_arc(ctr, CHIP_R - 2, 0, TAU, 16, Color8(180, 130, 30), 1.5)
		elif kind == "ammo":
			draw_rect(Rect2(ctr.x - 3, ctr.y - CHIP_R + 1, 6, 2 * CHIP_R - 2), col("AMMO_COLOR"))
		elif kind != "+":
			_icon(kind, ctr, CHIP_R)
		if kind == "+":
			draw_string(f, Vector2(x, 5), c[1], HORIZONTAL_ALIGNMENT_LEFT, -1, 14, c[2])
		else:
			draw_string(f, Vector2(x + 2 * CHIP_R + 3, 5), c[1], HORIZONTAL_ALIGNMENT_LEFT, -1, 14, c[2])
		x += _chip_w(c, f) + CHIP_GAP


# ------------------------------------------------------------------ текст

func _text(s: String, pos: Vector2, size: int, color: Color, bold := false) -> void:
	draw_string(font(bold), pos, s, HORIZONTAL_ALIGNMENT_LEFT, -1, size, color)


func _text_r(s: String, right_base: Vector2, size: int, color: Color, bold := false) -> void:
	var f := font(bold)
	var w := f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	draw_string(f, right_base - Vector2(w, 0), s, HORIZONTAL_ALIGNMENT_LEFT, -1, size, color)


func _text_c(s: String, center_base: Vector2, size: int, color: Color, bold := false) -> void:
	var f := font(bold)
	var w := f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	draw_string(f, center_base - Vector2(w / 2, 0), s, HORIZONTAL_ALIGNMENT_LEFT, -1, size, color)
