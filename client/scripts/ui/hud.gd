# Полоса сверху, одна строка: у каждой стороны — «Жжение земли», ячейки, имя, деньги, патроны, эффекты.
# Уровень, жизни и мана — у модели на поле (field_view.gd), таймера волн нет. 2×2 — двое в половине.
#
#   hud.assets = assets; hud.state = снимок; hud.me = своё место; hud.names = {место: имя}; hud.armed = выбор
extends Node2D

var W := 1200.0                  # ширина полосы — ширина поля на экране (play_screen._fit)
const Perf = preload("res://scripts/app/perf.gd")
const Fx = preload("res://scripts/render/fx.gd")
const HUD_H := 42                 # строка полосы; в 2×2 строк две (bar_h), поле — сразу под полосой
const CELL_1V1 := 26              # ячейка инвентаря, «Жжения», банок и эффектов в 1×1
const CELL_2V2 := 22              # …в 2×2, если двоим в половине тесно
const GEAR_K := 1.0               # места снаряжения — во столько раз крупнее ячейки (сейчас — как ячейки)
const CELL_GAP := 3
const POTION_GAP := 8                        # зазор между ячейками артефактов и ячейками банок
const CENTER_GAP := 8             # от середины полосы до «Жжения»
const EDGE := 8                   # от края полосы
const INFO_GAP := 4               # ячейки (банки) → эффекты — почти вплотную
const SLOT_GAP := 18              # 2×2: от черты между магами до имени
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
var sections := {}                            # id мага -> {секция: Rect2} — где что в полосе (справка «Status bar»)
var hover_kind = null                         # артефакт в ячейке под мышью (сразу, без задержки) — поле рисует его подсказку
const TIP_DELAY := 420           # мс: подсказка к ячейке — когда мышь задержалась (как в старом клиенте)


# Значение из конфига пакета (duel/config). Чисел-дублей в клиенте нет: нет ключа — ошибка в журнале, не тихая подмена.
func cfg(key: String):
	var c: Dictionary = assets.content.get("config", {}) if assets != null else {}
	if not c.has(key):
		push_error("нет в конфиге: " + key)
	return c.get(key)


func col(key: String) -> Color:
	return Fx.rgb(cfg(key))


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


# Строк в полосе: в 2×2 — две (капитаны сверху, напарники снизу), у каждого мага — целая половина ширины.
static func rows_of(st) -> int:
	if not st is Dictionary:
		return 1
	var n := {"blue": 0, "red": 0}
	for p in st.get("players", []):
		var side := "blue" if str(p.get("team", p.get("id"))) == "blue" else "red"
		n[side] += 1
	return 2 if maxi(n["blue"], n["red"]) > 1 else 1


func bar_h() -> float:
	return HUD_H * rows_of(state)


func _draw() -> void:
	var t0 := Time.get_ticks_usec()
	_draw_all()
	Perf.add("hud", Time.get_ticks_usec() - t0)


