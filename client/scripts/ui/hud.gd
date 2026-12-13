# Панель сверху (задача 2.4) — как duel/ui/play.py: draw_hud (1×1), draw_team_hud (2×2), draw_wave_timer;
# геометрия — duel/ui/layout.py. Без подсказок по наведению и магазина (это задача 3.5 и дальше).
#
#   hud.assets = assets; hud.state = снимок; hud.me = своё место; hud.names = {место: имя}; hud.armed = выбор
extends Node2D

const W := 1000
const HUD_H := 84
const CHIP_R := 9
const CHIP_GAP := 10
const BG := Color8(30, 33, 45)
const CELL := Color8(22, 24, 34)
const GREY := Color8(120, 120, 130)
const WHITE := Color(1, 1, 1)
const GOLD_TEXT := Color8(255, 235, 140)
const TEAM := {"blue": Color(0.51, 0.78, 1.0), "red": Color(1.0, 0.31, 0.31)}

var assets
var state = null
var me = null
var names := {}
var armed = null
var keys := ["1", "2", "3", "4"]
var banner := ""                 # крупная надпись посреди поля: отсчёт, «вы смотрите»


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
	draw_rect(Rect2(0, 0, W, HUD_H), BG)
	draw_line(Vector2(0, HUD_H), Vector2(W, HUD_H), GREY, 2)
	if state == null or assets == null:
		return
	_wave_timer()
	if banner != "":
		_text_c(banner, Vector2(W / 2, 300), 48 if banner.length() < 4 else 22, Color(1, 1, 1, 0.9), true)
	if state.get("winner") != null:                      # итог партии — поверх поля
		draw_rect(Rect2(300, 360, 400, 80), Color(0, 0, 0, 0.7))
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
		_text_c(line, Vector2(W / 2, 410), 32, TEAM.get(wid, WHITE), true)
	var players: Array = state.get("players", [])
	if players.size() > 2:
		_team_hud(players)
		return
	for p in players:
		var left: bool = p.get("team", p["id"]) == "blue"
		var cells := _inventory_rects(left)
		_cells(p, cells, 40)
		var inv_w: float = cells[-1].end.x - cells[0].position.x
		_status_block(p, left, inv_w)


# Ячейка своего мага под точкой экрана (номер) или -1.
func cell_at(pos: Vector2, pid) -> int:
	if state == null or pid == null:
		return -1
	var players: Array = state.get("players", [])
	var cells: Array
	if players.size() > 2:
		var team := "blue" if str(pid).begins_with("blue") else "red"
		cells = _team_rects(team == "blue", 0 if pid == team else 1)
	else:
		var p = null
		for q in players:
			if q["id"] == pid:
				p = q
		if p == null:
			return -1
		cells = _inventory_rects(p.get("team", pid) == "blue")
	for i in cells.size():
		if cells[i].has_point(pos):
			return i
	return -1


# ------------------------------------------------------------------ таймер волн

func _wave_timer() -> void:
	var hc: int = cfg("HUD_CENTER", 62)
	var box := Rect2(W / 2 - hc + 6, 8, 2 * hc - 12, HUD_H - 16)
	draw_rect(box, Color8(20, 18, 30))
	draw_rect(box, Color8(90, 80, 120), false, 1)
	var left := maxf(0.0, state.get("next_wave", 0.0) - state.get("time", 0.0))
	var wave: int = state.get("wave", 0)
	var t1: String = assets.text_args("wave.title", {"n": maxi(1, wave)})
	var t2: String = assets.text_args("wave.in" if wave == 0 else "wave.next", {"s": "%d" % roundi(left)})
	_text_c(t1, Vector2(box.get_center().x, box.position.y + 30), 14, col("MOB_IDLE_COLOR"))
	if left < 3600.0:                       # обучение: волн нет (срок «никогда») — без строки ожидания
		_text_c(t2, Vector2(box.get_center().x, box.position.y + 47), 14, WHITE)
	draw_circle(Vector2(box.get_center().x, box.position.y + 16), 8, Color8(90, 140, 60))


# ------------------------------------------------------------------ ячейки

