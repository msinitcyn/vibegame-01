# «Как играть»: основы, артефакты и герои. У артефакта со сценкой — кнопка «Сценка»: запись
# records/demos/<вид>.rec.gz проигрывается тем же ReplayScreen (задачи 5.1–5.2).
extends Control

const UI = preload("res://scripts/ui/ui.gd")

var app
var tab := "artifacts"
var sel := 0
var kinds: Array = []
var list_box: VBoxContainer
var info: VBoxContainer


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	var bar := UI.hbox([], 8)
	bar.position = Vector2(40, 16)
	bar.add_child(UI.button(_t("help.tab_rules", "Basics"), func(): _open("basics"), 18))
	bar.add_child(UI.button(_t("help.tab_artifacts", "Artifacts"), func(): _open("artifacts"), 18))
	bar.add_child(UI.button(_t("help.tab_heroes", "Heroes"), func(): _open("heroes"), 18))
	add_child(bar)
	var back := UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 18)
	back.position = Vector2(860, 16)
	add_child(back)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(40, 70)
	scroll.size = Vector2(340, 620)
	add_child(scroll)
	list_box = UI.vbox([], 4)
	scroll.add_child(list_box)
	info = UI.vbox([], 10)
	info.position = Vector2(410, 70)
	info.size = Vector2(550, 600)
	add_child(info)
	_fill()


func _open(which: String) -> void:
	tab = which
	sel = 0
	build()


func _fill() -> void:
	UI.clear(list_box)
	UI.clear(info)
	if tab == "basics":
		_basics()
		return
	kinds = []
	if tab == "artifacts":
		kinds.assign(app.assets.content.get("items", {}).keys())
	elif tab == "heroes":
		kinds.assign(app.assets.content.get("heroes", {}).get("playable", []))
	for i in kinds.size():
		var kind: String = kinds[i]
		var b := UI.button(_kind_name(kind), func(): _select(i), 17)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		list_box.add_child(b)
	_select(sel)


func _kind_name(kind: String) -> String:
	if tab == "heroes":
		return _t("hero." + kind, kind)
	return app.assets.item_name(kind)


func _kind_text(kind: String) -> String:
	if tab == "heroes":
		return _t("hero.%s.desc" % kind, "")
	return app.assets.item_help(kind)


func _select(i: int) -> void:
	if kinds.is_empty():
		return
	sel = clampi(i, 0, kinds.size() - 1)
	UI.clear(info)
	var kind: String = kinds[sel]
	info.add_child(UI.label(_kind_name(kind), 28, UI.ACCENT))
	var text := _kind_text(kind)
	if text != "":
		var l := UI.label(text, 16)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size = Vector2(540, 0)
		info.add_child(l)
	var demo := "records/demos/%s.rec.gz" % kind
	if app.pack != null and FileAccess.file_exists(app.pack.files_dir() + demo):
		info.add_child(UI.button(_t("help.play_scene", "Play scene"), func(): _play(kind), 18))
	else:
		info.add_child(UI.label(_t("help.no_demo", "No scene for this artifact"), 14, UI.DIM))


func _play(kind: String) -> void:
	app.open_replay(kind, func(): app.open_help())


func _basics() -> void:
	var box := UI.vbox([UI.label(_t("menu.help", "How to play"), 28, UI.ACCENT)], 8)
	var cfg: Dictionary = app.assets.content.get("config", {})
	var args := {"cd": _num(cfg.get("SHOT_COOLDOWN", 0)), "melee": _num(cfg.get("MELEE_DAMAGE", 0)),
		"melee_cd": _num(cfg.get("MELEE_COOLDOWN", 0)), "dps": _num(cfg.get("FOE_LAND_DPS", 0))}
	for kind in ["walk", "shoot", "melee", "foe_land"]:
		box.add_child(UI.label(app.assets.text("basic." + kind), 20, UI.ACCENT))
		var l := UI.label(app.assets.text_args("basic.%s_help" % kind, args), 15)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size = Vector2(900, 0)
		box.add_child(l)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(40, 70)
	scroll.size = Vector2(920, 620)
	scroll.add_child(box)
	add_child(scroll)


static func _num(x) -> String:
	var f := float(x)
	return str(int(f)) if f == int(f) else str(snappedf(f, 0.01))


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s
