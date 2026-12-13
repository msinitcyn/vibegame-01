# Справка: «Об игре», «Маги», «Артефакты» и «Правила».
# «Артефакты» начинаются с квадратиков земель (центральный магазин, расходники и шесть фракций),
# внутри земли — список её артефактов и сценка рядом. Сценка — тот же ReplayScreen в SubViewport 2:1.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const ReplayScreen = preload("res://scripts/screens/replay_screen.gd")

const TABS := ["about", "mages", "artifacts", "rules"]
const BASICS := ["walk", "shoot", "melee", "foe_land"]
const FACTIONS := ["fire", "light", "wind", "frost", "dark", "earth"]
const PREVIEW_W := 626
const PREVIEW_H := 313

var app
var tab := "artifacts"
var land := ""
var sel := 0
var _fallback_icons := {}


func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey) or not e.pressed or e.echo:
		return
	if e.keycode == KEY_ESCAPE:
		app.open_menu()
	elif e.keycode >= KEY_1 and e.keycode <= KEY_4:
		_open(TABS[int(e.keycode - KEY_1)])


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	_tabs()
	match tab:
		"about":
			_about()
		"mages":
			_mages()
		"artifacts":
			_artifacts()
		"rules":
			_rules()


# ------------------------------------------------------------------ общее

func _tabs() -> void:
	var bar := UI.hbox([], 8)
	bar.position = Vector2(32, 14)
	for name in TABS:
		var b := UI.button(_tab_name(name), func(): _open(name), 18)
		b.toggle_mode = true
		b.button_pressed = name == tab
		b.custom_minimum_size = Vector2(150, 38)
		bar.add_child(b)
	add_child(bar)
	var back := UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 18)
	back.position = Vector2(868, 14)
	back.custom_minimum_size = Vector2(100, 38)
	add_child(back)


func _open(name: String) -> void:
	tab = name
	land = ""
	sel = 0
	build()


func _tab_name(name: String) -> String:
	match name:
		"about":
			return _t("help.tab_about", "About")
		"mages":
			return _t("help.tab_mages", "Mages")
		"artifacts":
			return _t("help.tab_artifacts", "Artifacts")
		_:
			return _t("help.rules", "Rules")


func _t(key: String, fallback: String) -> String:
	if app == null or app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s


func _wrapped(text: String, size: int, width: int, color := UI.TEXT) -> Label:
	var l := UI.label(text, size, color)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size = Vector2(width, 0)
	return l


# ------------------------------------------------------------------ «Об игре»

func _about() -> void:
	var box := UI.vbox([], 14)
	box.position = Vector2(60, 96)
	box.size = Vector2(880, 530)
	add_child(box)
	var title := UI.label("Spellgunners", 54, UI.ACCENT)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(title)
	var text := _wrapped(_t("help.about_text", "A duel of mages with guns."), 22, 880)
	text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(text)
	var spacer := Control.new()
	spacer.custom_minimum_size = Vector2(0, 18)
	box.add_child(spacer)
	var watch := UI.button(_t("help.watch_intro", "Watch the intro"), _watch_intro, 20)
	watch.custom_minimum_size = Vector2(320, 44)
	watch.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(watch)
	var check := CheckButton.new()
	check.text = _t("help.intro_on_start", "Show at startup")
	check.button_pressed = bool(Settings.get_value("ui", "intro_on_start", true))
	check.toggled.connect(func(on): Settings.set_value("ui", "intro_on_start", on))
	check.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(check)


func _watch_intro() -> void:
	app.open_movie("intro", func(): app.open_help())


# ------------------------------------------------------------------ «Маги»