func _inventory_rects(left: bool) -> Array:
	var size := 40
	var gap := 4
	var n: int = cfg("INVENTORY_SIZE", 4)
	var width := n * size + (n - 1) * gap
	var hc: int = cfg("HUD_CENTER", 62)
	var x0: int = W / 2 - hc - width if left else W / 2 + hc
	var y := (HUD_H - size) / 2
	var out := []
	for i in n:
		out.append(Rect2(x0 + i * (size + gap), y, size, size))
	return out


func _team_rects(left: bool, row: int) -> Array:
	var size := 34
	var gap := 3
	var n: int = cfg("INVENTORY_SIZE", 4)
	var cy := 4 + row * 40 + 18
	var width := n * size + (n - 1) * gap
	var hc: int = cfg("HUD_CENTER", 62)
	var x0: int = W / 2 - hc - 6 - width if left else W / 2 + hc + 6
	var out := []
	for i in n:
		out.append(Rect2(x0 + i * (size + gap), cy - size / 2, size, size))
	return out


func _cells(p: Dictionary, cells: Array, size: int) -> void:
	var color := side_color(p)
	var mine: bool = p["id"] == me
	var items: Array = p.get("items", [])
	var charges: Array = p.get("charges", [])
	var counts: Array = p.get("counts", [])
	var cds: Array = p.get("item_cd", [])
	var costs: Array = p.get("item_mana", [])
	for i in cells.size():
		var rect: Rect2 = cells[i]
		var kind = items[i] if i < items.size() else null
		draw_rect(rect, CELL)
		draw_rect(rect, color if kind else GREY, false, 1)
		if mine and armed != null and armed[0] == i:
			var k := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 120.0)
			draw_rect(rect.grow(2), Color8(255, int(200 + 40 * k), 80), false, 3)
		if kind:
			_icon(kind, rect.get_center(), size / 2 - 4)
			if i < charges.size() and charges[i]:
				_text(n(charges[i]), rect.position + Vector2(2, 11), 11, GOLD_TEXT, true)
			if i < counts.size() and counts[i] > 1:
				_text_r("×" + n(counts[i]), Vector2(rect.end.x - 2, rect.position.y + 11), 11, GOLD_TEXT, true)
			if i < cds.size() and cds[i]:                       # кулдаун — тёмная шторка снизу на оставшуюся долю
				var h := roundf(rect.size.y * minf(1.0, cds[i]))
				draw_rect(Rect2(rect.position.x, rect.end.y - h, rect.size.x, h), Color(0, 0, 0, 0.59))
			if i < costs.size() and costs[i] and p.get("mana", 0) < costs[i]:     # не хватает маны
				draw_rect(rect, Color8(10, 20, 60, 150))
				_text_c(n(costs[i]), rect.get_center() + Vector2(0, 4), 11, Color8(140, 180, 255), true)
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


# ------------------------------------------------------------------ статус: имя, снаряжение, значки, опыт