func _draw_all() -> void:
	var bh := bar_h()
	draw_rect(Rect2(-extend, 0, W + 2 * extend, bh), BG)       # полоса во всю ширину окна
	draw_line(Vector2(-extend, bh), Vector2(W + extend, bh), GREY, 1)
	if bh > HUD_H:                                    # 2×2: черта между строками
		draw_line(Vector2(-extend, HUD_H), Vector2(W + extend, HUD_H), GREY.darkened(0.4), 1)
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
	elif what is Dictionary and what.has("name"):      # имя (в полосе обрезано) — полностью
		_card(hit[0], str(what["name"]), what["color"], "")
	elif what is Dictionary:                           # «Жжение»: сейчас горит / перезарядка / готово + что делает
		var p: Dictionary = what["burn"]
		var on := float(p.get("land_burn", 0) if p.get("land_burn") != null else 0)
		var cd := float(p.get("land_burn_cd", 0) if p.get("land_burn_cd") != null else 0)
		var st: String = assets.text("burn.on").format({"s": "%d" % ceili(on)}) if on > 0 else \
			assets.text("burn.cd").format({"s": "%d" % ceili(cd)}) if cd > 0 else assets.text("burn.ready")
		var help: String = assets.text("burn.help").format({"time": String.num(float(cfg("LAND_BURN_TIME"))),
			"cd": String.num(float(cfg("LAND_BURN_COOLDOWN")))})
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
	var box := Rect2(x, bar_h() + 4, w, h)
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
		var two := rows_of(state) > 1                    # 2×2: маг на строку, каждому — вся половина
		var sw: float = half if two else half / n
		var cs: int = CELL_1V1 if n == 1 or sw >= 340 else CELL_2V2
		var ps: int = cs
		var inv_n: int = cfg("INVENTORY_SIZE")
		for i in n:
			var ry: float = HUD_H * i if two else 0.0
			var y := ry + (HUD_H - cs) / 2.0
			var py := ry + (HUD_H - ps) / 2.0
			var col := 0 if two else i
			var edge_in: float = W / 2.0 - CENTER_GAP - col * sw if left else W / 2.0 + CENTER_GAP + col * sw
			var outer: float = edge_in - sw if left else edge_in + sw
			var shift := 6.0 if col > 0 else 0.0         # от черты до «Жжения» соседа
			var inner: float = edge_in - shift if left else edge_in + shift
			var burn := Rect2(inner - cs if left else inner, y, cs, cs)
			var cells := []
			for k in inv_n:
				# слева ячейки 1..4 идут слева направо и упираются в «Жжение»; справа — от «Жжения» вправо
				var x: float = inner - cs - (inv_n - k) * (cs + CELL_GAP) if left else inner + (k + 1) * (cs + CELL_GAP)
				cells.append(Rect2(x, y, cs, cs))
			for j in 2:                        # банки лечения и маны — снаружи от ячеек, через зазор
				var first: Rect2 = cells[0] if left else cells[inv_n - 1]
				var x: float = first.position.x - POTION_GAP - (2 - j) * (ps + CELL_GAP) + CELL_GAP if left \
					else first.end.x + POTION_GAP + j * (ps + CELL_GAP)
				cells.append(Rect2(x, py, ps, ps))
			var block := (inv_n + 1) * (cs + CELL_GAP) + POTION_GAP + 2 * (ps + CELL_GAP)
			var pad: float = SLOT_GAP if col < n - 1 and not two else 0.0   # за внешним краем — «Жжение» соседа
			var info := [outer + pad, inner - block - INFO_GAP] if left else [inner + block + INFO_GAP, outer - pad]
			out.append({"p": list[i], "left": left, "cell": cs, "cells": cells, "burn": burn, "info": info,
				"edge": outer if i < n - 1 and not two else null, "cy": ry + HUD_H / 2.0})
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
	var pot_kinds: Array = cfg("POTIONS")
	for i in cells.size():
		var rect: Rect2 = cells[i]
		if i >= 4:                               # ячейки банок: значок всегда (пустая — бледный), число — сколько
			var pk := str(pot_kinds[i - 4])
			var cnt := int(pots[i - 4]) if i - 4 < pots.size() else 0
			draw_rect(rect, POTION_CELL)
			draw_rect(rect, color if cnt > 0 else GREY, false, 1)
			_icon(pk, rect.get_center(), rect.size.x / 2.0 - 4, 1.0 if cnt > 0 else 0.3)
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
			_icon(kind, rect.get_center(), rect.size.x / 2.0 - 4)
			if kind == "avatar" and _has_avatar(p):          # аватар стоит — ячейка «прыгнуть в него»
				_jump_mark(rect)
			if i < charges.size() and charges[i]:
				_text(n(charges[i]), rect.position + Vector2(2, 11), 11, GOLD_TEXT, true)
			var rank := int((p.get("ranks") if p.get("ranks") is Dictionary else {}).get(str(kind), 1))
			if rank > 1:                                        # ранг каста (II … V) — снизу слева
				_text(["", "I", "II", "III", "IV", "V", "VI", "VII"][mini(rank, 7)],
					Vector2(rect.position.x + 2, rect.end.y - 2), 11, GOLD_TEXT, true)
			if i < counts.size() and (counts[i] > 1 or potion):     # у банок число — всегда: расходуются
				_text_r("×" + n(counts[i]), Vector2(rect.end.x - 2, rect.position.y + 11), 11, GOLD_TEXT, true)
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


func _has_avatar(p: Dictionary) -> bool:
	for sm in state.get("summons", []):
		if sm.get("kind") == "avatar" and sm.get("owner") == p.get("id"):
			return true
	return false


# Значок «прыжок в аватар»: поверх значка — тёмная вуаль, яркая стрелка вверх-вправо и голубая рамка.
func _jump_mark(rect: Rect2) -> void:
	draw_rect(rect.grow(-1), Color(0.05, 0.1, 0.2, 0.45))
	var c := rect.get_center()
	var a := rect.size.x * 0.3
	var tip := c + Vector2(a, -a)
	var col := Color8(200, 240, 255)
	draw_line(c + Vector2(-a, a), tip, Color8(16, 12, 20), 5)
	draw_line(c + Vector2(-a, a), tip, col, 3)
	draw_colored_polygon(PackedVector2Array([tip + Vector2(2, -2), tip + Vector2(-a * 0.9, -1), tip + Vector2(1, a * 0.9)]), col)
	draw_rect(rect.grow(1), Color8(140, 220, 255), false, 2)