func _mages() -> void:
	var list := VBoxContainer.new()
	list.position = Vector2(32, 96)
	list.size = Vector2(240, 560)
	list.add_theme_constant_override("separation", 6)
	add_child(list)
	for kind in BASICS:
		var b := UI.button(_basic_name(kind), func(): _select(kind), 18)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(236, 44)
		b.toggle_mode = true
		b.button_pressed = sel == BASICS.find(kind)
		list.add_child(b)
	var right := VBoxContainer.new()
	right.position = Vector2(300, 96)
	right.size = Vector2(PREVIEW_W, 570)
	right.add_theme_constant_override("separation", 8)
	add_child(right)
	var kind: String = BASICS[clampi(sel, 0, BASICS.size() - 1)]
	right.add_child(_preview_box(kind, PREVIEW_W, PREVIEW_H))
	var name_label := UI.label(_basic_name(kind), 26, UI.ACCENT)
	right.add_child(name_label)
	var text := _basic_text(kind)
	if text != "":
		var scroll := ScrollContainer.new()
		scroll.custom_minimum_size = Vector2(PREVIEW_W, 108)
		scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
		scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		scroll.add_child(_wrapped(text, 16, PREVIEW_W - 18))
		right.add_child(scroll)
	if _has_demo(kind):
		var play := UI.button(_t("help.play_scene", "Play scene"), func(): _play(kind), 18)
		play.custom_minimum_size = Vector2(180, 38)
		play.size_flags_horizontal = Control.SIZE_SHRINK_END
		right.add_child(play)
	else:
		right.add_child(UI.label(_t("help.no_demo", "no scene yet"), 14, UI.DIM))


func _select(index: int) -> void:
	sel = index
	build()


func _basic_name(kind: String) -> String:
	return _t("basic." + kind, kind.capitalize().replace("_", " "))


func _basic_text(kind: String) -> String:
	if app == null or app.assets == null:
		return ""
	var cfg := _config()
	var args := {}
	_add_num(args, "cd", cfg, "SHOT_COOLDOWN")
	_add_num(args, "melee", cfg, "MELEE_DAMAGE")
	_add_num(args, "melee_cd", cfg, "MELEE_COOLDOWN")
	_add_num(args, "dps", cfg, "FOE_LAND_DPS")
	_add_num(args, "arena_dps", cfg, "ARENA_DPS")
	var key := "basic.%s_help" % kind
	var s: String = app.assets.text(key)
	return "" if s == key else s.format(args)


# ------------------------------------------------------------------ «Артефакты»

func _artifacts() -> void:
	if land == "":
		_land_grid()
	else:
		_land_page()


func _land_grid() -> void:
	var title := UI.label(_t("help.tab_artifacts", "Artifacts"), 30, UI.ACCENT)
	title.position = Vector2(32, 82)
	add_child(title)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.position = Vector2(56, 126)
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 16)
	add_child(grid)
	for shop in ["arena", "neutral"] + FACTIONS:
		grid.add_child(_land_card(shop))
	var note := _wrapped(_t("help.lands_note", "Pick a shop."), 15, 880, UI.DIM)
	note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	note.position = Vector2(60, 618)
	add_child(note)


func _land_card(shop: String) -> Button:
	var color := _land_color(shop)
	var card := Button.new()
	card.custom_minimum_size = Vector2(210, 160)
	card.tooltip_text = _land_title(shop)
	card.pressed.connect(func(): _open_land(shop))
	var normal := StyleBoxFlat.new()
	normal.bg_color = Color(color.r * 0.16 + 0.06, color.g * 0.16 + 0.06, color.b * 0.16 + 0.06)
	normal.border_color = color
	normal.set_border_width_all(2)
	normal.set_corner_radius_all(8)
	for state in ["normal", "hover", "pressed", "focus"]:
		var sb: StyleBoxFlat = normal.duplicate()
		if state != "normal":
			sb.bg_color = Color(color.r * 0.24 + 0.07, color.g * 0.24 + 0.07, color.b * 0.24 + 0.07)
			sb.border_color = UI.ACCENT
		card.add_theme_stylebox_override(state, sb)
	var box := UI.vbox([], 6)
	box.set_anchors_preset(Control.PRESET_FULL_RECT)
	box.offset_left = 12
	box.offset_top = 10
	box.offset_right = -12
	box.offset_bottom = -10
	card.add_child(box)
	box.add_child(_wrapped(_land_title(shop), 18, 186, color))
	var spacer := Control.new()
	spacer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	box.add_child(spacer)
	var kinds := _land_items(shop)
	if kinds.is_empty():
		box.add_child(UI.label(_t("help.no_items", "No artifacts"), 13, UI.DIM))
	else:
		box.add_child(_icon_row(kinds))
	_ignore_mouse(box)
	return card