func _status_block(p: Dictionary, left: bool, inv_w: float) -> void:
	var hc: int = cfg("HUD_CENTER", 62)
	var avail := W / 2 - hc - inv_w - 20
	var color := side_color(p)
	# имя и 4 значка снаряжения
	var name := label(p["id"])
	var lives = state.get("team_lives")
	if lives is Dictionary and lives.has(p.get("team", p["id"])):
		name += "  ♥%d" % lives[p.get("team", p["id"])]
	var f := font(true)
	var name_w := f.get_string_size(name, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x
	var gear: Array = cfg("GEAR_ITEMS", [])
	var width := name_w + 12 + gear.size() * 24
	var k := minf(1.0, avail / width)
	var x0: float = 10.0 if left else W - 10 - width * k
	var cy := HUD_H / 2 - 14
	draw_set_transform(Vector2(x0, cy), 0, Vector2(k, 1))
	draw_string(f, Vector2(0, 6), name, HORIZONTAL_ALIGNMENT_LEFT, -1, 18, color)
	var have: Array = p.get("gear", [])
	var gx := name_w + 12
	for g in gear:
		var n := have.count(g)
		_icon(g, Vector2(gx + 11, 0), 10, 1.0 if n else 0.2)
		if n > 1:
			_text(str(n), Vector2(gx + 14, 10), 11, Color8(255, 230, 140), true)
		gx += 24
	draw_set_transform(Vector2.ZERO)
	# значки: уровень, деньги, патроны, мана, эффекты с таймерами
	var chips := chips_for(p)
	var total := 0.0
	var sf := font()
	for c in chips:
		total += _chip_w(c, sf) + CHIP_GAP
	total = maxf(1.0, total - CHIP_GAP)
	var kc := minf(1.0, avail / total)
	var cx0: float = 10.0 if left else W - 10 - total * kc
	var ccy := HUD_H / 2 + 14
	draw_set_transform(Vector2(cx0, ccy), 0, Vector2(kc, 1))
	_draw_chips(chips, sf)
	draw_set_transform(Vector2.ZERO)
	# полоска опыта
	var levels: Array = cfg("XP_LEVELS", [0])
	var lv: int = p.get("level", 1)
	var start: float = levels[lv - 1] if lv > 0 and lv <= levels.size() else 0.0
	var nxt = p.get("xp_next")
	var share := 1.0 if nxt == null else clampf((p.get("xp", 0) - start) / maxf(1.0, nxt - start), 0, 1)
	var bx0 := minf(x0, cx0)
	var bx1 := maxf(x0 + width * k, cx0 + total * kc)
	var y := minf(HUD_H - 5, ccy + CHIP_R + 2)
	draw_rect(Rect2(bx0, y, bx1 - bx0, 4), Color8(16, 18, 26))
	if share > 0:
		draw_rect(Rect2(bx0, y, maxf(1, (bx1 - bx0) * share), 4), Color8(150, 120, 255))


func chips_for(p: Dictionary) -> Array:
	var out := [["+", "Lv%d" % p.get("level", 1), col("MONEY_COLOR")]]
	if p.get("lives_total", 1) > 1:
		out.append(["+", "x%d" % p.get("lives", 1), col("BAD_TEXT")])
	out.append(["money", n(p.get("money", 0)), col("MONEY_COLOR")])
	var ammo: int = p.get("ammo", 0)
	out.append(["ammo", n(ammo), col("AMMO_COLOR") if ammo > 0 else col("BAD_TEXT")])
	if p.get("max_mana"):
		out.append(["mana", n(p.get("mana", 0)), Color8(120, 170, 255)])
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


func _item_color(kind: String) -> Color:
	var c = assets.content.get("items", {}).get(kind, {}).get("color")
	return Color8(int(c[0]), int(c[1]), int(c[2])) if c is Array else WHITE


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


# ------------------------------------------------------------------ 2×2

func _team_hud(players: Array) -> void:
	var by_id := {}
	for p in players:
		by_id[p["id"]] = p
	var lives = state.get("team_lives")
	for team in ["blue", "red"]:
		var left: bool = team == "blue"
		for row in 2:
			var pid: String = team if row == 0 else team + "2"
			if not by_id.has(pid):
				continue
			var p: Dictionary = by_id[pid]
			var cells := _team_rects(left, row)
			_cells(p, cells, 34)
			var cy := 4 + row * 40 + 18
			var name := ("★ " if row == 0 else "") + label(pid)
			if row == 0 and lives is Dictionary and lives.has(team):
				name += "  ♥%d" % lives[team]
			if p.get("out"):
				name += "  ✕"
			var f := font()
			var nw := f.get_string_size(name, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
			var x0: float = cells[0].position.x
			var x1: float = cells[-1].end.x
			var room: float = (x0 - 16) if left else (W - x1 - 16)
			var chips := chips_for(p)
			var total := 0.0
			for c in chips:
				total += _chip_w(c, f) + CHIP_GAP
			total = maxf(1.0, total - CHIP_GAP) * 0.75
			var k := minf(0.75, 0.75 * maxf(10.0, room - nw - 8) / total) if total > room - nw - 8 else 0.75
			var cw := total / 0.75 * k
			if left:
				draw_string(f, Vector2(10, cy + 5), name, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, side_color(p))
				draw_set_transform(Vector2(18 + nw, cy), 0, Vector2(k, 0.75))
			else:
				draw_string(f, Vector2(W - 10 - nw, cy + 5), name, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, side_color(p))
				draw_set_transform(Vector2(W - 18 - nw - cw, cy), 0, Vector2(k, 0.75))
			_draw_chips(chips, f)
			draw_set_transform(Vector2.ZERO)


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