func _icon(kind: String, center: Vector2, r: float, alpha := 1.0, tint := Color.WHITE) -> void:
	var path: String = assets.content.get("items", {}).get(kind, {}).get("icon", "icons/%s.png" % kind)
	var tex = assets.texture(path)
	if tex == null:
		tex = assets.texture("icons/%s.png" % kind)
	if tex == null:
		draw_circle(center, r, Color(0.6, 0.6, 0.6, alpha))
		return
	draw_texture_rect(tex, Rect2(center - Vector2(r, r), Vector2(2 * r, 2 * r)), false, Color(tint.r, tint.g, tint.b, alpha))


# «Жжение земли» (кнопка Q): готово — рамка цвета игрока; жжёт — пылает и тает по времени;
# перезарядка — шторка снизу и секунды (как draw_burn_button старого клиента).
# Значок «Жжения земли»: язык пламени (dim — на перезарядке, серый); outer/core — свои цвета (земля мобов).
func _flame(c: Vector2, rr: float, dim := false, outer := Color8(255, 120, 30), core := Color8(255, 220, 90)) -> void:
	var flame := PackedVector2Array([c + Vector2(0, -rr - 3), c + Vector2(rr * 0.75, 0), c + Vector2(rr * 0.45, rr * 0.7),
		c + Vector2(0, rr * 0.85), c + Vector2(-rr * 0.45, rr * 0.7), c + Vector2(-rr * 0.75, 0)])
	draw_colored_polygon(flame, Color8(90, 80, 70) if dim else outer)
	var inner := PackedVector2Array()
	for v in flame:
		inner.append(v * 0.55 + (c + Vector2(0, rr * 0.4)) * 0.45)
	draw_colored_polygon(inner, Color8(120, 110, 100) if dim else core)


func _burn_cell(p: Dictionary, r: Rect2) -> void:
	var on: float = float(p.get("land_burn", 0) if p.get("land_burn") != null else 0)
	var cd: float = float(p.get("land_burn_cd", 0) if p.get("land_burn_cd") != null else 0)
	if on > 0:
		var k := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 90.0)
		draw_rect(r, Color8(120 + int(60 * k), 40, 10))
		var h: float = r.size.y * minf(1.0, on / float(cfg("LAND_BURN_TIME")))
		draw_rect(Rect2(r.position.x, r.end.y - h, r.size.x, h), Color8(255, 150, 40))
		draw_rect(r.grow(2), Color8(255, 220, 120), false, 2)
	else:
		draw_rect(r, CELL)
		draw_rect(r, GREY if cd > 0 else side_color(p), false, 1)
	_flame(r.get_center() + Vector2(0, 1), r.size.x / 2.0 - 6, cd > 0)
	if cd > 0:
		var share := minf(1.0, cd / float(cfg("LAND_BURN_COOLDOWN")))
		var h := roundf(r.size.y * share)
		draw_rect(Rect2(r.position.x, r.end.y - h, r.size.x, h), Color(0, 0, 0, 0.59))
		_text_c(str(ceili(cd)), r.get_center() + Vector2(0, 5), 13, WHITE, true)
	if p["id"] == me:                    # клавиша — только у своего
		_text_r(burn_key, Vector2(r.end.x - 3, r.end.y - 2), 10, WHITE, true)


# Имя, деньги, патроны, снаряжение и эффекты — у каждого своё место (слева направо у синих, у красных — зеркально,
# от внешнего края к ячейкам): имя (не шире NAME_W, полное — в подсказке), деньги, патроны (не больше 3 знаков:
# 1K+ … 9K+), трафареты снаряжения GEAR_ITEMS (нет вещи — её тень), EFFECT_SLOTS мест под эффекты (раньше
# наложен — ближе к внешнему краю). Не влезает (2×2) — вся строка сжимается по ширине.
const NAME_W := 60.0
const ICON_R := 5.0
const NUM_W := 21.0                 # «9K+» шрифтом 11
const SLOT_GAP_IN := 2.0          # между местами снаряжения и эффектов
const EFFECT_SLOTS := 6
const GAP := 8.0
const MONEY_GAP := 3.0              # деньги и патроны — вплотную


func inv_n() -> int:
	return int(cfg("INVENTORY_SIZE"))