func _icon_row(kinds: Array) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 3)
	for i in mini(kinds.size(), 8):
		var kind: String = kinds[i]
		var icon := TextureRect.new()
		icon.texture = _icon_texture(kind)
		icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.custom_minimum_size = Vector2(21, 21)
		row.add_child(icon)
	if kinds.size() > 8:
		row.add_child(UI.label("+%d" % (kinds.size() - 8), 12, UI.DIM))
	return row


func _open_land(shop: String) -> void:
	land = shop
	sel = 0
	build()


func _land_page() -> void:
	var back := UI.button("← " + _t("help.tab_artifacts", "Artifacts"), func(): land = ""; sel = 0; build(), 16)
	back.position = Vector2(32, 78)
	back.custom_minimum_size = Vector2(150, 34)
	add_child(back)
	var title := UI.label(_land_title(land), 26, _land_color(land))
	title.position = Vector2(196, 78)
	add_child(title)
	var kinds := _land_items(land)
	if kinds.is_empty():
		var empty := _wrapped(_t("help.no_items", "No artifacts"), 20, 880, UI.DIM)
		empty.position = Vector2(60, 180)
		add_child(empty)
		return
	sel = clampi(sel, 0, kinds.size() - 1)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(32, 126)
	scroll.size = Vector2(290, 540)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(scroll)
	var list := UI.vbox([], 4)
	list.custom_minimum_size = Vector2(286, 0)
	scroll.add_child(list)
	for i in kinds.size():
		var kind: String = kinds[i]
		var b := UI.button(app.assets.item_name(kind), func(): _select_artifact(i), 16)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(286, 42)
		b.toggle_mode = true
		b.button_pressed = i == sel
		var tex = _icon_texture(kind)
		if tex != null:
			b.icon = tex
			b.expand_icon = true
			b.add_theme_constant_override("icon_max_width", 26)
		list.add_child(b)
	_artifact_info(kinds[sel])


func _select_artifact(index: int) -> void:
	sel = index
	build()


func _artifact_info(kind: String) -> void:
	var right := VBoxContainer.new()
	right.position = Vector2(340, 126)
	right.size = Vector2(PREVIEW_W, 540)
	right.add_theme_constant_override("separation", 8)
	add_child(right)
	right.add_child(_preview_box(kind, PREVIEW_W, PREVIEW_H))
	right.add_child(UI.label(app.assets.item_name(kind), 26, UI.ACCENT))
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(PREVIEW_W, 120)
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.add_child(_wrapped(app.assets.item_help(kind), 16, PREVIEW_W - 18))
	right.add_child(scroll)
	if _has_demo(kind):
		var more := UI.button(_t("help.more", "More"), func(): _play(kind), 18)
		more.custom_minimum_size = Vector2(180, 38)
		more.size_flags_horizontal = Control.SIZE_SHRINK_END
		right.add_child(more)
	else:
		right.add_child(UI.label(_t("help.no_demo", "no scene yet"), 14, UI.DIM))


# ------------------------------------------------------------------ земля и её артефакты

func _land_title(shop: String) -> String:
	if shop == "arena":
		return _t("helpshop.arena", "Central shop")
	if shop == "neutral":
		return _t("helpshop.neutral", "Neutral shops")
	var hero := _t("hero." + shop, shop.capitalize())
	return _t("helpshop.hero", "{hero} shop").replace("{hero}", hero)


func _land_color(shop: String) -> Color:
	match shop:
		"arena":
			return UI.ACCENT
		"neutral":
			return Color8(200, 205, 220)
		"fire":
			return Color8(255, 90, 80)
		"light":
			return Color8(255, 214, 80)
		"wind":
			return Color8(170, 230, 255)
		"frost":
			return Color8(215, 238, 255)
		"dark":
			return Color8(185, 120, 245)
		"earth":
			return Color8(72, 168, 96)
	return UI.ACCENT


func _land_items(shop: String) -> Array:
	if shop == "":
		return []
	if shop == "arena":
		return _strings(_first_shop().get("stock", {}).get("mob", []))
	if shop == "neutral":
		return _strings(_first_shop().get("stock", {}).get("neutral", []))
	var data := _shop(shop)
	var casts := _strings(data.get("casts", []))
	if not casts.is_empty():
		return casts
	var stock: Dictionary = data.get("stock", {})
	var kinds := _strings(stock.get("land", []))
	if not kinds.is_empty():
		return kinds
	for kind in _items():
		var info = _items()[kind]
		if info is Dictionary and str(info.get("hero", "")) == shop:
			kinds.append(str(kind))
	return kinds


func _first_shop() -> Dictionary:
	var shops := _shops()
	for key in shops:
		if shops[key] is Dictionary:
			return shops[key]
	return {}


func _shop(hero: String) -> Dictionary:
	var data = _shops().get(hero, {})
	return data if data is Dictionary else {}


func _strings(raw) -> Array:
	var out := []
	if raw is Array:
		for item in raw:
			out.append(str(item))
	return out


func _items() -> Dictionary:
	return _content().get("items", {})


func _shops() -> Dictionary:
	return _content().get("shops", {})


func _content() -> Dictionary:
	return app.assets.content if app != null and app.assets != null else {}


# ------------------------------------------------------------------ сценка в окне 2:1

func _preview_box(kind: String, width: int, height: int) -> Control:
	var panel := PanelContainer.new()
	panel.custom_minimum_size = Vector2(width, height)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color8(14, 16, 22)
	sb.border_color = Color8(90, 96, 120)
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(6)
	sb.content_margin_left = 0
	sb.content_margin_right = 0
	sb.content_margin_top = 0
	sb.content_margin_bottom = 0
	panel.add_theme_stylebox_override("panel", sb)
	if not _has_demo(kind):
		var box := UI.vbox([], 8)
		box.alignment = BoxContainer.ALIGNMENT_CENTER
		var icon := TextureRect.new()
		icon.texture = _icon_texture(kind)
		icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.custom_minimum_size = Vector2(96, 96)
		icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		box.add_child(icon)
		var note := UI.label(_t("help.no_demo", "no scene yet"), 16, UI.DIM)
		note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		box.add_child(note)
		panel.add_child(box)
		return panel
	var view := SubViewportContainer.new()
	view.stretch = true
	view.custom_minimum_size = Vector2(width, height)
	var viewport := SubViewport.new()
	viewport.size = Vector2i(width, height)
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	view.add_child(viewport)
	var replay := ReplayScreen.new()
	replay.setup(app, kind, Callable(), false)
	replay.size = Vector2(1000, 724)
	replay.set_process_unhandled_input(false)
	viewport.add_child(replay)
	replay.ready.connect(_preview_ready.bind(replay), CONNECT_ONE_SHOT)
	panel.add_child(view)
	return panel


func _preview_ready(replay) -> void:
	if replay.field == null:
		return
	if replay.label != null:
		replay.label.visible = false
	var view := [0.0, 112.0, 1000.0, 500.0]
	if replay.header is Dictionary:
		var stages = replay.header.get("stages", [])
		if stages is Array and not stages.is_empty():
			var stage = stages[0]
			if stage is Dictionary:
				var data = stage.get("data", {})
				if data is Dictionary:
					var raw = data.get("view")
					if raw is Array and raw.size() >= 4:
						view = [float(raw[0]), float(raw[1]), maxf(1.0, float(raw[2])), maxf(1.0, float(raw[3]))]
	var camera := Camera2D.new()
	camera.enabled = true
	camera.position = Vector2(view[0] + view[2] / 2.0, view[1] + view[3] / 2.0)
	replay.field.add_child(camera)
	camera.make_current()
	replay.set_meta("preview_camera", camera)
	replay.set_meta("preview_view", view)
	_fit_preview(replay)
	var viewport = replay.get_parent()
	if viewport is SubViewport:
		viewport.size_changed.connect(func(): _fit_preview(replay))