static func short(x) -> String:
	var v := int(x) if x != null else 0
	return str(v) if v < 1000 else "%dK+" % mini(9, v / 1000)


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
	var gear: Array = cfg("GEAR_ITEMS")
	var cs: float = sl["cell"]                                # снаряжение и эффекты — размером с ячейку
	var parts := [["name", NAME_W], ["money", 2 * ICON_R + 3 + NUM_W], ["ammo", 2 * ICON_R + 3 + NUM_W],
		["gear", gear.size() * (cs * GEAR_K + SLOT_GAP_IN)], ["effects", EFFECT_SLOTS * (cs + SLOT_GAP_IN)]]
	var width := 0.0
	for i in parts.size():
		width += parts[i][1] + (MONEY_GAP if parts[i][0] == "money" else GAP)
	width -= GAP
	var k := minf(1.0, avail / width)
	var cy: float = sl["cy"]
	var x := x0 if left else x1 - width * k                  # левый край строки
	if not left:
		parts.reverse()                                       # красные: от ячеек к краю — зеркально
	var sec := {"casts": sl["cells"][0].merge(sl["cells"][inv_n() - 1]), "burn": sl["burn"],
		"potions": sl["cells"][inv_n()].merge(sl["cells"][inv_n() + 1])}
	sections[str(p["id"])] = sec
	for part in parts:
		var w: float = part[1] * k
		var r := Rect2(x, cy - 10, w, 20)
		sec[part[0]] = r if part[0] != "ammo" else r.merge(sec.get("money", r))
		match part[0]:
			"name":
				_name(name, r, k, side_color(p), two, left)
			"money":
				_count(r, k, "money", short(p.get("money", 0)), col("MONEY_COLOR"), left)
			"ammo":
				var ammo := int(p.get("ammo", 0))
				_count(r, k, "ammo", short(ammo), col("AMMO_COLOR") if ammo > 0 else col("BAD_TEXT"), left)
			"gear":
				_gear(p, gear, r, k, left, cs * GEAR_K)
			"effects":
				_effects(p, r, k, left, cs)
		x += w + (MONEY_GAP if part[0] == ("money" if left else "ammo") else GAP) * k


func _name(text: String, r: Rect2, k: float, color: Color, two: bool, left: bool) -> void:
	var fs := 13 if two else 15
	var f := font(true)
	var full := text
	while text.length() > 1 and f.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x * k > r.size.x:
		text = text.substr(0, text.length() - 2) + "…"
	var tw := f.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x * k
	var x := r.position.x if left else r.end.x - tw
	draw_set_transform(Vector2(x, r.get_center().y), 0, Vector2(k, 1))
	draw_string(f, Vector2(0, fs * 0.36), text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, color)
	draw_set_transform(Vector2.ZERO)
	_tips.append([r, {"name": full, "color": color}])


func _count(r: Rect2, k: float, kind: String, text: String, color: Color, left: bool) -> void:
	var c := Vector2(r.position.x + ICON_R * k if left else r.end.x - (2 * ICON_R + 3 + NUM_W) * k + ICON_R * k, r.get_center().y)
	if kind == "money":
		draw_circle(c, ICON_R * k, col("MONEY_COLOR"))
		draw_arc(c, ICON_R * k - 1.5, 0, TAU, 16, Color8(180, 130, 30), 1.5)
	else:
		draw_rect(Rect2(c.x - 2.5 * k, c.y - ICON_R + 1, 5 * k, 2 * ICON_R - 2), col("AMMO_COLOR"))
	draw_set_transform(Vector2(c.x + (ICON_R + 3) * k, c.y), 0, Vector2(k, 1))
	draw_string(font(), Vector2(0, 4), text, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, color)
	draw_set_transform(Vector2.ZERO)


func _gear(p: Dictionary, gear: Array, r: Rect2, k: float, left: bool, cs: float) -> void:
	var have: Array = p.get("gear", [])
	var list := gear.duplicate()
	if not left:
		list.reverse()
	for i in list.size():
		var g: String = list[i]
		var step := (cs + SLOT_GAP_IN) * k
		var c := Vector2(r.position.x + (i + 0.5) * step, r.get_center().y)
		var box := Rect2(c - Vector2.ONE * cs * k / 2, Vector2.ONE * cs * k)      # квадрат: тесно — меньше, но квадрат
		var cnt := have.count(g)
		draw_rect(box, CELL)
		if cnt == 0:                                       # трафарет: где появится вещь — серая тень значка
			draw_rect(box, Color(1, 1, 1, 0.14), false, 1)
			_icon(g, c, cs * k / 2.0 - 3, 0.35, Color(0.55, 0.55, 0.62))
		else:
			draw_rect(box, _item_color(g), false, 1)
			_icon(g, c, cs * k / 2.0 - 3)
			if cnt > 1:
				_text_r("×%d" % cnt, Vector2(box.end.x - 2, box.position.y + 11), 11, GOLD_TEXT, true)
		_tips.append([box, g])