func _fit_preview(replay) -> void:
	var camera = replay.get_meta("preview_camera", null)
	var view = replay.get_meta("preview_view", [])
	var viewport = replay.get_parent()
	if camera == null or not camera is Camera2D or not viewport is SubViewport or view.size() < 4:
		return
	camera.zoom = Vector2(float(viewport.size.x) / float(view[2]), float(viewport.size.y) / float(view[3]))


func _has_demo(kind: String) -> bool:
	var dir := ""
	if app != null and app.pack != null:
		dir = app.pack.files_dir()
	elif app != null and app.assets != null:
		dir = app.assets.dir
	return dir != "" and FileAccess.file_exists(dir + "records/demos/" + kind + ".rec.gz")


func _play(kind: String) -> void:
	app.open_replay(kind, func(): app.open_help())


func _icon_texture(kind: String):
	if app != null and app.assets != null:
		var info = _items().get(kind, {})
		if info is Dictionary:
			var path := str(info.get("icon", ""))
			if path != "":
				var tex = app.assets.texture(path)
				if tex != null:
					return tex
		var tex = app.assets.texture("icons/%s.png" % kind)
		if tex != null:
			return tex
	return _fallback_icon(kind)


func _fallback_icon(kind: String):
	if _fallback_icons.has(kind):
		return _fallback_icons[kind]
	var color := UI.ACCENT
	var info = _items().get(kind, {})
	if info is Dictionary:
		var raw = info.get("color", [])
		if raw is Array and raw.size() >= 3:
			color = Color8(int(raw[0]), int(raw[1]), int(raw[2]))
	var image := Image.create_empty(32, 32, false, Image.FORMAT_RGBA8)
	image.fill(color)
	var tex := ImageTexture.create_from_image(image)
	_fallback_icons[kind] = tex
	return tex


func _ignore_mouse(node: Node) -> void:
	for child in node.get_children():
		if child is Control:
			child.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_ignore_mouse(child)


# ------------------------------------------------------------------ «Правила»

func _rules() -> void:
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(60, 90)
	scroll.size = Vector2(880, 590)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(scroll)
	var box := UI.vbox([], 10)
	box.custom_minimum_size = Vector2(860, 0)
	scroll.add_child(box)
	var args := _note_args()
	for i in range(1, 11):
		var key := "note.%d" % i
		var text := _t(key, "Note %d" % i)
		if app != null and app.assets != null:
			text = text.format(args)
		box.add_child(_wrapped("•  " + text, 16, 860))


func _note_args() -> Dictionary:
	var cfg := _config()
	var args := {}
	_add_num(args, "art_life", cfg, "ARTIFACT_LIFETIME")
	_add_num(args, "queue", cfg, "QUEUE_SHOWN")
	_add_num(args, "weapon", cfg, "WEAPON_TIME")
	_add_num(args, "wmax", cfg, "WEAPON_MAX")
	_add_num(args, "ammo", cfg, "START_AMMO")
	_add_num(args, "pack", cfg, "AMMO_PACK")
	_add_num(args, "every", cfg, "MOB_EVERY")
	_add_num(args, "mmax", cfg, "MOB_TOTAL_SLOTS")
	_add_num(args, "ranged", cfg, "MOB_RANGED_EVERY")
	_add_num(args, "range", cfg, "MOB_RANGE")
	_add_num(args, "melee", cfg, "MELEE_DAMAGE")
	_add_num(args, "melee_cd", cfg, "MELEE_COOLDOWN")
	_add_num(args, "dps", cfg, "FOE_LAND_DPS")
	_add_num(args, "arena_dps", cfg, "ARENA_DPS")
	return args


func _add_num(args: Dictionary, name: String, cfg: Dictionary, key: String) -> void:
	if cfg.has(key) and cfg[key] != null:
		args[name] = _num(cfg[key])


func _config() -> Dictionary:
	return _content().get("config", {})


func _num(x) -> String:
	var f := float(x)
	var s := str(int(f)) if f == int(f) else str(snappedf(f, 0.01))
	if "." in s:
		s = s.replace(".", _t("decimal", "."))
	return s