func _effects(p: Dictionary, r: Rect2, k: float, left: bool, cs: float) -> void:
	var list := effects_of(p).slice(0, EFFECT_SLOTS)        # в порядке наложения; первый — у внешнего края
	var t := Time.get_ticks_msec()
	for i in EFFECT_SLOTS:
		var slot := i if left else EFFECT_SLOTS - 1 - i
		var c := Vector2(r.position.x + (slot + 0.5) * (cs + SLOT_GAP_IN) * k, r.get_center().y)
		var box := Rect2(c - Vector2.ONE * cs * k / 2, Vector2.ONE * cs * k)
		draw_rect(box, Color(1, 1, 1, 0.05))
		if i >= list.size():
			continue
		var it: Array = list[i]
		var kind: String = it[0]
		var ic := c - Vector2(0, 2)
		var rr := cs * k / 2.0 - 4
		if kind == "land_burn":
			_flame(ic + Vector2(0, 1), rr - 1)
		elif kind == "foe_burn":
			_flame(ic + Vector2(0, 1), rr - 1 + sin(t / 110.0), false, Color8(230, 60, 30), Color8(255, 200, 80))
		elif kind == "mob_burn":
			_flame(ic + Vector2(0, 1), rr - 1 + sin(t / 110.0), false, Color8(170, 90, 230), Color8(235, 200, 255))
		else:
			_icon(kind, ic, rr)
		if not kind in ["foe_burn", "mob_burn"]:          # на время — полоска внизу места
			var bw := box.size.x - 4
			var by := box.end.y - 5
			draw_rect(Rect2(box.position.x + 1, by - 1, bw + 2, 5), Color8(16, 12, 20))
			draw_rect(Rect2(box.position.x + 2, by, roundf(bw * clampf(float(it[3]), 0, 1)), 3), it[2].lightened(0.2))
		_tips.append([box, {"burn": p} if kind == "land_burn" else kind])


# Эффекты мага на время — [значок, "", цвет, доля оставшегося 0..1], в порядке наложения (так их шлёт сервер);
# за ними яд «Склянки», горение на чужой земле и земле мобов, своё «Жжение», окно «Из пепла».
func effects_of(p: Dictionary) -> Array:
	var out := []
	var effects: Dictionary = p.get("effects", {})
	var full = p.get("effects_full", {})
	var names_ := effects.keys()
	var icons: Dictionary = assets.content.get("effects", {}).get("icon", {})
	for e in names_:
		var kind: String = icons.get(e, e)
		var t: float = effects[e]
		var text := ("%d×%d" % [p.get("shield_hits", 0), roundi(t)]) if e == "shield" else "%d" % roundi(t)
		var total := float(full.get(e, t)) if full is Dictionary else t
		out.append([kind, text, _item_color(kind), t / maxf(0.01, total)])     # 4-е — сколько осталось: полоска
	var venom := float(p.get("venom", 0))
	if venom > 0:                                   # яд «Склянки» — не эффект, но тоже на время
		out.append(["poison_flask", "%d" % ceili(venom), _item_color("poison_flask"), venom / maxf(0.01, float(cfg("FLASK_TIME")))])
	if p.get("burn") == "arena":                    # стоит на земле мобов — она жжёт, пока не сойдёт (без срока)
		out.append(["mob_burn", "", Color8(214, 160, 255), 1.0])
	elif p.get("burn"):                             # горит на чужой земле (след, фонтан) — тоже, пока не сойдёт
		out.append(["foe_burn", "", Color8(255, 120, 30), 1.0])
	var burn := float(p.get("land_burn", 0) if p.get("land_burn") != null else 0)
	if burn > 0:                                    # «Жжение земли» идёт
		out.append(["land_burn", "", Color8(255, 150, 40), burn / float(cfg("LAND_BURN_TIME"))])
	var ash := float(p.get("ash", 0))
	if ash > 0:                                     # окно «Из пепла»
		out.append(["ash", "%d" % ceili(ash), _item_color("ash"), ash / float(cfg("ASH_TIME"))])
	return out


func _item_color(kind: String) -> Color:
	var c = assets.content.get("items", {}).get(kind, {}).get("color")
	return Color8(int(c[0]), int(c[1]), int(c[2])) if c is Array else WHITE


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
